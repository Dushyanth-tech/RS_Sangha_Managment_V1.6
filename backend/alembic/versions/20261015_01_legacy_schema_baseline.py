"""Retain compatibility with databases stamped by the legacy revision.

The original migration for this revision is not present in this repository.
It is kept as a no-op baseline so databases that already recorded it can
continue through the maintained migration chain.
"""
revision = "20261015_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
