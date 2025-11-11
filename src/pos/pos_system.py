"""High-level orchestration for the POS system."""
from __future__ import annotations

from typing import Iterable, Mapping, Optional

from .config import POSConfig
from .google_sheets_backend import GoogleSheetsBackend
from .inventory_manager import InventoryManager
from .models import InventoryRecord, RestockPlan, SaleTransaction
from .payment import SquarePaymentProcessor


class PointOfSaleSystem:
    """Coordinates the persistence, inventory logic, and payments."""

    def __init__(self, config: POSConfig) -> None:
        self.config = config
        self.backend = GoogleSheetsBackend(config.google_sheets)
        items = self.backend.fetch_items()
        inventory = self.backend.fetch_inventory()
        self.manager = InventoryManager(
            warehouse_location_id=config.warehouse_location_id,
            items=items,
            inventory=inventory,
        )
        self.payment_processor: Optional[SquarePaymentProcessor]
        if config.square:
            self.payment_processor = SquarePaymentProcessor(config.square)
        else:
            self.payment_processor = None

    # Inventory operations -------------------------------------------------------
    def get_inventory(self, location_id: str) -> Mapping[str, InventoryRecord]:
        return self.manager.get_inventory(location_id)

    def calculate_restock_plan(self) -> RestockPlan:
        return self.manager.calculate_restock_plan()

    def apply_restock_plan(self, plan: RestockPlan) -> None:
        self.manager.record_restock_plan(plan)
        # Persist inventory updates for all affected locations
        records = []
        for location_id, sku_map in plan.suggestions.items():
            for sku in sku_map:
                records.append(self.manager.inventory[location_id][sku])
        for sku in {sku for sku_map in plan.suggestions.values() for sku in sku_map}:
            warehouse_records = self.manager.inventory[self.config.warehouse_location_id]
            records.append(warehouse_records[sku])
        self.backend.update_inventory(records)

    # Sales ---------------------------------------------------------------------
    def record_sale(
        self,
        location_id: str,
        line_items: Iterable[Mapping[str, int]],
        payment_source_id: Optional[str] = None,
    ) -> SaleTransaction:
        line_items = list(line_items)
        payment_reference: Optional[str] = None
        if self.payment_processor and payment_source_id:
            payment_reference = self.payment_processor.charge(
                amount=sum(
                    self.manager.get_item(line["sku"]).price * int(line["quantity"])
                    for line in line_items
                ),
                source_id=payment_source_id,
            )
        sale = self.manager.record_sale(location_id, line_items, payment_reference)
        # Persist inventory updates for SKUs sold at the location
        records = [self.manager.inventory[location_id][line["sku"]] for line in line_items]
        self.backend.update_inventory(records)
        self.backend.append_sale(sale)
        return sale
