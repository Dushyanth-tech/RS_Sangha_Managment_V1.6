"""Create persistent support requests."""
from alembic import op
import sqlalchemy as sa


revision = "20261208_01"
down_revision = "20261207_01"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "support_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("full_name", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
    )
    op.create_index(
        "ix_support_requests_created_by_created_at",
        "support_requests",
        ["created_by", "created_at"],
    )


def downgrade():
    bind = op.get_bind()
    has_requests = bind.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM support_requests)")
    ).scalar_one()
    if has_requests:
        raise RuntimeError(
            "Refusing to delete saved support requests during downgrade."
        )

    op.drop_index(
        "ix_support_requests_created_by_created_at",
        table_name="support_requests",
    )
    op.drop_table("support_requests")
