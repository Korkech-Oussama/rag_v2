"""Unit tests for Corpus scanning, traversal, and chunking strategies."""

from pathlib import Path

import pytest

from src.chunking import Corpus

ChunkTuple = tuple[str, str, int, int]


def _assert_valid_chunks(
    chunks: list[ChunkTuple],
    expected_path: str,
    raw_text: str,
    max_chunk_size: int,
) -> None:
    """Assert core chunking invariants on every emitted chunk."""
    assert len(chunks) > 0
    for chunk_text, file_path, start, end in chunks:
        assert isinstance(file_path, str)
        assert file_path == expected_path
        assert 0 <= start < end <= len(raw_text)
        assert end - start <= max_chunk_size
        assert chunk_text == raw_text[start:end]
        assert chunk_text.strip() != ""


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        pytest.param("empty.py", "", id="empty_py"),
        pytest.param("empty.md", "", id="empty_md"),
        pytest.param("ws.py", "   \n\t\n", id="ws_py"),
        pytest.param("ws.md", "   \n\t\n", id="ws_md"),
        pytest.param("crlf.md", "\r\n\r\n", id="crlf_md"),
    ],
)
def test_empty_and_whitespace_files(
    tmp_path: Path,
    filename: str,
    content: str,
) -> None:
    """Empty and whitespace-only files yield no chunks."""
    file_path = tmp_path / filename
    file_path.write_text(content, encoding="utf-8")

    corpus = Corpus(str(tmp_path))

    assert list(corpus.chunk_file(str(file_path))) == []


@pytest.mark.parametrize(
    ("filename", "create_file"),
    [
        pytest.param("notes.txt", True, id="txt_file"),
        pytest.param("data.json", True, id="json_file"),
        pytest.param("image.png", True, id="png_file"),
        pytest.param("missing.py", False, id="missing_py"),
    ],
)
def test_unsupported_and_missing_paths(
    tmp_path: Path,
    filename: str,
    create_file: bool,
) -> None:
    """Unsupported extensions and missing paths return no chunks safely."""
    file_path = tmp_path / filename
    if create_file:
        file_path.write_text("some content\n", encoding="utf-8")

    corpus = Corpus(str(tmp_path))

    assert list(corpus.chunk_file(str(file_path))) == []


def test_directory_with_py_suffix(tmp_path: Path) -> None:
    """A directory ending in .py yields no chunks instead of crashing."""
    dir_path = tmp_path / "folder.py"
    dir_path.mkdir()

    corpus = Corpus(str(tmp_path))

    assert list(corpus.chunk_file(str(dir_path))) == []


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        pytest.param("DOC.MD", "# Title\nBody text.\n", id="upper_md"),
        pytest.param(
            "MOD.PY",
            "def greet() -> str:\n    return 'hi'\n",
            id="upper_py",
        ),
    ],
)
def test_uppercase_extensions(
    tmp_path: Path,
    filename: str,
    content: str,
) -> None:
    """Uppercase .PY and .MD suffixes match in both scan and chunk_file."""
    file_path = tmp_path / filename
    file_path.write_text(content, encoding="utf-8")

    corpus = Corpus(str(tmp_path))
    chunks = list(corpus.chunk_file(str(file_path)))
    hashes = corpus.scan_files()

    _assert_valid_chunks(chunks, str(file_path), content, 2000)
    assert str(file_path) in hashes


@pytest.mark.parametrize("max_chunk_size", [1, 5, 10])
def test_tiny_max_chunk_size(tmp_path: Path, max_chunk_size: int) -> None:
    """Very small chunk caps terminate cleanly without exceeding the limit."""
    md_path = tmp_path / "long.md"
    md_text = "# Title\n" + ("a" * 80) + "\n"
    md_path.write_text(md_text, encoding="utf-8")

    py_path = tmp_path / "long.py"
    py_text = "def f() -> str:\n    return '" + ("a" * 80) + "'\n"
    py_path.write_text(py_text, encoding="utf-8")

    corpus = Corpus(str(tmp_path), max_chunk_size=max_chunk_size)
    md_chunks = list(corpus.chunk_file(str(md_path)))
    py_chunks = list(corpus.chunk_file(str(py_path)))

    _assert_valid_chunks(md_chunks, str(md_path), md_text, max_chunk_size)
    _assert_valid_chunks(py_chunks, str(py_path), py_text, max_chunk_size)


