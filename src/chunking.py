"""Corpus file scanning, traversal, and type-specific chunking."""

import ast
import hashlib
from pathlib import Path
import re
from typing import Dict, Iterator, Optional, Tuple, TypeAlias

ALLOWED_EXTENTIONS = {".py", ".md"}

Bounds: TypeAlias = Iterator[Tuple[int, int]]
ChunkInfos: TypeAlias = Iterator[Tuple[str, str, int, int]]

LINE_BREAK_RE = re.compile(r"\r\n|\n|\r")

MD_TOKEN_RE = re.compile(
    r"^ {0,3}(?:"
    r"(?P<fence>`{3,}|~{3,})(?P<rest>[^\r\n]*)"
    r"|(?P<heading>#{1,6})(?=[ \t\r\n]|\Z)"
    r")",
    re.MULTILINE,
)


class Corpus:
    """Read, scan, and chunk corpus files for indexing."""

    def __init__(
        self,
        path_to_folder: str = "data/raw/",
        max_chunk_size: int = 2000,
    ) -> None:
        """Initialize Corpus with a root folder and chunk-size limit.

        Args:
            path_to_folder: Root directory containing corpus files.
            max_chunk_size: Maximum characters allowed per chunk (1 to 2000).

        Raises:
            ValueError: If path_to_folder is invalid or max_chunk_size is
                not an integer between 1 and 2000.
        """
        if (
            not isinstance(path_to_folder, str)
            or not path_to_folder.strip()
            or "\x00" in path_to_folder
        ):
            raise ValueError(
                "path_to_folder must be a valid non-empty path string."
            )
        self.path_to_folder = Path(path_to_folder)

        if (
            isinstance(max_chunk_size, bool)
            or not isinstance(max_chunk_size, int)
            or not 1 <= max_chunk_size <= 2000
        ):
            raise ValueError(
                "max_chunk_size must be an integer between 1 and 2000."
            )

        self.max_chunk_size = max_chunk_size
        self.overlap = self.max_chunk_size // 10

    @staticmethod
    def _read_file(file_path: str) -> Optional[str]:
        """Read a UTF-8 text file safely, returning None on failure."""
        try:
            with open(file_path, mode="r", encoding="utf-8") as f:
                return f.read()
        except (OSError, UnicodeDecodeError) as e:
            print(f"Error reading file {file_path}: {e}")
            return None

    @staticmethod
    def _hash_full_file(file_path: str) -> Optional[str]:
        """Compute the SHA-256 hex digest of a file using chunked reads."""
        try:
            with open(file_path, "rb") as f:
                digest = hashlib.file_digest(f, "sha256")
            return digest.hexdigest()
        except OSError as e:
            print(f"Error hashing {file_path}: {e}")
            return None

    def scan_files(self) -> Dict[str, str]:
        """Scan supported files in deterministic order and return hashes."""
        if (
            not self.path_to_folder.exists()
            or not self.path_to_folder.is_dir()
        ):
            return {}

        scanned: Dict[str, str] = {}
        for file_obj in sorted(self.path_to_folder.rglob("*")):
            if (
                not file_obj.is_file()
                or file_obj.suffix.lower() not in ALLOWED_EXTENTIONS
            ):
                continue

            verbatim_path = str(file_obj)
            f_hash = self._hash_full_file(verbatim_path)
            if f_hash:
                scanned[verbatim_path] = f_hash

        return scanned

    def iterate_chunks(self) -> ChunkInfos:
        """Yield chunks from all supported corpus files in sorted order."""
        if (
            not self.path_to_folder.exists()
            or not self.path_to_folder.is_dir()
        ):
            return

        for file_obj in sorted(self.path_to_folder.rglob("*")):
            if (
                not file_obj.is_file()
                or file_obj.suffix.lower() not in ALLOWED_EXTENTIONS
            ):
                continue

            yield from self.chunk_file(str(file_obj))

    def chunk_file(self, file_path: str) -> ChunkInfos:
        """Read a single file and yield chunks using its type strategy.

        Args:
            file_path: Verbatim corpus-relative path to the file.

        Yields:
            Tuples of (chunk_text, file_path, start_idx, end_idx).
        """
        suffix = Path(file_path).suffix.lower()
        if suffix not in ALLOWED_EXTENTIONS:
            return

        content = self._read_file(file_path)
        if not content or not content.strip():
            return

        if suffix == ".py":
            yield from self._chunk_py(content, file_path)
        elif suffix == ".md":
            yield from self._chunk_md(content, file_path)

    def _chunk_md(
        self,
        text: str,
        file_path: str,
    ) -> ChunkInfos:
        """Chunk a Markdown file by headings while respecting code fences."""
        if self.max_chunk_size <= 0 or not text.strip():
            return

        sections = self._md_sections(text)
        buff_start: int | None = None
        buff_end: int | None = None

        for sec_start, sec_end in sections:
            if sec_end - sec_start <= self.max_chunk_size:
                if buff_start is None:
                    buff_start = sec_start
                    buff_end = sec_end
                elif sec_end - buff_start <= self.max_chunk_size:
                    buff_end = sec_end
                else:
                    if (
                        buff_end is not None
                        and text[buff_start:buff_end].strip()
                    ):
                        yield (
                            text[buff_start:buff_end],
                            file_path,
                            buff_start,
                            buff_end,
                        )
                    buff_start = sec_start
                    buff_end = sec_end
            else:
                if buff_start is not None and buff_end is not None:
                    if text[buff_start:buff_end].strip():
                        yield (
                            text[buff_start:buff_end],
                            file_path,
                            buff_start,
                            buff_end,
                        )
                    buff_start = None
                    buff_end = None

                oversized_sec = self._fallback_window(
                    text, sec_start, sec_end
                )
                for start, end in oversized_sec:
                    if text[start:end].strip():
                        yield (text[start:end], file_path, start, end)

        if (
            buff_start is not None
            and buff_end is not None
            and text[buff_start:buff_end].strip()
        ):
            yield (
                text[buff_start:buff_end],
                file_path,
                buff_start,
                buff_end,
            )

    @staticmethod
    def _md_sections(text: str) -> list[tuple[int, int]]:
        """Locate Markdown section (start, end) spans outside code fences."""
        if not text.strip():
            return []

        sections: list[tuple[int, int]] = []
        section_start = 0
        fence_char = ""
        fence_len = 0

        for match in MD_TOKEN_RE.finditer(text):
            fence = match.group("fence")
            if fence is not None:
                rest = match.group("rest") or ""
                if not fence_char:
                    if fence[0] == "`" and "`" in rest:
                        continue
                    fence_char = fence[0]
                    fence_len = len(fence)
                elif (
                    fence[0] == fence_char
                    and len(fence) >= fence_len
                    and not rest.strip()
                ):
                    fence_len = 0
                    fence_char = ""
                continue

            if not fence_char:
                pos = match.start()
                if pos > section_start and text[section_start:pos].strip():
                    sections.append((section_start, pos))
                section_start = pos

        if len(text) > section_start and text[section_start:].strip():
            sections.append((section_start, len(text)))

        return sections

    def _chunk_py(
        self,
        text: str,
        file_path: str,
    ) -> ChunkInfos:
        """Chunk a Python file using AST packing with window fallback.

        Args:
            text: Raw source text of the Python file.
            file_path: Exact corpus-relative path string for the file.

        Yields:
            Tuples of (chunk_text, file_path, start_idx, end_idx).
        """
        if self.max_chunk_size <= 0 or not text.strip():
            return

        line_starts = self._build_line_starts(text)
        spans: Bounds

        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            spans = self._fallback_window(text, 0, len(text))
        else:
            if tree.body:
                first_start, _ = self._node_span(tree.body[0], line_starts)
                leading_span = (0, first_start) if first_start > 0 else None
                spans = self._pack_statements(
                    text,
                    tree.body,
                    line_starts,
                    leading_span=leading_span,
                )
            else:
                spans = self._fallback_window(text, 0, len(text))

        for start, end in spans:
            yield (text[start:end], file_path, start, end)

    @staticmethod
    def _build_line_starts(text: str) -> list[int]:
        """Map 1-indexed AST line numbers to char offsets (CRLF/LF/CR only)."""
        line_starts = [0]
        for match in LINE_BREAK_RE.finditer(text):
            line_starts.append(match.end())
        if line_starts[-1] < len(text):
            line_starts.append(len(text))
        return line_starts

    @staticmethod
    def _node_span(
        node: ast.stmt,
        line_starts: list[int],
    ) -> Tuple[int, int]:
        """Return the (start_char, end_char) span for an AST statement node."""
        total_lines = len(line_starts) - 1
        if total_lines <= 0:
            return (0, 0)

        start_line = node.lineno
        if (
            isinstance(
                node,
                (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef),
            )
            and node.decorator_list
        ):
            start_line = node.decorator_list[0].lineno

        end_line = node.end_lineno
        if end_line is None:
            end_line = node.lineno

        if not (
            1 <= start_line <= total_lines
            and start_line <= end_line <= total_lines
        ):
            return (0, 0)

        return (line_starts[start_line - 1], line_starts[end_line])

    def _fallback_window(
        self,
        text: str,
        slice_start: int,
        slice_end: int,
    ) -> Bounds:
        """Split a text slice into bounded (start, end) spans."""
        slice_start = max(0, slice_start)
        slice_end = min(len(text), slice_end)

        if self.max_chunk_size <= 0 or slice_end <= slice_start:
            return

        window_text = text[slice_start:slice_end]
        lines = window_text.splitlines(keepends=True)

        cursor = slice_start
        window_start = cursor
        window_list: list[tuple[int, int]] = []

        for line in lines:
            line_start = cursor
            line_end = cursor + len(line)

            if len(line) > self.max_chunk_size:
                if window_list:
                    window_end = window_list[-1][1]
                    if text[window_start:window_end].strip():
                        yield (window_start, window_end)
                window_list = []

                pos = line_start
                step = max(1, self.max_chunk_size - self.overlap)
                while pos < line_end:
                    end = min(pos + self.max_chunk_size, line_end)
                    if text[pos:end].strip():
                        yield (pos, end)
                    if end == line_end:
                        break
                    pos += step

                cursor = line_end
                window_start = line_end
                continue

            if window_list and line_end - window_start > self.max_chunk_size:
                window_end = window_list[-1][1]
                if text[window_start:window_end].strip():
                    yield (window_start, window_end)
                    tail: list[tuple[int, int]] = []
                    for start, end in reversed(window_list):
                        if window_end - start <= self.overlap:
                            tail.append((start, end))
                        else:
                            break
                    tail.reverse()
                    if (
                        tail
                        and tail[0][0] > window_start
                        and line_end - tail[0][0] <= self.max_chunk_size
                    ):
                        window_list = tail
                        window_start = tail[0][0]
                    else:
                        window_list = []
                        window_start = line_start
                else:
                    window_list = []
                    window_start = line_start

            window_list.append((line_start, line_end))
            cursor += len(line)

        if window_list:
            window_end = window_list[-1][1]
            if text[window_start:window_end].strip():
                yield (window_start, window_end)

    def _pack_statements(
        self,
        text: str,
        statements: list[ast.stmt],
        line_starts: list[int],
        leading_span: tuple[int, int] | None = None,
    ) -> Bounds:
        """Pack AST statements into bounded (start, end) spans."""
        if self.max_chunk_size <= 0 or not statements:
            return

        buff_start: int | None = None
        buff_end: int | None = None
        last_end = 0

        if leading_span is not None:
            lead_start, lead_end = leading_span
            if lead_end > lead_start and text[lead_start:lead_end].strip():
                if lead_end - lead_start <= self.max_chunk_size:
                    buff_start = lead_start
                    buff_end = lead_end
                else:
                    yield from self._fallback_window(
                        text, lead_start, lead_end
                    )
                last_end = lead_end

        for node in statements:
            node_start, node_end = self._node_span(node, line_starts)
            if node_end <= node_start or node_end <= last_end:
                continue

            if node_end - node_start <= self.max_chunk_size:
                if buff_start is None:
                    buff_start = node_start
                    buff_end = node_end
                elif node_end - buff_start <= self.max_chunk_size:
                    buff_end = node_end
                else:
                    if (
                        buff_end is not None
                        and text[buff_start:buff_end].strip()
                    ):
                        yield (buff_start, buff_end)
                    buff_start = node_start
                    buff_end = node_end
                last_end = node_end
            else:
                if buff_start is not None and buff_end is not None:
                    if text[buff_start:buff_end].strip():
                        yield (buff_start, buff_end)
                buff_start = None
                buff_end = None

                if isinstance(node, ast.ClassDef):
                    first_method_idx: int | None = None
                    for idx, child in enumerate(node.body):
                        if isinstance(
                            child,
                            (
                                ast.ClassDef,
                                ast.FunctionDef,
                                ast.AsyncFunctionDef,
                            ),
                        ):
                            first_method_idx = idx
                            break

                    if first_method_idx is None:
                        yield from self._fallback_window(
                            text, node_start, node_end
                        )
                    else:
                        first_start, _ = self._node_span(
                            node.body[first_method_idx], line_starts
                        )
                        if first_start <= node_start:
                            yield from self._fallback_window(
                                text, node_start, node_end
                            )
                        else:
                            if first_start - node_start <= self.max_chunk_size:
                                if text[node_start:first_start].strip():
                                    yield (node_start, first_start)
                            else:
                                yield from self._fallback_window(
                                    text, node_start, first_start
                                )
                            yield from self._pack_statements(
                                text,
                                node.body[first_method_idx:],
                                line_starts,
                            )
                else:
                    yield from self._fallback_window(
                        text, node_start, node_end
                    )
                last_end = node_end

        if buff_start is not None and buff_end is not None:
            if text[buff_start:buff_end].strip():
                yield (buff_start, buff_end)