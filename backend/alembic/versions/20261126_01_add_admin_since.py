from alembic import op
import sqlalchemy as sa


revision = "20261126_01"
down_revision = "20261123_02"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("users")}
    if "admin_since" not in columns:
        op.add_column(
            "users",
            sa.Column("admin_since", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("users")}
    if "admin_since" in columns:
        op.drop_column("users", "admin_since")
