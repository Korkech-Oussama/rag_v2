from src.models import Manifest
from pathlib import Path
from pydantic import ValidationError

class ManifestStore:


    def __init__(self, index_dir: str="data/processed"):
        self.index_dir = Path(index_dir)
        self.manifest_path = self.index_dir/"manifest.json"

    def load(self, max_chunk_size: int) -> tuple[Manifest, bool]:
        try:
            with open(self.manifest_path, 'rb') as f:
                content = f.read()
                manifest_json = Manifest.model_validate_json(content)
                if not manifest_json or manifest_json.max_chunk_size != max_chunk_size:
                    return (Manifest(max_chunk_size=max_chunk_size), True) 
        except (FileNotFoundError, OSError, ValidationError) as e:
            print(f"Error: {e}")
            return None
        return (manifest_json, False)


    def diff(self, manifest: Manifest,
             curr_hashes: dict[str, str]) -> DiffResult:

        manifest_hashes = set(manifest.files.keys())

    def save(self, manifest: Manifest) -> None:
        ...


