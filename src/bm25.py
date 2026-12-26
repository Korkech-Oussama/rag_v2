import re


RAW_SPAN_PATTERN = re.compile(r"[A-Za-z0-9_]+")
ID_SPLIT_PATTERN = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+")




class Bm25:

    def __init__(self):
        pass


    @staticmethod
    def tokenise(text: str) -> list[str]:

        if not input or not input.strip():
            return []

        tokens: list[str] = []
        for match in RAW_SPAN_PATTERN.findall(text):

            cleaned = match.strip('_')
            if not cleaned:
                continue
            low = cleaned.lower()
            if len(low) >= 2:
                tokens.append(low)
            

    
