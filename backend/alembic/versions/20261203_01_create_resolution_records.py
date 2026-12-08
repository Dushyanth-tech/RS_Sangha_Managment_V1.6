"""Create or upgrade resolution records for member transactions."""
from alembic import op
import sqlalchemy as sa


revision = "20261203_01"
down_revision = "20261119_02"
branch_labels = ("resolution_only",)
depends_on = None

TABLE = "resolution_records"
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
DATE_KEY = ("transaction_date", "sangha_id", "member_id")
LEGACY_KEY = ("sangha_id", "member_id")


def _create_resolution_table():
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transaction_date", sa.Date(), nullable=True),
        sa.Column(
            "sangha_id",
            sa.Integer(),
            sa.ForeignKey("sanghas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "member_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        *[
            sa.Column(name, sa.Numeric(12, 2), nullable=False)
            for name in AMOUNT_COLUMNS
        ],
        sa.Column(TOTAL_COLUMN, sa.Numeric(12, 2), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            *DATE_KEY, name="uq_resolution_date_sangha_member"
        ),
        sa.CheckConstraint(
            "savings_amount >= 0 AND sangha_loan >= 0 AND service_charges >= 0 "
            "AND loan_repayment >= 0 AND sangha_expenses >= 0 AND other_income >= 0 "
            "AND loan_approval_distribution >= 0 AND total_amount_transaction >= 0",
            name="ck_resolution_amounts_nonnegative",
        ),
        sa.CheckConstraint(
            "total_amount_transaction = savings_amount + sangha_loan + service_charges "
            "+ loan_repayment + sangha_expenses + other_income "
            "+ loan_approval_distribution",
            name="ck_resolution_total_matches_amounts",
        ),
    )
    op.create_index(
        "ix_resolution_records_sangha_id", TABLE, ["sangha_id"]
    )
    op.create_index(
        "ix_resolution_records_member_id", TABLE, ["member_id"]
    )


def _has_unique(columns):
    inspector = sa.inspect(op.get_bind())
    target = tuple(columns)
    if any(
        tuple(constraint.get("column_names") or ()) == target
        for constraint in inspector.get_unique_constraints(TABLE)
    ):
        return True
    return any(
        index.get("unique")
        and tuple(index.get("column_names") or ()) == target
        for index in inspector.get_indexes(TABLE)
    )


def _replace_legacy_unique_constraint():
    inspector = sa.inspect(op.get_bind())
    for constraint in inspector.get_unique_constraints(TABLE):
        if tuple(constraint.get("column_names") or ()) == LEGACY_KEY:
            op.drop_constraint(constraint["name"], TABLE, type_="unique")

    inspector = sa.inspect(op.get_bind())
    for index in inspector.get_indexes(TABLE):
        if (
            index.get("unique")
            and tuple(index.get("column_names") or ()) == LEGACY_KEY
        ):
            op.drop_index(index["name"], table_name=TABLE)


def _ensure_resolution_foreign_key(columns, referred_table, referred_columns, ondelete):
    inspector = sa.inspect(op.get_bind())
    for foreign_key in inspector.get_foreign_keys(TABLE):
        options = foreign_key.get("options") or {}
        if (
            tuple(foreign_key.get("constrained_columns") or ()) == tuple(columns)
            and foreign_key.get("referred_table") == referred_table
            and tuple(foreign_key.get("referred_columns") or ())
            == tuple(referred_columns)
            and options.get("ondelete") == ondelete
        ):
            return

    name = "fk_resolution_records_" + "_".join(columns)
    op.create_foreign_key(
        name,
        TABLE,
        referred_table,
        list(columns),
        list(referred_columns),
        ondelete=ondelete,
    )


def _ensure_resolution_index(name, columns):
    inspector = sa.inspect(op.get_bind())
    if any(index.get("name") == name for index in inspector.get_indexes(TABLE)):
        return
    op.create_index(name, TABLE, list(columns))


def _ensure_resolution_constraint(name, sqltext):
    inspector = sa.inspect(op.get_bind())
    checks = {
        constraint.get("name")
        for constraint in inspector.get_check_constraints(TABLE)
    }
    if name not in checks:
        op.create_check_constraint(name, TABLE, sqltext)


def _upgrade_existing_resolution_table():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"]: column for column in inspector.get_columns(TABLE)}
    required_existing_columns = {
        "id",
        "sangha_id",
        "member_id",
        "created_by",
        "updated_by",
        "created_at",
        "updated_at",
    }
    missing_columns = required_existing_columns - columns.keys()
    if missing_columns:
        raise RuntimeError(
            "Cannot upgrade resolution_records; required legacy columns are missing: "
            + ", ".join(sorted(missing_columns))
        )

    legacy_text = columns.get("resolution_text")
    if (
        legacy_text
        and not legacy_text["nullable"]
        and legacy_text["default"] is None
    ):
        op.alter_column(
            TABLE,
            "resolution_text",
            existing_type=legacy_text["type"],
            existing_nullable=False,
            server_default=sa.text("''"),
        )

    date_column = columns.get("transaction_date")
    if date_column is None:
        op.add_column(
            TABLE, sa.Column("transaction_date", sa.Date(), nullable=True)
        )
        if "resolution_date" in columns:
            op.execute(
                sa.text(
                    "UPDATE resolution_records "
                    "SET transaction_date = resolution_date "
                    "WHERE transaction_date IS NULL AND resolution_date IS NOT NULL"
                )
            )
    elif not isinstance(date_column["type"], sa.Date) or isinstance(
        date_column["type"], sa.DateTime
    ):
        op.alter_column(
            TABLE,
            "transaction_date",
            existing_type=date_column["type"],
            type_=sa.Date(),
            postgresql_using="transaction_date::date",
        )

    missing_date_ids = bind.execute(
        sa.text(
            "SELECT id FROM resolution_records "
            "WHERE transaction_date IS NULL ORDER BY id"
        )
    ).scalars().all()
    if missing_date_ids:
        print(
            "WARNING: resolution_records rows have no recoverable transaction date; "
            "transaction_date remains nullable. Recover dates from authoritative "
            "source records before making it NOT NULL. Row IDs: "
            + ", ".join(str(record_id) for record_id in missing_date_ids)
        )

    for name in AMOUNT_COLUMNS:
        inspector = sa.inspect(op.get_bind())
        existing = next(
            (
                column
                for column in inspector.get_columns(TABLE)
                if column["name"] == name
            ),
            None,
        )
        if existing is None:
            raise RuntimeError(
                f"Cannot safely migrate resolution_records: required monetary "
                f"column {name!r} is missing. No historical amount will be "
                "invented; map it from an authoritative source before rerunning."
            )
        if not (
            isinstance(existing["type"], sa.Numeric)
            and existing["type"].precision == 12
            and existing["type"].scale == 2
        ):
            raise RuntimeError(
                f"Cannot safely migrate resolution_records.{name}: expected NUMERIC(12, 2), "
                f"found {existing['type']}."
            )
        if existing["nullable"]:
            null_ids = bind.execute(
                sa.text(
                    f'SELECT id FROM resolution_records WHERE "{name}" IS NULL '
                    "ORDER BY id"
                )
            ).scalars().all()
            if null_ids:
                raise RuntimeError(
                    f"Cannot require resolution_records.{name}: NULL values exist "
                    "for row IDs "
                    + ", ".join(str(record_id) for record_id in null_ids)
                    + ". Recover the original amounts before rerunning."
                )
            op.alter_column(
                TABLE,
                name,
                existing_type=existing["type"],
                existing_nullable=True,
                nullable=False,
            )

    inspector = sa.inspect(op.get_bind())
    total_column = next(
        (
            column
            for column in inspector.get_columns(TABLE)
            if column["name"] == TOTAL_COLUMN
        ),
        None,
    )
    amount_sum = " + ".join(AMOUNT_COLUMNS)
    if total_column is None:
        op.add_column(
            TABLE,
            sa.Column(TOTAL_COLUMN, sa.Numeric(12, 2), nullable=True),
        )
        op.execute(
            sa.text(
                f"UPDATE resolution_records SET {TOTAL_COLUMN} = {amount_sum}"
            )
        )
        op.alter_column(
            TABLE,
            TOTAL_COLUMN,
            existing_type=sa.Numeric(12, 2),
            existing_nullable=True,
            nullable=False,
        )
    else:
        if not (
            isinstance(total_column["type"], sa.Numeric)
            and total_column["type"].precision == 12
            and total_column["type"].scale == 2
        ):
            raise RuntimeError(
                "Cannot safely migrate resolution_records.total_amount_transaction: "
                f"expected NUMERIC(12, 2), found {total_column['type']}."
            )
        null_total_ids = bind.execute(
            sa.text(
                "SELECT id FROM resolution_records "
                "WHERE total_amount_transaction IS NULL ORDER BY id"
            )
        ).scalars().all()
        if null_total_ids:
            raise RuntimeError(
                "Cannot require resolution_records.total_amount_transaction: "
                "NULL values exist for row IDs "
                + ", ".join(str(record_id) for record_id in null_total_ids)
                + ". Recover or calculate totals from authoritative component "
                "amounts before rerunning."
            )
        mismatch_ids = bind.execute(
            sa.text(
                f"SELECT id FROM resolution_records "
                f"WHERE total_amount_transaction IS DISTINCT FROM ({amount_sum}) "
                "ORDER BY id"
            )
        ).scalars().all()
        if mismatch_ids:
            raise RuntimeError(
                "Existing resolution totals do not match their component amounts "
                "for row IDs "
                + ", ".join(str(record_id) for record_id in mismatch_ids)
                + ". Existing monetary values were not changed."
            )
        if total_column["nullable"]:
            op.alter_column(
                TABLE,
                TOTAL_COLUMN,
                existing_type=total_column["type"],
                existing_nullable=True,
                nullable=False,
            )

    _replace_legacy_unique_constraint()
    if not _has_unique(DATE_KEY):
        op.create_unique_constraint(
            "uq_resolution_date_sangha_member", TABLE, list(DATE_KEY)
        )

    _ensure_resolution_foreign_key(
        ("sangha_id",), "sanghas", ("id",), "CASCADE"
    )
    _ensure_resolution_foreign_key(
        ("member_id",), "users", ("id",), "CASCADE"
    )
    _ensure_resolution_foreign_key(
        ("created_by",), "users", ("id",), None
    )
    _ensure_resolution_foreign_key(
        ("updated_by",), "users", ("id",), None
    )
    _ensure_resolution_index("ix_resolution_records_sangha_id", ("sangha_id",))
    _ensure_resolution_index("ix_resolution_records_member_id", ("member_id",))
    _ensure_resolution_constraint(
        "ck_resolution_amounts_nonnegative",
        "savings_amount >= 0 AND sangha_loan >= 0 AND service_charges >= 0 "
        "AND loan_repayment >= 0 AND sangha_expenses >= 0 AND other_income >= 0 "
        "AND loan_approval_distribution >= 0 AND total_amount_transaction >= 0",
    )
    _ensure_resolution_constraint(
        "ck_resolution_total_matches_amounts",
        "total_amount_transaction = savings_amount + sangha_loan + service_charges "
        "+ loan_repayment + sangha_expenses + other_income "
        "+ loan_approval_distribution",
    )


def upgrade():
    if not sa.inspect(op.get_bind()).has_table(TABLE):
        _create_resolution_table()
        return
    _upgrade_existing_resolution_table()


def downgrade():
    if sa.inspect(op.get_bind()).has_table(TABLE):
        raise RuntimeError(
            "Refusing to downgrade resolution_records because this would remove "
            "schema used by existing records."
        )
