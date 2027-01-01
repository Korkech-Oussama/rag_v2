from src.chunking import Corpus , ChunkInfos
from src.interfaces import BaseIndex
from src.models import MinimalSource
from typing import Self
from src.bm25 import Bm25


class LexicalIndex(BaseIndex):

    def __init__(self):
        self.bm25 : Bm25 = Bm25()
        self.doc_metadata: dict[int, MinimalSource] = {}
        self.next_doc_id: int = 0


    def add_chunks(self, chunks) -> list[MinimalSource]:


        chunks_store: list[MinimalSource] = []

        for chunk_text, f_path, start_i, end_i in chunks:
            doc_id = self.next_doc_id
            self.next_doc_id += 1
            chunks_store.append(MinimalSource(file_path=f_path, 
                                              first_character_index=start_i,
                                              last_character_index=end_i))
            
            self.bm25.add_document(doc_id, chunk_text)

    def delete_chunks(self, doc_ids) -> None:
        ...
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