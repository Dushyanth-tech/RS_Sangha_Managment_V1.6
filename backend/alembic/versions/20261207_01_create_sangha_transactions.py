"""Create durable Sangha transactions and copy existing resolution records."""
from alembic import op
import sqlalchemy as sa


revision = "20261207_01"
down_revision = "20261205_01"
branch_labels = None
depends_on = None


SOURCE_TABLE = "resolution_records"
TARGET_TABLE = "sangha_transactions"
AMOUNT_COLUMNS = (
    "savings_amount",
    "sangha_loan",
    "service_charges",
    "loan_repayment",
    "sangha_expenses",
    "other_income",
    "loan_approval_distribution",
)
TOTAL_COLUMN = "total_amount_transaction"
AMOUNT_SUM = " + ".join(AMOUNT_COLUMNS)


def _preflight_source(bind):
    inspector = sa.inspect(bind)
    if not inspector.has_table(SOURCE_TABLE):
        raise RuntimeError(
            "Cannot migrate resolution history: resolution_records is missing."
        )
    if inspector.has_table(TARGET_TABLE):
        raise RuntimeError(
            "Cannot create sangha_transactions because that table already exists; "
            "inspect it before applying this migration."
        )

    source_columns = {
        column["name"] for column in inspector.get_columns(SOURCE_TABLE)
    }
    required_columns = {
        "id",
        "transaction_date",
        "sangha_id",
        "member_id",
        "created_by",
        "created_at",
        "updated_at",
        *AMOUNT_COLUMNS,
        TOTAL_COLUMN,
    }
    missing_columns = required_columns - source_columns
    if missing_columns:
        raise RuntimeError(
            "Cannot migrate resolution history; resolution_records is missing "
            "required columns: " + ", ".join(sorted(missing_columns))
        )

    invalid_rows = bind.execute(
        sa.text(
            "SELECT r.id FROM resolution_records AS r "
            "LEFT JOIN sanghas AS s ON s.id = r.sangha_id "
            "LEFT JOIN users AS m ON m.id = r.member_id "
            "LEFT JOIN users AS c ON c.id = r.created_by "
            "WHERE r.transaction_date IS NULL "
            f"OR r.{TOTAL_COLUMN} IS DISTINCT FROM ({AMOUNT_SUM}) "
            "OR s.id IS NULL OR m.id IS NULL OR c.id IS NULL "
            "OR s.name IS NULL OR m.fullname IS NULL "
            "ORDER BY r.id"
        )
    ).scalars().all()
    if invalid_rows:
        raise RuntimeError(
            "Cannot migrate resolution records with missing dates/relationships "
            "or inconsistent totals. No rows were copied. Resolve these source "
            "row IDs first: " + ", ".join(str(row_id) for row_id in invalid_rows)
        )

    return bind.execute(
        sa.text("SELECT COUNT(*) FROM resolution_records")
    ).scalar_one()


