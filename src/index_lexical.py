from src.chunking import Corpus , ChunkInfos
from src.interfaces import BaseIndex
from src.models import MinimalSource
from typing import Self

class LexicalIndex(BaseIndex):

    
    def ingest(self, chunks: ChunkInfos) -> None:
        ...

    def search(self, query: str, k: int) -> list[MinimalSource]:
        ...


    def save(self, save_directory: str) -> None:
        ...


    @classmethod    
    def load(cls, directory_) -> Self:
        ...


    def clear(self) -> None:
        ...


    def add_chunks(self):
        ...