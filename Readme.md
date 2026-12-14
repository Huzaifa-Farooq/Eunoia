
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
python -m app.scheduler
docker compose up -d db

flutter run