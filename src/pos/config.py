"""Configuration handling for the POS system."""
from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Optional


@dataclass
class GoogleSheetsConfig:
    spreadsheet_id: str
    service_account_file: Optional[str] = None
    inventory_sheet: str = "Inventory"
    items_sheet: str = "Items"
    sales_sheet: str = "Sales"


@dataclass
class SquareConfig:
    access_token: str
    location_id: str


@dataclass
class POSConfig:
    warehouse_location_id: str
    google_sheets: GoogleSheetsConfig
    square: Optional[SquareConfig] = None

    @classmethod
    def from_env(cls) -> "POSConfig":
        spreadsheet_id = os.environ["GOOGLE_SHEETS_SPREADSHEET_ID"]
        warehouse_location = os.environ.get("WAREHOUSE_LOCATION_ID", "WAREHOUSE")
        service_account_file = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
        gs_config = GoogleSheetsConfig(
            spreadsheet_id=spreadsheet_id,
            service_account_file=service_account_file,
            inventory_sheet=os.environ.get("GOOGLE_SHEETS_INVENTORY_SHEET", "Inventory"),
            items_sheet=os.environ.get("GOOGLE_SHEETS_ITEMS_SHEET", "Items"),
            sales_sheet=os.environ.get("GOOGLE_SHEETS_SALES_SHEET", "Sales"),
        )

        square_token = os.environ.get("SQUARE_ACCESS_TOKEN")
        square_location = os.environ.get("SQUARE_LOCATION_ID")
        square_config = None
        if square_token and square_location:
            square_config = SquareConfig(
                access_token=square_token,
                location_id=square_location,
            )

        return cls(
            warehouse_location_id=warehouse_location,
            google_sheets=gs_config,
            square=square_config,
        )
