"""Connecting an XLSX workbook and correcting a sheet in a real browser on the installed wheel, DRIVN-60 AC-01
(DRIVN-66), AC-03 and AC-04 (DRIVN-67)."""

from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from ..conftest import StartDrivnX
from ..integration.test_xlsx_sheets_api import sheet_data
from ..integration.test_xlsx_sources import sales
from ..xlsx_writer import workbook
from .test_accessibility import violations
from .test_connect_csv import connect, details_of, open_set_up_app


@pytest.fixture
def app(start_drivnx: StartDrivnX, page: Page) -> Page:
    open_set_up_app(page, start_drivnx("--no-browser").wait_for_launch().url)
    return page


def test_connecting_a_workbook_lists_its_sheets_and_chooses_the_first_visible_one(
    app: Page, tmp_path: Path
) -> None:
    # DRIVN-60/AC-01
    connect(app, sales(tmp_path))

    explorer = app.get_by_role("navigation", name="Data Explorer")
    expect(explorer.get_by_role("button", name="sales.xlsx", exact=True)).to_be_visible()
    expect(explorer.locator(".column-list li")).to_have_text(["Orders", "Customers (hidden)"])
    details = details_of(app, "sales.xlsx")
    expect(details.get_by_role("checkbox")).to_have_count(2)
    expect(details.get_by_role("checkbox", name="Choose Orders")).to_be_checked()
    expect(details.get_by_role("checkbox", name="Choose Customers")).not_to_be_checked()
    expect(details.get_by_text("Trend")).to_have_count(0)
    assert violations(app) == []


def q3_sales(directory: Path) -> Path:
    """AC-03's sheet: the title "Q3 sales" in A1, and its table in B3:F200, whose Amount column holds AC-04's 10,
    12.5, n/a and 7 before its other numbers."""
    amounts: list[object] = [10, 12.5, "n/a", 7]
    rows: dict[int, dict[str, object]] = {
        1: {"A": "Q3 sales"},
        3: {"B": "region", "C": "month", "D": "units", "E": "Amount", "F": "rep"},
    }
    for number in range(4, 201):
        rows[number] = {
            "B": f"Region {number}",
            "C": "July",
            "D": number,
            "E": amounts[number - 4] if number < 8 else number * 10,
            "F": f"Rep {number}",
        }
    return workbook(
        directory / "data" / "q3.xlsx",
        [("Sales", "worksheet", None)],
        content={"Sales": sheet_data("A1:F200", rows)},
    )


def test_correcting_a_sheets_range_and_header_shows_its_table(app: Page, tmp_path: Path) -> None:
    # DRIVN-60/AC-03 and DRIVN-60/AC-04
    console_errors: list[str] = []
    app.on("console", lambda message: message.type == "error" and console_errors.append(message.text))
    connect(app, q3_sales(tmp_path))
    details = details_of(app, "q3.xlsx")
    details.get_by_role("button", name="Sales", exact=True).click()
    sheet = details.get_by_role("region", name="Sales", exact=True)
    columns = sheet.get_by_role("table", name="Columns")
    # Found by DrivnX: A1:F200, whose first row isn't all text, so it isn't a header. Column E holds the text
    # Amount and n/a among its numbers.
    range_field = sheet.get_by_role("textbox", name="Range")
    expect(range_field).to_have_value("A1:F200")
    expect(sheet.get_by_text("Worked out automatically")).to_be_visible()
    expect(columns.get_by_role("row", name="column4 Mixed values, read as text number")).to_be_visible()

    range_field.fill("B3:F200")
    sheet.get_by_role("checkbox", name="The first row holds column names").check()
    sheet.get_by_role("button", name="Save settings").click()

    expect(sheet.get_by_text("Settings saved. The columns and preview now use them.")).to_be_visible()
    expect(columns.locator("tbody tr td:first-child")).to_have_text(["region", "month", "units", "Amount", "rep"])
    expect(columns.get_by_role("row", name="Amount Mixed values, read as text number")).to_be_visible()
    preview = sheet.get_by_role("table", name="Preview")
    expect(preview.get_by_role("columnheader")).to_have_text(["region", "month", "units", "Amount", "rep"])
    expect(preview.locator("tbody tr").first.get_by_role("cell")).to_have_text(
        ["Region 4", "July", "4", "10", "Rep 4"]
    )
    expect(range_field).to_have_value("B3:F200")
    expect(sheet.get_by_text("Worked out automatically")).to_have_count(0)
    assert violations(app) == []
    assert console_errors == []
