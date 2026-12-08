import logging
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.authModal import ResolutionRecord, Role, Sanghas, User
from app.dbconnection import get_db
from app.schemas_reports import AMOUNT_FIELDS, ResolutionRecordUpdate


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reports", tags=["reports"])

REPORT_FIELDS = (
    "created_at",
    "member_name",
    *AMOUNT_FIELDS,
    "total_amount_transaction",
)
REPORT_HEADERS = (
    "Created At",
    "Member",
    "Savings Amount",
    "Sangha Loan",
    "Service Charges",
    "Loan Repayment",
    "Sangha Expenses",
    "Other Income",
    "Loan Approval Distribution",
    "Total Amount Transaction",
)


def _require_manager(db: Session, current_user_id: str | int) -> User:
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    if user.role not in (Role.admin, Role.superadmin):
        raise HTTPException(
            status_code=403,
            detail="Only admins and superadmins can access Sangha reports.",
        )
    return user


def _get_managed_sangha(db: Session, user: User, sangha_id: int) -> Sanghas:
    query = db.query(Sanghas).filter(Sanghas.id == sangha_id)
    if user.role == Role.admin:
        query = query.filter(Sanghas.admin_id == user.id)
    sangha = query.first()
    if not sangha:
        raise HTTPException(
            status_code=404, detail="Sangha not found or you do not manage it."
        )
    return sangha


def _record_data(record: ResolutionRecord, member_name: str) -> dict:
    return {
        "id": record.id,
        "created_at": record.created_at.isoformat() if record.created_at else None,
        "member_name": member_name,
        **{field: str(getattr(record, field)) for field in AMOUNT_FIELDS},
        "total_amount_transaction": str(record.total_amount_transaction),
    }


def _load_report_rows(
    db: Session,
    user: User,
    sangha_id: int,
    member_id: int | None,
    from_date: date,
    to_date: date,
):
    sangha = _get_managed_sangha(db, user, sangha_id)
    if from_date > to_date:
        raise HTTPException(
            status_code=422, detail="From Date must be on or before To Date."
        )
    if member_id is not None:
        member = (
            db.query(User.id)
            .filter(
                User.id == member_id,
                User.sangha_id == sangha_id,
                User.role == Role.member,
            )
            .first()
        )
        if not member:
            raise HTTPException(
                status_code=404, detail="Member not found in the selected Sangha."
            )

    records = (
        db.query(ResolutionRecord, User.fullname)
        .join(User, User.id == ResolutionRecord.member_id)
        .filter(
            ResolutionRecord.sangha_id == sangha_id,
            ResolutionRecord.created_at >= datetime.combine(from_date, time.min),
            ResolutionRecord.created_at
            < datetime.combine(to_date + timedelta(days=1), time.min),
        )
    )
    if member_id is not None:
        records = records.filter(ResolutionRecord.member_id == member_id)

    try:
        rows = [
            _record_data(record, member_name)
            for record, member_name in records.order_by(
                ResolutionRecord.created_at.asc(), ResolutionRecord.id.asc()
            ).all()
        ]
    except SQLAlchemyError as exc:
        logger.exception("Unable to load resolution report records")
        raise HTTPException(
            status_code=500, detail="Unable to load resolution records."
        ) from exc
    return sangha, rows


def _filter_report_rows(rows: list[dict], search: str | None) -> list[dict]:
    needle = (search or "").strip().casefold()
    if not needle:
        return rows
    filtered_rows = []
    for row in rows:
        values = []
        for field in REPORT_FIELDS:
            value = row[field]
            if field == "created_at" and value:
                value = datetime.fromisoformat(value).strftime("%d-%m-%Y %H:%M")
            values.append(str(value or "").casefold())
        if any(needle in value for value in values):
            filtered_rows.append(row)
    return filtered_rows


def _validated_report_filters(
    sangha_id: int,
    member_id: int | None,
    from_date: date,
    to_date: date,
    db: Session,
    current_user_id: str,
):
    try:
        user = _require_manager(db, current_user_id)
        sangha, rows = _load_report_rows(
            db, user, sangha_id, member_id, from_date, to_date
        )
    except SQLAlchemyError as exc:
        logger.exception("Unable to authorize or load resolution report")
        raise HTTPException(
            status_code=500, detail="Unable to load the Sangha report."
        ) from exc
    return user, sangha, rows


