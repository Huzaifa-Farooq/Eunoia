import whisper
import torch

from pathlib import Path
from typing import Union


class WhisperModel:
    _instance = None
    _initialized = False

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, model_name: str = "base.en"):
        if self.__class__._initialized:
            return
        """
        Load the Whisper model once on initialization.
        model_name: name of the whisper model to load
        """
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = whisper.load_model(model_name).to(device)
        self.__class__._initialized = True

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
