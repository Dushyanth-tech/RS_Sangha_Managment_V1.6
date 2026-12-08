import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.authModal import SupportRequest, User
from app.authSchema import SupportRequestCreate
from app.dbconnection import get_db


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/support-requests", tags=["Support"])


@router.post("", status_code=201)
def create_support_request(
    payload: SupportRequestCreate,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    try:
        user_id = int(current_user_id)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Invalid user session.") from exc

    if not db.query(User.id).filter(User.id == user_id).first():
        raise HTTPException(status_code=401, detail="User not found.")

    request = SupportRequest(
        full_name=payload.full_name,
        email=str(payload.email),
        subject=payload.subject,
        message=payload.message,
        created_by=user_id,
    )
    db.add(request)

    try:
        db.commit()
        db.refresh(request)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Unable to save support request for user %s.", user_id)
        raise HTTPException(
            status_code=500, detail="Unable to submit your message right now."
        ) from exc

    return {"id": request.id, "detail": "Support request submitted."}
