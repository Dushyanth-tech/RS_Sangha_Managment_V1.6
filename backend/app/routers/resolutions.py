import logging
from decimal import Decimal
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import extract
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.authModal import Role, SanghaTransaction, Sanghas, User
from app.dbconnection import get_db
from app.schemas_resolutions import ResolutionBatch


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/resolutions", tags=["resolutions"])
AMOUNT_FIELDS = (
    "savings_amount",
    "sangha_loan",
    "service_charges",
    "loan_repayment",
    "sangha_expenses",
    "other_income",
    "loan_approval_distribution",
)


def _require_manager(db: Session, current_user_id: str | int) -> User:
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    if user.role not in (Role.admin, Role.superadmin):
        raise HTTPException(
            status_code=403, detail="Only admins and superadmins can manage resolutions."
        )
    return user


def _managed_sanghas_query(db: Session, user: User):
    query = db.query(Sanghas)
    if user.role == Role.admin:
        query = query.filter(Sanghas.admin_id == user.id)
    return query


def _get_managed_sangha(db: Session, user: User, sangha_id: int) -> Sanghas:
    sangha = _managed_sanghas_query(db, user).filter(Sanghas.id == sangha_id).first()
    if not sangha:
        raise HTTPException(
            status_code=404, detail="Sangha not found or you do not manage it."
        )
    return sangha


def _record_data(record: SanghaTransaction) -> dict:
    return {
        "id": record.id,
        "transaction_date": record.transaction_date.isoformat(),
        "sangha_id": record.sangha_id,
        "sangha_code": record.sangha_code,
        "sangha_name": record.sangha_name,
        "member_id": record.member_id,
        "member_name": record.member_name,
        **{field: str(getattr(record, field)) for field in AMOUNT_FIELDS},
        "total_amount_transaction": str(record.total_amount_transaction),
        "created_by": record.created_by,
        "created_at": record.created_at.isoformat() if record.created_at else None,
        "updated_at": record.updated_at.isoformat() if record.updated_at else None,
    }


def _record_key(record: SanghaTransaction) -> tuple[date, int, int]:
    return (record.transaction_date, record.sangha_id, record.member_id)


