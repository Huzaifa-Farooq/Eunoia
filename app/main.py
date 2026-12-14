from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
import time

from app.api.router import router
from app.core.config import settings
from app.core.logging import configure_logging, get_logger

from app.ai.whisper_model import WhisperModel
from app.ai.classifier import MessageClassifier
from app.ai.embeddings import Embeddings


logger = get_logger(__name__)


def initialize_models():
    """
    initialize models on app startup
    """
    logger.info("Initializing AI models")
    WhisperModel()
    MessageClassifier()
    Embeddings()
    logger.info("AI models initialized")


def startup_event():
    configure_logging()
    logger.info("Backend startup complete project={}", settings.PROJECT_NAME)
    # initialize_models()


app = FastAPI(
    title=settings.PROJECT_NAME,
    debug=True,
    )

origins = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://localhost:5000",
    "http://127.0.0.1:5000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],  # allow all origins
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    # allow_origin_regex=r'*',
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],    # allow all headers
)

app.include_router(router)
app.add_event_handler("startup", startup_event)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    logger.info("Request started method={} path={}", request.method, request.url.path)
    try:
        response = await call_next(request)
    except Exception:
        elapsed_ms = (time.perf_counter() - start) * 1000
        logger.exception(
            "Request failed method={} path={} duration_ms={:.2f}",
            request.method,
            request.url.path,
            elapsed_ms,
        )
        raise

    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "Request completed method={} path={} status={} duration_ms={:.2f}",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response
