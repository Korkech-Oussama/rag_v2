from src.chunking import Corpus , ChunkInfos
from src.interfaces import BaseIndex
from src.models import MinimalSource
from typing import Self

class LexicalIndex(BaseIndex):

    def __init__(self):
        self.bm25 : int = 0
        self.doc_metadata: dict = {}
        self.next_doc_id: int = 0 


    def ingest(self, chunks: ChunkInfos) -> None:
        ...

    def search(self, query: str, k: int) -> list[MinimalSource]:
        ...


    def save(self, save_directory: str) -> None:
        ...


    @classmethod    
    def load(cls, directory_path: str) -> Self:
        ...


    def clear(self) -> None:
        ...


    def add_chunks(self):
        ...