@router.get("/sanghas")
def list_resolution_sanghas(
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    user = _require_manager(db, current_user_id)
    query = _managed_sanghas_query(db, user).order_by(Sanghas.name.asc())
    return [
        {"id": sangha.id, "name": sangha.name, "code": sangha.code}
        for sangha in query.all()
    ]


@router.get("/sanghas/{sangha_id}/members")
def list_resolution_members(
    sangha_id: int,
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    user = _require_manager(db, current_user_id)
    _get_managed_sangha(db, user, sangha_id)
    members = (
        db.query(User)
        .filter(User.sangha_id == sangha_id, User.role == Role.member)
        .order_by(User.fullname.asc())
        .all()
    )
    return [{"id": member.id, "name": member.fullname} for member in members]


@router.get("/transaction-members")
def list_transaction_members(
    sangha_id: int = Query(gt=0),
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    user = _require_manager(db, current_user_id)
    _get_managed_sangha(db, user, sangha_id)
    members = (
        db.query(SanghaTransaction.member_id, SanghaTransaction.member_name)
        .filter(SanghaTransaction.sangha_id == sangha_id)
        .distinct()
        .order_by(SanghaTransaction.member_name.asc())
        .all()
    )
    return [{"id": member.member_id, "name": member.member_name} for member in members]


@router.get("/lookup")
def lookup_resolution(
    transaction_date: date,
    sangha_id: int = Query(gt=0),
    member_id: int = Query(gt=0),
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    user = _require_manager(db, current_user_id)
    _get_managed_sangha(db, user, sangha_id)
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

    record = (
        db.query(SanghaTransaction)
        .filter(
            SanghaTransaction.transaction_date == transaction_date,
            SanghaTransaction.sangha_id == sangha_id,
            SanghaTransaction.member_id == member_id,
        )
        .first()
    )
    return _record_data(record) if record else None


@router.get("")
def list_resolution_transactions(
    sangha_id: int | None = Query(default=None, gt=0),
    member_id: int | None = Query(default=None, gt=0),
    transaction_date: date | None = None,
    month: int | None = Query(default=None, ge=1, le=12),
    year: int | None = Query(default=None, ge=1, le=9999),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    user = _require_manager(db, current_user_id)
    query = db.query(SanghaTransaction)
    if user.role == Role.admin:
        managed_sangha_ids = _managed_sanghas_query(db, user).with_entities(
            Sanghas.id
        )
        query = query.filter(SanghaTransaction.sangha_id.in_(managed_sangha_ids))
    if sangha_id is not None:
        _get_managed_sangha(db, user, sangha_id)
        query = query.filter(SanghaTransaction.sangha_id == sangha_id)
    if member_id is not None:
        query = query.filter(SanghaTransaction.member_id == member_id)
    if transaction_date is not None:
        query = query.filter(SanghaTransaction.transaction_date == transaction_date)
    if month is not None:
        query = query.filter(extract("month", SanghaTransaction.transaction_date) == month)
    if year is not None:
        query = query.filter(extract("year", SanghaTransaction.transaction_date) == year)

    total = query.count()
    records = (
        query.order_by(
            SanghaTransaction.transaction_date.desc(), SanghaTransaction.id.desc()
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "items": [_record_data(record) for record in records],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.put("/bulk")
def save_resolutions(
    payload: ResolutionBatch,
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    user = _require_manager(db, current_user_id)
    keys = [
        (row.transaction_date, row.sangha_id, row.member_id)
        for row in payload.rows
    ]
    if len(keys) != len(set(keys)):
        raise HTTPException(
            status_code=422,
            detail="A member can appear only once for the same Sangha and date.",
        )
    record_ids = [row.id for row in payload.rows if row.id is not None]
    if len(record_ids) != len(set(record_ids)):
        raise HTTPException(
            status_code=422,
            detail="An existing transaction can be updated only once per submission.",
        )

    sangha_ids = {row.sangha_id for row in payload.rows}
    sangha_query = _managed_sanghas_query(db, user).filter(
        Sanghas.id.in_(sangha_ids)
    )
    sanghas = sangha_query.all()
    sanghas_by_id = {sangha.id: sangha for sangha in sanghas}
    if set(sanghas_by_id) != sangha_ids:
        raise HTTPException(
            status_code=404, detail="One or more Sanghas are not available to you."
        )

    requested_ids = {row.id for row in payload.rows if row.id is not None}
    existing_by_id = {}
    if requested_ids:
        try:
            requested_records = (
                db.query(SanghaTransaction)
                .filter(SanghaTransaction.id.in_(requested_ids))
                .with_for_update()
                .all()
            )
        except SQLAlchemyError as exc:
            logger.exception("Unable to load transactions for update")
            raise HTTPException(
                status_code=500, detail="Unable to load transactions for update."
            ) from exc
        existing_by_id = {record.id: record for record in requested_records}
        if set(existing_by_id) != requested_ids:
            raise HTTPException(status_code=404, detail="Transaction not found.")
        for record in existing_by_id.values():
            _get_managed_sangha(db, user, record.sangha_id)

    member_ids = {row.member_id for row in payload.rows}
    members = (
        db.query(User)
        .filter(
            User.id.in_(member_ids),
            User.sangha_id.in_(sangha_ids),
            User.role == Role.member,
        )
        .all()
    )
    members_by_id = {member.id: member for member in members}

    for row in payload.rows:
        member = members_by_id.get(row.member_id)
        is_current_member = member is not None and member.sangha_id == row.sangha_id
        existing_record = existing_by_id.get(row.id)
        is_unchanged_historical_member = (
            existing_record is not None
            and existing_record.member_id == row.member_id
            and existing_record.sangha_id == row.sangha_id
        )
        if not is_current_member and not is_unchanged_historical_member:
            raise HTTPException(
                status_code=422,
                detail="Every member must belong to the Sangha selected in that row.",
            )
        calculated_total = sum(
            (getattr(row, field) for field in AMOUNT_FIELDS), Decimal("0.00")
        )
        if calculated_total != row.total_amount_transaction:
            raise HTTPException(
                status_code=422,
                detail="Total Amount Transaction does not match the row amounts.",
            )

    try:
        existing_records = (
            db.query(SanghaTransaction)
            .filter(
                SanghaTransaction.transaction_date.in_(
                    {row.transaction_date for row in payload.rows}
                ),
                SanghaTransaction.sangha_id.in_(sangha_ids),
                SanghaTransaction.member_id.in_(member_ids),
            )
            .with_for_update()
            .all()
        )
        records_by_key = {_record_key(record): record for record in existing_records}
        records_by_id = {record.id: record for record in existing_records}
        records_by_id.update(existing_by_id)

        for row, key in zip(payload.rows, keys):
            record = records_by_id.get(row.id) if row.id is not None else None
            if row.id is not None and record is None:
                raise HTTPException(status_code=404, detail="Transaction not found.")
            if record is not None:
                _get_managed_sangha(db, user, record.sangha_id)
                duplicate = records_by_key.get(key)
                if duplicate is not None and duplicate.id != record.id:
                    raise HTTPException(
                        status_code=409,
                        detail="A transaction already exists for that date, Sangha, and member.",
                    )
            else:
                record = records_by_key.get(key)

            values = {
                field: getattr(row, field)
                for field in (*AMOUNT_FIELDS, "total_amount_transaction")
            }
            if record:
                sangha_changed = record.sangha_id != row.sangha_id
                member_changed = record.member_id != row.member_id
                record.transaction_date = row.transaction_date
                record.sangha_id = row.sangha_id
                record.member_id = row.member_id
                if sangha_changed:
                    record.sangha_code = sanghas_by_id[row.sangha_id].code
                    record.sangha_name = sanghas_by_id[row.sangha_id].name
                if member_changed:
                    record.member_name = members_by_id[row.member_id].fullname
                for field, value in values.items():
                    setattr(record, field, value)
            else:
                record = SanghaTransaction(
                    transaction_date=row.transaction_date,
                    sangha_id=row.sangha_id,
                    sangha_code=sanghas_by_id[row.sangha_id].code,
                    sangha_name=sanghas_by_id[row.sangha_id].name,
                    member_id=row.member_id,
                    member_name=members_by_id[row.member_id].fullname,
                    **values,
                    created_by=user.id,
                )
                db.add(record)

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        logger.exception("Transaction uniqueness or relationship constraint failed")
        raise HTTPException(
            status_code=409,
            detail="A transaction with these details already exists or a related record changed.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Unable to save resolution batch")
        raise HTTPException(
            status_code=500, detail="Unable to save resolution records."
        ) from exc

    return {"saved_count": len(payload.rows)}
