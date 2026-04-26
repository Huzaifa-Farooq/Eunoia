from pathlib import Path

from loguru import logger

from app.core.config import settings


_LOG_FORMAT = "{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function}:{line} | {message}"


def configure_logging() -> None:
	log_path = Path(settings.LOG_FILE_PATH)
	log_path.parent.mkdir(parents=True, exist_ok=True)

	logger.remove()
	logger.add(
		sink=lambda message: print(message, end=""),
		level=settings.LOG_LEVEL.upper(),
		format=_LOG_FORMAT,
		colorize=False,
		backtrace=False,
		diagnose=False,
	)
	logger.add(
		sink=str(log_path),
		level=settings.LOG_LEVEL.upper(),
		format=_LOG_FORMAT,
		rotation="10 MB",
		retention=5,
		compression="zip",
		enqueue=True,
		backtrace=False,
		diagnose=False,
	)


def get_logger(name: str):
	return logger.bind(logger_name=name)
