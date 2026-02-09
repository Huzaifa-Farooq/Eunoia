from sqlalchemy.orm import Session
from app.services.filestorage_service import FileStorageService
from app.repositories.audio_file_repository import AudioFileRepository
from app.services.whisper_service import WhisperModel
from app.models.audio_file import AudioFile
from fastapi import File


class AudioFileService:
    def __init__(self, db: Session):
        self.audio_repo = AudioFileRepository(db)
        self.filestorage_service = FileStorageService()
        self.whisper = WhisperModel()

    def delete_audio_file(self, _id: int) -> bool:
        return self.audio_repo.delete_audio_file(_id)
    
    def save_audio_file(self, audio_file: File) -> AudioFile:
        public_url = self.filestorage_service.save_file(audio_file.file.read(), audio_file.filename)
        return self.audio_repo.add_audio_file(duration=0, public_url=public_url)

    def transcribe_audio_file(self, audio_file: AudioFile) -> str:
        audio_bytes = self.filestorage_service.get_file(audio_file.public_url)
        transcription = self.whisper.transcribe(audio_bytes)
        return transcription
