from enum import Enum

from pydantic import BaseModel


class ItemStatus(str, Enum):
    """Progress of a memory, event or reminder."""

    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


STATUS_LABELS = {
    ItemStatus.NOT_STARTED.value: "Not started",
    ItemStatus.IN_PROGRESS.value: "In progress",
    ItemStatus.COMPLETED.value: "Completed",
}


def status_label(raw: str | None) -> str:
    return STATUS_LABELS.get(raw or "", "Not started")


class StatusUpdateRequest(BaseModel):
    status: ItemStatus
