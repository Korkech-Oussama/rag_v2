from src.manifest import ManifestStore, Path
from src.models import Manifest, FileRecord
import json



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




# def test_diff_all_cases_and_duplicate_hashes():
#     ...



# def test_scan_files_filtering_and_paths():
#     ...
