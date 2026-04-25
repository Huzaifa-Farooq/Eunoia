from sqlalchemy.orm import Session
from app.models.audio_file import AudioFile


class AudioFileRepository:
    def __init__(self, db: Session):
        self.db = db

    def add_audio_file(self, duration, public_url) -> AudioFile:
        audio_file = AudioFile(duration=duration, public_url=public_url)
        self.db.add(audio_file)
        self.db.commit()
        self.db.refresh(audio_file)
        return audio_file

    def get_audio_file(self, _id: int) -> AudioFile | None:
        return self.db.query(AudioFile).filter_by(id=_id).first()
    
    def delete_audio_file(self, _id) -> bool:
        audio_file = self.db.query(AudioFile).filter_by(id=_id).first()
        if not audio_file:
            return True  # already deleted due to cascade condition

        self.db.delete(audio_file)
        self.db.commit()
        return True
    
