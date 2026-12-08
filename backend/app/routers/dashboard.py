from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, case, extract, func
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.authModal import ResolutionRecord, Role, Sanghas, User
from app.dbconnection import get_db

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _shift_month(value: datetime, offset: int) -> datetime:
    month_index = value.year * 12 + value.month - 1 + offset
    return datetime(month_index // 12, month_index % 12 + 1, 1)


@router.get("/insights")
def get_dashboard_insights(
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user),
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")
    if current_user.role != Role.superadmin:
        raise HTTPException(
            status_code=403,
            detail="Only superadmin can view dashboard insights.",
        )

    current_month = datetime.utcnow().replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    )
    first_month = _shift_month(current_month, -5)
    next_month = _shift_month(current_month, 1)
    year_expr = extract("year", User.sangha_joined_at)
    month_expr = extract("month", User.sangha_joined_at)

    growth_rows = (
        db.query(
            year_expr.label("year"),
            month_expr.label("month"),
            func.count(User.id).label("member_count"),
        )
        .filter(
            User.role == Role.member,
            User.sangha_joined_at >= first_month,
            User.sangha_joined_at < next_month,
        )
        .group_by(year_expr, month_expr)
        .all()
    )
    growth_counts = {
        (int(year), int(month)): int(count)
        for year, month, count in growth_rows
    }
    members_growth = []
    for offset in range(6):
        month_start = _shift_month(first_month, offset)
        members_growth.append(
            {
                "month": month_start.strftime("%Y-%m"),
                "count": growth_counts.get(
                    (month_start.year, month_start.month), 0
                ),
            }
        )

    member_count = func.count(User.id).label("member_count")
    sangha_rows = (
        db.query(Sanghas.id, Sanghas.name, member_count)
        .outerjoin(
            User,
            and_(
                User.sangha_id == Sanghas.id,
                User.role == Role.member,
            ),
        )
        .group_by(Sanghas.id, Sanghas.name)
        .order_by(func.count(User.id).desc(), Sanghas.name.asc())
        .limit(8)
        .all()
    )

    verification_row = (
        db.query(
            func.count(
                case((User.isVerified.is_(True), User.id))
            ).label("verified"),
            func.count(
                case((User.isVerified.is_(False), User.id))
            ).label("unverified"),
        )
        .filter(User.role == Role.member)
        .one()
    )

    latest_rows = (
        db.query(
            ResolutionRecord.id,
            Sanghas.name,
            User.fullname,
            ResolutionRecord.created_at,
        )
        .join(Sanghas, Sanghas.id == ResolutionRecord.sangha_id)
        .join(User, User.id == ResolutionRecord.member_id)
        .order_by(
            ResolutionRecord.created_at.desc(),
            ResolutionRecord.id.desc(),
        )
        .limit(5)
        .all()
    )

    return {
        "members_growth": members_growth,
        "members_per_sangha": [
            {
                "sangha_id": sangha_id,
                "sangha_name": sangha_name,
                "member_count": int(count),
            }
            for sangha_id, sangha_name, count in sangha_rows
        ],
        "verification": {
            "verified": int(verification_row.verified or 0),
            "unverified": int(verification_row.unverified or 0),
        },
        "latest_resolutions": [
            {
                "id": record_id,
                "sangha_name": sangha_name,
                "title": f"Resolution #{record_id} - {member_name}",
                "created_at": created_at,
            }
            for record_id, sangha_name, member_name, created_at in latest_rows
        ],
    }
