from app.crypto import encrypt_value, decrypt_value, mask_last4, encrypt_bytes, decrypt_bytes, hash_value
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import Response
# from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from app.authSchema import ForgotPasswordRequest, VerifyResetOtpRequest, CompletePasswordResetRequest
from app.authSchema import NewUser, LoginUser, GoogleAuthRequest, NewSanghas, Search, AdminRequestCreate,AddAdminRequest,RemoveSanghasPayload,SanghaUpdate, ProfileWizardUpdate, NotificationCreate, ClearNotificationsRequest, SanghaSavingsAccountCreate, SettingsProfileUpdate, AuthenticatedPasswordChangeRequest, PasswordResetRequest, NotificationPreferencesUpdate, EmploymentProfileUpdate
from app.bank_balance import (
    BankBalanceSourceUnavailable,
    fetch_verified_member_balance,
)
from decimal import Decimal
from app.authModal import (
    User, Role, Sanghas, SubAdminRequest, RequestStatus, BankDetails, Notification, PasswordResetChallenge,
    NotificationRecipient, SanghaSavingsAccount, VerificationRequest,
    NotificationType, RecipientRule, NotificationStatus,
    UserNotificationPreferences, SanghaTransaction,
)
from app.dbconnection import get_db
from app.auth import create_access_token, hash_password, verify_password, get_current_user
from app.google_auth import verify_google_credential
from sqlalchemy import or_,func, select
from sqlalchemy.orm import aliased, Session, joinedload
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from datetime import datetime, timezone, date, timedelta
from fastapi import Query
import re
import json
import os
import hashlib
import secrets
import hmac

app = FastAPI()
from app.routers.resolutions import router as resolutions_router
from app.routers.reports import router as reports_router
from app.routers.support import router as support_router
from app.routers.dashboard import router as dashboard_router
app.include_router(resolutions_router)
app.include_router(reports_router)
app.include_router(support_router)
app.include_router(dashboard_router)

origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]
for origin in tuple(origins):
    if re.fullmatch(r"https?://localhost(?::\d+)?", origin):
        origins.append(origin.replace("localhost", "127.0.0.1", 1))
    elif re.fullmatch(r"https?://127\.0\.0\.1(?::\d+)?", origin):
        origins.append(origin.replace("127.0.0.1", "localhost", 1))
origins = list(dict.fromkeys(origins))

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_MEMBERS_PER_SANGHA = 20

UPLOAD_DIR = "uploads/profile_photos"
os.makedirs(UPLOAD_DIR, exist_ok=True)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024   # 5 MB per image


def _require_sangha_manager(db: Session, current_user_id, sangha_id: int) -> User:
    """Superadmin may manage any sangha; an admin only the sanghas where admin_id == self."""
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    if user.role == "superadmin":
        return user
    if user.role == "admin":
        owns = db.query(Sanghas.id).filter(
            Sanghas.id == sangha_id, Sanghas.admin_id == user.id
        ).first()
        if owns:
            return user
        raise HTTPException(status_code=403, detail="You do not manage this Sangha.")
    raise HTTPException(status_code=403, detail="Only admin and superadmin can do this.")


def _looks_like_image(raw: bytes) -> bool:
    """Check the real file bytes (JPEG / PNG / WEBP), not the client-supplied content type."""
    return (
        raw[:3] == b"\xff\xd8\xff"
        or raw[:8] == b"\x89PNG\r\n\x1a\n"
        or (raw[:4] == b"RIFF" and raw[8:12] == b"WEBP")
    )


async def _read_image_limited(upload: UploadFile) -> bytes:
    raw = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large (max 5 MB).")
    if not _looks_like_image(raw):
        raise HTTPException(status_code=400, detail="File is not a valid JPEG, PNG, or WEBP image.")
    return raw

