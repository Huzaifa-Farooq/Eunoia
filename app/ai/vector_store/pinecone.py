from pinecone import Pinecone

from app.core.config import settings


class PineconeClient:
    _instance = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, index_name='eunoia', dim=384):
        if self.__class__._initialized:
            return
        pc = Pinecone(api_key=settings.PINECONE_API_KEY)

        if not pc.has_index(index_name):
            pc.create_index(
                name=index_name,
                dimension=dim,
                metric="cosine"
            )
        self.index = pc.Index(index_name)
        self.__class__._initialized = True

    def add(self, _id: int, vector: list[float], metadata=dict):
        self.index.upsert(vectors=[(str(_id), vector, metadata)])

    def query(self, vector: list[float], top_k: int = 5, include_metadata: bool = True, filters: dict = {}):
        results = self.index.query(
            vector=vector,
            top_k=top_k,
            include_metadata=include_metadata,
            filter=filters if filters else None
        )
        return results

    def delete(self, id: int):
        self.index.delete(ids=[str(id)])
