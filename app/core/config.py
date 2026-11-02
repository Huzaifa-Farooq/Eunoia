from pydantic_settings import BaseSettings
import os


class Settings(BaseSettings):
    PROJECT_NAME: str = "Eunoia"
    DB_URL: str
    SECRET_KEY: str
    ALGORITHM: str
    PINECONE_API_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: str
    REFRESH_TOKEN_EXPIRE_DAYS: str = "7"
    FILE_STORAGE_PATH: str
    LOG_LEVEL: str = "INFO"
    LOG_FILE_PATH: str = "logs/backend.log"
    RUNPOD_API_KEY: str
    RUNPOD_ENDPOINT_ID: str
    RUNPOD_MODEL_NAME: str = "qwen/qwen2.5-7b-instruct"

    @property
    def DATABASE_URL(self) -> str:
        return self.DB_URL

    class Config:
        env_file = os.path.join(os.path.dirname(__file__), "../../.env")


settings = Settings()
