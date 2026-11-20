from pydantic_settings import BaseSettings
import os


class Settings(BaseSettings):
    PROJECT_NAME: str = "Eunoia"
    DB_URL: str
    SECRET_KEY: str
    ALGORITHM: str
    ACCESS_TOKEN_EXPIRE_MINUTES: str
    REFRESH_TOKEN_EXPIRE_DAYS: str = "7"
    FILE_STORAGE_PATH: str
    LOG_LEVEL: str = "INFO"
    LOG_FILE_PATH: str = "logs/backend.log"
    RUNPOD_API_KEY: str
    RUNPOD_ENDPOINT_ID: str
    RUNPOD_MODEL_NAME: str = "qwen/qwen2.5-7b-instruct"

    # ── Email (caretaker reports). Leave SMTP_HOST empty to turn emailing off.
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str | None = None          # defaults to SMTP_USERNAME
    SMTP_STARTTLS: bool = True            # port 587
    SMTP_SSL: bool = False                # port 465

    # 6-digit email codes on sign up, login and when a caretaker creates a patient account.
    # Without SMTP_HOST the code is written to the server log instead (for local testing).
    EMAIL_VERIFICATION_ENABLED: bool = True

    @property
    def DATABASE_URL(self) -> str:
        return self.DB_URL

    class Config:
        env_file = os.path.join(os.path.dirname(__file__), "../../.env")


settings = Settings()
