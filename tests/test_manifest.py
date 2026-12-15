from src.manifest import ManifestStore, Path
from src.models import Manifest, FileRecord
import json
from src.chunking import Corpus


def test_load_missing_manifest(tmp_path: Path):
    store = ManifestStore(str(tmp_path))
    loaded_manifest, needs_rebuild = store.load(2000)

    assert needs_rebuild is True
    assert loaded_manifest.max_chunk_size == 2000
    assert loaded_manifest.version == 0
    assert loaded_manifest.files == {}

    



def test_save_and_reload_atomic(tmp_path: Path):

    manifest = Manifest(
        max_chunk_size=2000,
        version=1,
        files={'path': FileRecord(file_hash='hash', chunk_ids=[1, 2])}
    )
    store = ManifestStore(str(tmp_path))
    store.save(manifest)
    loaded_manifest, needs_rebuild = store.load(2000)

    assert needs_rebuild is False
    assert loaded_manifest == manifest
    assert (tmp_path / "manifest.json.temp").exists() is False
    assert (tmp_path / "manifest.json").exists() is True


def test_load_chunk_size_mismatch(tmp_path: Path):

    manifest = Manifest(
        max_chunk_size=2000,
        version=1,
        files={'dummy_file': FileRecord(file_hash='dummy_hash', chunk_ids=[1, 2])}
        )

    store = ManifestStore(tmp_path)
    store.save(manifest=manifest)
    manifest_loaded, needs_rebuild = store.load(max_chunk_size=1000)

    assert needs_rebuild is True
    assert manifest.max_chunk_size != manifest_loaded.max_chunk_size
    assert manifest_loaded.max_chunk_size == 1000
    assert manifest_loaded.files == {}
    assert manifest_loaded.version == 0


def test_load_corrupted_or_extra_fields(tmp_path):

    # use this instead of the following payload

    malformed_manifest = "{max_chunk_size"

    payload = {
        "max_chunk_size": 2000,
        "version": 0,
        "files": {
            'dummy_file': {
                'dummy_hash': [1, 2]
            }
        },
        "extra_field": True
    }

    store = ManifestStore(tmp_path)
    store.manifest_path.write_text(json.dumps(payload), encoding='utf-8')
    
    manifest_loaded, needs_rebuild = store.load(2000)

    assert needs_rebuild is True
    assert manifest_loaded.max_chunk_size == 2000
    assert manifest_loaded.files == {}
    assert manifest_loaded.version == 0




def test_diff_all_cases_and_duplicate_hashes():

    manifest = Manifest(
        max_chunk_size=2000,
        version=0,
        files=  {
            "src/unchanged.py": FileRecord(file_hash='same_hash', chunk_ids=[1]),
            "src/modified.py": FileRecord(file_hash="old_hash", chunk_ids=[2]),
            "src/deleted.py": FileRecord(file_hash="del_hash", chunk_ids=[3]),
            "a/__init__.py": FileRecord(file_hash="empty_hash", chunk_ids=[]),
            "b/__init__.py": FileRecord(file_hash="empty_hash", chunk_ids=[])
        }
    )

    curr_hashes = {
        "src/unchanged.py": "same_hash",
        "src/modified.py": "new_hash",
        "src/added.py": "added_hash",
        "a/__init__.py": "empty_hash"
    }

    store = ManifestStore()
    result = store.diff(manifest, curr_hashes)

    assert result.added == {"src/added.py"}
    assert result.modified == {"src/modified.py"}
    assert result.deleted == {"src/deleted.py", "b/__init__.py"}
    assert result.has_changed is True
    assert result.to_reindex == {"src/added.py", "src/modified.py"}
    assert result.to_delete == {"src/deleted.py", "b/__init__.py", "src/modified.py"}


from pathlib import Path
from src.chunking import Corpus


def test_scan_files_filtering_and_paths(tmp_path: Path) -> None:
    sub_dir = tmp_path / "dummy_corpus"
    sub_dir.mkdir(parents=True, exist_ok=True)
    (sub_dir / "empty_folder").mkdir()

    md1 = sub_dir / "doc1.md"
    md2 = sub_dir / "doc2.md"
    py1 = sub_dir / "script1.py"
    py2 = sub_dir / "script2.py"
    txt = sub_dir / "file.txt"

    md1.write_text("# First Document\nSome text.", encoding="utf-8")
    md2.write_text("# Second Document\nMore text.", encoding="utf-8")
    py1.write_text("def hello():\n    return 'world'\n", encoding="utf-8")
    py2.write_text("x = 42\n", encoding="utf-8")
    txt.write_text("should be ignored\n", encoding="utf-8")

    corpus = Corpus(str(tmp_path))
    path_to_hash = corpus.scan_files()

    expected_paths = {str(md1), str(md2), str(py1), str(py2)}
    assert set(path_to_hash.keys()) == expected_paths

    for file_hash in path_to_hash.values():
        assert isinstance(file_hash, str)
        assert len(file_hash) == 64

    missing_corpus = Corpus(str(tmp_path / "does_not_exist"))
    assert missing_corpus.scan_files() == {}

