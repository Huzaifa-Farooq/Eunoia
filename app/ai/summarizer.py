from transformers import pipeline
from transformers import pipeline
from typing import Optional
from fastapi import HTTPException
from app.core.config import settings
import torch


class Summarizer:
    _model = None

    @classmethod
    def _load_model(cls):
        device = 0 if torch.cuda.is_available() else -1
        if cls._model is None:
            cls._model = pipeline(
                task="summarization",
                # model="facebook/bart-large-cnn",
                model="sshleifer/distilbart-cnn-12-6",
                device=device,
            )

        return cls._model

    def _chunk_text(self, text: str, max_length: int = 1024) -> list[str]:
        """
        Splits the input text into smaller chunks based on sentence boundaries while ensuring that each chunk does not exceed the specified maximum token length.
        :param text: The input text to be chunked.
        :param max_length: The maximum token length for each chunk.
        :return: A list of text chunks.
        """

        sentences = text.replace("\n", " ").split(". ")

        chunks = []
        current_chunk = ""

        for sentence in sentences:
            estimated_tokens = len((current_chunk + sentence).split()) * 1.3
            if estimated_tokens < max_length:
                current_chunk += sentence + ". "
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = sentence + ". "

        if current_chunk:
            chunks.append(current_chunk.strip())

        return chunks
    
    def summarize(self, text: str, max_length: int = 1024, min_length: int = 40, truncation: bool=True) -> str:
        model = Summarizer._load_model()

        chunks = self._chunk_text(text, max_length)

        summaries = []
        for chunk in chunks:
            summary = model(
                chunk, 
                max_length=max_length, 
                min_length=min_length, 
                truncation=truncation
            )[0]['summary_text']
            summaries.append(summary)

        final_summary = " ".join(summaries)
        return final_summary
