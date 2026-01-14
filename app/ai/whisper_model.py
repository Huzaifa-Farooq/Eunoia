import whisper
import torch

from pathlib import Path
from typing import Union


class WhisperModel:
    def __init__(self, model_name: str = "base.en"):
        """
        Load the Whisper model once on initialization.
        model_name: name of the whisper model to load
        """
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = whisper.load_model(model_name).to(device)

    def transcribe(self, file_path: Union[str, Path], language: str = "en") -> str:
        """
        Transcribe an audio file to text.
        file_path: path to local audio file
        language: language code for transcription
        """
        result = self.model.transcribe(
            str(file_path), language=language,
            word_timestamps=True
            )
        return result["text"]
