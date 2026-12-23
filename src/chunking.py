from pathlib import Path
from typing import Tuple, Iterator, Dict, Optional
import hashlib
import re
import ast



ALLOWED_EXTENTIONS = {".py", '.md'}


class Corpus:

    def __init__(self, path_to_folder: str = 'data/raw/', max_chunk_size: int = 2000):
        self.path_to_folder = Path(path_to_folder)
        self.max_chunk_size = max_chunk_size
        self.overlap = self.max_chunk_size // 4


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



    def _chunk_py(self, content: Optional[str], file_path: str) -> Iterator:


        if not content or not file_path:
            yield []


        
        content = content.splitlines(keepends=True)

    @staticmethod
    def _build_line_starts(text: str) -> list[int]:
        """Build a lookup table mapping 1-indexed lines to char offsets."""


        lines = text.splitlines(keepends=True)

        lines_start = [0]
        acc = 0

        for line in lines:
            acc += len(line)
            lines_start.append(acc)

        return lines_start
    


    @staticmethod
    def _node_span(
        node: ast.stmt,
        line_starts: list[int],
    ) -> tuple[int, int]:
        """Return the (start_char, end_char) span for an AST statement node."""


        total_lines = len(line_starts) - 1

        if total_lines <= 0:
            return (0, 0)

        start_line = node.lineno
        if (isinstance(node, (ast.FunctionDef, 
                             ast.ClassDef, ast.AsyncFunctionDef)) 
                                and node.decorator_list):
            start_line = node.decorator_list[0].lineno

        end_line = node.end_lineno
        if end_line is None:
            end_line = node.lineno

        if  not (1 <= start_line <= total_lines and 
             start_line <= end_line <= total_lines):
            return (0, 0)


        return (line_starts[start_line - 1], line_starts[end_line])

        

    def _fallback_window(
        self,
        text: str,
        slice_start: int,
        slice_end: int,

    ) -> Iterator[tuple[int, int]]:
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
                    if text[pos: end].strip():
                        yield (pos, end)

                    if end == line_end:
                        break
                    pos += step
                cursor = line_end
                window_start = line_end
                continue
            

            if window_list and line_end - window_start > self.max_chunk_size:
                window_end = window_list[-1][1]
                if text[window_start: window_end].strip():
                    yield (window_start, window_end)
                    # here the implementation of the overlap
                    tail : list[tuple[int, int]] = []
                    for start, end in reversed(window_list):
                        if window_end - start <= self.overlap:
                            tail.append((start, end))
                        else:
                            break
                    tail.reverse()
                    if (tail and tail[0][0] > window_start and 
                        line_end - tail[0][0] <= self.max_chunk_size):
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
            if text[window_start: window_end].strip():
                yield (window_start, window_end)


    def _pack_statements(
    self,
    text: str,
    statements: list[ast.stmt],
    line_starts: list[int],
    ) -> Iterator[tuple[int, int]]:
        """Pack AST statements into bounded (start, end) spans."""
        ...

