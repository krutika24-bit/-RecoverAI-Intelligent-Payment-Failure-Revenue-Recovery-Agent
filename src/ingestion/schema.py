"""
Data schema for RecoverAI transactions.

A "Transaction" represents a single payment attempt (successful, failed,
or pending) that RecoverAI may need to reason about for revenue recovery.
"""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class PaymentStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"
    PENDING = "pending"


class FailureCode(str, Enum):
    INSUFFICIENT_FUNDS = "insufficient_funds"
    CARD_EXPIRED = "card_expired"
    BANK_DECLINE = "bank_decline"
    NETWORK_ERROR = "network_error"
    FRAUD_SUSPECTED = "fraud_suspected"
    NONE = "none"  # used when status != failed


VALID_PAYMENT_METHODS = {"card", "upi", "netbanking", "wallet", "emi"}
VALID_CURRENCIES = {"INR", "USD", "EUR", "GBP"}


class Transaction(BaseModel):
    transaction_id: str
    customer_id: str
    amount: float = Field(gt=0, description="Transaction amount, must be positive")
    currency: str
    payment_method: str
    status: PaymentStatus
    failure_code: Optional[str] = None
    failure_reason: Optional[str] = None
    attempted_at: datetime
    retry_count: int = Field(default=0, ge=0)
    customer_tenure_days: int = Field(default=0, ge=0)
    previous_successful_payments: int = Field(default=0, ge=0)
    is_subscription: bool = False

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, v: str) -> str:
        v = v.strip().upper()
        return v

    @field_validator("payment_method")
    @classmethod
    def normalize_payment_method(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("failure_code")
    @classmethod
    def normalize_failure_code(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return v.strip().lower()
