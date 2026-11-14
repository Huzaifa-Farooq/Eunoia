from sqlalchemy.orm import Session
from datetime import datetime
from app.models.care_link import CareLink, CareLinkStatus


class CareLinkRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, caretaker_id: int, patient_id: int, relationship_type: str | None) -> CareLink:
        link = CareLink(
            caretaker_id=caretaker_id,
            patient_id=patient_id,
            relationship_type=relationship_type,
            status=CareLinkStatus.ACTIVE,
        )
        self.db.add(link)
        self.db.commit()
        self.db.refresh(link)
        return link

    def get(self, link_id: int) -> CareLink | None:
        return self.db.query(CareLink).filter_by(id=link_id).first()

    def get_active(self, caretaker_id: int, patient_id: int) -> CareLink | None:
        return (
            self.db.query(CareLink)
            .filter_by(caretaker_id=caretaker_id, patient_id=patient_id, status=CareLinkStatus.ACTIVE)
            .first()
        )

    def list_active_by_caretaker(self, caretaker_id: int) -> list[CareLink]:
        return (
            self.db.query(CareLink)
            .filter_by(caretaker_id=caretaker_id, status=CareLinkStatus.ACTIVE)
            .order_by(CareLink.created_at.asc())
            .all()
        )

    def list_active_by_patient(self, patient_id: int) -> list[CareLink]:
        return (
            self.db.query(CareLink)
            .filter_by(patient_id=patient_id, status=CareLinkStatus.ACTIVE)
            .order_by(CareLink.created_at.asc())
            .all()
        )

    def remove(self, link: CareLink) -> CareLink:
        link.status = CareLinkStatus.REMOVED
        link.removed_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(link)
        return link
