from app.ai.embeddings import Embeddings
from app.ai.vector_store.pinecone import PineconeClient


class MemoryService:
    def __init__(self):
        self.embedder = Embeddings()
        self.vector_store = PineconeClient()

    def is_memorable(self, message: str) -> bool:
        # TODO: implement actual logic to determine if a message is memorable
        return True

    def add_memory(self, memory_id: int, memory: str, metadata: dict | None = None):
        if not self.is_memorable(memory):
            return

        vector = self.embedder.embed_text(memory)
        self.vector_store.add(memory_id, vector, metadata or {})

    def query_memories(self, query: str, top_k: int = 5, filters: dict | None = None) -> list[dict]:
        vector = self.embedder.embed_text(query)
        results = self.vector_store.query(vector, top_k=top_k, filters=filters or {})
        return results['matches']

    def delete_memory(self, memory_id: int):
        self.vector_store.delete(memory_id)
