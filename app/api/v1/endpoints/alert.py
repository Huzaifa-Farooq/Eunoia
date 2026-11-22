from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.api.deps import require_caretaker, verify_patient_access
from app.models.user import User
from app.services.alert_service import AlertService
from app.services.care_service import CareService, to_alert_response
from app.schemas.alert import AlertResponse, HandleAlertRequest


router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("/", response_model=list[AlertResponse])
def list_alerts(
    patient_id: int,
    only_open: bool = False,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    link = Depends(verify_patient_access),
):
    alerts = AlertService(db).list_alerts(
        patient_id, only_open=only_open, limit=limit, offset=offset, caretaker_id=link.caretaker_id
    )
    return [to_alert_response(a) for a in alerts]


@router.post("/handle", response_model=AlertResponse)
def handle_alert(
    payload: HandleAlertRequest,
    db: Session = Depends(get_db),
    caretaker: User = Depends(require_caretaker),
):
    service = AlertService(db)
    alert = service.get_alert(payload.alert_id)
    if not CareService(db).get_active_link(caretaker.id, alert.patient_id):
        raise HTTPException(status_code=403, detail="You do not care for this person")
    return to_alert_response(service.handle_alert(alert, caretaker))
