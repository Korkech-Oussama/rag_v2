import re
from collections import Counter
import math

RAW_SPAN_PATTERN = re.compile(r"[A-Za-z0-9_]+")
ID_SPLIT_PATTERN = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+")




class Bm25:

    def __init__(self):
        self.inverted_index: dict[str, dict[int, int]] = {}
        self.doc_lengths: dict[int, int] = {}
        self.total_tokens: int = 0
        self.doc_terms: dict[int, set[int]]= {}
        self.k1 = 1.75
        self.b = 0.75


    def score(self, query: str, k: int) -> list[tuple[int, float]]:

        if not self.doc_lengths or self.total_tokens == 0:
            return []

        if not query.strip() or k <= 0:
            return []

        query_tokens = self.tokenise(query)
        if not query_tokens:
            return []

        N = len(self.doc_lengths)
        avgdl = self.total_tokens / N
        scores: dict[int, float] = {}
        for term in set(query_tokens):
            postings = self.inverted_index.get(term)
            if not postings:
                continue
            df = len(postings)

            idf = math.log(1 + (N - df + 0.5) / (df + 0.5))

            for doc_id, tf in postings.items():
                doc_len = self.doc_lengths[doc_id]
                length_norm = 1 - self.b + self.b * (doc_len / avgdl)
                tf_norm = (tf * (self.k1 + 1)) / (tf + self.k1 * length_norm)
                scores[doc_id] = scores.get(doc_id, 0.0) + idf * tf_norm

        sorted_scores = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        return sorted_scores[:k]    



    @staticmethod
    def tokenise(text: str) -> list[str]:

        if not text or not text.strip():
            return []

        tokens: list[str] = []
        for match in RAW_SPAN_PATTERN.findall(text):

            cleaned = match.strip('_')
            if not cleaned:
                continue
            low = cleaned.lower()
            if len(low) >= 2:
                tokens.append(low)
            for part in cleaned.split('_'):
                if not part: 
                    continue
                sub_parts = ID_SPLIT_PATTERN.findall(part)
                for sub_part in sub_parts:

                    sub_low = sub_part.lower()
                    
                    if len(sub_low) >= 2 and sub_low != low:
                        tokens.append(sub_low)

        return tokens


    def add_document(self, doc_id: int, text: str) -> None:


        if doc_id in self.doc_lengths:
            self.remove_document(doc_id)


        tokens = self.tokenise(text)
        doc_len = len(tokens)
        freq_dict: Counter = Counter(tokens)

        for token, freq in freq_dict.items():

            if token not in self.inverted_index:
                self.inverted_index[token] = {}
            self.inverted_index[token][doc_id] = freq

        self.doc_lengths[doc_id] = doc_len
        self.doc_terms[doc_id] = set(freq_dict.keys())
        self.total_tokens += doc_len


    def remove_document(self , doc_id: int) -> None:

        len_doc: int

        len_doc = self.doc_lengths.pop(doc_id, None)
        if len_doc is None:
            return

        self.total_tokens -= len_doc

        terms = self.doc_terms.pop(doc_id, set())

        for term in terms:
            postings = self.inverted_index.get(term)

            if postings is not None:
                
                postings.pop(doc_id, None)
                if not postings:
                    del self.inverted_index[term]



    

        

        





            
            