def upgrade():
    bind = op.get_bind()
    source_count = _preflight_source(bind)

    op.create_table(
        TARGET_TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("sangha_id", sa.Integer(), nullable=False),
        sa.Column("sangha_code", sa.String(length=7), nullable=True),
        sa.Column("sangha_name", sa.String(length=50), nullable=False),
        sa.Column("member_id", sa.Integer(), nullable=False),
        sa.Column("member_name", sa.String(length=50), nullable=False),
        *[
            sa.Column(name, sa.Numeric(12, 2), nullable=False)
            for name in AMOUNT_COLUMNS
        ],
        sa.Column(TOTAL_COLUMN, sa.Numeric(12, 2), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["sangha_id"], ["sanghas.id"]),
        sa.ForeignKeyConstraint(["member_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.UniqueConstraint(
            "transaction_date",
            "sangha_id",
            "member_id",
            name="uq_sangha_txn_date_sangha_member",
        ),
        sa.CheckConstraint(
            "savings_amount >= 0 AND sangha_loan >= 0 AND service_charges >= 0 "
            "AND loan_repayment >= 0 AND sangha_expenses >= 0 AND other_income >= 0 "
            "AND loan_approval_distribution >= 0 AND total_amount_transaction >= 0",
            name="ck_sangha_transactions_amounts_nonnegative",
        ),
        sa.CheckConstraint(
            "total_amount_transaction = savings_amount + sangha_loan + service_charges "
            "+ loan_repayment + sangha_expenses + other_income "
            "+ loan_approval_distribution",
            name="ck_sangha_transactions_total_matches_amounts",
        ),
    )
    op.create_index(
        "ix_sangha_transactions_sangha_date",
        TARGET_TABLE,
        ["sangha_id", "transaction_date"],
    )
    op.create_index(
        "ix_sangha_transactions_member_date",
        TARGET_TABLE,
        ["member_id", "transaction_date"],
    )
    op.create_index(
        "ix_sangha_transactions_created_by", TARGET_TABLE, ["created_by"]
    )

    if source_count:
        copy_columns = (
            "id",
            "transaction_date",
            "sangha_id",
            "sangha_code",
            "sangha_name",
            "member_id",
            "member_name",
            *AMOUNT_COLUMNS,
            TOTAL_COLUMN,
            "created_by",
            "created_at",
            "updated_at",
        )
        columns_sql = ", ".join(copy_columns)
        bind.execute(
            sa.text(
                f"INSERT INTO {TARGET_TABLE} ({columns_sql}) "
                f"SELECT r.id, r.transaction_date, r.sangha_id, s.code, s.name, "
                f"r.member_id, m.fullname, "
                f"{', '.join('r.' + name for name in AMOUNT_COLUMNS)}, "
                f"r.{TOTAL_COLUMN}, r.created_by, r.created_at, r.updated_at "
                "FROM resolution_records AS r "
                "JOIN sanghas AS s ON s.id = r.sangha_id "
                "JOIN users AS m ON m.id = r.member_id "
                "ORDER BY r.id"
            )
        )
        bind.execute(
            sa.text(
                "SELECT setval("
                "pg_get_serial_sequence('sangha_transactions', 'id'), "
                "COALESCE(MAX(id), 1), COUNT(*) > 0) "
                "FROM sangha_transactions"
            )
        )

    target_count = bind.execute(
        sa.text(f"SELECT COUNT(*) FROM {TARGET_TABLE}")
    ).scalar_one()
    if target_count != source_count:
        raise RuntimeError(
            "Sangha transaction copy verification failed: "
            f"source has {source_count} rows, target has {target_count}."
        )

    copied_columns = (
        "transaction_date",
        "sangha_id",
        "sangha_code",
        "sangha_name",
        "member_id",
        "member_name",
        *AMOUNT_COLUMNS,
        TOTAL_COLUMN,
        "created_by",
        "created_at",
        "updated_at",
    )
    target_values = ", ".join("t." + name for name in copied_columns)
    source_snapshot_columns = {
        "sangha_code": "s.code",
        "sangha_name": "s.name",
        "member_name": "m.fullname",
    }
    source_values = ", ".join(
        source_snapshot_columns.get(name, "r." + name) for name in copied_columns
    )
    mismatched_records = bind.execute(
        sa.text(
            "SELECT r.id FROM resolution_records AS r "
            "LEFT JOIN sangha_transactions AS t ON t.id = r.id "
            "LEFT JOIN sanghas AS s ON s.id = r.sangha_id "
            "LEFT JOIN users AS m ON m.id = r.member_id "
            f"WHERE t.id IS NULL OR ROW({target_values}) "
            f"IS DISTINCT FROM ROW({source_values}) ORDER BY r.id"
        )
    ).scalars().all()
    if mismatched_records:
        raise RuntimeError(
            "Copied transaction values failed source comparison for IDs: "
            + ", ".join(str(row_id) for row_id in mismatched_records)
        )

    mismatched_totals = bind.execute(
        sa.text(
            f"SELECT id FROM {TARGET_TABLE} "
            f"WHERE {TOTAL_COLUMN} IS DISTINCT FROM ({AMOUNT_SUM}) ORDER BY id"
        )
    ).scalars().all()
    if mismatched_totals:
        raise RuntimeError(
            "Copied transaction totals failed verification for IDs: "
            + ", ".join(str(row_id) for row_id in mismatched_totals)
        )


def downgrade():
    raise RuntimeError(
        "Refusing to drop sangha_transactions because it may contain financial "
        "records entered after migration. Back up and reconcile records manually "
        "before performing a downgrade."
    )
