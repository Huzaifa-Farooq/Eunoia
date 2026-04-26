from sqlalchemy.orm import Session
from app.services.filestorage_service import FileStorageService
from app.repositories.audio_file_repository import AudioFileRepository
from app.ai.whisper_model import WhisperModel
from app.models.audio_file import AudioFile
from fastapi import UploadFile
from app.core.logging import get_logger


logger = get_logger(__name__)


class AudioFileService:
    def __init__(self, db: Session):
        self.audio_repo = AudioFileRepository(db)
        self.filestorage_service = FileStorageService()
        self.whisper = WhisperModel()

    def delete_audio_file(self, _id: int) -> bool:
        audio_file = self.audio_repo.get_audio_file(_id)
        if not audio_file:
            return False

        self.filestorage_service.delete_file(audio_file.public_url)
        return self.audio_repo.delete_audio_file(_id)

    def delete_audio_file_with_storage(self, audio_file: AudioFile) -> bool:
        self.filestorage_service.delete_file(audio_file.public_url)
        return self.audio_repo.delete_audio_file(audio_file.id)

    def save_audio_file(self, audio_file: UploadFile) -> AudioFile:
        public_url = self.filestorage_service.save_file(audio_file.file.read(), audio_file.filename)
        return self.audio_repo.add_audio_file(duration=0, public_url=public_url)

    def transcribe_audio_file(self, audio_file: AudioFile) -> str:
        transcription = self.whisper.transcribe(audio_file.public_url)
        return transcription
