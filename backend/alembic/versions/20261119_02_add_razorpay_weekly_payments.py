from alembic import op
import sqlalchemy as sa


revision = "20261119_02"
down_revision = "20261119_01"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    account_columns = {column["name"] for column in inspector.get_columns("sangha_savings_accounts")}
    if "razorpay_linked_account_id" not in account_columns:
        op.add_column(
            "sangha_savings_accounts",
            sa.Column("razorpay_linked_account_id", sa.String(length=64), nullable=True),
        )

    tables = set(inspector.get_table_names())
    if "weekly_payment_attempts" not in tables:
        op.create_table(
        "weekly_payment_attempts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("sangha_id", sa.Integer(), sa.ForeignKey("sanghas.id"), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("expected_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("actual_amount", sa.Numeric(12, 2), nullable=True),
        sa.Column("receiver_name", sa.String(length=100), nullable=False),
        sa.Column("receiver_linked_account_id", sa.String(length=64), nullable=False),
        sa.Column("gateway_qr_id", sa.String(length=64), nullable=True, unique=True),
        sa.Column("gateway_payment_id", sa.String(length=64), nullable=True, unique=True),
        sa.Column("gateway_transfer_id", sa.String(length=64), nullable=True),
        sa.Column("transaction_reference", sa.String(length=36), nullable=False, unique=True),
        sa.Column("qr_image_url", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="PENDING"),
        sa.Column("verification_details", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        )
    attempt_indexes = {index["name"] for index in inspector.get_indexes("weekly_payment_attempts")}
    if "ix_weekly_payment_attempts_member_id" not in attempt_indexes:
        op.create_index("ix_weekly_payment_attempts_member_id", "weekly_payment_attempts", ["member_id"])
    if "ix_weekly_payment_attempts_sangha_id" not in attempt_indexes:
        op.create_index("ix_weekly_payment_attempts_sangha_id", "weekly_payment_attempts", ["sangha_id"])
    if "uq_weekly_payment_attempt_open_week" not in attempt_indexes:
        op.create_index(
        "uq_weekly_payment_attempt_open_week", "weekly_payment_attempts",
        ["member_id", "week_start"], unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
        )
    if "razorpay_webhook_events" not in tables:
        op.create_table(
        "razorpay_webhook_events",
        sa.Column("event_id", sa.String(length=128), primary_key=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("received_at", sa.DateTime(), nullable=False),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        )


def downgrade():
    op.drop_table("razorpay_webhook_events")
    op.drop_index("uq_weekly_payment_attempt_open_week", table_name="weekly_payment_attempts")
    op.drop_index("ix_weekly_payment_attempts_sangha_id", table_name="weekly_payment_attempts")
    op.drop_index("ix_weekly_payment_attempts_member_id", table_name="weekly_payment_attempts")
    op.drop_table("weekly_payment_attempts")
    op.drop_column("sangha_savings_accounts", "razorpay_linked_account_id")
