from fastapi import APIRouter, Depends

from app.api.v1.endpoints.conversation import router as conversation_router
from app.api.v1.endpoints.message import router as message_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.memory import router as memory_router
from app.api.v1.endpoints.timeline import router as timeline_router
from app.api.deps import get_current_user


router = APIRouter(
    prefix="/v1",
    )

@router.get("/")
def read_root():
    return {"message": "Welcome to the API"}


router.include_router(conversation_router)
router.include_router(message_router)
router.include_router(auth_router)
router.include_router(memory_router)
router.include_router(timeline_router)

