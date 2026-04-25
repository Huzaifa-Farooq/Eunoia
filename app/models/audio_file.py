from sqlalchemy import Column, Integer, Text
from app.db.base_class import Base
from sqlalchemy.orm import relationship


class AudioFile(Base):
    __tablename__ = "audio_files"

    id = Column(Integer, primary_key=True)
    duration = Column(Integer, nullable=False)
    public_url = Column(Text, nullable=False)
