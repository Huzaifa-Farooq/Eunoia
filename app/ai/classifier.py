from transformers import pipeline


class MessageClassifier:
    _model = None

    @classmethod
    def _load_model(cls, model="facebook/bart-large-mnli"):
        if cls._model is None:
            cls._model = pipeline(
                "zero-shot-classification",
                model=model
                )

    def get_category_labels(self, text: str, min_score: float = 0.5, top_k=3) -> list:
        MessageClassifier._load_model()

        category_labels = ["work", "study", "personal", "finance", "health", "social", "shopping", "entertainment"]
        result = MessageClassifier._model(text, candidate_labels=category_labels)
        labels = [
            label for label, score in zip(result['labels'], result['scores']) 
            if score >= min_score
        ]
        return labels[ :top_k]
