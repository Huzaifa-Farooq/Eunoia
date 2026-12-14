FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/models/hf \
    XDG_CACHE_HOME=/models/cache

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN python -m pip install --upgrade pip setuptools wheel

COPY requirements.txt ./requirements.txt
RUN pip install -r requirements.txt

COPY alembic.ini ./alembic.ini
COPY app ./app

RUN mkdir -p /data/audio_files /app/logs /models

EXPOSE 8000

# Applies database migrations, then starts the API.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8000"]