@app.get("/overview")
def get_overview_stats(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = db.query(User).filter(
        User.id == int(current_user_id)
    ).first()

    if not current_user:
        raise HTTPException(
            status_code=401,
            detail="User not found."
        )

    if current_user.role != "superadmin":
        raise HTTPException(
            status_code=403,
            detail="Only superadmin can view overview stats."
        )

    total_admins = db.scalar(
        select(func.count(User.id)).where(
            User.role == "admin"
        )
    )

    total_sanghas = db.scalar(
        select(func.count(Sanghas.id))
    )

    total_members = db.query(User).filter(
        User.role == "member"
    ).count()

    # Verified members
    verified_members = db.query(User).filter(
        User.role == "member",
        User.isVerified == True
    ).count()

    # Unverified members
    unverified_members = db.query(User).filter(
        User.role == "member",
        User.isVerified == False
    ).count()

    pending_requests = db.scalar(
        select(func.count(SubAdminRequest.id)).where(
            SubAdminRequest.status == "pending"
        )
    )

    return {
        "totalAdmins": total_admins or 0,
        "totalSanghas": total_sanghas or 0,
        "pendingRequests": pending_requests or 0,
        "totalMembers": total_members or 0,
        "verifiedMembers": verified_members or 0,
        "unverifiedMembers": unverified_members or 0,
    }

# ---------------------------------------------------------------------
# GET /admin/overview
# Everything the Admin dashboard Overview needs, in one call and scoped to
# the Sanghas THIS admin manages (the backend decides, not the client).
# Optional ?sangha_id= narrows every number and the weekly graph to one Sangha.
# ---------------------------------------------------------------------
@app.get("/admin/overview")
def get_admin_overview(
    sangha_id: int | None = None,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    if getattr(user.role, "value", user.role) != "admin":
        raise HTTPException(status_code=403, detail="Only admin can view this overview.")

    managed = db.query(Sanghas).filter(Sanghas.admin_id == user.id).order_by(Sanghas.id).all()
    managed_ids = [s.id for s in managed]
    if sangha_id is not None:
        if sangha_id not in managed_ids:
            raise HTTPException(status_code=403, detail="You do not manage this Sangha.")
        ids = [sangha_id]
    else:
        ids = managed_ids

    accounts = (
        db.query(SanghaSavingsAccount, Sanghas)
        .join(Sanghas, Sanghas.id == SanghaSavingsAccount.sangha_id)
        .filter(SanghaSavingsAccount.sangha_id.in_(ids))
        .order_by(Sanghas.id)
        .all()
    ) if ids else []
    savings_accounts = [
        {"sanghaId": sangha.id, "sanghaName": sangha.name,
         "status": account.status, "balance": float(_balance(account))}
        for account, sangha in accounts
    ]

    return {
        "sanghas": [{"id": sangha.id, "name": sangha.name} for sangha in managed],
        "selectedSanghaId": sangha_id,
        "savings": {
            "accountsCount": len(savings_accounts),
            "totalBalance": sum(a["balance"] for a in savings_accounts),
            "accounts": savings_accounts,
        },
    }


@app.post("/auth/register")
def register_user(user: NewUser, db = Depends(get_db)):
    # Check if the email already exists in the database
    existing_user = db.query(User).filter(User.email == user.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Email already registered")
    if db.query(User.id).filter(User.username == user.username).first():
        raise HTTPException(status_code=400, detail="Username already taken")
    if db.query(User.id).filter(User.phone == user.phone).first():
        raise HTTPException(status_code=400, detail="Phone number already registered")

    # Create a new user instance
    new_user = User(
        fullname=user.fullname,
        username=user.username,
        email=user.email,
        phone=user.phone,
        password=hash_password(user.password),  # Hash the password before storing it
    )

    # Add the new user to the database
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:           # FIX: race between check and insert
        db.rollback()
        raise HTTPException(status_code=400, detail="Email, username or phone already registered")
    db.refresh(new_user)

    return {"message": "User registered successfully", "user_id": new_user.id}


RESET_RESPONSE = {"detail": "If an account matches, a demo verification code is ready."}
RESET_MAX_ATTEMPTS = 5


def _reset_digest(value: str) -> str:
    secret = os.getenv("SECRET_KEY")
    if not secret:
        raise HTTPException(status_code=503, detail="Password recovery is temporarily unavailable.")
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def _mask_reset_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    return f"{'*' * max(0, len(digits) - 4)}{digits[-4:]}" if digits else ""


@app.post("/auth/forgot-password", status_code=202)
def start_password_reset(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    now = datetime.utcnow()
    phone = payload.phone.strip()
    user = db.query(User).filter(User.phone == phone).first()
    if not user:
        raise HTTPException(status_code=404, detail="This phone number is not registered with RS-Sangha.")

    identifier_hash = _reset_digest(phone)
    ip = request.client.host if request.client else "unknown"
    ip_hash = _reset_digest(ip)
    challenge = db.query(PasswordResetChallenge).filter(
        PasswordResetChallenge.identifier_hash == identifier_hash
    ).with_for_update().first()

    if challenge and challenge.otp_sent_at and (now - challenge.otp_sent_at).total_seconds() < 60:
        return RESET_RESPONSE
    recent_requests = db.query(PasswordResetChallenge).filter(
        PasswordResetChallenge.requester_hash == ip_hash,
        PasswordResetChallenge.last_request_at >= now - timedelta(hours=1),
    ).count()
    if recent_requests >= 10:
        raise HTTPException(status_code=429, detail="Too many recovery requests. Please try again later.")

    code = f"{secrets.randbelow(1_000_000):06d}"
    if challenge is None:
        challenge = PasswordResetChallenge(identifier_hash=identifier_hash)
        db.add(challenge)
    challenge.requester_hash = ip_hash
    challenge.last_request_at = now
    challenge.user_id = user.id if user else None
    challenge.otp_hash = _reset_digest(code) if user and user.phone else None
    challenge.otp_expires_at = now + timedelta(minutes=5) if user and user.phone else None
    challenge.otp_sent_at = now
    challenge.attempts = 0
    challenge.reset_token_hash = None
    challenge.reset_token_expires_at = None
    db.commit()

    response = dict(RESET_RESPONSE)
    response.update({"otp": code, "masked_phone": _mask_reset_phone(user.phone)})
    return response


@app.post("/auth/verify-reset-otp")
def verify_password_reset_otp(payload: VerifyResetOtpRequest, db: Session = Depends(get_db)):
    identifier_hash = _reset_digest(payload.phone.strip())
    challenge = db.query(PasswordResetChallenge).filter(
        PasswordResetChallenge.identifier_hash == identifier_hash
    ).with_for_update().first()
    now = datetime.utcnow()
    if (not challenge or not challenge.otp_hash or not challenge.otp_expires_at
        or challenge.otp_expires_at <= now or challenge.attempts >= RESET_MAX_ATTEMPTS
        or not hmac.compare_digest(challenge.otp_hash, _reset_digest(payload.otp))):
        if challenge and challenge.otp_hash and challenge.attempts < RESET_MAX_ATTEMPTS:
            challenge.attempts += 1
            if challenge.attempts >= RESET_MAX_ATTEMPTS:
                challenge.otp_hash = None
            db.commit()
        raise HTTPException(status_code=400, detail="The code is invalid or expired. Request a new code and try again.")

    token = secrets.token_urlsafe(48)
    challenge.otp_hash = None
    challenge.otp_expires_at = None
    challenge.reset_token_hash = _reset_digest(token)
    challenge.reset_token_expires_at = now + timedelta(minutes=10)
    db.commit()
    return {"reset_token": token, "expires_in": 600}


@app.post("/auth/reset-password")
def complete_password_reset(payload: CompletePasswordResetRequest, db: Session = Depends(get_db)):
    token_hash = _reset_digest(payload.reset_token)
    challenge = db.query(PasswordResetChallenge).filter(
        PasswordResetChallenge.reset_token_hash == token_hash,
        PasswordResetChallenge.reset_token_expires_at > datetime.utcnow(),
    ).with_for_update().first()
    if not challenge or not challenge.user_id:
        raise HTTPException(status_code=400, detail="The password reset session is invalid or expired. Start again.")
    user = db.query(User).filter(User.id == challenge.user_id).with_for_update().first()
    if not user:
        raise HTTPException(status_code=400, detail="The password reset session is invalid or expired. Start again.")
    user.password = hash_password(payload.new_password)
    challenge.reset_token_hash = None
    challenge.reset_token_expires_at = None
    challenge.otp_hash = None
    challenge.otp_expires_at = None
    db.commit()
    return {"detail": "Your password has been reset. You can now sign in."}

@app.post("/auth/login")
def login_user(
    user:LoginUser,
    db=Depends(get_db)
):
    db_user = db.query(User).filter(
        User.email == user.email
    ).first()

    if not db_user:
        raise HTTPException(
            status_code=400,
            detail="Invalid email or password"
        )

    if not verify_password(user.password, db_user.password):
        raise HTTPException(
            status_code=400,
            detail="Invalid email or password"
        )

    access_token = create_access_token({
        "sub": str(db_user.id),
        "email": db_user.email,
        "role": db_user.role
    })

    return {
        "message": "Login successful",
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": db_user.id,
            "fullname": db_user.fullname,
            "email": db_user.email,
            "role": db_user.role
        }
    }

@app.post("/auth/google")
def login_with_google(
    payload: GoogleAuthRequest,
    db: Session = Depends(get_db),
):
    claims = verify_google_credential(payload.credential)
    user = db.query(User).filter(User.google_id == claims["google_id"]).first()
    is_new_user = False

    if user is None:
        user = (
            db.query(User)
            .filter(func.lower(User.email) == claims["email"])
            .first()
        )
        if user is not None:
            if user.google_id and user.google_id != claims["google_id"]:
                raise HTTPException(
                    status_code=409,
                    detail="This account is already linked to a different Google account.",
                )
            user.google_id = claims["google_id"]
            user.google_email_verified = True
            user.google_picture_url = claims["picture_url"]
        else:
            user = User(
                fullname=claims["fullname"],
                username=f"g{hashlib.sha256(claims['google_id'].encode()).hexdigest()[:29]}",
                email=claims["email"],
                phone=None,
                password=hash_password(secrets.token_urlsafe(48)),
                role=Role.member,
                isVerified=False,
                isActive=True,
                google_id=claims["google_id"],
                google_picture_url=claims["picture_url"],
                google_email_verified=True,
                sangha_id=None,
            )
            db.add(user)
            is_new_user = True

    if not is_new_user:
        user.google_email_verified = True
        if claims["picture_url"]:
            user.google_picture_url = claims["picture_url"]

    try:
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        user = db.query(User).filter(User.google_id == claims["google_id"]).first()
        if user is None:
            raise HTTPException(
                status_code=409,
                detail="An account with this email or Google account already exists.",
            ) from exc
        is_new_user = False
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to sign in with Google.") from exc

    role = getattr(user.role, "value", user.role)
    token = create_access_token({
        "sub": str(user.id),
        "email": user.email,
        "role": role,
    })
    bank = db.query(BankDetails).filter(BankDetails.user_id == user.id).first()
    onboarding_required = role == "member" and (
        not _is_profile_complete(user) or not _is_banking_added(bank)
    )

    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "fullname": user.fullname,
            "email": user.email,
            "role": role,
            "google_picture_url": user.google_picture_url,
            "onboarding_required": onboarding_required,
        },
    }

@app.post("/sanghas")
def create_sangha(
    sangha: NewSanghas,
    db=Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role == "admin":
        admin_id = current_user.id            # self-assign, ignore payload
    elif current_user.role == "superadmin":
        admin_id = sangha.admin_id             # superadmin may leave unassigned or assign anyone
    else:
        raise HTTPException(status_code=403, detail="Only admin and superadmin can create a sangha.")

    new_sangha = Sanghas(
        name=sangha.name,
        address=sangha.address,
        city=sangha.city,
        state=sangha.state,
        isActive=True,
        membersCount=0,
        created_by=current_user.id,
        admin_id=admin_id,
        subadmin_id=None
    )
    db.add(new_sangha)
    db.flush()
    db.commit()
    db.refresh(new_sangha)

    new_sangha.code = f"RS{new_sangha.id:05d}"
    db.commit()
    db.refresh(new_sangha)

    return new_sangha

@app.get("/sanghas")
def list_sanghas(db=Depends(get_db), current_user_id=Depends(get_current_user)):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    admin = aliased(User)
    subadmin = aliased(User)

    query = (
        db.query(
            Sanghas,
            admin.fullname.label("admin_name"),
            subadmin.fullname.label("subadmin_name"),
        )
        .outerjoin(admin, Sanghas.admin_id == admin.id)
        .outerjoin(subadmin, Sanghas.subadmin_id == subadmin.id)
    )

    if current_user.role == "admin":
        query = query.filter(Sanghas.admin_id == current_user.id)
    # superadmin: no filter, sees all

    rows = query.all()

    return [
        {
            "id": s.id,
            "name": s.name,
            "code": s.code,
            "admin_id": s.admin_id,
            "admin_name": admin_name,
            "subadmin_id": s.subadmin_id,
            "subadmin_name": subadmin_name,
            "membersCount": s.membersCount,
        }
        for s, admin_name, subadmin_name in rows
    ]


# ---------------------------------------------------------------------
# GET /admin/sanghas/{sangha_id}/details
# Complete information about one Sangha for the "Info" popup in Manage Sanghas.
# Admin: only their own Sanghas. Superadmin: any.
# ---------------------------------------------------------------------
@app.get("/admin/sanghas/{sangha_id}/details")
def get_sangha_details(
    sangha_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    from sqlalchemy.orm import load_only

    _require_sangha_manager(db, current_user_id, sangha_id)

    sangha = db.query(Sanghas).filter(Sanghas.id == sangha_id).first()
    if not sangha:
        raise HTTPException(status_code=404, detail="Sangha not found.")

    def name_of(user_id):
        if not user_id:
            return None
        return db.query(User.fullname).filter(User.id == user_id).scalar()

    def utc_iso(dt):
        # Stored as naive UTC; the trailing Z lets the browser convert to local time.
        return dt.isoformat() + "Z" if dt else None

    # ---- savings account (balance only; no account number) ----
    account = _account_for(db, sangha_id)
    bank = None
    if account:
        bank = {
            "bankName": decrypt_value(account.bank_name_enc),
            "accountType": decrypt_value(account.account_type_enc),
            "status": account.status,
            "balance": float(_balance(account)),
        }

    # ---- members (skip the heavy image columns; photos load separately) ----
    members = (
        db.query(User)
        .options(load_only(
            User.id, User.fullname, User.phone, User.address,
            User.role, User.sangha_joined_at,
        ))
        .filter(User.sangha_id == sangha_id)
        .order_by(User.fullname.asc())
        .all()
    )
    member_ids = [m.id for m in members]

    with_photo = set()
    if member_ids:
        with_photo = {
            row[0] for row in db.query(User.id)
            .filter(User.id.in_(member_ids), User.profile_photo_image.isnot(None)).all()
        }

    members_out = []
    for m in members:
        role = getattr(m.role, "value", m.role)
        members_out.append({
            "id": m.id,
            "name": m.fullname,
            "phone": m.phone,
            "address": m.address,
            "isSubadmin": role == "subadmin" or m.id == sangha.subadmin_id,
            "joinedAt": utc_iso(m.sangha_joined_at),
            "hasPhoto": m.id in with_photo,
        })

    return {
        "sangha": {
            "id": sangha.id,
            "name": sangha.name,
            "code": sangha.code,
            "address": sangha.address,
            "city": sangha.city,
            "state": sangha.state,
            "isActive": bool(sangha.isActive),
            "createdAt": utc_iso(sangha.created_at),
            "adminName": name_of(sangha.admin_id),
            "subadminName": name_of(sangha.subadmin_id),
            "membersCount": len(members),
            "capacity": MAX_MEMBERS_PER_SANGHA,
        },
        "bank": bank,
        "members": members_out,
    }


# ---------------------------------------------------------------------
# GET /admin/sanghas/{sangha_id}/members/{member_id}/photo
# Profile photo of a member of a Sangha the caller manages.
# ---------------------------------------------------------------------
@app.get("/admin/sanghas/{sangha_id}/members/{member_id}/photo")
def get_sangha_member_photo(
    sangha_id: int,
    member_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_sangha_manager(db, current_user_id, sangha_id)
    member = db.query(User).filter(User.id == member_id, User.sangha_id == sangha_id).first()
    if not member or not member.profile_photo_image:
        raise HTTPException(status_code=404, detail="No profile photo on file.")
    return Response(
        content=member.profile_photo_image,
        media_type=member.profile_photo_content_type or "image/jpeg",
    )


@app.get("/member/my-sangha")
def get_my_sangha(
    db=Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = db.query(User).filter(
        User.id == int(current_user_id)
    ).first()

    if not current_user:
        raise HTTPException(
            status_code=401,
            detail="User not found."
        )

    if current_user.role != "member":
        raise HTTPException(
            status_code=403,
            detail="Only members can access this endpoint."
        )

    if current_user.sangha_id is None:
        return []

    admin = aliased(User)

    result = (
        db.query(
            Sanghas,
            admin.fullname.label("admin_name")
        )
        .outerjoin(admin, Sanghas.admin_id == admin.id)
        .filter(Sanghas.id == current_user.sangha_id)
        .first()
    )

    if not result:
        return []

    sangha, admin_name = result

    return [{
        "id": sangha.id,
        "code": sangha.code,
        "name": sangha.name,
        "address": sangha.address,
        "city": sangha.city,
        "state": sangha.state,
        "admin_name": admin_name,
        "membersCount": db.query(User).filter(
            User.sangha_id == sangha.id, User.role == "member"
        ).count(),
        "maxMembers": MAX_MEMBERS_PER_SANGHA,
    }]

@app.get("/member/my-sangha/members")
def get_my_sangha_members(
    db=Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = db.query(User).filter(
        User.id == int(current_user_id)
    ).first()

    if not current_user:
        raise HTTPException(
            status_code=401,
            detail="User not found."
        )

    if current_user.role != "member":
        raise HTTPException(
            status_code=403,
            detail="Only members can access this endpoint."
        )

    if current_user.sangha_id is None:
        return []

    members = (
        db.query(User)
        .filter(
            User.sangha_id == current_user.sangha_id,
            User.role == "member"
        )
        .order_by(User.fullname.asc())
        .all()
    )

    return [
        {
            "id": member.id,
            "name": member.fullname,
            "address": member.address,
            "is_current_user": member.id == current_user.id
        }
        for member in members
    ]


@app.post("/sanghas/{sangha_id}/members")
def add_member(
    sangha_id: int,
    payload: dict,  # {"member_id": int}
    db=Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_sangha_manager(db, current_user_id, sangha_id)   # FIX: permission check
    member_id = payload.get("member_id")

    # Lock the sangha row so two simultaneous adds can't both slip past the limit
    sangha = (
        db.query(Sanghas)
        .filter(Sanghas.id == sangha_id)
        .with_for_update()
        .first()
    )
    if not sangha:
        raise HTTPException(404, "Sangha not found")

    member = db.query(User).filter(User.id == member_id).first()
    if not member:
        raise HTTPException(404, "User not found")

    if member.sangha_id is not None:
        raise HTTPException(
            400,
            "User already belongs to a sangha"
            if member.sangha_id != sangha_id
            else "User is already a member of this sangha"
        )

    # Count real rows rather than trusting membersCount, which can drift
    current_count = db.query(User).filter(User.sangha_id == sangha_id).count()
    if current_count >= MAX_MEMBERS_PER_SANGHA:
        raise HTTPException(
            400,
            f"This Sangha is full ({MAX_MEMBERS_PER_SANGHA} members maximum).",
        )

    member.sangha_id = sangha_id
    member.sangha_joined_at = datetime.utcnow()
    sangha.membersCount = current_count + 1
    db.commit()

    return {"detail": "Member added", "membersCount": sangha.membersCount}

@app.get("/users/search")
def search_members(
    q: str = "",
    role: str = "member",
    db=Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    current_user = (
        db.query(User)
        .filter(User.id == int(current_user_id))
        .first()
    )

    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role not in ("admin", "superadmin"):
        raise HTTPException(
            status_code=403,
            detail="Only admin and superadmin can search users."
        )

    roles = [r.strip() for r in role.split(",") if r.strip()]

    query = db.query(User).filter(User.role.in_(roles))

    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                User.fullname.ilike(like),
                User.email.ilike(like),
                User.phone.ilike(like),
            )
        )

    results = query.limit(20).all()

    sangha_ids = {u.sangha_id for u in results if u.sangha_id is not None}
    sangha_names = {}
    if sangha_ids:
        sangha_names = {
            s.id: s.name
            for s in db.query(Sanghas).filter(Sanghas.id.in_(sangha_ids)).all()
        }

    return [
        {
            "id": u.id,
            "name": u.fullname,
            "email": u.email,
            "phone": u.phone,
            "isActive": u.isActive,
            "role": u.role,
            "sanghaId": u.sangha_id,
            "sanghaName": sangha_names.get(u.sangha_id) if u.sangha_id else None,
        }
        for u in results
    ]

@app.get("/admins")
def list_admins(db=Depends(get_db), current_user_id=Depends(get_current_user)):
    rows = (
        db.query(
            User.id,
            User.fullname,
            User.email,
            User.isActive,
            User.admin_since,
            func.count(Sanghas.id).label("sangha_count"),
        )
        .outerjoin(Sanghas, Sanghas.admin_id == User.id)
        .filter(User.role == "admin")
        .group_by(User.id)
        .all()
    )

    return [
        {
            "id": r.id,
            "name": r.fullname,
            "email": r.email,
            "adminSince": r.admin_since,
            "sanghaCount": r.sangha_count,
            "status": "active" if r.isActive else "inactive",
        }
        for r in rows
    ]


@app.post("/admins")
def add_admin(
    payload: AddAdminRequest,
    db=Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    current_user = (
        db.query(User)
        .filter(User.id == int(current_user_id))
        .first()
    )

    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role != "superadmin":
        raise HTTPException(
            status_code=403,
            detail="Only superadmin can assign admins."
        )

    # Find selected member/admin
    member = db.query(User).filter(
        User.id == payload.member_id
    ).first()

    if not member:
        raise HTTPException(status_code=404, detail="User not found")

    # User must be a member OR an existing admin (to allow multi-sangha admins)
    if member.role not in ("member", "admin"):
        raise HTTPException(
            status_code=400,
            detail="User is not eligible for promotion"
        )

    # Find selected Sangha
    sangha = db.query(Sanghas).filter(
        Sanghas.id == payload.sangha_id
    ).first()

    if not sangha:
        raise HTTPException(status_code=404, detail="Sangha not found")

    if sangha.admin_id is not None:
        raise HTTPException(
            status_code=400,
            detail="This Sangha already has an admin"
        )

    # --------------------------------
    # UPDATE USERS TABLE
    # --------------------------------

    if member.role != "admin":
        member.admin_since = datetime.now(timezone.utc)
    member.role = "admin"
    # No member.sangha_id assignment — an admin's sanghas are derived from
    # Sanghas.admin_id (one-to-many), not stored on the User row.

    # --------------------------------
    # UPDATE SANGHAS TABLE
    # --------------------------------

    sangha.admin_id = member.id

    db.commit()
    db.refresh(member)
    db.refresh(sangha)

    return {
        "id": member.id,
        "name": member.fullname,
        "email": member.email,
        "role": member.role,
        "status": "active" if member.isActive else "inactive",

        "sanghaId": sangha.id,
        "sanghaName": sangha.name,
        "sanghaAdminId": sangha.admin_id,
    }

@app.delete("/admins/{admin_id}")
def remove_admin(
    admin_id: int,
    db=Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    admin = db.query(User).filter(User.id == admin_id, User.role == "admin").first()
    if not admin:
        raise HTTPException(404, "Admin not found")

    # Unassign this admin from every sangha they currently manage
    unassigned_count = (
        db.query(Sanghas)
        .filter(Sanghas.admin_id == admin_id)
        .update({Sanghas.admin_id: None})
    )

    admin.role = "member"
    admin.admin_since = None
    db.commit()

    return {
        "detail": "Admin removed",
        "sanghas_unassigned": unassigned_count,
    }

@app.delete("/sanghas/{sangha_id}/members/{member_id}")
def remove_member(
    sangha_id: int,
    member_id: int,
    db=Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_sangha_manager(db, current_user_id, sangha_id)   # FIX: permission check
    sangha = db.query(Sanghas).filter(Sanghas.id == sangha_id).first()
    if not sangha:
        raise HTTPException(404, "Sangha not found")

    member = db.query(User).filter(User.id == member_id).first()
    if not member:
        raise HTTPException(404, "User not found")

    if member.sangha_id != sangha_id:
        raise HTTPException(400, "User is not a member of this sangha")

    member.sangha_id = None
    member.sangha_joined_at = None
    if sangha.membersCount > 0:
        sangha.membersCount -= 1
    db.commit()

    return {"detail": "Member removed", "membersCount": sangha.membersCount}

@app.get("/admins/{admin_id}/sanghas")
def get_admin_sanghas(
    admin_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()

    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role != "superadmin":
        raise HTTPException(status_code=403, detail="Only superadmin can view an admin's sanghas.")

    admin = db.query(User).filter(User.id == admin_id, User.role == "admin").first()
    if not admin:
        raise HTTPException(status_code=404, detail="Admin not found")

    sanghas = db.query(Sanghas).filter(Sanghas.admin_id == admin_id).all()

    return [{"id": s.id, "name": s.name} for s in sanghas]


@app.delete("/admins/{admin_id}/sanghas")
def remove_admin_from_sanghas(
    admin_id: int,
    payload: RemoveSanghasPayload,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()

    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role != "superadmin":
        raise HTTPException(status_code=403, detail="Only superadmin can remove an admin from sanghas.")

    admin = db.query(User).filter(User.id == admin_id, User.role == "admin").first()
    if not admin:
        raise HTTPException(status_code=404, detail="Admin not found")

    sanghas_to_update = db.query(Sanghas).filter(
        Sanghas.id.in_(payload.sangha_ids),
        Sanghas.admin_id == admin_id
    ).all()

    for sangha in sanghas_to_update:
        sangha.admin_id = None

    db.flush()  # make the unassignments visible to the count query below

    remaining_count = db.query(Sanghas).filter(Sanghas.admin_id == admin_id).count()

    demoted = False
    if remaining_count == 0:
        admin.role = "member"
        demoted = True

    db.commit()

    return {
        "detail": "Admin unassigned from selected sanghas",
        "sanghas_unassigned": len(sanghas_to_update),
        "demoted_to_member": demoted
    }

@app.get("/sanghas/{sangha_id}/members")
def list_sangha_members(
    sangha_id: int,
    q: str = "",
    db=Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    sangha = db.query(Sanghas).filter(Sanghas.id == sangha_id).first()
    if not sangha:
        raise HTTPException(404, "Sangha not found")

    query = db.query(User).filter(
        User.sangha_id == sangha_id,
        User.role == "member",
    )

    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                User.fullname.ilike(like),
                User.email.ilike(like),
                User.phone.ilike(like),
            )
        )

    members = query.all()

    return [
        {"id": m.id, "name": m.fullname, "email": m.email, "phone": m.phone}
        for m in members
    ]

@app.get("/admin/members")
def get_members_for_admin(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    # Get actual logged-in user
    current_user = (
        db.query(User)
        .filter(User.id == int(current_user_id))
        .first()
    )

    if not current_user:
        raise HTTPException(
            status_code=401,
            detail="User not found."
        )

    if current_user.role not in ("admin", "superadmin"):
        raise HTTPException(
            status_code=403,
            detail="Only admin and superadmin can access this."
        )

    members = (
        db.query(User)
        .filter(User.role == "member")
        .all()
    )

    return [
        {
            "id": member.id,
            "name": member.fullname,
            "email": member.email,
            "phone": member.phone,
            "address": member.address,
        }
        for member in members
    ]

@app.get("/sanghas/unassigned")
def get_unassigned_sanghas(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = (
        db.query(User)
        .filter(User.id == int(current_user_id))
        .first()
    )

    if not current_user:
        raise HTTPException(
            status_code=401,
            detail="User not found."
        )

    if current_user.role not in ("admin", "superadmin"):
        raise HTTPException(
            status_code=403,
            detail="Only admin and superadmin can access this."
        )

    sanghas = (
        db.query(Sanghas)
        .filter(Sanghas.admin_id.is_(None))
        .all()
    )

    return [
        {
            "id": sangha.id,
            "name": sangha.name
        }
        for sangha in sanghas
    ]

@app.get("/sanghas/managed")
def get_managed_sanghas(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role not in ("admin", "superadmin"):
        raise HTTPException(status_code=403, detail="Only admin and superadmin can access this.")

    query = db.query(Sanghas).filter(Sanghas.subadmin_id.is_(None))

    if current_user.role == "admin":
        query = query.filter(Sanghas.admin_id == current_user.id)
    # superadmin: sees all sanghas without a subadmin yet

    sanghas = query.all()

    return [{"id": s.id, "name": s.name} for s in sanghas]

@app.post("/admin-requests")
def create_admin_request(
    data: AdminRequestCreate,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = (
        db.query(User)
        .filter(User.id == int(current_user_id))
        .first()
    )

    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role not in ("admin", "superadmin"):
        raise HTTPException(
            status_code=403,
            detail="Only admin and superadmin can create an admin request."
        )

    sangha = (
        db.query(Sanghas)
        .filter(Sanghas.id == data.sangha_id)
        .first()
    )

    if not sangha:
        raise HTTPException(status_code=404, detail="Sangha not found.")

    if sangha.admin_id is None:
        raise HTTPException(
            status_code=400,
            detail="This Sangha has no admin assigned yet."
        )

    if current_user.role == "admin" and sangha.admin_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only propose a subadmin for a Sangha you manage."
        )

    if sangha.subadmin_id is not None:
        raise HTTPException(
            status_code=400,
            detail="This Sangha already has a subadmin."
        )

    member = (
        db.query(User)
        .filter(User.id == data.requester_id)
        .first()
    )

    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")

    if member.role != "member":
        raise HTTPException(
            status_code=400,
            detail="Only members can be proposed as Admin."
        )

    if not data.message or not data.message.strip():
        raise HTTPException(status_code=400, detail="Reason is required.")

    existing_request = (
        db.query(SubAdminRequest)
        .filter(
            SubAdminRequest.sangha_id == data.sangha_id,
            SubAdminRequest.requester_id == data.requester_id,
            SubAdminRequest.status == RequestStatus.pending
        )
        .first()
    )

    if existing_request:
        raise HTTPException(status_code=400, detail="A pending request already exists.")

    new_request = SubAdminRequest(
    sangha_id=sangha.id,
    admin_id=current_user.id,
    requester_id=member.id,
    subadmin_name=member.fullname,
    subadmin_email=member.email,
    subadmin_phone=member.phone or "",
    address=member.address or "",
    aadhar_number=mask_last4(decrypt_value(member.id_proof_number_enc)) if member.id_proof_number_enc else "",   # FIX: masked, never plaintext
    message=data.message.strip(),
    experience=None,
    qualifications=None,
    availability=None,
    additional_info=None,
    status=RequestStatus.pending,
    rejection_reason=None,
    reviewed_at=None
    )

    db.add(new_request)
    db.commit()
    db.refresh(new_request)

    return {
        "message": "Admin request created successfully.",
        "request": {
            "id": new_request.id,
            "sangha_name": sangha.name,
            "candidate_name": member.fullname,
            "candidate_email": member.email,
            "candidate_phone": member.phone,
            "message": new_request.message,
            "status": new_request.status.value
        }
    }

@app.get("/admin-requests")
def get_admin_requests(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")
    if current_user.role not in ("admin", "superadmin"):
        raise HTTPException(status_code=403, detail="Only admin and superadmin can view admin requests.")

    query = db.query(SubAdminRequest).order_by(SubAdminRequest.submitted_at.desc())

    if current_user.role == "admin":
        query = query.filter(SubAdminRequest.admin_id == current_user.id)
    # superadmin: sees all requests

    requests = query.all()

    result = []
    for request in requests:
        sangha = db.query(Sanghas).filter(Sanghas.id == request.sangha_id).first()
        requesting_admin = db.query(User).filter(User.id == request.admin_id).first()

        result.append({
            "id": request.id,
            "sangha_id": request.sangha_id,
            "sangha_name": sangha.name if sangha else "-",
            "candidate_name": request.subadmin_name,
            "candidate_email": request.subadmin_email,
            "candidate_phone": request.subadmin_phone,
            "requested_by": requesting_admin.fullname if requesting_admin else "-",
            "message": request.message,
            "status": request.status.value if hasattr(request.status, "value") else request.status,
            "rejection_reason": request.rejection_reason
        })

    return result

@app.patch("/admin-requests/{request_id}/approve")
def approve_admin_request(
    request_id: int,
    db=Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    current_user = (
        db.query(User)
        .filter(User.id == int(current_user_id))
        .first()
    )

    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role != "superadmin":
        raise HTTPException(
            status_code=403,
            detail="Only superadmin can approve admin requests."
        )

    request_row = (
        db.query(SubAdminRequest)
        .filter(SubAdminRequest.id == request_id)
        .first()
    )

    if not request_row:
        raise HTTPException(status_code=404, detail="Request not found.")

    if request_row.status != RequestStatus.pending:
        raise HTTPException(status_code=400, detail="Request has already been reviewed.")

    sangha = (
        db.query(Sanghas)
        .filter(Sanghas.id == request_row.sangha_id)
        .first()
    )
    if not sangha:
        raise HTTPException(status_code=404, detail="Sangha no longer exists.")

    member = (
        db.query(User)
        .filter(User.id == request_row.requester_id)
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Candidate member no longer exists.")

    if member.role != "member":
        raise HTTPException(status_code=400, detail="Candidate is no longer eligible for promotion.")

    outgoing_admin_id = sangha.admin_id

    # Promote the proposed member to admin, replacing the current one on this sangha
    member.admin_since = datetime.now(timezone.utc)
    member.role = "admin"
    sangha.admin_id = member.id

    # If the outgoing admin no longer manages any sangha, demote them back to member
    if outgoing_admin_id is not None and outgoing_admin_id != member.id:
        outgoing_admin = db.query(User).filter(User.id == outgoing_admin_id).first()
        if outgoing_admin:
            db.flush()  # make sangha.admin_id change visible to the count below
            remaining = db.query(Sanghas).filter(Sanghas.admin_id == outgoing_admin_id).count()
            if remaining == 0:
                outgoing_admin.role = "member"
                outgoing_admin.admin_since = None

    request_row.status = RequestStatus.approved
    request_row.reviewed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(request_row)

    return {
        "id": request_row.id,
        "status": request_row.status.value,
        "detail": "Request approved. Member promoted to admin of this Sangha."
    }

@app.patch("/admin-requests/{request_id}/reject")
def reject_admin_request(
    request_id: int,
    payload: dict,  # {"reason": str} — optional
    db=Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    current_user = (
        db.query(User)
        .filter(User.id == int(current_user_id))
        .first()
    )

    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role != "superadmin":
        raise HTTPException(
            status_code=403,
            detail="Only superadmin can reject admin requests."
        )

    request_row = (
        db.query(SubAdminRequest)
        .filter(SubAdminRequest.id == request_id)
        .first()
    )

    if not request_row:
        raise HTTPException(status_code=404, detail="Request not found.")

    if request_row.status != RequestStatus.pending:
        raise HTTPException(status_code=400, detail="Request has already been reviewed.")

    request_row.status = RequestStatus.rejected
    request_row.rejection_reason = (payload or {}).get("reason")
    request_row.reviewed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(request_row)

    return {
        "id": request_row.id,
        "status": request_row.status.value,
        "rejection_reason": request_row.rejection_reason,
        "detail": "Request rejected."
    }

@app.get("/admin-requests/pending-count")
def get_pending_admin_requests_count(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user)
):
    current_user = (
        db.query(User)
        .filter(User.id == int(current_user_id))
        .first()
    )

    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role not in ("admin", "superadmin"):
        raise HTTPException(
            status_code=403,
            detail="Only admin and superadmin can view admin requests."
        )

    query = db.query(SubAdminRequest).filter(
        SubAdminRequest.status == RequestStatus.pending
    )

    if current_user.role == "admin":
        query = query.filter(SubAdminRequest.admin_id == current_user.id)
    # superadmin: no admin_id filter, sees global pending count

    count = query.count()

    return {"pending_count": count}

@app.patch("/sanghas/{sangha_id}")
def update_sangha(
    sangha_id: int,
    payload: SanghaUpdate,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_sangha_manager(db, current_user_id, sangha_id)   # FIX: permission check
    sangha = db.query(Sanghas).filter(Sanghas.id == sangha_id).first()
    if not sangha:
        raise HTTPException(404, "Sangha not found")

    # Only touch fields that were actually sent and non-empty —
    # this is the safety net; the frontend also only sends changed fields.
    update_data = payload.dict(exclude_unset=True)
    for field, value in update_data.items():
        if value is not None and value.strip() != "":
            setattr(sangha, field, value.strip())

    try:
        db.commit()
    except IntegrityError:           # FIX: duplicate sangha name -> 409 instead of 500
        db.rollback()
        raise HTTPException(409, "A Sangha with this name already exists.")
    db.refresh(sangha)

    return {
        "id": sangha.id,
        "name": sangha.name,
        "code": sangha.code,
        "address": sangha.address,
        "city": sangha.city,
        "state": sangha.state,
    }

@app.delete("/sanghas/{sangha_id}")
def delete_sangha(
    sangha_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role not in ("admin", "superadmin"):
        raise HTTPException(status_code=403, detail="Not allowed.")

    sangha = db.query(Sanghas).filter(Sanghas.id == sangha_id).first()
    if not sangha:
        raise HTTPException(404, "Sangha not found")

    # An admin can only delete a sangha they manage
    if current_user.role == "admin" and sangha.admin_id != current_user.id:
        raise HTTPException(403, "You can only delete a Sangha you manage.")

    transaction_count = (
        db.query(SanghaTransaction)
        .filter(SanghaTransaction.sangha_id == sangha_id)
        .count()
    )
    if transaction_count:
        raise HTTPException(
            status_code=409,
            detail=(
                "This Sangha has saved financial transactions and cannot be deleted. "
                "Its transaction history must be retained."
            ),
        )

    admin_id = sangha.admin_id
    subadmin_id = sangha.subadmin_id

    # 1. Detach all members (they become unassigned, not deleted)
    db.query(User).filter(User.sangha_id == sangha_id).update(
        {User.sangha_id: None, User.sangha_joined_at: None}
    )

    # 2. Delete any requests tied to this sangha (they reference it by FK)
    db.query(SubAdminRequest).filter(SubAdminRequest.sangha_id == sangha_id).delete()

    # 3. Delete the sangha itself
    db.delete(sangha)
    db.flush()

    # 4. Demote the admin / subadmin if this was their only sangha
    demoted = []

    if admin_id:
        remaining = db.query(Sanghas).filter(Sanghas.admin_id == admin_id).count()
        if remaining == 0:
            admin_user = db.query(User).filter(User.id == admin_id).first()
            if admin_user and admin_user.role == "admin":
                admin_user.role = "member"
                demoted.append(admin_id)

    if subadmin_id:
        remaining = db.query(Sanghas).filter(Sanghas.subadmin_id == subadmin_id).count()
        if remaining == 0:
            sub_user = db.query(User).filter(User.id == subadmin_id).first()
            if sub_user and sub_user.role == "subadmin":
                sub_user.role = "member"
                demoted.append(subadmin_id)

    db.commit()

    return {"detail": "Sangha deleted", "demoted_user_ids": demoted}


@app.post("/me/photo")
async def upload_profile_photo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")

    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(400, "Only JPEG, PNG, or WEBP images are allowed.")

    user.profile_photo_image = await _read_image_limited(file)   # FIX: size + real-bytes check
    user.profile_photo_content_type = file.content_type
    db.commit()

    return {"detail": "Profile photo uploaded."}



@app.get("/me/profile-wizard")
def get_profile_wizard(db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")

    bank = db.query(BankDetails).filter(BankDetails.user_id == user.id).first()

    return {
        "profile": {
            "fullname": user.fullname,
            "is_verified": bool(user.isVerified),
            "date_of_birth": user.date_of_birth,
            "email": user.email,
            "phone": user.phone,
            "google_picture_url": user.google_picture_url,
            "address": user.address,
            "id_proof_type": user.id_proof_type,
            "id_proof_number_masked": mask_last4(decrypt_value(user.id_proof_number_enc)) if user.id_proof_number_enc else None,
            "has_profile_photo": bool(user.profile_photo_image),
            "has_pan_image": bool(user.pan_image_enc),
            "has_id_proof_image": bool(user.id_proof_image_enc),
        },
        "banking": {
            "pan_number_masked": mask_last4(decrypt_value(user.pan_number_enc)) if user.pan_number_enc else None,
            "account_number_masked": mask_last4(decrypt_value(bank.account_number_enc)) if bank and bank.account_number_enc else None,
            "account_holder_name": bank.account_holder_name if bank else None,
            "bank_name": bank.bank_name if bank else None,
            "account_type": bank.account_type if bank else None,
            "ifsc_code": bank.ifsc_code if bank else None,
            "branch_name": bank.branch_name if bank else None,
        },
    }


def _serialize_notification_preferences(preferences: UserNotificationPreferences) -> dict:
    return {
        "in_app_notifications": preferences.in_app_notifications,
        "email_notifications": preferences.email_notifications,
        "account_verification_updates": preferences.account_verification_updates,
        "important_announcements": preferences.important_announcements,
    }


@app.patch("/me/settings/profile")
def update_settings_profile(
    payload: SettingsProfileUpdate,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = _load_user(db, current_user_id)
    user.fullname = payload.fullname
    try:
        db.commit()
        db.refresh(user)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to update your profile.") from exc
    return {"fullname": user.fullname}


@app.post("/me/settings/change-password")
def change_account_password(
    payload: AuthenticatedPasswordChangeRequest,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = _load_user(db, current_user_id)
    if not verify_password(payload.current_password, user.password):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if verify_password(payload.new_password, user.password):
        raise HTTPException(status_code=400, detail="New password must be different from the current password.")

    user.password = hash_password(payload.new_password)
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to change your password.") from exc
    return {"detail": "Password changed successfully."}


@app.post("/me/settings/reset-password")
def reset_account_password(
    payload: PasswordResetRequest,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = _load_user(db, current_user_id)
    if verify_password(payload.new_password, user.password):
        raise HTTPException(status_code=400, detail="New password must be different from the current password.")
    user.password = hash_password(payload.new_password)
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to reset your password.") from exc
    return {"detail": "Your password has been changed successfully."}


@app.get("/me/settings/notification-preferences")
def get_notification_preferences(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = _load_user(db, current_user_id)
    preferences = (
        db.query(UserNotificationPreferences)
        .filter(UserNotificationPreferences.user_id == user.id)
        .first()
    )
    if not preferences:
        preferences = UserNotificationPreferences(user_id=user.id)
        db.add(preferences)
        try:
            db.commit()
            db.refresh(preferences)
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(status_code=500, detail="Unable to load notification preferences.") from exc
    return _serialize_notification_preferences(preferences)


@app.put("/me/settings/notification-preferences")
def update_notification_preferences(
    payload: NotificationPreferencesUpdate,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    if payload.email_notifications:
        raise HTTPException(
            status_code=409,
            detail="Email notifications are unavailable because email delivery is not configured.",
        )

    user = _load_user(db, current_user_id)
    preferences = (
        db.query(UserNotificationPreferences)
        .filter(UserNotificationPreferences.user_id == user.id)
        .first()
    )
    if not preferences:
        preferences = UserNotificationPreferences(user_id=user.id)
        db.add(preferences)

    for field in NotificationPreferencesUpdate.model_fields:
        setattr(preferences, field, getattr(payload, field))

    try:
        db.commit()
        db.refresh(preferences)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to save notification preferences.") from exc
    return _serialize_notification_preferences(preferences)


@app.get("/me/settings/sanghas")
def get_settings_sanghas(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = _load_user(db, current_user_id)
    query = db.query(Sanghas)
    if user.role == "member":
        if not user.sangha_id:
            return []
        query = query.filter(Sanghas.id == user.sangha_id)
    elif user.role == "admin":
        query = query.filter(Sanghas.admin_id == user.id)
    elif user.role == "subadmin":
        query = query.filter(Sanghas.subadmin_id == user.id)
    elif user.role != "superadmin":
        return []

    return [
        {
            "id": sangha.id,
            "name": sangha.name,
            "code": sangha.code,
            "address": sangha.address,
            "city": sangha.city,
            "state": sangha.state,
            "membersCount": sangha.membersCount,
            "canEdit": user.role in ("admin", "superadmin"),
        }
        for sangha in query.order_by(Sanghas.name.asc()).all()
    ]


@app.patch("/me/complete-profile")   # was @app.post(...)
async def complete_profile(
    fullname: str | None = Form(None),
    date_of_birth: str | None = Form(None),
    phone: str | None = Form(None),
    address: str | None = Form(None),
    id_proof_number: str | None = Form(None),
    id_proof_type: str | None = Form(None),
    id_proof_image: UploadFile | None = File(None),
    pan_number: str | None = Form(None),
    pan_image: UploadFile | None = File(None),
    account_number: str | None = Form(None),
    account_holder_name: str | None = Form(None),
    bank_name: str | None = Form(None),
    account_type: str | None = Form(None),
    ifsc_code: str | None = Form(None),
    branch_name: str | None = Form(None),
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    # ...body unchanged from what I gave you before...
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")

    if user.isVerified:
        raise HTTPException(status_code=403, detail="Verified account details cannot be edited.")

    if fullname:
        user.fullname = fullname.strip()
    if date_of_birth:
        user.date_of_birth = date_of_birth
    if phone:
        phone = phone.strip()
        if db.query(User.id).filter(User.phone == phone, User.id != user.id).first():
            raise HTTPException(422, detail="This phone number is already registered to another account.")
        user.phone = phone
    if address:
        user.address = address.strip()

    if id_proof_type:
        if id_proof_type not in ("aadhaar", "passport"):
            raise HTTPException(422, detail="id_proof_type must be 'aadhaar' or 'passport'.")
        user.id_proof_type = id_proof_type

    if id_proof_number:
        cleaned = id_proof_number.strip().upper()
        h = hash_value(cleaned)
        clash = db.query(User).filter(User.id_proof_number_hash == h, User.id != user.id).first()
        if clash:
            raise HTTPException(422, detail="This ID proof number is already registered to another account.")
        user.id_proof_number_enc = encrypt_value(cleaned)
        user.id_proof_number_hash = h

    if id_proof_image is not None:
        if id_proof_image.content_type not in ALLOWED_IMAGE_TYPES:
            raise HTTPException(422, detail="ID proof image must be JPEG, PNG, or WEBP.")
        raw = await _read_image_limited(id_proof_image)
        user.id_proof_image_enc = encrypt_bytes(raw)
        user.id_proof_image_content_type = id_proof_image.content_type

    if pan_number:
        pan = pan_number.strip().upper()
        if not re.match(r"^[A-Z]{5}[0-9]{4}[A-Z]$", pan):
            raise HTTPException(422, detail="Invalid PAN format.")
        h = hash_value(pan)
        clash = db.query(User).filter(User.pan_number_hash == h, User.id != user.id).first()
        if clash:
            raise HTTPException(422, detail="This PAN is already registered to another account.")
        user.pan_number_enc = encrypt_value(pan)
        user.pan_number_hash = h

    if pan_image is not None:
        if pan_image.content_type not in ALLOWED_IMAGE_TYPES:
            raise HTTPException(422, detail="PAN image must be JPEG, PNG, or WEBP.")
        raw = await _read_image_limited(pan_image)
        user.pan_image_enc = encrypt_bytes(raw)
        user.pan_image_content_type = pan_image.content_type

    if any([account_number, account_holder_name, bank_name, account_type, ifsc_code, branch_name]):
        bank = db.query(BankDetails).filter(BankDetails.user_id == user.id).first()
        if not bank:
            bank = BankDetails(user_id=user.id)
            db.add(bank)

        if account_number:
            digits = re.sub(r"\D", "", account_number.strip())
            if not (9 <= len(digits) <= 18):
                raise HTTPException(422, detail="Account number length looks invalid.")
            bank.account_number_enc = encrypt_value(digits)
        if account_holder_name:
            bank.account_holder_name = account_holder_name.strip()
        if bank_name:
            bank.bank_name = bank_name.strip()
        if account_type:
            bank.account_type = account_type
        if ifsc_code:
            ifsc = ifsc_code.strip().upper()
            if not re.match(r"^[A-Z]{4}0[A-Z0-9]{6}$", ifsc):
                raise HTTPException(422, detail="Invalid IFSC code.")
            bank.ifsc_code = ifsc
        if branch_name:
            bank.branch_name = branch_name.strip()

    db.commit()
    return {"detail": "Profile updated successfully."}



def _require_superadmin(db: Session, current_user_id):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    if user.role != "superadmin":
        raise HTTPException(status_code=403, detail="Only superadmin can manage notifications.")
    return user


def _require_member_access(db: Session, current_user_id, member_id: int):
    """Superadmin: any member. Admin: only members of the Sanghas they manage."""
    user = _require_staff(db, current_user_id)
    if user.role == "superadmin":
        return user
    manages = (
        db.query(User.id)
        .join(Sanghas, Sanghas.id == User.sangha_id)
        .filter(User.id == member_id, Sanghas.admin_id == user.id)
        .first()
    )
    if not manages:
        raise HTTPException(status_code=403, detail="You can only access members of the Sanghas you manage.")
    return user


def _resolve_recipient_ids(db: Session, rule: str, sangha_ids: list[int] | None) -> list[int]:
    query = db.query(User.id).filter(User.role == "member")

    if sangha_ids:
        query = query.filter(User.sangha_id.in_(sangha_ids))
    else:
        query = query.filter(User.sangha_id.is_not(None))

    if rule == "Members Without Completed Profile":
        query = query.filter(
            or_(
                User.date_of_birth.is_(None),
                User.address.is_(None),
                User.id_proof_number_enc.is_(None),
            )
        )

    elif rule == "Members Without Banking Details":
        incomplete_banking_users = (
            db.query(BankDetails.user_id)
            .filter(
                or_(
                    BankDetails.account_holder_name.is_(None),
                    BankDetails.bank_name.is_(None),
                    BankDetails.account_type.is_(None),
                    BankDetails.ifsc_code.is_(None),
                    BankDetails.branch_name.is_(None),
                    BankDetails.account_number_enc.is_(None),
                )
            )
        )
        query = query.filter(
            or_(
                User.pan_number_enc.is_(None),
                ~User.id.in_(db.query(BankDetails.user_id)),
                User.id.in_(incomplete_banking_users),
            )
        )

    elif rule == "Members Without Completed Profile or Banking Details":
        incomplete_banking_users = (
            db.query(BankDetails.user_id)
            .filter(
                or_(
                    BankDetails.account_holder_name.is_(None),
                    BankDetails.bank_name.is_(None),
                    BankDetails.account_type.is_(None),
                    BankDetails.ifsc_code.is_(None),
                    BankDetails.branch_name.is_(None),
                    BankDetails.account_number_enc.is_(None),
                )
            )
        )
        query = query.filter(
            or_(
                User.date_of_birth.is_(None),
                User.address.is_(None),
                User.id_proof_number_enc.is_(None),
                User.pan_number_enc.is_(None),
                ~User.id.in_(db.query(BankDetails.user_id)),
                User.id.in_(incomplete_banking_users),
            )
        )

    return [row[0] for row in query.all()]


def _serialize(db: Session, n: Notification) -> dict:
    sangha_ids = json.loads(n.sangha_ids) if n.sangha_ids else []
    if sangha_ids:
        names = [s.name for s in db.query(Sanghas).filter(Sanghas.id.in_(sangha_ids)).all()]
        sangha_label = ", ".join(names) if names else "Selected Sanghas"
    else:
        sangha_label = "All Sanghas"

    return {
        "id": n.id,
        "title": n.title,
        "type": n.type,
        "recipient": n.recipient,
        "sanghaLabel": sangha_label,
        "sanghaIds": sangha_ids,
        "status": n.status,
        "sentAt": n.sent_at.strftime("%d %b %Y, %I:%M %p") if n.sent_at else "-",
        "message": n.message,
        "path": json.loads(n.navigation_path) if n.navigation_path else [],
    }

@app.get("/me/photo")
def get_my_photo(db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user or not user.profile_photo_image:
        raise HTTPException(404, "No profile photo on file.")
    return Response(content=user.profile_photo_image, media_type=user.profile_photo_content_type or "image/jpeg")


@app.get("/superadmin/members/{member_id}/photo")
def get_member_photo(member_id: int, db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    _require_member_access(db, current_user_id, member_id)
    user = db.query(User).filter(User.id == member_id).first()
    if not user or not user.profile_photo_image:
        raise HTTPException(404, "No profile photo on file.")
    return Response(content=user.profile_photo_image, media_type=user.profile_photo_content_type or "image/jpeg")

@app.get("/me/pan-image")
def get_my_pan_image(db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user or not user.pan_image_enc:
        raise HTTPException(404, "No PAN image on file.")
    return Response(content=decrypt_bytes(user.pan_image_enc), media_type=user.pan_image_content_type or "image/jpeg")


@app.get("/me/id-proof-image")
def get_my_id_proof_image(db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user or not user.id_proof_image_enc:
        raise HTTPException(404, "No ID proof image on file.")
    return Response(content=decrypt_bytes(user.id_proof_image_enc), media_type=user.id_proof_image_content_type or "image/jpeg")


@app.get("/superadmin/members/{member_id}/pan-image")
def get_member_pan_image(member_id: int, db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    _require_member_access(db, current_user_id, member_id)
    user = db.query(User).filter(User.id == member_id).first()
    if not user or not user.pan_image_enc:
        raise HTTPException(404, "No PAN image on file.")
    return Response(content=decrypt_bytes(user.pan_image_enc), media_type=user.pan_image_content_type or "image/jpeg")


@app.get("/superadmin/members/{member_id}/id-proof-image")
def get_member_id_proof_image(member_id: int, db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    _require_member_access(db, current_user_id, member_id)
    user = db.query(User).filter(User.id == member_id).first()
    if not user or not user.id_proof_image_enc:
        raise HTTPException(404, "No ID proof image on file.")
    return Response(content=decrypt_bytes(user.id_proof_image_enc), media_type=user.id_proof_image_content_type or "image/jpeg")

@app.get("/notifications")
def list_notifications(db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    _require_superadmin(db, current_user_id)
    rows = db.query(Notification).order_by(Notification.created_at.desc()).all()
    return [_serialize(db, n) for n in rows]


@app.post("/notifications")
def create_notification(
    payload: NotificationCreate,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    admin = _require_superadmin(db, current_user_id)

    if not payload.title.strip() or not payload.message.strip():
        raise HTTPException(status_code=422, detail="Title and message are required.")

    notification_type = getattr(payload.type, "value", payload.type)
    preference_category = {
        "Account Verification": "account_verification_updates",
        "Announcement": "important_announcements",
        "Important": "important_announcements",
    }.get(notification_type)
    notification = Notification(
        title=payload.title.strip(),
        type=payload.type,
        recipient=payload.recipient,
        sangha_ids=json.dumps(payload.sangha_ids) if payload.sangha_ids else None,
        message=payload.message.strip(),
        navigation_path=json.dumps(payload.navigation_path) if (payload.include_path and payload.navigation_path) else None,
        status="Sent" if payload.send_now else "Draft",
        created_by=admin.id,
        sent_at=datetime.now(timezone.utc) if payload.send_now else None,
        preference_category=preference_category,
    )
    db.add(notification)
    db.flush()

    if payload.send_now:
        for uid in _resolve_recipient_ids(db, payload.recipient, payload.sangha_ids):
            db.add(NotificationRecipient(notification_id=notification.id, user_id=uid))

    db.commit()
    db.refresh(notification)
    return _serialize(db, notification)


# ---------- Member-facing (for when the Member Notifications page connects) ----------

@app.get("/me/notifications")
def get_my_notifications(db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    preferences = (
        db.query(UserNotificationPreferences)
        .filter(UserNotificationPreferences.user_id == int(current_user_id))
        .first()
    )
    if preferences and not preferences.in_app_notifications:
        return []

    rows = (
        db.query(NotificationRecipient, Notification)
        .join(Notification, NotificationRecipient.notification_id == Notification.id)
        .filter(NotificationRecipient.user_id == int(current_user_id))
        .order_by(Notification.sent_at.desc())
        .all()
    )
    preference_flags = {
        "account_verification_updates": preferences.account_verification_updates,
        "important_announcements": preferences.important_announcements,
    } if preferences else {}
    return [
        {
            "id": recipient.id,
            "title": notif.title,
            "message": notif.message,
            "type": notif.type,
            "path": json.loads(notif.navigation_path) if notif.navigation_path else [],
            "sentAt": notif.sent_at.strftime("%d %b %Y, %I:%M %p") if notif.sent_at else "-",
            "isRead": recipient.is_read,
        }
        for recipient, notif in rows
        if not notif.preference_category or preference_flags.get(notif.preference_category, True)
    ]


@app.patch("/me/notifications/{recipient_id}/read")
def mark_notification_read(
    recipient_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    recipient = (
        db.query(NotificationRecipient)
        .filter(NotificationRecipient.id == recipient_id, NotificationRecipient.user_id == int(current_user_id))
        .first()
    )
    if not recipient:
        raise HTTPException(status_code=404, detail="Notification not found.")
    recipient.is_read = True
    recipient.read_at = datetime.now(timezone.utc)
    db.commit()
    return {"detail": "Marked as read"}

@app.delete("/notifications/{notification_id}")
def delete_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_superadmin(db, current_user_id)

    notification = (
        db.query(Notification)
        .filter(Notification.id == notification_id)
        .first()
    )

    if not notification:
        raise HTTPException(
            status_code=404,
            detail="Notification not found."
        )

    # Delete related recipients first
    db.query(NotificationRecipient).filter(
        NotificationRecipient.notification_id == notification_id
    ).delete(synchronize_session=False)

    db.delete(notification)
    db.commit()

    return {"detail": "Notification deleted successfully."}


@app.post("/notifications/clear-selected")
def clear_selected_notifications(
    payload: ClearNotificationsRequest,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_superadmin(db, current_user_id)

    if not payload.notification_ids:
        raise HTTPException(
            status_code=400,
            detail="No notifications selected."
        )

    db.query(NotificationRecipient).filter(
        NotificationRecipient.notification_id.in_(
            payload.notification_ids
        )
    ).delete(synchronize_session=False)

    deleted_count = (
        db.query(Notification)
        .filter(Notification.id.in_(payload.notification_ids))
        .delete(synchronize_session=False)
    )

    db.commit()

    return {
        "detail": "Selected notifications cleared successfully.",
        "deleted_count": deleted_count,
    }

def _require_staff(db: Session, current_user_id):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    if user.role != "superadmin" and user.role!="admin":
        raise HTTPException(status_code=403, detail="Only admin and superadmin can access this.")
    return user


@app.get("/superadmin/members")
def list_members(db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    viewer = _require_staff(db, current_user_id)    # superadmin: all members; admin: own Sanghas only

    sangha = aliased(Sanghas)
    admin = aliased(User)

    query = (
        db.query(User, sangha.name, admin.fullname)
        .join(BankDetails, BankDetails.user_id == User.id)
        .outerjoin(sangha, User.sangha_id == sangha.id)
        .outerjoin(admin, sangha.admin_id == admin.id)
        .filter(
            User.role == "member",
            User.date_of_birth.is_not(None),
            User.address.is_not(None),
            User.id_proof_number_enc.is_not(None),
            User.pan_number_enc.is_not(None),
            BankDetails.account_number_enc.is_not(None),
        )
    )
    if viewer.role == "admin":
        query = query.filter(sangha.admin_id == viewer.id)
    rows = query.all()

    return [
        {
            "id": u.id,
            "name": u.fullname,
            "email": u.email,
            "phone": u.phone,
            "sanghaName": sangha_name or "-",
            "adminName": admin_name or "-",
            "isVerified": u.isVerified,
        }
        for u, sangha_name, admin_name in rows
    ]

@app.get("/superadmin/members/{member_id}")
def get_member_detail(member_id: int, db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    _require_member_access(db, current_user_id, member_id)

    member = db.query(User).filter(User.id == member_id, User.role == "member").first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")

    sangha_name = None
    if member.sangha_id:
        sangha = db.query(Sanghas).filter(Sanghas.id == member.sangha_id).first()
        sangha_name = sangha.name if sangha else None

    bank = db.query(BankDetails).filter(BankDetails.user_id == member.id).first()

    return {
        "id": member.id,
        "isVerified": member.isVerified,
        "profile": {
            "fullname": member.fullname,
            "email": member.email,
            "phone": member.phone,
            "address": member.address,
            "date_of_birth": member.date_of_birth,
            "id_proof_type": member.id_proof_type,
            "id_proof_number": decrypt_value(member.id_proof_number_enc) if member.id_proof_number_enc else None,
            "pan_number": decrypt_value(member.pan_number_enc) if member.pan_number_enc else None,
            "has_profile_photo": bool(member.profile_photo_image),
            "has_pan_image": bool(member.pan_image_enc),
            "has_id_proof_image": bool(member.id_proof_image_enc),
            "sanghaName": sangha_name or "-",
        },
        "banking": {
            "account_number": decrypt_value(bank.account_number_enc) if bank and bank.account_number_enc else None,
            "account_holder_name": bank.account_holder_name if bank else None,
            "bank_name": bank.bank_name if bank else None,
            "account_type": bank.account_type if bank else None,
            "ifsc_code": bank.ifsc_code if bank else None,
            "branch_name": bank.branch_name if bank else None,
        } if bank else None,
    }

@app.post("/superadmin/members/{member_id}/verify")
def verify_member(
    member_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    verifier = _require_member_access(db, current_user_id, member_id)   # superadmin: any member; admin: own Sanghas only

    member = db.query(User).filter(User.id == member_id, User.role == "member").first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")

    # Already verified: don't send a duplicate notification
    if member.isVerified:
        return {"detail": "Member already verified", "isVerified": True}

    member.isVerified = True

    db.query(VerificationRequest).filter(
        VerificationRequest.user_id == member.id,
        VerificationRequest.status == RequestStatus.pending,
    ).update({
        VerificationRequest.status: RequestStatus.approved,
        VerificationRequest.reviewed_by: verifier.id,
        VerificationRequest.reviewed_at: datetime.now(timezone.utc),
    })
    # ---------------------------------------------------------
    # NOTIFY THE MEMBER
    # ---------------------------------------------------------
    sangha = None
    if member.sangha_id:
        sangha = db.query(Sanghas).filter(Sanghas.id == member.sangha_id).first()

    greeting = (
        f"Dear {sangha.name} sangha member,"
        if sangha else "Dear member,"
    )
    verified_by = "Super Admin" if verifier.role == "superadmin" else "Admin"

    notification = Notification(
        title="Account details verified",
        type="Announcement",
        recipient="All Members",     # label only; delivery is via the NotificationRecipient row below
        sangha_ids=json.dumps([sangha.id]) if sangha else None,
        message=(
            f"{greeting}\n\n"
            f"Your account details have been verified successfully by the {verified_by}.\n\n"
            f"Your profile and banking details are now approved."
        ),
        navigation_path=None,
        status="Sent",
        created_by=verifier.id,
        sent_at=datetime.now(timezone.utc),
        preference_category="account_verification_updates",
    )
    db.add(notification)
    db.flush()

    db.add(NotificationRecipient(notification_id=notification.id, user_id=member.id))

    db.commit()

    return {"detail": "Member verified", "isVerified": True}

@app.post("/sangha-savings-accounts")
def create_sangha_savings_account(
    payload: SanghaSavingsAccountCreate,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role not in ("superadmin", "admin"):
        raise HTTPException(
            status_code=403,
            detail="Only admin and superadmin can create Sangha savings accounts."
        )

    sangha = db.query(Sanghas).filter(Sanghas.id == payload.sangha_id).first()
    if not sangha:
        raise HTTPException(status_code=404, detail="Sangha not found.")

    # An admin can only create an account for a Sangha they manage
    if current_user.role == "admin" and sangha.admin_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only create a savings account for a Sangha you manage."
        )

    existing_account = (
        db.query(SanghaSavingsAccount)
        .filter(SanghaSavingsAccount.sangha_id == sangha.id)
        .first()
    )
    if existing_account:
        raise HTTPException(
            status_code=409,
            detail="A savings account already exists for this Sangha."
        )

    cleaned_account_number = re.sub(r"\D", "", payload.account_number.strip())
    if not (9 <= len(cleaned_account_number) <= 18):
        raise HTTPException(
            status_code=422,
            detail="Account number must contain between 9 and 18 digits."
        )

    cleaned_ifsc = payload.ifsc.strip().upper()
    if not re.match(r"^[A-Z]{4}0[A-Z0-9]{6}$", cleaned_ifsc):
        raise HTTPException(status_code=422, detail="Invalid IFSC code.")

    cleaned_account_type = payload.account_type.strip().title()
    if cleaned_account_type not in ("Savings", "Current"):
        raise HTTPException(
            status_code=422,
            detail="Account type must be Savings or Current."
        )

    account_holder = payload.account_holder.strip()
    bank = payload.bank.strip()
    branch = payload.branch.strip()

    if not account_holder:
        raise HTTPException(status_code=422, detail="Account holder name is required.")
    if not bank:
        raise HTTPException(status_code=422, detail="Bank name is required.")
    if not branch:
        raise HTTPException(status_code=422, detail="Branch name is required.")

    savings_account = SanghaSavingsAccount(
        sangha_id=sangha.id,
        account_holder_enc=encrypt_value(account_holder),
        bank_name_enc=encrypt_value(bank),
        account_number_enc=encrypt_value(cleaned_account_number),
        ifsc_code_enc=encrypt_value(cleaned_ifsc),
        branch_name_enc=encrypt_value(branch),
        account_type_enc=encrypt_value(cleaned_account_type),
        balance_enc=encrypt_value("0"),   # always start at ₹0
        status="Active",
    )
    db.add(savings_account)
    db.flush()   # get the id, but don't commit yet

    # ---------------------------------------------------------
    # NOTIFY ALL MEMBERS OF THIS SANGHA
    # ---------------------------------------------------------
    member_ids = [
        row[0]
        for row in db.query(User.id)
        .filter(User.sangha_id == sangha.id, User.role == "member")
        .all()
    ]

    if member_ids:
        notification = Notification(
            title="Savings account created for your Sangha",
            type="Announcement",        # was "Info"
            recipient="All Members",    # was "Sangha Members"
            sangha_ids=json.dumps([sangha.id]),
            message=(
                f"Dear Sangha Members,\n\n" 
                f"A savings account has been created successfully for your Sangha "
                f"{sangha.name} ({sangha.code}).\n\n"
                f"Account Holder: {account_holder},\n"
                f"Bank: {bank},\n"
                f"Branch: {branch},\n"
                f"Account Type: {cleaned_account_type},\n"
                f"Account Number: {mask_last4(cleaned_account_number)},\n"
                f"IFSC: {cleaned_ifsc},\n"
                f"Opening Balance: ₹0"
            ),
            navigation_path=None,
            status="Sent",
            created_by=current_user.id,
            sent_at=datetime.now(timezone.utc),
            preference_category="important_announcements",
        )
        db.add(notification)
        db.flush()

        for uid in member_ids:
            db.add(NotificationRecipient(notification_id=notification.id, user_id=uid))

    db.commit()
    db.refresh(savings_account)

    return {
        "message": "Sangha savings account created successfully.",
        "notified_members": len(member_ids),
        "account": {
            "id": savings_account.id,
            "sangha_id": sangha.id,
            "sangha_code": sangha.code,
            "sangha_name": sangha.name,
            "account_holder": account_holder,
            "bank": bank,
            "account_number": cleaned_account_number,
            "ifsc": cleaned_ifsc,
            "branch": branch,
            "account_type": cleaned_account_type,
            "balance": 0,
            "status": "Active",
        },
    }

@app.get("/sangha-savings-accounts")
def get_sangha_savings_accounts(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role not in ("superadmin", "admin"):
        raise HTTPException(
            status_code=403,
            detail="Only admin and superadmin can view Sangha savings accounts."
        )

    accounts_query = (
        db.query(SanghaSavingsAccount)
        .options(joinedload(SanghaSavingsAccount.sangha))
        .join(Sanghas, Sanghas.id == SanghaSavingsAccount.sangha_id)
    )

    # An admin only sees accounts of Sanghas they manage
    if current_user.role == "admin":
        accounts_query = accounts_query.filter(Sanghas.admin_id == current_user.id)

    accounts = accounts_query.all()

    # Admin names in one query
    admin_ids = {a.sangha.admin_id for a in accounts if a.sangha.admin_id}
    admin_names = {}
    if admin_ids:
        admin_names = {
            u.id: u.fullname
            for u in db.query(User).filter(User.id.in_(admin_ids)).all()
        }

    # Member counts in one grouped query
    sangha_ids = [a.sangha_id for a in accounts]
    member_counts = {}
    if sangha_ids:
        member_counts = dict(
            db.query(User.sangha_id, func.count(User.id))
            .filter(User.sangha_id.in_(sangha_ids), User.role == "member")
            .group_by(User.sangha_id)
            .all()
        )

    def admin_label(sangha):
        if sangha.admin_id is None:
            return "—"
        if current_user.role == "admin" and sangha.admin_id == current_user.id:
            return "You"
        return admin_names.get(sangha.admin_id, "—")

    result = []
    for account in accounts:
        sangha = account.sangha

        result.append({
            "id": account.id,
            "status": account.status,
            "sanghaId": sangha.id,
            "sanghaCode": sangha.code,
            "sanghaName": sangha.name,
            "admin": admin_label(sangha),
            "membersCount": member_counts.get(sangha.id, 0),
            "bankDetails": {
                "accountHolder": decrypt_value(account.account_holder_enc),
                "bank": decrypt_value(account.bank_name_enc),
                "accountNumber": decrypt_value(account.account_number_enc),
                "ifsc": decrypt_value(account.ifsc_code_enc),
                "branch": decrypt_value(account.branch_name_enc),
                "accountType": decrypt_value(account.account_type_enc),
                "balance": float(decrypt_value(account.balance_enc)),
                "status": account.status,
            },
        })

    return result

@app.get("/sangha-savings-accounts/{sangha_id}/members")
def get_sangha_members(
    sangha_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    current_user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not current_user:
        raise HTTPException(status_code=401, detail="User not found.")

    if current_user.role not in ("superadmin", "admin"):
        raise HTTPException(status_code=403, detail="Not allowed.")

    # Admins may only view Sanghas they manage
    if current_user.role == "admin":
        owns = db.query(Sanghas).filter(
            Sanghas.id == sangha_id,
            Sanghas.admin_id == current_user.id,
        ).first()
        if not owns:
            raise HTTPException(status_code=403, detail="You do not manage this Sangha.")

    rows = (
        db.query(User, BankDetails)
        .outerjoin(BankDetails, BankDetails.user_id == User.id)
        .filter(User.sangha_id == sangha_id, User.role == "member")
        .order_by(User.fullname.asc())
        .all()
    )

    return [
        {
            "id": member.id,
            "name": member.fullname,
            "bank": bank.bank_name if bank else None,
            "accountNumber": (
                mask_last4(decrypt_value(bank.account_number_enc))
                if bank and bank.account_number_enc else None
            ),
            "ifsc": bank.ifsc_code if bank else None,
            "status": "Verified" if member.isVerified else "Unverified",
        }
        for member, bank in rows
    ]

VERIFY_REQUEST_TITLE = "Account verification request"


def _is_profile_complete(user) -> bool:
    # Same fields your /superadmin/members list requires
    return all([user.date_of_birth, user.address, user.id_proof_number_enc, user.pan_number_enc])


def _is_banking_added(bank) -> bool:
    return bool(bank) and all([
        bank.account_holder_name, bank.bank_name, bank.account_type,
        bank.ifsc_code, bank.branch_name, bank.account_number_enc,
    ])


def _has_pending_verification_request(db: Session, user) -> bool:
    if user.isVerified:
        return False
    return (
        db.query(VerificationRequest.id)
        .filter(
            VerificationRequest.user_id == user.id,
            VerificationRequest.status == RequestStatus.pending,
        )
        .first()
        is not None
    )


@app.get("/me/account-status")
def get_account_status(db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")

    bank = db.query(BankDetails).filter(BankDetails.user_id == user.id).first()

    sangha_name = None
    if user.sangha_id:
        sangha = db.query(Sanghas).filter(Sanghas.id == user.sangha_id).first()
        sangha_name = sangha.name if sangha else None

    profile_complete = _is_profile_complete(user)
    banking_added = _is_banking_added(bank)

    return {
        "isActive": user.isActive is not False,
        "isVerified": bool(user.isVerified),
        "profileComplete": profile_complete,
        "bankingAdded": banking_added,
        "sanghaName": sangha_name,
        "verificationRequested": _has_pending_verification_request(db, user),
        "canRequestVerification": profile_complete and banking_added,
    }


@app.post("/me/verification-request")
def request_account_verification(db: Session = Depends(get_db), current_user_id=Depends(get_current_user)):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")

    if user.role != "member":
        raise HTTPException(status_code=403, detail="Only members can request verification.")

    if user.isVerified:
        raise HTTPException(status_code=400, detail="Your account is already verified.")

    if _has_pending_verification_request(db, user):
        raise HTTPException(status_code=409, detail="A verification request is already pending.")

    bank = db.query(BankDetails).filter(BankDetails.user_id == user.id).first()
    if not (_is_profile_complete(user) and _is_banking_added(bank)):
        raise HTTPException(
            status_code=400,
            detail="Please complete your profile and banking details before requesting verification.",
        )

    sangha_name = None
    if user.sangha_id:
        sangha = db.query(Sanghas).filter(Sanghas.id == user.sangha_id).first()
        sangha_name = sangha.name if sangha else None

    db.add(VerificationRequest(user_id=user.id))
    notification = Notification(
        title=VERIFY_REQUEST_TITLE,
        type="Announcement",
        recipient="All Members",       # label only; delivery is via NotificationRecipient rows
        sangha_ids=json.dumps([user.sangha_id]) if user.sangha_id else None,
        message=(
            f"{user.fullname} ({sangha_name or 'No Sangha'}) has requested verification "
            f"of their account details.\n\n"
            f"Please review and verify them from Manage Members."
        ),
        navigation_path=None,
        status="Sent",
        created_by=user.id,
        sent_at=datetime.now(timezone.utc),
        preference_category="account_verification_updates",
    )
    db.add(notification)
    db.flush()

    superadmin_ids = [row[0] for row in db.query(User.id).filter(User.role == "superadmin").all()]
    for uid in superadmin_ids:
        db.add(NotificationRecipient(notification_id=notification.id, user_id=uid))

    db.commit()

    return {"detail": "Verification request sent.", "verificationRequested": True}

@app.get("/member/home-summary")
def get_member_home_summary(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    if user.role != "member":
        raise HTTPException(status_code=403, detail="Only members can access this endpoint.")

    # Sangha savings balance (belongs to the Sangha, not the member)
    savings = None
    if user.sangha_id:
        account = (
            db.query(SanghaSavingsAccount)
            .filter(SanghaSavingsAccount.sangha_id == user.sangha_id)
            .first()
        )
        if account:
            savings = {
                "balance": float(decrypt_value(account.balance_enc)),
                "status": account.status,
            }

    return {"savings": savings}

def _d(value) -> Decimal:
    return Decimal(str(value if value is not None else 0))


def _load_user(db: Session, current_user_id) -> User:
    user = db.query(User).filter(User.id == int(current_user_id)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found.")
    return user


def _account_for(db: Session, sangha_id: int):
    return db.query(SanghaSavingsAccount).filter(
        SanghaSavingsAccount.sangha_id == sangha_id
    ).first()


def _balance(account) -> Decimal:
    return _d(decrypt_value(account.balance_enc))


@app.get("/me/employment-profile")
def get_employment_profile(
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = db.query(User).filter(
        User.id == int(current_user_id)
    ).first()

    if not user:
        raise HTTPException(status_code=401, detail="User not found.")

    if user.role != "member":
        raise HTTPException(
            status_code=403,
            detail="Only members can access this profile.",
        )

    professional = (user.professional or "").strip()
    is_house_wife = professional.casefold() == "house wife"

    completed = bool(
        is_house_wife
        or (professional and user.salary is not None)
    )

    return {
        "professional": user.professional,
        "salary": user.salary,
        "employment_type": (
            "house_wife" if is_house_wife
            else "other" if professional
            else None
        ),
        "needs_completion": not completed,
    }


@app.patch("/me/employment-profile")
def update_employment_profile(
    payload: EmploymentProfileUpdate,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    user = db.query(User).filter(
        User.id == int(current_user_id)
    ).first()

    if not user:
        raise HTTPException(status_code=401, detail="User not found.")

    if user.role != "member":
        raise HTTPException(
            status_code=403,
            detail="Only members can update this profile.",
        )

    if payload.employment_type == "house_wife":
        user.professional = "House wife"
        user.salary = None

    else:
        professional = (payload.professional or "").strip()

        if not professional:
            raise HTTPException(
                status_code=422,
                detail="Please enter your profession.",
            )

        if len(professional) > 100:
            raise HTTPException(
                status_code=422,
                detail="Profession must be 100 characters or fewer.",
            )

        if payload.salary is None:
            raise HTTPException(
                status_code=422,
                detail="Please enter your monthly salary.",
            )

        user.professional = professional
        user.salary = payload.salary

    db.commit()
    db.refresh(user)

    return {
        "message": "Employment details saved successfully.",
        "professional": user.professional,
        "salary": user.salary,
        "completed": True,
    }


@app.get("/superadmin/global-search")
def superadmin_global_search(
    category: str = Query(...),
    q: str = Query("", max_length=100),
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_superadmin(db, current_user_id)
    search = (q or "").strip()
    if not search:
        return {"results": []}

    category_key = category.strip().lower()
    if category_key == "admin":
        rows = (
            db.query(User)
            .filter(User.role == "admin", User.fullname.ilike(f"%{search}%"))
            .order_by(User.fullname.asc())
            .limit(25)
            .all()
        )
        return {"results": [{"id": row.id, "name": row.fullname} for row in rows]}

    if category_key in ("sangha", "sanghas"):
        rows = (
            db.query(Sanghas)
            .filter(Sanghas.name.ilike(f"%{search}%"))
            .order_by(Sanghas.name.asc())
            .limit(25)
            .all()
        )
        return {"results": [{"id": row.id, "name": row.name} for row in rows]}

    if category_key in ("member", "members"):
        rows = (
            db.query(User)
            .filter(User.role == "member", User.fullname.ilike(f"%{search}%"))
            .order_by(User.fullname.asc())
            .limit(25)
            .all()
        )
        return {"results": [{"id": row.id, "name": row.fullname} for row in rows]}

    raise HTTPException(status_code=400, detail="Invalid search category.")


@app.get("/superadmin/global-search/Admin/{admin_id}")
def superadmin_admin_details(
    admin_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_superadmin(db, current_user_id)
    admin = db.query(User).filter(User.id == admin_id, User.role == "admin").first()
    if not admin:
        raise HTTPException(status_code=404, detail="Admin not found.")

    sanghas = db.query(Sanghas).filter(Sanghas.admin_id == admin.id).order_by(Sanghas.name.asc()).all()
    sangha_ids = [sangha.id for sangha in sanghas]
    counts = {}
    if sangha_ids:
        rows = (
            db.query(User.sangha_id, func.count(User.id))
            .filter(User.role == "member", User.sangha_id.in_(sangha_ids))
            .group_by(User.sangha_id)
            .all()
        )
        counts = {sangha_id: int(count) for sangha_id, count in rows}

    return {
        "id": admin.id,
        "fullname": admin.fullname,
        "phone": admin.phone,
        "email": admin.email,
        "status": "Active" if admin.isActive else "Inactive",
        "adminSince": admin.admin_since.isoformat() if admin.admin_since else None,
        "managedSanghaCount": len(sanghas),
        "sanghas": [
            {"id": sangha.id, "name": sangha.name, "memberCount": counts.get(sangha.id, 0)}
            for sangha in sanghas
        ],
    }


@app.get("/superadmin/global-search/Sangha/{sangha_id}")
def superadmin_sangha_details(
    sangha_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_superadmin(db, current_user_id)
    sangha = db.query(Sanghas).filter(Sanghas.id == sangha_id).first()
    if not sangha:
        raise HTTPException(status_code=404, detail="Sangha not found.")

    members = (
        db.query(User)
        .filter(User.role == "member", User.sangha_id == sangha.id)
        .order_by(User.fullname.asc())
        .all()
    )
    creator = db.query(User.fullname).filter(User.id == sangha.created_by).first()
    assigned_admin = db.query(User.fullname).filter(User.id == sangha.admin_id).first() if sangha.admin_id else None

    return {
        "id": sangha.id,
        "name": sangha.name,
        "code": sangha.code,
        "memberCount": len(members),
        "createdAt": sangha.created_at.isoformat() if sangha.created_at else None,
        "createdBy": creator[0] if creator else "Not available",
        "assignedAdmin": assigned_admin[0] if assigned_admin else "Not available",
        "status": "Active" if sangha.isActive else "Inactive",
        "address": ", ".join(part for part in (sangha.address, sangha.city, sangha.state) if part) or None,
        "members": [
            {"id": member.id, "fullname": member.fullname, "phone": member.phone}
            for member in members
        ],
    }


@app.get("/superadmin/global-search/Member/{member_id}")
def superadmin_member_search_details(
    member_id: int,
    db: Session = Depends(get_db),
    current_user_id=Depends(get_current_user),
):
    _require_superadmin(db, current_user_id)
    member = db.query(User).filter(User.id == member_id, User.role == "member").first()
    if not member:
        raise HTTPException(status_code=404, detail="Member not found.")

    sangha = db.query(Sanghas).filter(Sanghas.id == member.sangha_id).first() if member.sangha_id else None
    assigned_admin = db.query(User.fullname).filter(User.id == sangha.admin_id).first() if sangha and sangha.admin_id else None

    return {
        "id": member.id,
        "fullname": member.fullname,
        "phone": member.phone,
        "address": member.address,
        "sanghaJoinedAt": member.sangha_joined_at.isoformat() if member.sangha_joined_at else None,
        "sanghaName": sangha.name if sangha else None,
        "isVerified": member.isVerified,
        "assignedAdmin": assigned_admin[0] if assigned_admin else None,
    }
