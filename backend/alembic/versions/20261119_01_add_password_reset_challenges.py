from alembic import op
import sqlalchemy as sa


revision = "20261119_01"
down_revision = "20261116_01"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "password_reset_challenges" in inspector.get_table_names():
        return
    op.create_table(
        "password_reset_challenges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("identifier_hash", sa.String(length=64), nullable=False),
        sa.Column("requester_hash", sa.String(length=64), nullable=True),
        sa.Column("last_request_at", sa.DateTime(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("otp_hash", sa.String(length=64), nullable=True),
        sa.Column("otp_expires_at", sa.DateTime(), nullable=True),
        sa.Column("otp_sent_at", sa.DateTime(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reset_token_hash", sa.String(length=64), nullable=True),
        sa.Column("reset_token_expires_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_password_reset_challenges_identifier_hash", "password_reset_challenges", ["identifier_hash"], unique=True)
    op.create_index("ix_password_reset_challenges_requester_hash", "password_reset_challenges", ["requester_hash"])


def downgrade():
    op.drop_index("ix_password_reset_challenges_requester_hash", table_name="password_reset_challenges")
    op.drop_index("ix_password_reset_challenges_identifier_hash", table_name="password_reset_challenges")
    op.drop_table("password_reset_challenges")
