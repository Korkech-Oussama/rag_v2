from pathlib import Path
from typing import Tuple, Iterator, Dict, Optional
import hashlib
import re

ALLOWED_EXTENTIONS = {".py", '.md'}


class Corpus:

    def __init__(self, path_to_folder: str = 'data/raw/', max_chunk_size: int = 2000):
        self.path_to_folder = Path(path_to_folder)
        self.max_chunk_size = max_chunk_size

    @staticmethod
    def _read_file(file_path: str):
        try:
            with open(file_path, mode='r', encoding='utf-8') as f:
                content = f.read()
            return content
        except (OSError, UnicodeDecodeError, Exception) as e:
            print(f"Error Treating file {file_path}: {e}")
            return None

    @staticmethod
    def _hash_full_file(file_path: str) -> Optional[str]:
        try:
            with open(file_path, 'rb') as f:
                digest = hashlib.file_digest(f, "sha256")
            return digest.hexdigest()
        except (OSError, Exception) as e:
            print(f"Error hashing {file_path}: {e}")
            return None
    

    def scan_files(self) -> Dict[str, str]:

        if not self.path_to_folder.exists() or not self.path_to_folder.is_dir():
            return {}

        scanned: Dict[str, str] = {}

        for file_obj in  self.path_to_folder.rglob('*'):

            if not file_obj.is_file() or file_obj.suffix not in ALLOWED_EXTENTIONS:
                continue

            verbatim_path = str(file_obj)
            f_hash = self._hash_full_file(verbatim_path)

            if f_hash:
                scanned[verbatim_path] = f_hash

        return scanned

            


    def chunk_file(self, file_path: str) -> Iterator:

        content = self._read_file(file_path)

        if not content or not content.strip():
            return

        file_obj = Path(file_path)
        if file_obj.suffix.lower() == '.py':
            yield from self._chunk_py(content, file_path)

        elif file_obj.suffix.lower() == '.md':
            yield from self._chunk_md(content, file_path)

