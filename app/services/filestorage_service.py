from app.core.config import settings
import os
import re
import uuid


class FileStorageService:
    def __init__(self):
        pass

    def _get_filepath(self, filename: str) -> str:
        return os.path.join(settings.FILE_STORAGE_PATH, filename)

    def save_file(self, file_data: bytes, filename: str) -> str:
        """Saves under a new random name; only a short alphanumeric extension is kept from `filename`,
        so client names cannot overwrite other files or point outside the storage folder."""
        os.makedirs(settings.FILE_STORAGE_PATH, exist_ok=True)
        extension = os.path.splitext(os.path.basename(filename or ""))[1].lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,5}", extension):
            extension = ""
        filepath = self._get_filepath(f"{uuid.uuid4().hex}{extension}")
        with open(filepath, 'wb') as f:
            f.write(file_data)

        return filepath
    
    def get_file(self, filepath: str) -> bytes:
        with open(filepath, 'rb') as f:
            return f.read()

    def delete_file(self, filename: str) -> bool:
        filepath = self._get_filepath(filename)
        if os.path.exists(filepath):
            os.remove(filepath)
            return True
        return False
