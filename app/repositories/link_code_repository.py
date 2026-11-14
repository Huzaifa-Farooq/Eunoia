from sqlalchemy.orm import Session
from datetime import datetime
from app.models.link_code import LinkCode, LinkCodePurpose


class LinkCodeRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
            self,
            code: str,
            patient_id: int,
            purpose: LinkCodePurpose,
            expires_at: datetime,
            created_by_id: int | None = None,
        ) -> LinkCode:
        link_code = LinkCode(
            code=code,
            patient_id=patient_id,
            purpose=purpose,
            expires_at=expires_at,
            created_by_id=created_by_id,
        )
        self.db.add(link_code)
        self.db.commit()
        self.db.refresh(link_code)
        return link_code

    def get_valid(self, code: str, purpose: LinkCodePurpose, now: datetime) -> LinkCode | None:
        return (
            self.db.query(LinkCode)
            .filter(
                LinkCode.code == code,
                LinkCode.purpose == purpose,
                LinkCode.used_at.is_(None),
                LinkCode.expires_at > now,
            )
            .order_by(LinkCode.created_at.desc())
            .first()
        )

    def is_code_in_use(self, code: str, now: datetime) -> bool:
        return (
            self.db.query(LinkCode)
            .filter(
                LinkCode.code == code,
                LinkCode.used_at.is_(None),
                LinkCode.expires_at > now,
            )
            .first()
            is not None
        )

    def mark_used(self, link_code: LinkCode, now: datetime) -> LinkCode:
        link_code.used_at = now
        self.db.commit()
        self.db.refresh(link_code)
        return link_code
