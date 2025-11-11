from __future__ import annotations

from pos.inventory_manager import InventoryManager
from pos.models import InventoryRecord, Item


def build_manager():
    items = {
        "SKU1": Item(sku="SKU1", name="Shirt", category="Apparel", size="M", price=20.0),
        "SKU2": Item(sku="SKU2", name="Pants", category="Apparel", size="32", price=30.0),
    }
    inventory = {
        "WAREHOUSE": {
            "SKU1": InventoryRecord(sku="SKU1", location_id="WAREHOUSE", on_hand=50),
            "SKU2": InventoryRecord(sku="SKU2", location_id="WAREHOUSE", on_hand=10),
        },
        "STORE1": {
            "SKU1": InventoryRecord(sku="SKU1", location_id="STORE1", on_hand=5, target=10),
            "SKU2": InventoryRecord(sku="SKU2", location_id="STORE1", on_hand=3, target=5),
        },
    }
    return InventoryManager(
        warehouse_location_id="WAREHOUSE",
        items=items,
        inventory=inventory,
    )


def test_record_sale_decrements_inventory():
    manager = build_manager()
    sale = manager.record_sale("STORE1", [{"sku": "SKU1", "quantity": 2}])
    assert sale.total == 40.0
    assert manager.inventory["STORE1"]["SKU1"].on_hand == 3


def test_calculate_restock_plan_uses_targets():
    manager = build_manager()
    plan = manager.calculate_restock_plan()
    assert plan.suggestions["STORE1"] == {"SKU1": 5, "SKU2": 2}


def test_apply_restock_respects_warehouse_stock():
    manager = build_manager()
    # Reduce warehouse stock so SKU2 only has 1 unit available
    manager.inventory["WAREHOUSE"]["SKU2"].on_hand = 1
    plan = manager.calculate_restock_plan()
    assert plan.suggestions["STORE1"] == {"SKU1": 5, "SKU2": 1}


def test_apply_restock_updates_both_locations():
    manager = build_manager()
    plan = manager.calculate_restock_plan()
    manager.record_restock_plan(plan)
    assert manager.inventory["STORE1"]["SKU1"].on_hand == 10
    assert manager.inventory["WAREHOUSE"]["SKU1"].on_hand == 45
