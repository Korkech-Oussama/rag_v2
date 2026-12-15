from src.models import Manifest, DiffResult
from pathlib import Path
from pydantic import ValidationError
import os


class ManifestStore:


    def __init__(self, index_dir: str="data/processed"):
        self.index_dir = Path(index_dir)
        self.manifest_path = self.index_dir / "manifest.json"

    def load(self, max_chunk_size: int) -> tuple[Manifest, bool]:
        try:
            with open(self.manifest_path, 'rb') as f:
                content = f.read()
                manifest = Manifest.model_validate_json(content)
                if manifest.max_chunk_size != max_chunk_size:
                    return (Manifest(max_chunk_size=max_chunk_size), True)

        except FileNotFoundError:
            return (Manifest(max_chunk_size=max_chunk_size), True)

        except (OSError, ValidationError) as e:
            print(f"Error: {e}")
            return (Manifest(max_chunk_size=max_chunk_size), True)


        return (manifest, False)


    def diff(self, manifest: Manifest,
             curr_hashes: dict[str, str]) -> DiffResult:


        old_paths = set(manifest.files.keys())
        new_paths = set(curr_hashes.keys())

        added: set[str] = new_paths - old_paths
        deleted: set[str] = old_paths - new_paths


        common_paths = old_paths & new_paths

        modified = set()
        for path in common_paths:
            if curr_hashes[path] != manifest.files[path].file_hash:
                modified.add(path)

        return DiffResult(added=added, modified=modified, deleted=deleted)
    


    def save(self, manifest: Manifest) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        
        temp_path = self.manifest_path.with_suffix('.json.temp')

        try:
            with temp_path.open(mode='w', encoding='utf-8') as f:
                f.write(manifest.model_dump_json(indent=2))
                f.flush()
                os.fsync(f.fileno())

            os.replace(temp_path, self.manifest_path)
        except (OSError, UnicodeError):
            temp_path.unlink(missing_ok=True)
            raise # needs to be hamdeled

        
        


