"""Google Sheets persistence layer for the POS system."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from .config import GoogleSheetsConfig
from .models import InventoryRecord, Item, SaleTransaction

try:
    import gspread
    from google.oauth2.service_account import Credentials
except Exception:  # pragma: no cover - optional dependency
    gspread = None  # type: ignore
    Credentials = None  # type: ignore


@dataclass
class GoogleSheetsBackend:
    """Abstraction around Google Sheets as a persistence layer."""

    config: GoogleSheetsConfig
    client: Optional["gspread.Client"] = None

    def _ensure_client(self) -> "gspread.Client":  # pragma: no cover - thin wrapper
        if self.client:
            return self.client
        if gspread is None:
            raise RuntimeError(
                "gspread is not installed. Install dependencies or run 'pip install -r requirements.txt'."
            )
        if self.config.service_account_file:
            creds = Credentials.from_service_account_file(self.config.service_account_file)
        else:
            creds = Credentials.from_service_account_info({})  # type: ignore[arg-type]
        scoped_creds = creds.with_scopes(
            [
                "https://www.googleapis.com/auth/spreadsheets",
                "https://www.googleapis.com/auth/drive",
            ]
        )
        self.client = gspread.authorize(scoped_creds)
        return self.client

    # Public API -----------------------------------------------------------------
    def fetch_items(self) -> Dict[str, Item]:
        sheet = self._ensure_client().open_by_key(self.config.spreadsheet_id)[
            self.config.items_sheet
        ]
        rows = sheet.get_all_records()
        items: Dict[str, Item] = {}
        for row in rows:
            sku = str(row["SKU"]).strip()
            if not sku:
                continue
            items[sku] = Item(
                sku=sku,
                name=row.get("Name", ""),
                category=row.get("Category", ""),
                size=row.get("Size", ""),
                price=float(row.get("Price", 0)),
            )
        return items

    def fetch_inventory(self) -> Dict[str, Dict[str, InventoryRecord]]:
        sheet = self._ensure_client().open_by_key(self.config.spreadsheet_id)[
            self.config.inventory_sheet
        ]
        rows = sheet.get_all_records()
        inventory: Dict[str, Dict[str, InventoryRecord]] = {}
        for row in rows:
            location_id = str(row["Location"]).strip()
            sku = str(row["SKU"]).strip()
            if not location_id or not sku:
                continue
            location_inventory = inventory.setdefault(location_id, {})
            location_inventory[sku] = InventoryRecord(
                sku=sku,
                location_id=location_id,
                on_hand=int(row.get("OnHand", 0)),
                target=int(row.get("Target", 0)) if row.get("Target") else None,
            )
        return inventory

    def update_inventory(self, records: Iterable[InventoryRecord]) -> None:  # pragma: no cover - network
        sheet = self._ensure_client().open_by_key(self.config.spreadsheet_id)[
            self.config.inventory_sheet
        ]
        rows = sheet.get_all_records()
        # Build lookup for row index
        row_lookup = {
            (str(row["Location"]).strip(), str(row["SKU"]).strip()): idx
            for idx, row in enumerate(rows, start=2)
        }
        updates: List[List] = []
        for record in records:
            key = (record.location_id, record.sku)
            row_idx = row_lookup.get(key)
            if row_idx is None:
                updates.append(
                    [record.location_id, record.sku, record.on_hand, record.target or ""]
                )
            else:
                sheet.update_cell(row_idx, 3, record.on_hand)
                sheet.update_cell(row_idx, 4, record.target or "")
        if updates:
            sheet.append_rows(updates)

    def append_sale(self, sale: SaleTransaction) -> None:  # pragma: no cover - network
        sheet = self._ensure_client().open_by_key(self.config.spreadsheet_id)[
            self.config.sales_sheet
        ]
        for line in sale.items:
            sheet.append_row(
                [
                    sale.id,
                    sale.location_id,
                    sale.created_at.isoformat(),
                    line.sku,
                    line.quantity,
                    line.price,
                    line.subtotal,
                    sale.total,
                    sale.payment_reference or "",
                ]
            )
