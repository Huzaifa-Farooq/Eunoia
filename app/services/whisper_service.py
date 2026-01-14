from app.ai.whisper_model import WhisperModel
from fastapi import UploadFile


class WhisperService:
    def __init__(self):
        self.model = WhisperModel()

    async def transcribe(self, file: UploadFile) -> str:
        # Save uploaded file to a temp path
        tmp_path = f"/tmp/{file.filename}"
        with open(tmp_path, "wb") as f:
            f.write(await file.read())

        # Use whisper_model.py for transcription
        text = self.model.transcribe(tmp_path)
        return text
