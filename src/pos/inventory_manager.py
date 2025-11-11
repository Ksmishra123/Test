"""Business logic for managing inventory across locations."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Iterable, List, Mapping, MutableMapping, Optional

from .models import (
    InventoryRecord,
    Item,
    RestockPlan,
    SaleLineItem,
    SaleTransaction,
)


@dataclass
class InventoryManager:
    """Coordinates inventory data across locations and warehouse."""

    warehouse_location_id: str
    items: Dict[str, Item]
    inventory: MutableMapping[str, MutableMapping[str, InventoryRecord]]
    sales: List[SaleTransaction] = field(default_factory=list)

    def get_item(self, sku: str) -> Item:
        try:
            return self.items[sku]
        except KeyError as exc:  # pragma: no cover - simple guard
            raise KeyError(f"Unknown SKU: {sku}") from exc

    def get_inventory(self, location_id: str) -> Dict[str, InventoryRecord]:
        return dict(self.inventory.get(location_id, {}))

    def record_sale(
        self,
        location_id: str,
        items: Iterable[Mapping[str, int]],
        payment_reference: Optional[str] = None,
    ) -> SaleTransaction:
        """Record a sale, adjust inventory, and return the created transaction."""

        line_items: List[SaleLineItem] = []
        for line in items:
            sku = line["sku"]
            quantity = int(line["quantity"])
            product = self.get_item(sku)
            inventory_record = self.inventory.setdefault(location_id, {}).setdefault(
                sku,
                InventoryRecord(sku=sku, location_id=location_id, on_hand=0),
            )
            if inventory_record.on_hand < quantity:
                raise ValueError(
                    f"Insufficient stock for SKU {sku} at {location_id}: "
                    f"requested {quantity}, available {inventory_record.on_hand}"
                )
            inventory_record.adjust(-quantity)
            line_items.append(
                SaleLineItem(sku=sku, quantity=quantity, price=product.price)
            )

        transaction = SaleTransaction(
            id=f"SALE-{len(self.sales)+1:06d}",
            location_id=location_id,
            created_at=datetime.utcnow(),
            items=line_items,
            payment_reference=payment_reference,
        )
        self.sales.append(transaction)
        return transaction

    def apply_restock(self, location_id: str, adjustments: Mapping[str, int]) -> None:
        """Apply restocking adjustments from the warehouse to a location."""

        warehouse_inventory = self.inventory.setdefault(self.warehouse_location_id, {})
        location_inventory = self.inventory.setdefault(location_id, {})
        for sku, qty in adjustments.items():
            if qty <= 0:
                continue
            warehouse_record = warehouse_inventory.setdefault(
                sku, InventoryRecord(sku=sku, location_id=self.warehouse_location_id, on_hand=0)
            )
            if warehouse_record.on_hand < qty:
                raise ValueError(
                    f"Not enough stock in warehouse for SKU {sku}. Requested {qty}, "
                    f"available {warehouse_record.on_hand}."
                )
            warehouse_record.adjust(-qty)
            location_record = location_inventory.setdefault(
                sku, InventoryRecord(sku=sku, location_id=location_id, on_hand=0)
            )
            location_record.adjust(qty)

    def calculate_restock_plan(self) -> RestockPlan:
        """Suggest how many units to send from warehouse to each location."""

        warehouse_inventory = self.inventory.get(self.warehouse_location_id, {})
        suggestions: Dict[str, Dict[str, int]] = defaultdict(dict)
        for location_id, records in self.inventory.items():
            if location_id == self.warehouse_location_id:
                continue
            for sku, record in records.items():
                if record.target is None:
                    continue
                needed = max(record.target - record.on_hand, 0)
                if needed <= 0:
                    continue
                warehouse_record = warehouse_inventory.get(sku)
                warehouse_on_hand = warehouse_record.on_hand if warehouse_record else 0
                allocation = min(needed, warehouse_on_hand)
                if allocation > 0:
                    suggestions[location_id][sku] = allocation
        return RestockPlan(
            warehouse_location_id=self.warehouse_location_id,
            suggestions=dict(suggestions),
        )

    def record_restock_plan(self, plan: RestockPlan) -> None:
        """Apply the suggested restock plan to the in-memory inventory."""

        for location_id, sku_map in plan.suggestions.items():
            self.apply_restock(location_id, sku_map)
