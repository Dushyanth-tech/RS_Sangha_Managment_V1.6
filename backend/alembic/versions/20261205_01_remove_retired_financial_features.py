"""Remove retired attendance, contribution, loan, and emergency-fund storage."""
from alembic import op
import sqlalchemy as sa


revision = "20261205_01"
down_revision = "20261204_02"
branch_labels = None
depends_on = None


DROP_ORDER = (
    "attendance_records",
    "attendance_sessions",
    "fund_payments",
    "fund_repayments",
    "fund_transactions",
    "fund_requests",
    "loan_repayments",
    "loans",
    "weekly_payment_attempts",
    "razorpay_webhook_events",
    "contributions",
    "member_savings_transactions",
    "member_bank_balance_snapshots",
    "member_available_balance_snapshots",
    "sangha_report_settings",
)

REMOVED_PREFERENCE_COLUMNS = (
    "payment_reminders",
    "attendance_notifications",
    "emergency_request_updates",
    "loan_repayment_reminders",
)


def _drop_columns_if_present(table_name: str, column_names: tuple[str, ...]) -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return

    existing = {column["name"] for column in inspector.get_columns(table_name)}
    to_drop = [name for name in column_names if name in existing]
    if to_drop:
        with op.batch_alter_table(table_name) as batch_op:
            for name in to_drop:
                batch_op.drop_column(name)


def _drop_unused_enum_types(bind) -> None:
    if bind.dialect.name != "postgresql":
        return

    inspector = sa.inspect(bind)
    remaining_tables = set(inspector.get_table_names())
    enums = {enum["name"]: enum for enum in inspector.get_enums()}
    for enum_name in ("fundrequeststatus", "loanstatus"):
        enum = enums.get(enum_name)
        if not enum:
            continue

        for table_name in remaining_tables:
            if any(
                getattr(column["type"], "name", None) == enum_name
                for column in inspector.get_columns(table_name)
            ):
                raise RuntimeError(
                    f"Cannot remove enum {enum_name}: it is still used by {table_name}."
                )

        preparer = bind.dialect.identifier_preparer
        schema = enum.get("schema")
        qualified_name = (
            f"{preparer.quote_schema(schema)}.{preparer.quote(enum_name)}"
            if schema
            else preparer.quote(enum_name)
        )
        op.execute(sa.text(f"DROP TYPE {qualified_name}"))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    targets = existing_tables.intersection(DROP_ORDER)

    for table_name in existing_tables - targets:
        for foreign_key in inspector.get_foreign_keys(table_name):
            referenced_table = foreign_key.get("referred_table")
            if referenced_table in targets:
                raise RuntimeError(
                    f"Cannot remove retired tables: {table_name} references "
                    f"{referenced_table}, which is not in the cleanup drop set."
                )

    _drop_columns_if_present(
        "user_notification_preferences", REMOVED_PREFERENCE_COLUMNS
    )
    _drop_columns_if_present(
        "sangha_savings_accounts", ("razorpay_linked_account_id",)
    )

    for table_name in DROP_ORDER:
        if table_name in targets:
            op.drop_table(table_name)
    _drop_unused_enum_types(bind)


def downgrade() -> None:
    raise RuntimeError(
        "This migration removes historical records. Restore the pre-migration "
        "database backup to reverse it; recreating empty tables would not restore data."
    )
