"""Square payment integration layer."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Optional

from .config import SquareConfig

try:
    from square.client import Client
except Exception:  # pragma: no cover - optional dependency
    Client = None  # type: ignore


@dataclass
class SquarePaymentProcessor:
    """Handles payments using Square's Payments API."""

    config: SquareConfig
    client: Optional["Client"] = None

    def _ensure_client(self) -> "Client":  # pragma: no cover - thin wrapper
        if self.client:
            return self.client
        if Client is None:
            raise RuntimeError(
                "square Python SDK is not installed. Install dependencies or run 'pip install -r requirements.txt'."
            )
        self.client = Client(access_token=self.config.access_token)
        return self.client

    def charge(self, amount: float, source_id: str, idempotency_key: Optional[str] = None) -> str:
        """Create a payment in Square and return the payment identifier.

        Parameters
        ----------
        amount:
            The total amount to charge in the business's currency.
        source_id:
            The payment token (e.g., a card nonce produced by Square's reader/SDK).
        idempotency_key:
            Optional unique identifier to prevent duplicate charges. If omitted, a
            random key is generated.
        """

        client = self._ensure_client()
        key = idempotency_key or uuid.uuid4().hex
        body = {
            "idempotency_key": key,
            "amount_money": {"amount": int(round(amount * 100)), "currency": "USD"},
            "source_id": source_id,
            "location_id": self.config.location_id,
        }
        response = client.payments.create_payment(body)
        if response.is_error():  # pragma: no cover - network
            raise RuntimeError(response.errors)  # type: ignore[arg-type]
        payment_id = response.body["payment"]["id"]
        return str(payment_id)