def test_md_headings_and_fences(tmp_path: Path) -> None:
    """Fenced code comments, nested fences, inline ticks, and tildes hold."""
    sec1 = (
        "# Intro\n"
        "Some intro text here.\n"
        "```python\n"
        "# not a heading\n"
        "x = 1\n"
        "```\n"
    )
    sec2 = (
        "## Nested\n"
        "````markdown\n"
        "```python\n"
        "# nested fake\n"
        "y = 2\n"
        "```\n"
        "````\n"
    )
    sec3 = "### Inline\n```foo``` is inline text.\n"
    sec4 = "## Real\n~~~\n# tilde comment\n~~~\nAfter tilde.\n"
    raw_text = "\n\n" + sec1 + sec2 + sec3 + sec4

    file_path = tmp_path / "guide.md"
    file_path.write_text(raw_text, encoding="utf-8")

    corpus = Corpus(str(tmp_path), max_chunk_size=80)
    chunks = list(corpus.chunk_file(str(file_path)))

    _assert_valid_chunks(chunks, str(file_path), raw_text, 80)
    assert len(chunks) == 4
    assert chunks[0][0] == sec1
    assert chunks[0][2] == 2
    assert chunks[1][0] == sec2
    assert chunks[2][0] == sec3
    assert chunks[3][0] == sec4


def test_md_packing_overflow_and_final_flush(tmp_path: Path) -> None:
    """Small sections pack, overflows reseed, and final flush keeps offsets."""
    sec1 = "# One\nShort section one.\n"
    sec2 = "## Two\nShort section two.\n"
    sec3 = (
        "## Three\n"
        "This third section pushes past the limit of one hundred chars.\n"
    )
    sec4 = "## Big\n" + ("Detailed line about vLLM.\n" * 6)
    sec5 = "## Tail\nFinal short note.\n"
    raw_text = sec1 + sec2 + sec3 + sec4 + sec5

    file_path = tmp_path / "packing.md"
    file_path.write_text(raw_text, encoding="utf-8")

    corpus = Corpus(str(tmp_path), max_chunk_size=100)
    chunks = list(corpus.chunk_file(str(file_path)))

    _assert_valid_chunks(chunks, str(file_path), raw_text, 100)
    assert chunks[0][0] == sec1 + sec2
    assert chunks[1][0] == sec3
    assert chunks[-1][0] == sec5
    assert chunks[-1][2] < chunks[-1][3]
    assert len(chunks) >= 5


def test_md_no_headings_and_unclosed_fence(tmp_path: Path) -> None:
    """Headingless docs and unclosed fences split cleanly within the cap."""
    plain_path = tmp_path / "plain.md"
    plain_text = "Plain paragraph one.\n\nPlain paragraph two.\n"
    plain_path.write_text(plain_text, encoding="utf-8")

    unclosed_path = tmp_path / "unclosed.md"
    unclosed_text = "# Start\n```python\n" + ("# still code\n" * 12)
    unclosed_path.write_text(unclosed_text, encoding="utf-8")

    corpus = Corpus(str(tmp_path), max_chunk_size=100)
    plain_chunks = list(corpus.chunk_file(str(plain_path)))
    unclosed_chunks = list(corpus.chunk_file(str(unclosed_path)))

    _assert_valid_chunks(plain_chunks, str(plain_path), plain_text, 100)
    assert len(plain_chunks) == 1
    _assert_valid_chunks(
        unclosed_chunks, str(unclosed_path), unclosed_text, 100
    )
    assert len(unclosed_chunks) > 1


