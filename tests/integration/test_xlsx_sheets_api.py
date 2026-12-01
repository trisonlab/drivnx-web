"""A chosen sheet's details, rows and corrected settings through the API, DRIVN-60 AC-02, AC-03, AC-04, AC-05,
AC-10, AC-26 and AC-27 (DRIVN-67)."""

import os
import sqlite3
import threading
import zipfile
from pathlib import Path

import pytest
from artifacts.sources import StoredField, save_sheet_settings
from fastapi.testclient import TestClient

from ..conftest import posix_only
from ..xlsx_writer import workbook
from local_api import sources_api

# `held_run` is a fixture, which pytest finds by its name here.
from .test_fast_profile import finished, held_run, start
from .test_replacing_column_names import raw_bytes

NOT_CHOSEN = "Choose this sheet to preview or profile it."


def connect(client: TestClient, path: Path) -> dict:
    response = client.post("/api/sources", json={"path": str(path)})
    assert response.status_code in (200, 201), response.text
    return response.json()


def sheet_id(source: dict, name: str) -> str:
    return next(sheet["id"] for sheet in source["sheets"] if sheet["name"] == name)


def cell(reference: str, value: object) -> str:
    """A cell as Excel writes it: a number as its value, text inline."""
    if isinstance(value, str):
        return f'<c r="{reference}" t="inlineStr"><is><t>{value}</t></is></c>'
    return f'<c r="{reference}"><v>{value}</v></c>'


def sheet_data(dimension: str | None, rows: dict[int, dict[str, object]]) -> str:
    """A worksheet's `<dimension>` and its cells, as `{row: {column: value}}`."""
    shown = f'<dimension ref="{dimension}"/>' if dimension else ""
    return shown + "<sheetData>" + "".join(
        f'<row r="{number}">'
        + "".join(cell(f"{column}{number}", value) for column, value in cells.items())
        + "</row>"
        for number, cells in rows.items()
    ) + "</sheetData>"


# AC-04's Amount column: 10, 12.5, n/a and 7.
ORDERS = sheet_data(
    "A1:B5",
    {
        1: {"A": "id", "B": "Amount"},
        2: {"A": 1, "B": 10},
        3: {"A": 2, "B": 12.5},
        4: {"A": 3, "B": "n/a"},
        5: {"A": 4, "B": 7},
    },
)


def two_sheets(directory: Path) -> Path:
    """`Orders`, chosen when connected as the first visible sheet, and `Customers`, which isn't."""
    return workbook(
        directory / "sales.xlsx",
        [("Orders", "worksheet", None), ("Customers", "worksheet", None)],
        content={"Orders": ORDERS},
    )


