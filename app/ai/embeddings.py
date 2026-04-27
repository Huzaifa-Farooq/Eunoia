from sentence_transformers import SentenceTransformer


class Embeddings:
    _instance = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    # def __init__(self, model_name="all-MiniLM-L6-v2"):
    def __init__(self, model_name="multi-qa-MiniLM-L6-cos-v1"):
        if self.__class__._initialized:
            return
        self.model = SentenceTransformer(model_name)
        self.__class__._initialized = True

    def embed_text(self, text: str) -> list[float]:
        embedding = self.model.encode(text)
        return embedding.tolist()
