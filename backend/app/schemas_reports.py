from decimal import Decimal

from pydantic import BaseModel, Field, model_validator


AMOUNT_FIELDS = (
    "savings_amount",
    "sangha_loan",
    "service_charges",
    "loan_repayment",
    "sangha_expenses",
    "other_income",
    "loan_approval_distribution",
)


class ResolutionRecordUpdate(BaseModel):
    savings_amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    sangha_loan: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    service_charges: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    loan_repayment: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    sangha_expenses: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    other_income: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    loan_approval_distribution: Decimal = Field(
        ge=0, max_digits=12, decimal_places=2
    )

    @model_validator(mode="after")
    def validate_total_amount(self):
        total = sum(
            (getattr(self, field) for field in AMOUNT_FIELDS), Decimal("0.00")
        )
        if total > Decimal("9999999999.99"):
            raise ValueError("The total amount exceeds the supported limit.")
        return self
