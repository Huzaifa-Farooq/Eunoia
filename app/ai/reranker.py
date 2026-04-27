from sentence_transformers import CrossEncoder


class MemoryReranker:
    """Reranks retrieval candidates using a CrossEncoder model."""
    _instance = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, model_name = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        if self.__class__._initialized:
            return
        self.model = CrossEncoder(model_name)
        self.__class__._initialized = True

    def rerank(self, query_text, matches):
        prepared_matches = [dict(match) for match in matches]
        if not prepared_matches:
            return prepared_matches

        pairs = []
        for match in prepared_matches:
            metadata = dict(match.get("metadata") or {})
            memory_text = metadata.get("memory_text") or ""
            match["metadata"] = metadata
            pairs.append((query_text, memory_text))

        scores = self.model.predict(pairs)

        for match, score in zip(prepared_matches, scores):
            match["rerank"] = {
                "cross_encoder_score": float(score),
            }

        prepared_matches.sort(
            key=lambda item: (
                (item.get("rerank") or {}).get("cross_encoder_score", 0.0),
                float(item.get("similarity") or 0.0),
            ),
            reverse=True,
        )
        return prepared_matches