@router.get("/resolution-records")
def list_resolution_records(
    sangha_id: int = Query(gt=0),
    member_id: int | None = Query(default=None, gt=0),
    from_date: date = Query(),
    to_date: date = Query(),
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    _, _, rows = _validated_report_filters(
        sangha_id, member_id, from_date, to_date, db, current_user_id
    )
    return rows


@router.get("/resolution-records/export")
def export_resolution_records(
    sangha_id: int = Query(gt=0),
    member_id: int | None = Query(default=None, gt=0),
    from_date: date = Query(),
    to_date: date = Query(),
    search: str | None = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    _, sangha, rows = _validated_report_filters(
        sangha_id, member_id, from_date, to_date, db, current_user_id
    )
    rows = _filter_report_rows(rows, search)

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Sangha Report"
    worksheet.append(("S.No", *REPORT_HEADERS))
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46A5")
        cell.alignment = Alignment(horizontal="center")

    for serial_number, row in enumerate(rows, start=1):
        created_at = (
            datetime.fromisoformat(row["created_at"])
            if row["created_at"]
            else None
        )
        worksheet.append(
            [
                serial_number,
                created_at,
                row["member_name"],
                *[Decimal(row[field]) for field in AMOUNT_FIELDS],
                Decimal(row["total_amount_transaction"]),
            ]
        )
        worksheet.cell(worksheet.max_row, 2).number_format = "dd-mm-yyyy hh:mm"
        for column in range(4, len(REPORT_HEADERS) + 2):
            worksheet.cell(worksheet.max_row, column).number_format = '#,##0.00'

    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    widths = (8, 22, 24, 18, 18, 18, 18, 18, 18, 28, 24)
    for column, width in enumerate(widths, start=1):
        column_letter = worksheet.cell(1, column).column_letter
        worksheet.column_dimensions[column_letter].width = width

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    sangha_name = re.sub(r"[^A-Za-z0-9._-]+", "_", sangha.name).strip("_")
    filename = f"Sangha_Report_{sangha_name}_{from_date}_to_{to_date}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.put("/resolution-records/{record_id}")
def update_resolution_record(
    record_id: int,
    payload: ResolutionRecordUpdate,
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    user = _require_manager(db, current_user_id)
    try:
        record = (
            db.query(ResolutionRecord)
            .filter(ResolutionRecord.id == record_id)
            .with_for_update()
            .first()
        )
    except SQLAlchemyError as exc:
        logger.exception("Unable to load resolution record for update")
        raise HTTPException(
            status_code=500, detail="Unable to load the resolution record."
        ) from exc
    if not record:
        raise HTTPException(status_code=404, detail="Resolution record not found.")
    _get_managed_sangha(db, user, record.sangha_id)

    for field in AMOUNT_FIELDS:
        setattr(record, field, getattr(payload, field))
    record.total_amount_transaction = sum(
        (getattr(payload, field) for field in AMOUNT_FIELDS), Decimal("0.00")
    )
    record.updated_by = user.id

    try:
        db.commit()
        db.refresh(record)
    except IntegrityError as exc:
        db.rollback()
        logger.exception("Resolution record update violated a database constraint")
        raise HTTPException(
            status_code=409,
            detail="A resolution record already exists for that date and member.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Unable to update resolution record")
        raise HTTPException(
            status_code=500, detail="Unable to update the resolution record."
        ) from exc

    try:
        member_name = (
            db.query(User.fullname).filter(User.id == record.member_id).scalar()
        )
    except SQLAlchemyError as exc:
        logger.exception("Unable to load member name for updated resolution")
        raise HTTPException(
            status_code=500, detail="Resolution was saved but could not be reloaded."
        ) from exc
    if member_name is None:
        logger.error("Updated resolution record %s has no member", record.id)
        raise HTTPException(
            status_code=500, detail="Resolution was saved but member details are missing."
        )
    return _record_data(record, member_name)
