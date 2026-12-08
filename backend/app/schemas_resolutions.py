from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class ResolutionRow(BaseModel):
    id: int | None = Field(default=None, gt=0)
    transaction_date: date
    sangha_id: int = Field(gt=0)
    member_id: int = Field(gt=0)
    savings_amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    sangha_loan: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    service_charges: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    loan_repayment: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    sangha_expenses: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    other_income: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    loan_approval_distribution: Decimal = Field(
        ge=0, max_digits=12, decimal_places=2
    )
    total_amount_transaction: Decimal = Field(
        ge=0, max_digits=12, decimal_places=2
    )


class ResolutionBatch(BaseModel):
    rows: list[ResolutionRow] = Field(min_length=1)
