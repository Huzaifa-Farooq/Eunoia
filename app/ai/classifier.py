from transformers import pipeline


class MessageClassifier:
    def __init__(self, model="facebook/bart-large-mnli"):
        self.classifier = pipeline(
            "zero-shot-classification",
            model=model
            )

    def get_category_labels(self, text: str, min_score: float = 0.5, top_k=3) -> list:
        category_labels = ["work", "study", "personal", "finance", "health", "social", "shopping", "entertainment"]
        result = self.classifier(text, candidate_labels=category_labels)
        labels = [
            label for label, score in zip(result['labels'], result['scores']) 
            if score >= min_score
        ]
        return labels[ :top_k]
