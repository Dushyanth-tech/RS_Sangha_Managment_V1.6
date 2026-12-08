import enum
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import (
    Integer, String, ForeignKey, Boolean, Enum, DateTime, Text, func, Date,
    UniqueConstraint, LargeBinary, Numeric, CheckConstraint, Index, text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.dbconnection import Base


class Role(str, enum.Enum):
    superadmin = "superadmin"
    admin = "admin"
    subadmin = "subadmin"
    member = "member"


class RequestStatus(str, enum.Enum):
    pending = "PENDING"
    approved = "APPROVED"
    rejected = "REJECTED"
    not_submitted = "NOT_SUBMITTED"

class NotificationType(str, enum.Enum):
    account_verification = "Account Verification"
    profile = "Profile"
    announcement = "Announcement"
    important = "Important"


class RecipientRule(str, enum.Enum):
    all_members = "All Members"
    incomplete_profile = "Members Without Completed Profile"
    missing_banking = "Members Without Banking Details"
    incomplete_profile_or_banking = "Members Without Completed Profile or Banking Details"


class NotificationStatus(str, enum.Enum):
    draft = "Draft"
    sent = "Sent"

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fullname: Mapped[str] = mapped_column(String(50))
    username: Mapped[str] = mapped_column(String(30), unique=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    phone: Mapped[str | None] = mapped_column(String(15), unique=True, nullable=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password: Mapped[str] = mapped_column(String(255))
    google_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, unique=True, index=True
    )
    google_picture_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    google_email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.member)
    admin_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    isVerified: Mapped[bool] = mapped_column(Boolean, default=False)
    isActive: Mapped[bool] = mapped_column(Boolean, default=True)

    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    profile_photo_image: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    profile_photo_content_type: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # ---- ID Proof: Aadhaar or Passport ----
    id_proof_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    id_proof_number_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    id_proof_number_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    id_proof_image_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    id_proof_image_content_type: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # ---- PAN Card ----
    pan_number_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    pan_number_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    pan_image_enc: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    pan_image_content_type: Mapped[str | None] = mapped_column(String(50), nullable=True)

    otp: Mapped[str | None] = mapped_column(String(6), nullable=True)
    otp_expiry: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    creator: Mapped["User"] = relationship(remote_side=[id])

    sangha_id: Mapped[int | None] = mapped_column(ForeignKey("sanghas.id"), nullable=True)
    # When the member was added to their current sangha (NULL if added before this column existed)
    sangha_joined_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


        # Entered by admin/superadmin from a real report. Never calculated here.
    cibil_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cibil_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    
    professional: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    salary: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )

    # Money held in the member's app account (stored in this DB, not a live bank link).
    bank_balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=0,
        server_default="0",
    )

    sangha: Mapped["Sanghas"] = relationship(
        back_populates="members", foreign_keys=[sangha_id]
    )


class PasswordResetChallenge(Base):
    __tablename__ = "password_reset_challenges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    identifier_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    requester_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    last_request_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    otp_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    otp_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    otp_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reset_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reset_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Sanghas(Base):
    __tablename__ = "sanghas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str | None] = mapped_column(String(7),unique=True,nullable=True)  # e.g. "RS042429"
    name: Mapped[str] = mapped_column(String(50), unique=True)
    address: Mapped[str] = mapped_column(String(255))
    city: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(20))
    isActive: Mapped[bool] = mapped_column(Boolean, default=True)
    membersCount: Mapped[int] = mapped_column(Integer, default=0)
    # NULL for sanghas created before this column existed
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=datetime.utcnow)

    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))            # superadmin or admin
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)   # must have role=admin
    subadmin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True, nullable=True)

    admin: Mapped["User | None"] = relationship("User", foreign_keys=[admin_id])

    members: Mapped[list["User"]] = relationship(
        back_populates="sangha", foreign_keys="User.sangha_id"
    )
    savings_account = relationship(
        "SanghaSavingsAccount",
        back_populates="sangha",
        uselist=False,
        cascade="all, delete-orphan",
    )


class SubAdminRequest(Base):
    """Pending request for a member to become a sangha's subadmin — the approval workflow itself."""
    __tablename__ = "subadmin_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sangha_id: Mapped[int] = mapped_column(ForeignKey("sanghas.id"))
    admin_id: Mapped[int] = mapped_column(ForeignKey("users.id"))     # reviewer
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"))  # the member requesting/proposed

    # Snapshot of submitted details (kept even if the user later edits their profile)
    subadmin_name: Mapped[str] = mapped_column(String(50))
    subadmin_email: Mapped[str] = mapped_column(String(50))
    subadmin_phone: Mapped[str] = mapped_column(String(15))
    address: Mapped[str] = mapped_column(String(255))
    aadhar_number: Mapped[str] = mapped_column(String(20))
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    experience: Mapped[str | None] = mapped_column(Text, nullable=True)
    qualifications: Mapped[str | None] = mapped_column(Text, nullable=True)
    availability: Mapped[str | None] = mapped_column(String(100), nullable=True)
    additional_info: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[RequestStatus] = mapped_column(Enum(RequestStatus), default=RequestStatus.pending)
    rejection_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SubAdminActivityLog(Base):
    __tablename__ = "subadmin_activity_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subadmin_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(50))
    performed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)  # 45 = IPv6-safe

class BankDetails(Base):
    __tablename__ = "bank_details"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)

    account_number_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    account_holder_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    account_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ifsc_code: Mapped[str | None] = mapped_column(String(11), nullable=True)
    branch_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now(), nullable=True)
    
