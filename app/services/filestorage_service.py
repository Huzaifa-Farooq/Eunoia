from app.core.config import settings
import os


class FileStorageService:
    def __init__(self):
        pass

    def _get_filepath(self, filename: str) -> str:
        return os.path.join(settings.FILE_STORAGE_PATH, filename)

    def save_file(self, file_data: bytes, filename: str) -> str:
        os.makedirs(settings.FILE_STORAGE_PATH, exist_ok=True)
        filepath = self._get_filepath(filename)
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
