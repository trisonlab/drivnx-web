"""Profiling a workbook's chosen sheets in a real browser, on the installed wheel, DRIVN-60 AC-11 and AC-14
(DRIVN-68)."""

from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from ..conftest import StartDrivnX
from ..integration.test_xlsx_profile import sales
from .test_accessibility import violations
from .test_connect_csv import connect, details_of, open_set_up_app


@pytest.fixture
def app(start_drivnx: StartDrivnX, page: Page) -> Page:
    open_set_up_app(page, start_drivnx("--no-browser").wait_for_launch().url)
    return page


def test_a_workbooks_chosen_sheets_are_profiled_with_their_values_and_earlier_runs(
    app: Page, tmp_path: Path
) -> None:
    # DRIVN-60/AC-11 and AC-14, with an automated accessibility check in each state.
    connect(app, sales(tmp_path, orders=300, customers=20))
    details = details_of(app, "sales.xlsx")
    details.get_by_role("checkbox", name="Choose Customers").check()
    details.get_by_role("button", name="Save selection").click()
    expect(details.get_by_role("status")).to_have_text("Selection saved.")
    profile = app.get_by_role("tabpanel", name="Profile")

    profile.get_by_role("button", name="Fast profile").click()

    orders = profile.get_by_role("table", name="Orders: the first 300 rows, not random")
    expect(orders).to_be_visible()
    expect(profile.get_by_role("table", name="Customers: the first 20 rows, not random")).to_be_visible()
    expect(orders.get_by_role("columnheader", name="Not fitting")).to_be_visible()
    assert violations(app) == []

    profile.get_by_role("button", name="Show values of amount in Orders").click()

    values = profile.get_by_role("region", name="Values in amount of Orders")
    expect(values).to_contain_text("from the first 300 rows, not random, and not saved.")
    expect(values.get_by_role("heading", name="Values in amount of Orders")).to_be_focused()
    assert violations(app) == []

    profile.get_by_role("button", name="Full profile").click()

    expect(profile.get_by_role("table", name="Orders: every row, 300 rows")).to_be_visible()
    runs = profile.get_by_role("list", name="Runs of this file").get_by_role("listitem")
    expect(runs).to_have_count(2)
    expect(runs.nth(0)).to_contain_text("of Orders, Customers")
    assert violations(app) == []