class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    type: Mapped[NotificationType] = mapped_column(Enum(NotificationType))
    recipient: Mapped[RecipientRule] = mapped_column(Enum(RecipientRule), default=RecipientRule.all_members)
    message: Mapped[str] = mapped_column(Text)
    navigation_path: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON-encoded list of steps
    status: Mapped[NotificationStatus] = mapped_column(Enum(NotificationStatus), default=NotificationStatus.draft)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sangha_ids: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list of sangha ids; null/empty = All Sanghas
    preference_category: Mapped[str | None] = mapped_column(String(40), nullable=True)


class NotificationRecipient(Base):
    """Snapshot of who actually received a notification, taken at send time."""
    __tablename__ = "notification_recipients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (UniqueConstraint("notification_id", "user_id", name="uq_notification_recipient"),)


class UserNotificationPreferences(Base):
    __tablename__ = "user_notification_preferences"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    in_app_notifications: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    email_notifications: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    account_verification_updates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    important_announcements: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    user: Mapped["User"] = relationship()


class SanghaSavingsAccount(Base):
    __tablename__ = "sangha_savings_accounts"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    sangha_id: Mapped[int] = mapped_column(
        ForeignKey("sanghas.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    account_holder_enc: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    bank_name_enc: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    account_number_enc: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    ifsc_code_enc: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    branch_name_enc: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    account_type_enc: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    balance_enc: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="Active",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # -----------------------------------------
    # Relationship → Sangha
    # -----------------------------------------

    sangha: Mapped["Sanghas"] = relationship(
        "Sanghas",
        back_populates="savings_account",
    )

class VerificationRequest(Base):
    __tablename__ = "verification_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[RequestStatus] = mapped_column(Enum(RequestStatus), default=RequestStatus.pending)
    requested_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # At most one pending request per member, enforced by the database
    __table_args__ = (
        Index(
            "uq_one_pending_verification",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

class ResolutionRecord(Base):
    """A member's financial resolution for one Sangha transaction date."""
    __tablename__ = "resolution_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sangha_id: Mapped[int] = mapped_column(
        ForeignKey("sanghas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    savings_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    sangha_loan: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    service_charges: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    loan_repayment: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    sangha_expenses: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    other_income: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    loan_approval_distribution: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    total_amount_transaction: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    __table_args__ = (
        UniqueConstraint(
            "transaction_date",
            "sangha_id",
            "member_id",
            name="uq_resolution_date_sangha_member",
        ),
        CheckConstraint(
            "savings_amount >= 0 AND sangha_loan >= 0 AND service_charges >= 0 "
            "AND loan_repayment >= 0 AND sangha_expenses >= 0 AND other_income >= 0 "
            "AND loan_approval_distribution >= 0 AND total_amount_transaction >= 0",
            name="ck_resolution_amounts_nonnegative",
        ),
        CheckConstraint(
            "total_amount_transaction = savings_amount + sangha_loan + service_charges "
            "+ loan_repayment + sangha_expenses + other_income "
            "+ loan_approval_distribution",
            name="ck_resolution_total_matches_amounts",
        ),
    )


class SanghaTransaction(Base):
    """Permanent financial transaction record with historical display snapshots."""

    __tablename__ = "sangha_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    sangha_id: Mapped[int] = mapped_column(ForeignKey("sanghas.id"), nullable=False)
    sangha_code: Mapped[str | None] = mapped_column(String(7), nullable=True)
    sangha_name: Mapped[str] = mapped_column(String(50), nullable=False)
    member_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    member_name: Mapped[str] = mapped_column(String(50), nullable=False)
    savings_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    sangha_loan: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    service_charges: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    loan_repayment: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    sangha_expenses: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    other_income: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    loan_approval_distribution: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    total_amount_transaction: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        server_default=func.now(),
    )


    sangha: Mapped["Sanghas"] = relationship(
        "Sanghas", foreign_keys=[sangha_id]
    )
    member: Mapped["User"] = relationship("User", foreign_keys=[member_id])
    creator: Mapped["User"] = relationship("User", foreign_keys=[created_by])

    __table_args__ = (
        UniqueConstraint(
            "transaction_date",
            "sangha_id",
            "member_id",
            name="uq_sangha_txn_date_sangha_member",
        ),
        CheckConstraint(
            "savings_amount >= 0 AND sangha_loan >= 0 AND service_charges >= 0 "
            "AND loan_repayment >= 0 AND sangha_expenses >= 0 AND other_income >= 0 "
            "AND loan_approval_distribution >= 0 AND total_amount_transaction >= 0",
            name="ck_sangha_transactions_amounts_nonnegative",
        ),
        CheckConstraint(
            "total_amount_transaction = savings_amount + sangha_loan + service_charges "
            "+ loan_repayment + sangha_expenses + other_income "
            "+ loan_approval_distribution",
            name="ck_sangha_transactions_total_matches_amounts",
        ),
        Index(
            "ix_sangha_transactions_sangha_date",
            "sangha_id",
            "transaction_date",
        ),
        Index(
            "ix_sangha_transactions_member_date",
            "member_id",
            "transaction_date",
        ),
        Index("ix_sangha_transactions_created_by", "created_by"),
    )


class SupportRequest(Base):
    __tablename__ = "support_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        Index("ix_support_requests_created_by_created_at", "created_by", "created_at"),
    )
