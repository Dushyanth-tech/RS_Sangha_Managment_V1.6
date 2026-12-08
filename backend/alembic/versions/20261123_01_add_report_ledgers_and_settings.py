"""Add per-Sangha report settings and member savings ledger."""
from alembic import op
import sqlalchemy as sa

revision = "20261123_01"
down_revision = "20261119_02"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sangha_report_settings",
        sa.Column("sangha_id", sa.Integer(), sa.ForeignKey("sanghas.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("weekly_contribution_amount", sa.Numeric(12, 2), nullable=False, server_default="100"),
        sa.Column("attendance_fine_amount", sa.Numeric(12, 2), nullable=False, server_default="25"),
        sa.Column("savings_interest_rate", sa.Numeric(7, 4), nullable=False, server_default="6"),
        sa.Column("loan_interest_rate", sa.Numeric(7, 4), nullable=False, server_default="0"),
    )
    op.create_table(
        "member_savings_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sangha_id", sa.Integer(), sa.ForeignKey("sanghas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("member_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("reference", sa.String(80), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="Pending"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_member_savings_transactions_sangha_id", "member_savings_transactions", ["sangha_id"])
    op.create_index("ix_member_savings_transactions_member_id", "member_savings_transactions", ["member_id"])
    op.execute("INSERT INTO sangha_report_settings (sangha_id) SELECT id FROM sanghas")


def downgrade():
    op.drop_index("ix_member_savings_transactions_member_id", table_name="member_savings_transactions")
    op.drop_index("ix_member_savings_transactions_sangha_id", table_name="member_savings_transactions")
    op.drop_table("member_savings_transactions")
    op.drop_table("sangha_report_settings")
