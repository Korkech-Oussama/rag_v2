from pathlib import Path
from typing import Tuple, Iterator, Dict, Optional, TypeAlias, List
import hashlib
import re
import ast



ALLOWED_EXTENTIONS = {".py", '.md'}

Bounds: TypeAlias = Iterator[Tuple[int, int]]
ChunkInfos: TypeAlias = Iterator[Tuple[str, str, int, int]]

MD_TOKEN_RE = re.compile(
r"^ {0,3}(?:"
r"(?P<fence>`{3,}|~{3,})(?P<rest>[^\r\n]*)"
r"|(?P<heading>#{1,6})(?=[ \t\r\n]|\Z)"
r")",
re.MULTILINE,)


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


    def _chunk_md(
    self,
    text: str,
    file_path: str,
    ) -> ChunkInfos:
        """Chunk a Markdown file by headings while respecting code fences."""



    @staticmethod
    def _md_sections(text: str) -> list[tuple[int, int]]:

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
                else:
                    if (fence[0] == fence_char 
                        and len(fence) >= fence_len 
                        and not rest.strip()):
                        fence_len = 0
                        fence_char = ""
                continue

            if not fence_char:
                pos = match.start()
                if pos > section_start and text[section_start: pos].strip():
                    sections.append((section_start, pos))
                section_start = pos

        if len(text) > section_start and text[section_start:].strip():
            sections.append((section_start, len(text)))

        return sections



    def chunk_file(self, file_path: str) -> ChunkInfos:

        content = self._read_file(file_path)

        if not content or not content.strip():
            return

        file_obj = Path(file_path)
        if file_obj.suffix.lower() == '.py':
            yield from self._chunk_py(content, file_path)

        elif file_obj.suffix.lower() == '.md':
            yield from self._chunk_md(content, file_path)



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
                if first_start > 0 and text[:first_start].strip():
                    leading_spans = self._fallback_window(
                        text, 0, first_start
                    )
                    for start, end in leading_spans:
                        yield (text[start:end], file_path, start, end)
                spans = self._pack_statements(text, tree.body, line_starts)
            else:
                spans = self._fallback_window(text, 0, len(text))

        for start, end in spans:
            yield (text[start:end], file_path, start, end)
        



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
    ) -> Bounds:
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
    ) -> Bounds:
        """Pack AST statements into bounded (start, end) spans."""
        if self.max_chunk_size <= 0 or statements is None:
            return

        buff_start: int | None = None
        buff_end: int | None = None

        for node in statements:

            node_start, node_end = self._node_span(node, line_starts)

            if node_end <= node_start:
                continue

            if node_end - node_start <= self.max_chunk_size:

                if buff_start is None:
                    buff_start = node_start
                    buff_end = node_end
                elif node_end - buff_start <= self.max_chunk_size:
                    buff_end = node_end
                else:
                    if buff_end is not None and text[buff_start: buff_end].strip():
                        yield (buff_start, buff_end)
                    
                    buff_start = node_start
                    buff_end = node_end

            elif node_end - node_start > self.max_chunk_size:

                if buff_start is not None and buff_end is not None:
                    if text[buff_start:buff_end].strip():
                        yield (buff_start, buff_end)
                
                buff_start = None
                buff_end = None
                if isinstance(node, ast.ClassDef):
                    i = 0
                    first_method_idx: int | None = None
                    for i, child in enumerate(node.body):
                        if isinstance(child, (ast.ClassDef, ast.FunctionDef, 
                                                    ast.AsyncFunctionDef)):
                            first_method_idx = i
                            break
                    
                    if first_method_idx is None:
                        yield from self._fallback_window(text, node_start,
                                                        node_end)
                
                    else:
                        first_start, _ = self._node_span(node.body[i], line_starts)
                    
                        if first_start <= node_start:
                            yield from self._fallback_window(text, node_start,
                                                        node_end)
                        else:
                            if first_start - node_start  <= self.max_chunk_size:
                                if text[node_start: first_start].strip():
                                    yield (node_start, first_start)
                            else:
                                yield from self._fallback_window(text, node_start, first_start)

                            yield from self._pack_statements(text, node.body[i:], line_starts)
                else:
                    yield from self._fallback_window(text, node_start, node_end)

        if buff_start is not None and buff_end is not None:
            if text[buff_start: buff_end].strip():
                yield (buff_start, buff_end)
        
        

            
                    

            

