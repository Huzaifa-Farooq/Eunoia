from pinecone import Pinecone

from app.core.config import settings


class PineconeClient:
    def __init__(self, index_name='eunoia', dim=384):
        pc = Pinecone(api_key=settings.PINECONE_API_KEY)

        if not pc.has_index(index_name):
            pc.create_index(
                name=index_name,
                dimension=dim,
                metric="cosine"
            )
        self.index = pc.Index(index_name)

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