def test_md_unicode_and_crlf(tmp_path: Path) -> None:
    """Unicode characters and CRLF endings keep exact slice alignment."""
    file_path = tmp_path / "unicode.md"
    disk_bytes = "# Café → 🚀\r\nLine with accents: naïve.\r\n".encode("utf-8")
    file_path.write_bytes(disk_bytes)

    raw_text = file_path.read_text(encoding="utf-8")
    corpus = Corpus(str(tmp_path))
    chunks = list(corpus.chunk_file(str(file_path)))

    _assert_valid_chunks(chunks, str(file_path), raw_text, 2000)
    combined = "".join(c[0] for c in chunks)
    assert "Café" in combined
    assert "🚀" in combined


def test_py_decorators_and_packing(tmp_path: Path) -> None:
    """Decorators stay attached to their function and adjacent defs pack."""
    imp = "import os\nimport sys\nimport math\nCONSTANT_VALUE = 1234567890\n\n"
    dec_fn = "@my_decorator\ndef alpha() -> int:\n    return 1\n\n"
    fn2 = "def beta() -> int:\n    return 2\n"
    raw_text = imp + dec_fn + fn2

    file_path = tmp_path / "mod.py"
    file_path.write_text(raw_text, encoding="utf-8")

    corpus = Corpus(str(tmp_path), max_chunk_size=100)
    chunks = list(corpus.chunk_file(str(file_path)))

    _assert_valid_chunks(chunks, str(file_path), raw_text, 100)
    assert len(chunks) == 2
    assert "@my_decorator" not in chunks[0][0]
    assert "@my_decorator" in chunks[1][0]
    assert "def alpha" in chunks[1][0]
    assert "def beta" in chunks[1][0]


def test_py_oversized_class_and_attr_only_class(tmp_path: Path) -> None:
    """Oversized classes split by method; attr-only classes fall back."""
    big_class = (
        "class BigBox:\n"
        '    """Documentation header for BigBox."""\n'
        "    scale = 10\n\n"
        "    def a(self) -> int:\n"
        "        return 1\n\n"
        "    def b(self) -> int:\n"
        "        return 2\n\n"
        "    def huge(self) -> int:\n"
        "        x1 = 100\n"
        "        x2 = 200\n"
        "        x3 = 300\n"
        "        x4 = 400\n"
        "        x5 = 500\n"
        "        x6 = 600\n"
        "        x7 = 700\n"
        "        return x7\n"
    )
    class_path = tmp_path / "big_class.py"
    class_path.write_text(big_class, encoding="utf-8")

    attr_only = "class Constants:\n" + "".join(
        f"    CONST_{i} = {i * 1000}\n" for i in range(10)
    )
    attr_path = tmp_path / "attrs.py"
    attr_path.write_text(attr_only, encoding="utf-8")

    corpus = Corpus(str(tmp_path), max_chunk_size=120)
    class_chunks = list(corpus.chunk_file(str(class_path)))
    attr_chunks = list(corpus.chunk_file(str(attr_path)))

    _assert_valid_chunks(class_chunks, str(class_path), big_class, 120)
    assert len(class_chunks) >= 4
    assert any("class BigBox:" in c[0] for c in class_chunks)
    assert any("def a" in c[0] and "def b" in c[0] for c in class_chunks)
    assert any("def huge" in c[0] for c in class_chunks)
    assert any("return x7" in c[0] for c in class_chunks)

    _assert_valid_chunks(attr_chunks, str(attr_path), attr_only, 120)
    assert len(attr_chunks) >= 2


