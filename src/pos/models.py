"""Domain models for the POS system."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Item:
    """Represents a sellable item."""

    sku: str
    name: str
    category: str
    size: str
    price: float


@dataclass
class InventoryRecord:
    """Inventory information for a specific item at a location."""

    sku: str
    location_id: str
    on_hand: int
    target: Optional[int] = None

    def adjust(self, delta: int) -> None:
        """Adjust inventory levels by ``delta`` units."""

        self.on_hand += delta
        if self.on_hand < 0:
            raise ValueError(
                f"Inventory for SKU {self.sku} at {self.location_id} cannot be negative"
            )


@dataclass
class SaleLineItem:
    """Line item for a sale."""

    sku: str
    quantity: int
    price: float

    @property
    def subtotal(self) -> float:
        return round(self.quantity * self.price, 2)


@dataclass
class SaleTransaction:
    """Represents a sale that occurred at a location."""

    id: str
    location_id: str
    created_at: datetime
    items: List[SaleLineItem] = field(default_factory=list)
    payment_reference: Optional[str] = None

    @property
    def total(self) -> float:
        return round(sum(item.subtotal for item in self.items), 2)


@dataclass
class RestockPlan:
    """Represents a plan to move inventory from the warehouse to locations."""

    warehouse_location_id: str
    suggestions: Dict[str, Dict[str, int]]  # location -> sku -> qty

    def for_location(self, location_id: str) -> Dict[str, int]:
        return self.suggestions.get(location_id, {})
