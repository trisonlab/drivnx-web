"""Connecting an XLSX workbook in a real browser on the installed wheel, DRIVN-60 AC-01 (DRIVN-66)."""

from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from ..conftest import StartDrivnX
from ..integration.test_xlsx_sources import sales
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
