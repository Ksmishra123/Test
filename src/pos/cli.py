"""Command line interface for the POS system."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .config import GoogleSheetsConfig, POSConfig, SquareConfig
from .models import RestockPlan
from .pos_system import PointOfSaleSystem


def load_config(config_path: Optional[Path]) -> POSConfig:
    if config_path is None:
        return POSConfig.from_env()
    data = json.loads(config_path.read_text())
    gs_data: Dict[str, str] = data["google_sheets"]
    sq_data = data.get("square")
    google_sheets = GoogleSheetsConfig(
        spreadsheet_id=gs_data["spreadsheet_id"],
        service_account_file=gs_data.get("service_account_file"),
        inventory_sheet=gs_data.get("inventory_sheet", "Inventory"),
        items_sheet=gs_data.get("items_sheet", "Items"),
        sales_sheet=gs_data.get("sales_sheet", "Sales"),
    )
    square = None
    if sq_data:
        square = SquareConfig(
            access_token=sq_data["access_token"],
            location_id=sq_data["location_id"],
        )
    return POSConfig(
        warehouse_location_id=data.get("warehouse_location_id", "WAREHOUSE"),
        google_sheets=google_sheets,
        square=square,
    )


def parse_items(items: Iterable[str]) -> List[Dict[str, int]]:
    result: List[Dict[str, int]] = []
    for entry in items:
        sku, _, qty_str = entry.partition(":")
        quantity = int(qty_str) if qty_str else 1
        result.append({"sku": sku, "quantity": quantity})
    return result


def prompt_items(system: PointOfSaleSystem, location_id: str) -> List[Dict[str, int]]:
    print(
        "Scan items using your barcode reader (or type SKU manually). "
        "Press enter on an empty line when finished."
    )
    items: Dict[str, int] = {}
    while True:
        raw = input("SKU (or blank to finish): ").strip()
        if not raw:
            break
        if raw.lower() == "undo":
            if items:
                sku, qty = items.popitem()
                print(f"Removed {sku} x{qty}")
            continue
        sku = raw
        quantity = 1
        if ":" in raw:
            sku, quantity_str = raw.split(":", 1)
            sku = sku.strip()
            quantity = int(quantity_str or 1)
        system.manager.get_item(sku)  # Validate SKU
        items[sku] = items.get(sku, 0) + quantity
        print(f"Added {sku} x{quantity} (total {items[sku]})")
    return [{"sku": sku, "quantity": qty} for sku, qty in items.items()]


def display_restock_plan(plan: RestockPlan) -> None:
    print("Restock Plan:")
    if not plan.suggestions:
        print("  No restocking required.")
        return
    for location_id, sku_map in plan.suggestions.items():
        print(f"  Location {location_id}:")
        for sku, qty in sku_map.items():
            print(f"    - {sku}: {qty}")


def cmd_sale(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    system = PointOfSaleSystem(config)
    if args.items:
        items = parse_items(args.items)
    else:
        items = prompt_items(system, args.location)
    sale = system.record_sale(
        location_id=args.location,
        line_items=items,
        payment_source_id=args.payment_source,
    )
    print(f"Recorded sale {sale.id} totaling ${sale.total:.2f}")
    if sale.payment_reference:
        print(f"Payment reference: {sale.payment_reference}")


def cmd_restock_plan(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    system = PointOfSaleSystem(config)
    plan = system.calculate_restock_plan()
    display_restock_plan(plan)


def cmd_restock_apply(args: argparse.Namespace) -> None:
    config = load_config(args.config)
    system = PointOfSaleSystem(config)
    plan = system.calculate_restock_plan()
    display_restock_plan(plan)
    if not plan.suggestions:
        print("Nothing to apply.")
        return
    if not args.yes:
        confirm = input("Apply this restock plan? [y/N]: ").strip().lower()
        if confirm != "y":
            print("Aborted.")
            return
    system.apply_restock_plan(plan)
    print("Restock applied and persisted to Google Sheets.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="POS system CLI")
    parser.add_argument(
        "--config",
        type=Path,
        help="Path to JSON configuration file. If omitted, environment variables are used.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sale = sub.add_parser("sale", help="Record a sale at a location")
    sale.add_argument("--location", required=True, help="Location identifier")
    sale.add_argument(
        "--items",
        nargs="*",
        help="Line items as SKU or SKU:qty. If omitted, an interactive prompt is used.",
    )
    sale.add_argument(
        "--payment-source",
        help="Square payment source token (e.g., nonce from POS reader).",
    )
    sale.set_defaults(func=cmd_sale)

    restock_plan = sub.add_parser("restock-plan", help="Display restock suggestions")
    restock_plan.set_defaults(func=cmd_restock_plan)

    restock_apply = sub.add_parser("restock-apply", help="Apply restock suggestions")
    restock_apply.add_argument("-y", "--yes", action="store_true", help="Skip confirmation")
    restock_apply.set_defaults(func=cmd_restock_apply)

    return parser


def main(argv: Optional[List[str]] = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":  # pragma: no cover
    main()
