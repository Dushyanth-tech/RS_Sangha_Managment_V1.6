"""Create the member balance snapshot tables when they are absent."""

from alembic import op
import sqlalchemy as sa


revision = "20261204_02"
down_revision = "20261204_01"
branch_labels = None
depends_on = None


def _create_bank_balance_snapshots():
    op.create_table(
        "member_bank_balance_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "member_id",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("balance", sa.Numeric(18, 2), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("source_reference", sa.String(length=128), nullable=False),
        sa.UniqueConstraint(
            "member_id",
            "source",
            "source_reference",
            name="uq_member_bank_snapshot_source_reference",
        ),
    )
    op.create_index(
        "ix_member_bank_balance_snapshots_member_recorded_at",
        "member_bank_balance_snapshots",
        ["member_id", "recorded_at"],
    )


def _create_available_balance_snapshots():
    op.create_table(
        "member_available_balance_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "member_id",
            sa.Integer(),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("balance", sa.Numeric(18, 2), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot_day", sa.Date(), nullable=False),
        sa.UniqueConstraint(
            "member_id",
            "snapshot_day",
            name="uq_member_available_balance_snapshot_day",
        ),
    )
    op.create_index(
        "ix_member_available_balance_snapshots_member_recorded_at",
        "member_available_balance_snapshots",
        ["member_id", "recorded_at"],
    )


def upgrade():
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "member_bank_balance_snapshots" not in tables:
        _create_bank_balance_snapshots()
    if "member_available_balance_snapshots" not in tables:
        _create_available_balance_snapshots()


def downgrade():
    if any(
        sa.inspect(op.get_bind()).has_table(table)
        for table in (
            "member_available_balance_snapshots",
            "member_bank_balance_snapshots",
        )
    ):
        raise RuntimeError(
            "Refusing to drop balance snapshot tables; preserve the existing records."
        )