def test_py_syntax_error_null_bytes_and_comments(tmp_path: Path) -> None:
    """Malformed Python, null bytes, and comment-only files fall back."""
    broken_path = tmp_path / "broken.py"
    broken_text = "def broken(:\n    pass\n"
    broken_path.write_text(broken_text, encoding="utf-8")

    null_path = tmp_path / "null_bytes.py"
    null_path.write_bytes(b"x = 1\x00y = 2\n")
    null_text = null_path.read_text(encoding="utf-8")

    comment_path = tmp_path / "license.py"
    comment_text = "# Copyright header\n# Just comments\n"
    comment_path.write_text(comment_text, encoding="utf-8")

    corpus = Corpus(str(tmp_path))
    broken_chunks = list(corpus.chunk_file(str(broken_path)))
    null_chunks = list(corpus.chunk_file(str(null_path)))
    comment_chunks = list(corpus.chunk_file(str(comment_path)))

    _assert_valid_chunks(broken_chunks, str(broken_path), broken_text, 2000)
    _assert_valid_chunks(null_chunks, str(null_path), null_text, 2000)
    _assert_valid_chunks(
        comment_chunks, str(comment_path), comment_text, 2000
    )
    assert "Copyright header" in comment_chunks[0][0]


def test_py_long_line_and_unicode_crlf(tmp_path: Path) -> None:
    """Long Python lines with Unicode and CRLF stay bounded and aligned."""
    file_path = tmp_path / "wide.py"
    disk_text = "# café → 🚀\r\nDATA = '" + ("x" * 180) + "'\r\n"
    file_path.write_bytes(disk_text.encode("utf-8"))

    raw_text = file_path.read_text(encoding="utf-8")
    corpus = Corpus(str(tmp_path), max_chunk_size=100)
    chunks = list(corpus.chunk_file(str(file_path)))

    _assert_valid_chunks(chunks, str(file_path), raw_text, 100)
    assert len(chunks) >= 2
    combined = "".join(c[0] for c in chunks)
    assert "café" in combined
    assert "🚀" in combined


def test_iterate_chunks_and_scan_files(tmp_path: Path) -> None:
    """Traversal filters extensions, skips dirs, and keeps verbatim paths."""
    sub = tmp_path / "sub"
    deep = sub / "deep"
    deep.mkdir(parents=True)
    (sub / "empty_dir").mkdir()
    (sub / "tricky.py").mkdir()

    py1 = sub / "a.py"
    md1 = sub / "b.md"
    py_upper = deep / "c.PY"
    txt = sub / "ignore.txt"

    raw_texts = {
        str(py1): "def a() -> int:\n    return 1\n",
        str(md1): "# Doc\nBody.\n",
        str(py_upper): "x = 42\n",
    }
    py1.write_text(raw_texts[str(py1)], encoding="utf-8")
    md1.write_text(raw_texts[str(md1)], encoding="utf-8")
    py_upper.write_text(raw_texts[str(py_upper)], encoding="utf-8")
    txt.write_text("ignored\n", encoding="utf-8")

    expected_paths = set(raw_texts.keys())
    corpus = Corpus(str(tmp_path))

    hashes = corpus.scan_files()
    assert set(hashes.keys()) == expected_paths
    for file_hash in hashes.values():
        assert isinstance(file_hash, str)
        assert len(file_hash) == 64

    chunks = list(corpus.iterate_chunks())
    assert len(chunks) > 0
    assert {c[1] for c in chunks} == expected_paths
    for chunk_text, file_path, start, end in chunks:
        assert isinstance(file_path, str)
        assert 0 <= start < end <= len(raw_texts[file_path])
        assert end - start <= 2000
        assert chunk_text == raw_texts[file_path][start:end]
        assert chunk_text.strip() != ""

    missing = Corpus(str(tmp_path / "does_not_exist"))
    assert missing.scan_files() == {}
    assert list(missing.iterate_chunks()) == []


@pytest.mark.parametrize("bad_size", [0, -10, 2001, True, False])
def test_invalid_max_chunk_size_raises(tmp_path: Path, bad_size: int) -> None:
    """Invalid max_chunk_size values raise ValueError."""
    with pytest.raises(ValueError):
        Corpus(str(tmp_path), max_chunk_size=bad_size)