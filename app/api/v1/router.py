from fastapi import APIRouter
from app.api.v1.endpoints.conversation import router as conversation_router

router = APIRouter(prefix="/v1")

@router.get("/")
def read_root():
    return {"message": "Welcome to the API"}

router.include_router(conversation_router)
