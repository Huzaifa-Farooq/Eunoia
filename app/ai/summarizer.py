from transformers import AutoTokenizer, AutoModelForSeq2SeqLM


class Summarizer:
    def __init__(self, model="sshleifer/distilbart-cnn-12-6"):
        self.tokenizer = AutoTokenizer.from_pretrained(model)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(model)

    def summarize(self, text: str, max_length: int = 1024, min_length: int = 40, truncation: bool=True) -> str:
        inputs = self.tokenizer(text, return_tensors="pt", max_length=max_length, truncation=truncation, min_length=min_length)
        summary_ids = self.model.generate(
            inputs["input_ids"], 
        )
        summary = self.tokenizer.decode(summary_ids[0], skip_special_tokens=True)
        return summary