def test_a_sheet_that_isnt_chosen_has_no_details(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-02
    source = connect(client, two_sheets(tmp_path))

    response = client.get(f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Customers')}")

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == NOT_CHOSEN


def test_a_chosen_sheets_details_give_its_range_header_and_typed_columns(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-04
    source = connect(client, two_sheets(tmp_path))
    orders = sheet_id(source, "Orders")

    response = client.get(f"/api/sources/{source['id']}/sheets/{orders}")

    assert response.status_code == 200, response.text
    assert response.json() == {
        "id": orders,
        "name": "Orders",
        "hidden": False,
        "chosen": True,
        "range": "A1:B5",
        "range_corrected": False,
        "has_header": True,
        "columns": [
            {"name": "id", "physical_type": "number", "normalised_type": "number"},
            {"name": "Amount", "physical_type": "mixed", "normalised_type": "number"},
        ],
    }


def test_a_sheet_that_isnt_chosen_has_no_rows(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-02
    source = connect(client, two_sheets(tmp_path))

    response = client.get(
        f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Customers')}/rows"
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == NOT_CHOSEN


def values(page: dict) -> list[list[str | None]]:
    return [[shown["value"] for shown in row] for row in page["rows"]]


def test_a_chosen_sheets_rows_are_read_below_its_header(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-10
    source = connect(client, two_sheets(tmp_path))

    response = client.get(f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}/rows")

    assert response.status_code == 200, response.text
    page = response.json()
    assert [shown["value"] for shown in page["columns"]] == ["id", "Amount"]
    assert values(page) == [["1", "10"], ["2", "12.5"], ["3", "n/a"], ["4", "7"]]
    assert (page["offset"], page["has_next"], page["skipped_lines"]) == (0, False, 0)


def long_sheet(directory: Path) -> Path:
    """`Orders`: a header `note`, then 260 rows, the first holding a 1,500-character cell."""
    rows: dict[int, dict[str, object]] = {1: {"A": "note"}, 2: {"A": "Zanzibar" + "z" * 1492}}
    rows.update({number: {"A": f"row {number}"} for number in range(3, 262)})
    return workbook(
        directory / "long.xlsx",
        [("Orders", "worksheet", None)],
        content={"Orders": sheet_data("A1:A261", rows)},
    )


@pytest.mark.parametrize(("query", "shown", "more"), [("", 50, True), ("?limit=200", 200, True)])
def test_a_page_of_a_sheet_is_50_rows_or_up_to_200_when_asked(
    client: TestClient, tmp_path: Path, query: str, shown: int, more: bool
) -> None:
    # DRIVN-60/AC-10
    source = connect(client, long_sheet(tmp_path))

    response = client.get(
        f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}/rows{query}"
    )

    assert response.status_code == 200, response.text
    page = response.json()
    assert (len(page["rows"]), page["has_next"]) == (shown, more)
    assert page["rows"][-1][0]["value"] == f"row {shown + 1}"


def test_a_page_of_a_sheet_is_never_more_than_200_rows(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-10
    source = connect(client, long_sheet(tmp_path))

    response = client.get(
        f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}/rows?limit=201"
    )

    assert response.status_code == 422, response.text


def test_a_full_last_page_of_a_sheet_says_there_is_no_next(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-10: exactly 50 rows are left after the first 210.
    source = connect(client, long_sheet(tmp_path))

    response = client.get(
        f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}/rows?offset=210"
    )

    page = response.json()
    assert values(page) == [[f"row {number}"] for number in range(212, 262)]
    assert (page["offset"], page["has_next"]) == (210, False)


def test_a_sheets_cell_is_cut_at_1000_characters_and_nothing_previewed_is_kept(
    client: TestClient, tmp_path: Path, workspace_dir: Path
) -> None:
    # DRIVN-60/AC-10
    source = connect(client, long_sheet(tmp_path))
    orders = f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}"

    details = client.get(orders)
    response = client.get(f"{orders}/rows")

    for sent in (details, response):
        assert sent.status_code == 200, sent.text
        assert sent.headers["Cache-Control"] == "no-store"
    first = response.json()["rows"][0][0]
    assert first == {"value": "Zanzibar" + "z" * 992, "cut": True}
    assert b"Zanzibar" not in raw_bytes(workspace_dir)
    assert b"row 3" not in raw_bytes(workspace_dir)


@pytest.mark.parametrize("ending", ["", "/rows"])
def test_a_sheet_is_found_only_in_its_own_workbook(
    client: TestClient, tmp_path: Path, ending: str
) -> None:
    source = connect(client, two_sheets(tmp_path))
    other = connect(client, two_sheets(tmp_path / "other"))
    csv = tmp_path / "people.csv"
    csv.write_text("id\n1\n", encoding="utf-8", newline="")
    people = connect(client, csv)
    orders = sheet_id(source, "Orders")

    refusals = {
        address: client.get(f"/api/sources/{address}{ending}")
        for address in (
            f"nothing/sheets/{orders}",
            f"{other['id']}/sheets/{orders}",
            f"{source['id']}/sheets/nothing",
            f"{people['id']}/sheets/{orders}",
        )
    }

    assert {
        address: (response.status_code, response.json()["detail"])
        for address, response in refusals.items()
    } == {
        f"nothing/sheets/{orders}": (404, "There's no such source."),
        f"{other['id']}/sheets/{orders}": (404, "There's no such sheet."),
        f"{source['id']}/sheets/nothing": (404, "There's no such sheet."),
        f"{people['id']}/sheets/{orders}": (409, "Only a workbook has sheets."),
    }


@pytest.mark.parametrize("ending", ["", "/rows"])
def test_a_sheet_of_a_workbook_that_has_gone_says_so(
    client: TestClient, tmp_path: Path, ending: str
) -> None:
    path = two_sheets(tmp_path)
    source = connect(client, path)
    path.unlink()

    response = client.get(f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}{ending}")

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "DrivnX can't find this file. It may have moved or been deleted."


@pytest.mark.parametrize("ending", ["", "/rows"])
def test_a_sheet_of_a_file_that_is_no_longer_a_workbook_says_so(
    client: TestClient, tmp_path: Path, ending: str
) -> None:
    path = two_sheets(tmp_path)
    source = connect(client, path)
    path.write_text("id\n1\n", encoding="utf-8", newline="")

    response = client.get(f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}{ending}")

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "This file isn't an Excel workbook, so it can't be read as one."


def test_a_page_of_a_sheet_reads_under_the_profiles_memory_limit(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # ADR 0012 decision 6: 60,000 distinct strings of 1,000 characters are about 60 MB, over a limit of 32 MB.
    strings = [f"{'x' * 990}{n:010d}" for n in range(60_000)]
    path = workbook(
        tmp_path / "strings.xlsx",
        [("Orders", "worksheet", None)],
        content={
            "Orders": '<dimension ref="A1:A2"/><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>s</t></is></c></row>'
            '<row r="2"><c r="A2" t="s"><v>59999</v></c></row></sheetData>'
        },
        strings=strings,
    )
    source = connect(client, path)
    monkeypatch.setattr(sources_api, "PROFILE_MEMORY_LIMIT", "32MB")

    response = client.get(f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}/rows")

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "DrivnX ran out of memory showing this page."


@pytest.mark.parametrize("ending", ["", "/rows"])
def test_a_sheet_of_a_workbook_that_now_unpacks_too_far_says_so(
    client: TestClient, tmp_path: Path, ending: str
) -> None:
    # DRIVN-60/AC-06's limits hold for a workbook changed after it was connected: 20 MB of spaces packs to a few KB.
    path = two_sheets(tmp_path)
    source = connect(client, path)
    with zipfile.ZipFile(path, "a", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/padding.xml", " " * 20_000_000)

    response = client.get(f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}{ending}")

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == (
        "This workbook would take far more space to unpack than its size on disk, so DrivnX won't read it."
    )


@posix_only
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root can read any file")
@pytest.mark.parametrize("ending", ["", "/rows"])
def test_a_sheet_of_a_workbook_drivnx_may_no_longer_read_says_so(
    client: TestClient, tmp_path: Path, ending: str
) -> None:
    path = two_sheets(tmp_path)
    source = connect(client, path)
    path.chmod(0)

    try:
        response = client.get(
            f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}{ending}"
        )
    finally:
        path.chmod(0o600)

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "DrivnX doesn't have permission to read this file."


def sheet_fields(workspace_dir: Path, sheet: str) -> list[tuple[str, str, str]]:
    database = sqlite3.connect(workspace_dir / "workspace.db")
    try:
        return database.execute(
            "SELECT name, physical_type, normalised_type FROM field WHERE dataset_id = ? ORDER BY position",
            (sheet,),
        ).fetchall()
    finally:
        database.close()


def test_a_sheets_columns_are_kept_when_its_workbook_is_connected_and_used_after(
    client: TestClient, tmp_path: Path, workspace_dir: Path
) -> None:
    # ADR 0012: a sheet's columns are worked out once, so a page doesn't walk the sheet again, and they stay as
    # first worked out, as a CSV's do until its settings are saved. Decision 7: when the sheet is chosen, here by
    # connecting, never by a read. `Customers` isn't chosen, so it isn't walked.
    path = two_sheets(tmp_path)
    source = connect(client, path)
    orders = sheet_id(source, "Orders")
    first = sheet_fields(workspace_dir, orders)
    assert sheet_fields(workspace_dir, sheet_id(source, "Customers")) == []
    # Amount now holds text only, under the same names.
    workbook(
        path,
        [("Orders", "worksheet", None), ("Customers", "worksheet", None)],
        content={"Orders": sheet_data("A1:B2", {1: {"A": "id", "B": "Amount"}, 2: {"A": 1, "B": "ten"}})},
    )
    details = client.get(f"/api/sources/{source['id']}/sheets/{orders}").json()

    assert first == [("id", "number", "number"), ("Amount", "mixed", "number")]
    assert [
        (column["name"], column["physical_type"], column["normalised_type"])
        for column in details["columns"]
    ] == first
    assert sheet_fields(workspace_dir, orders) == first


def workspace_dump(workspace_dir: Path) -> list[str]:
    database = sqlite3.connect(workspace_dir / "workspace.db")
    try:
        return list(database.iterdump())
    finally:
        database.close()


CUSTOMERS = sheet_data("A1:B2", {1: {"A": "name", "B": "joined"}, 2: {"A": "Ann", "B": "yes"}})


def choose(client: TestClient, source: dict, *names: str) -> object:
    return client.put(
        f"/api/sources/{source['id']}/sheets", json={"sheet_ids": [sheet_id(source, name) for name in names]}
    )


def test_choosing_a_sheet_keeps_its_columns_and_keeps_a_chosen_sheets_own(
    client: TestClient, tmp_path: Path, workspace_dir: Path
) -> None:
    # ADR 0012, decision 7: a sheet's columns are kept when it's chosen. `Orders` was chosen, and its columns
    # kept, when the workbook was connected.
    path = workbook(
        tmp_path / "sales.xlsx",
        [("Orders", "worksheet", None), ("Customers", "worksheet", None)],
        content={"Orders": ORDERS, "Customers": CUSTOMERS},
    )
    source = connect(client, path)
    kept = sheet_fields(workspace_dir, sheet_id(source, "Orders"))

    response = choose(client, source, "Orders", "Customers")

    assert response.status_code == 200, response.text
    assert sheet_fields(workspace_dir, sheet_id(source, "Customers")) == [
        ("name", "string", "string"),
        ("joined", "string", "string"),
    ]
    assert sheet_fields(workspace_dir, sheet_id(source, "Orders")) == kept


def test_a_sheet_corrected_while_it_is_chosen_keeps_its_corrected_columns(
    client: TestClient, tmp_path: Path, workspace_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # ADR 0012, decision 7: the choice is saved before the sheet is walked, outside the write lock, so its
    # settings may be saved meanwhile, with the columns they give.
    path = workbook(
        tmp_path / "sales.xlsx",
        [("Orders", "worksheet", None), ("Customers", "worksheet", None)],
        content={"Orders": ORDERS, "Customers": CUSTOMERS},
    )
    source = connect(client, path)
    customers = sheet_id(source, "Customers")
    walk = sources_api.sheet_layout
    corrected: list[str] = []

    def corrected_meanwhile(*args, **kwargs):
        monkeypatch.setattr(sources_api, "sheet_layout", walk)
        corrected.append(
            save_sheet_settings(
                client.app.state.workspace.engine,
                source["id"],
                customers,
                "A1:A2",
                False,
                (StoredField("column0", "string", "string"),),
            )
        )
        return walk(*args, **kwargs)

    monkeypatch.setattr(sources_api, "sheet_layout", corrected_meanwhile)
    response = choose(client, source, "Orders", "Customers")

    assert response.status_code == 200, response.text
    assert sheet_fields(workspace_dir, corrected[0]) == [("column0", "string", "string")]
    assert sheet_fields(workspace_dir, customers) == []


# `Orders` with a row whose number isn't one, which the walk refuses.
DAMAGED_ORDERS = ORDERS.replace("</sheetData>", '<row r="x"><c><v>9</v></c></row></sheetData>')


def test_a_workbook_whose_chosen_sheet_cant_be_walked_is_connected_and_its_details_say_why(
    client: TestClient, tmp_path: Path, workspace_dir: Path
) -> None:
    # ADR 0012, decision 7: a failed walk doesn't refuse the connection. The sheet is kept without columns.
    path = workbook(tmp_path / "sales.xlsx", [("Orders", "worksheet", None)], content={"Orders": DAMAGED_ORDERS})

    response = client.post("/api/sources", json={"path": str(path)})

    assert response.status_code == 201, response.text
    source = response.json()
    orders = sheet_id(source, "Orders")
    assert source["sheets"] == [{"id": orders, "name": "Orders", "hidden": False, "chosen": True}]
    assert sheet_fields(workspace_dir, orders) == []
    details = client.get(f"/api/sources/{source['id']}/sheets/{orders}")
    assert details.status_code == 409, details.text
    assert details.json()["detail"] == "This file isn't an Excel workbook, so it can't be read as one."


def test_a_sheet_that_cant_be_walked_is_still_chosen_without_columns(
    client: TestClient, tmp_path: Path, workspace_dir: Path
) -> None:
    # ADR 0012, decision 7: a failed walk doesn't refuse the choice.
    path = workbook(
        tmp_path / "sales.xlsx",
        [("Orders", "worksheet", None), ("Customers", "worksheet", None)],
        content={"Orders": ORDERS, "Customers": DAMAGED_ORDERS},
    )
    source = connect(client, path)

    response = choose(client, source, "Orders", "Customers")

    assert response.status_code == 200, response.text
    assert [sheet["chosen"] for sheet in response.json()["sheets"]] == [True, True]
    assert sheet_fields(workspace_dir, sheet_id(source, "Customers")) == []


def test_a_sheet_with_no_kept_columns_is_read_and_nothing_is_saved(
    client: TestClient, tmp_path: Path, workspace_dir: Path
) -> None:
    # ADR 0012, decision 7, and DRIVN-8/AC-13: no GET changes workspace data. A sheet chosen before decision 7 has
    # no columns kept, so each read works them out again.
    source = connect(client, two_sheets(tmp_path))
    orders = sheet_id(source, "Orders")
    database = sqlite3.connect(workspace_dir / "workspace.db")
    with database:
        database.execute("DELETE FROM field WHERE dataset_id = ?", (orders,))
    database.close()
    before = workspace_dump(workspace_dir)

    details = client.get(f"/api/sources/{source['id']}/sheets/{orders}")
    page = client.get(f"/api/sources/{source['id']}/sheets/{orders}/rows")

    assert details.status_code == 200, details.text
    assert [column["physical_type"] for column in details.json()["columns"]] == ["number", "mixed"]
    assert page.status_code == 200, page.text
    assert values(page.json()) == [["1", "10"], ["2", "12.5"], ["3", "n/a"], ["4", "7"]]
    assert workspace_dump(workspace_dir) == before


def test_once_a_sheets_columns_are_kept_it_is_read_no_further_than_its_header(
    client: TestClient, tmp_path: Path
) -> None:
    # ADR 0012: a page doesn't walk the sheet again. A walk would refuse the damaged row below its range, which
    # the page itself never reads.
    path = two_sheets(tmp_path)
    source = connect(client, path)
    orders = f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}"
    client.get(orders)
    workbook(
        path,
        [("Orders", "worksheet", None), ("Customers", "worksheet", None)],
        content={"Orders": ORDERS.replace("</sheetData>", '<row r="x"><c><v>9</v></c></row></sheetData>')},
    )

    details = client.get(orders)
    response = client.get(f"{orders}/rows")

    assert details.status_code == 200, details.text
    assert [column["physical_type"] for column in details.json()["columns"]] == ["number", "mixed"]
    assert response.status_code == 200, response.text
    assert values(response.json()) == [["1", "10"], ["2", "12.5"], ["3", "n/a"], ["4", "7"]]


def test_a_sheet_whose_header_changed_since_its_columns_were_kept_shows_its_new_ones(
    client: TestClient, tmp_path: Path
) -> None:
    path = two_sheets(tmp_path)
    source = connect(client, path)
    orders = f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}"
    client.get(orders)
    workbook(
        path,
        [("Orders", "worksheet", None), ("Customers", "worksheet", None)],
        content={"Orders": ORDERS.replace("Amount", "Total")},
    )

    details = client.get(orders).json()
    page = client.get(f"{orders}/rows").json()

    assert [column["name"] for column in details["columns"]] == ["id", "Total"]
    assert [shown["value"] for shown in page["columns"]] == ["id", "Total"]


@pytest.mark.parametrize(("date1904", "serial"), [(False, 46348), (True, 44886)])
def test_a_date_reads_the_same_from_a_1900_and_a_1904_workbook(
    client: TestClient, tmp_path: Path, date1904: bool, serial: int
) -> None:
    # DRIVN-60/AC-05: a cell Excel shows as 22/11/2026, in the built-in date format 14.
    path = workbook(
        tmp_path / "dates.xlsx",
        [("Orders", "worksheet", None)],
        content={
            "Orders": '<dimension ref="A1:A2"/><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>ordered</t></is></c></row>'
            f'<row r="2"><c r="A2" s="1"><v>{serial}</v></c></row></sheetData>'
        },
        formats=[14],
        date1904=date1904,
    )
    source = connect(client, path)
    orders = f"/api/sources/{source['id']}/sheets/{sheet_id(source, 'Orders')}"

    details = client.get(orders).json()
    page = client.get(f"{orders}/rows").json()

    assert details["columns"] == [{"name": "ordered", "physical_type": "date", "normalised_type": "date"}]
    assert values(page) == [["2026-11-22"]]


# AC-03's sheet: the title "Q3 sales" in A1, and its table in B3:D6.
Q3_SALES = sheet_data(
    "A1:D6",
    {
        1: {"A": "Q3 sales"},
        3: {"B": "region", "C": "month", "D": "total"},
        4: {"B": "North", "C": "July", "D": 120},
        5: {"B": "South", "C": "August", "D": 95},
        6: {"B": "East", "C": "September", "D": 130},
    },
)


def q3_sales(directory: Path) -> Path:
    return workbook(directory / "q3.xlsx", [("Orders", "worksheet", None)], content={"Orders": Q3_SALES})


def save(client: TestClient, source: dict, sheet: str, **settings: object) -> object:
    return client.put(f"/api/sources/{source['id']}/sheets/{sheet}/settings", json=settings)


def test_a_corrected_range_and_header_give_the_tables_columns_and_rows(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-03
    source = connect(client, q3_sales(tmp_path))
    orders = sheet_id(source, "Orders")

    response = save(client, source, orders, range="B3:D6", has_header=True)

    assert response.status_code == 200, response.text
    corrected = response.json()
    assert corrected["id"] != orders
    assert {key: corrected[key] for key in ("name", "chosen", "range", "range_corrected", "has_header")} == {
        "name": "Orders",
        "chosen": True,
        "range": "B3:D6",
        "range_corrected": True,
        "has_header": True,
    }
    assert [(column["name"], column["normalised_type"]) for column in corrected["columns"]] == [
        ("region", "string"),
        ("month", "string"),
        ("total", "number"),
    ]
    page = client.get(f"/api/sources/{source['id']}/sheets/{corrected['id']}/rows").json()
    assert [shown["value"] for shown in page["columns"]] == ["region", "month", "total"]
    assert values(page)[0] == ["North", "July", "120"]


def test_a_corrected_range_past_the_sheets_cells_stays_as_entered_and_reads_only_its_cells(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-03, with ADR 0012's clipping: the cells end at D6.
    source = connect(client, q3_sales(tmp_path))

    corrected = save(client, source, sheet_id(source, "Orders"), range="B3:F200", has_header=True).json()
    again = client.get(f"/api/sources/{source['id']}/sheets/{corrected['id']}").json()

    for shown in (corrected, again):
        assert (shown["range"], shown["range_corrected"]) == ("B3:F200", True)
        assert [column["name"] for column in shown["columns"]] == ["region", "month", "total"]


NOT_A_RANGE = "Enter a range like B3:F200, from its top-left cell to its bottom-right cell."


@pytest.mark.parametrize(
    "entered",
    [
        # AC-03's three,
        "F200:B3",
        "B3",
        "B3:F",
        # the bottom-left first, and the top-right,
        "B200:F3",
        "F3:B200",
        # past Excel's last column and row (ADR 0012), which DuckDB would take,
        "A1:XFE4",
        "A1:B1048577",
        # lower case, spaces, a row 0 and a leading 0, which aren't A1 style,
        "b3:f200",
        " B3:F200",
        "B3 : F200",
        "A0:B4",
        "B03:F200",
        # a sheet's name, an R1C1 range and nothing.
        "Orders!B3:F200",
        "R3C2:R200C6",
        "",
    ],
)
def test_a_range_that_isnt_one_is_refused_and_the_settings_stay(
    client: TestClient, tmp_path: Path, workspace_dir: Path, entered: str
) -> None:
    # DRIVN-60/AC-03
    source = connect(client, q3_sales(tmp_path))
    orders = sheet_id(source, "Orders")
    before = client.get(f"/api/sources/{source['id']}/sheets/{orders}").json()

    response = save(client, source, orders, range=entered, has_header=True)

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == NOT_A_RANGE
    assert client.get(f"/api/sources/{source['id']}/sheets/{orders}").json() == before
    assert sheet_fields(workspace_dir, orders) == [
        (column["name"], column["physical_type"], column["normalised_type"]) for column in before["columns"]
    ]


@pytest.mark.parametrize(
    ("entered", "names"),
    [
        # Excel's whole sheet, read only where it has cells (ADR 0012),
        ("A1:XFD1048576", ["Q3 sales", "column1", "column2", "column3"]),
        # and one cell.
        ("B3:B3", ["region"]),
    ],
)
def test_a_range_up_to_excels_last_cell_or_of_one_cell_is_taken(
    client: TestClient, tmp_path: Path, entered: str, names: list[str]
) -> None:
    # DRIVN-60/AC-03
    source = connect(client, q3_sales(tmp_path))

    response = save(client, source, sheet_id(source, "Orders"), range=entered, has_header=True)

    assert response.status_code == 200, response.text
    assert [column["name"] for column in response.json()["columns"]] == names


def test_a_range_without_a_header_names_its_columns_as_a_csvs_are(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-03
    source = connect(client, q3_sales(tmp_path))

    corrected = save(client, source, sheet_id(source, "Orders"), range="B3:D6", has_header=False).json()
    page = client.get(f"/api/sources/{source['id']}/sheets/{corrected['id']}/rows").json()

    assert corrected["has_header"] is False
    assert [column["name"] for column in corrected["columns"]] == ["column0", "column1", "column2"]
    assert [shown["value"] for shown in page["columns"]] == ["column0", "column1", "column2"]
    assert values(page) == [
        ["region", "month", "total"],
        ["North", "July", "120"],
        ["South", "August", "95"],
        ["East", "September", "130"],
    ]


def test_saving_a_sheets_settings_while_a_profile_runs_is_refused_and_they_stay(
    client: TestClient, tmp_path: Path, workspace_dir: Path, held_run: threading.Event
) -> None:
    # DRIVN-60/AC-27: any profile, as a workbook can't be profiled before DRIVN-68.
    source = connect(client, q3_sales(tmp_path))
    orders = sheet_id(source, "Orders")
    before = client.get(f"/api/sources/{source['id']}/sheets/{orders}").json()
    people = tmp_path / "people.csv"
    people.write_text("id,name\n1,Ann\n", encoding="utf-8", newline="")
    run = start(client, connect(client, people))

    response = save(client, source, orders, range="B3:D6", has_header=True)

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == (
        "A profile is running. Wait for it to finish, then save these settings again."
    )
    assert client.get(f"/api/sources/{source['id']}/sheets/{orders}").json() == before
    assert len(sheet_fields(workspace_dir, orders)) == len(before["columns"])
    held_run.set()
    assert finished(client, run)["status"] == "completed"


def test_connecting_the_same_workbook_again_opens_its_corrected_sheet(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-26
    path = q3_sales(tmp_path)
    source = connect(client, path)
    # No header, which DrivnX wouldn't find itself, as every cell of B3:D3 is text.
    corrected = save(client, source, sheet_id(source, "Orders"), range="B3:D6", has_header=False).json()

    again = client.post("/api/sources", json={"path": str(path)})

    assert again.status_code == 200, again.text
    assert again.json()["id"] == source["id"]
    assert again.json()["sheets"] == [
        {"id": corrected["id"], "name": "Orders", "hidden": False, "chosen": True}
    ]
    assert client.get(f"/api/sources/{source['id']}/sheets/{corrected['id']}").json() == corrected


def test_a_sheet_that_isnt_chosen_has_no_settings_to_save(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-02: its details are refused, so there's nothing to correct.
    source = connect(client, two_sheets(tmp_path))

    response = save(client, source, sheet_id(source, "Customers"), range="A1:A2", has_header=True)

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == NOT_CHOSEN


def test_a_sheet_corrected_by_another_request_meanwhile_is_no_longer_found(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Its settings are saved while this request reads the file, so its id is no longer a current sheet's. Only a
    # save can find that out: a read saves nothing (ADR 0012, decision 7), so it answers with what it read.
    source = connect(client, q3_sales(tmp_path))
    orders = sheet_id(source, "Orders")
    walk = sources_api.sheet_layout

    def corrected_meanwhile(*args, **kwargs):
        monkeypatch.setattr(sources_api, "sheet_layout", walk)
        save_sheet_settings(client.app.state.workspace.engine, source["id"], orders, "A1:A1", False, ())
        return walk(*args, **kwargs)

    monkeypatch.setattr(sources_api, "sheet_layout", corrected_meanwhile)
    response = save(client, source, orders, range="B3:D6", has_header=True)

    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "There's no such sheet."
