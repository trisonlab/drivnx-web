"""Profiling a workbook's chosen sheets through the API, DRIVN-60 AC-02, AC-04, AC-05, AC-11, AC-13, AC-14 and AC-31
(DRIVN-68, ADR 0013)."""

import sqlite3
import threading
import time
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient
from local_api import profile_jobs

from connectors.excel import NotAWorkbook, SheetUnreadable, TooLargeToUnpack

from ..conftest import posix_only
from ..xlsx_writer import workbook
from .test_fast_profile import WAIT_FOR_A_RUN_SECONDS, finished, start
from .test_full_profile import CANCEL_WITHIN_SECONDS
from .test_replacing_column_names import raw_bytes
from .test_xlsx_sheets_api import ORDERS, connect, save, sheet_data, sheet_id


def rows_of(header: dict[str, str], count: int, row: "callable") -> str:
    """A sheet of a header and `count` rows, each `row(n)` as `{column: value}`, written straight to XML."""
    cells = []
    for number in range(2, count + 2):
        values = row(number - 1)
        cells.append(
            f'<row r="{number}">'
            + "".join(
                f'<c r="{column}{number}" t="inlineStr"><is><t>{value}</t></is></c>'
                if isinstance(value, str)
                else f'<c r="{column}{number}"><v>{value}</v></c>'
                for column, value in values.items()
            )
            + "</row>"
        )
    last = max(header)
    head = sheet_data(f"A1:{last}{count + 1}", {1: header})
    return head.replace("</sheetData>", "".join(cells) + "</sheetData>")


def sales(directory: Path, orders: int = 100_050, customers: int = 900) -> Path:
    """`sales.xlsx`: `Orders` of an id and an amount, then `Customers` of a name."""
    return workbook(
        directory / "sales.xlsx",
        [("Orders", "worksheet", None), ("Customers", "worksheet", None)],
        content={
            "Orders": rows_of({"A": "id", "B": "amount"}, orders, lambda n: {"A": n, "B": n % 1000 / 4}),
            "Customers": rows_of({"A": "name"}, customers, lambda n: {"A": f"Customer {n}"}),
        },
    )


def choose_both(client: TestClient, source: dict) -> None:
    response = client.put(
        f"/api/sources/{source['id']}/sheets",
        json={"sheet_ids": [sheet_id(source, "Orders"), sheet_id(source, "Customers")]},
    )
    assert response.status_code == 200, response.text


def read_by_sheet(run: dict) -> dict[str, tuple[int, str]]:
    """Each sheet's rows read, with their scope."""
    return {
        metric["object"]: (metric["value"], metric["scope"])
        for metric in run["metrics"]
        if metric["column"] is None and metric["metric"] == "rows_read"
    }


def test_a_fast_profile_reads_each_chosen_sheets_first_rows_in_workbook_order(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-11: one run, `Orders`' first 100,000 rows and then all of `Customers`.
    source = connect(client, sales(tmp_path))
    choose_both(client, source)

    run = finished(client, start(client, source))

    assert run["status"] == "completed", run
    assert run["object_names"] == ["Orders", "Customers"]
    assert [(found["name"], found["method"]) for found in run["objects"]] == [
        ("Orders", "first_rows"),
        ("Customers", "whole"),
    ]
    assert read_by_sheet(run) == {"Orders": (100_000, "sample"), "Customers": (900, "full")}


def test_a_workbook_with_no_sheet_chosen_isnt_profiled_and_no_run_is_saved(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-02: only chosen sheets are profiled, so with none there's nothing to run.
    source = connect(client, sales(tmp_path, orders=2, customers=2))
    assert client.put(f"/api/sources/{source['id']}/sheets", json={"sheet_ids": []}).status_code == 200

    response = client.post("/api/profile-runs", json={"source_id": source["id"], "mode": "fast"})

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Choose the sheets to profile first."
    assert client.get("/api/profile-runs").json() == []


def metric(run: dict, sheet: str, column: str | None, name: str) -> int | float | list:
    (found,) = [
        seen["value"]
        for seen in run["metrics"]
        if (seen["object"], seen["column"], seen["metric"]) == (sheet, column, name)
    ]
    return found


def test_a_mixed_column_counts_its_cells_that_dont_fit_its_type(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-04: `Amount` holds 10, 12.5, `n/a` and 7, so it's typed `number`, and `n/a` doesn't fit.
    path = workbook(tmp_path / "sales.xlsx", [("Orders", "worksheet", None)], content={"Orders": ORDERS})
    source = connect(client, path)

    run = finished(client, start(client, source))

    assert run["status"] == "completed", run
    assert (metric(run, "Orders", "Amount", "not_fitting_count"), metric(run, "Orders", "id", "not_fitting_count")) == (
        1,
        0,
    )


def test_a_plain_number_in_a_date_column_doesnt_fit_though_it_reads_as_a_date(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-04, ADR 0012 decision 3: three cells formatted as dates and one plain number. Converted to text,
    # the number reads as a date too, so the count is the walk's, by what each cell is.
    rows = "".join(f'<row r="{n}"><c r="A{n}" s="1"><v>{46340 + n}</v></c></row>' for n in (2, 3, 4))
    path = workbook(
        tmp_path / "sales.xlsx",
        [("Orders", "worksheet", None)],
        content={
            "Orders": '<dimension ref="A1:A5"/><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>ordered</t></is></c></row>'
            f'{rows}<row r="5"><c r="A5"><v>45000</v></c></row></sheetData>'
        },
        formats=[14],
    )
    source = connect(client, path)

    run = finished(client, start(client, source))

    assert run["status"] == "completed", run
    assert metric(run, "Orders", "ordered", "not_fitting_count") == 1


def scope_of(run: dict, sheet: str, column: str | None, name: str) -> str:
    (found,) = [
        seen["scope"]
        for seen in run["metrics"]
        if (seen["object"], seen["column"], seen["metric"]) == (sheet, column, name)
    ]
    return found


def test_a_full_profile_reads_every_row_of_each_chosen_sheet(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-11: "250,000 rows" and "900 rows". Copies of a row are a full profile's, and masked patterns only
    # ever come from the first rows (ADR 0004).
    source = connect(client, sales(tmp_path, orders=250_000))
    choose_both(client, source)

    run = finished(client, start(client, source, "full"))

    assert run["status"] == "completed", run
    assert [(found["name"], found["method"]) for found in run["objects"]] == [("Orders", "full"), ("Customers", "full")]
    assert read_by_sheet(run) == {"Orders": (250_000, "full"), "Customers": (900, "full")}
    assert (metric(run, "Orders", None, "duplicate_rows"), metric(run, "Customers", None, "duplicate_rows")) == (0, 0)
    assert (scope_of(run, "Orders", "id", "masked_patterns"), scope_of(run, "Customers", "name", "masked_patterns")) == (
        "sample",
        "full",
    )


@pytest.mark.parametrize("mode", ["fast", "full"])
def test_a_sheet_whose_range_holds_no_cells_reads_no_rows_and_the_next_sheet_is_still_read(
    client: TestClient, tmp_path: Path, mode: str
) -> None:
    # A range is saved wherever the user puts it (DRIVN-60/AC-03), so one beside the sheet's cells has no columns. It
    # reads as an empty sheet does, and doesn't fail the run of the sheets after it (DRIVN-60/AC-11).
    source = connect(client, sales(tmp_path, orders=2, customers=3))
    choose_both(client, source)
    assert save(client, source, sheet_id(source, "Orders"), range="G1:H5", has_header=True).status_code == 200

    run = finished(client, start(client, source, mode))

    assert run["status"] == "completed", run
    assert read_by_sheet(run) == {"Orders": (0, "full"), "Customers": (3, "full")}


@pytest.fixture(scope="module")
def million_rows(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """AC-13's sheet: `Orders` of 1,000,000 rows, built once, as it takes a while."""
    return sales(tmp_path_factory.mktemp("million"), orders=1_000_000, customers=2)


def cancelled_within(client: TestClient, run: dict) -> tuple[dict, float]:
    """The run cancelled now, once it has ended, and how long that took."""
    cancelled_at = time.monotonic()
    response = client.post(f"/api/profile-runs/{run['id']}/cancel")
    assert response.status_code == 202, response.text
    ended = finished(client, run)
    return ended, time.monotonic() - cancelled_at


@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_full_profile_of_a_million_row_sheet_stops_within_5_s_of_a_cancel(
    client: TestClient, million_rows: Path
) -> None:
    # DRIVN-60/AC-13: cancelled 3 s after it starts, while the walk of every row is still counting cells (about 30 s
    # here), "it stops within 5 s, its status is `cancelled`, and none of its results or findings appear as current".
    source = connect(client, million_rows)
    run = start(client, source, "full")
    time.sleep(3)

    ended, took = cancelled_within(client, run)

    assert took < CANCEL_WITHIN_SECONDS
    assert (ended["status"], ended["metrics"], ended["failure"]) == ("cancelled", [], None)
    assert client.get("/api/findings", params={"profile_run_id": run["id"]}).json() == []


@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_cancel_while_a_sheets_rows_are_loading_interrupts_the_load(
    client: TestClient, million_rows: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DRIVN-60/AC-13: the rows are read by DuckDB, which the cancel interrupts.
    source = connect(client, million_rows)
    loading = threading.Event()
    raised: list[type[BaseException]] = []
    load = profile_jobs.load_sheet_rows

    def watched(*args, **kwargs):
        loading.set()
        try:
            return load(*args, **kwargs)
        except BaseException as error:
            raised.append(type(error))
            raise

    monkeypatch.setattr(profile_jobs, "load_sheet_rows", watched)
    run = start(client, source)
    assert loading.wait(WAIT_FOR_A_RUN_SECONDS)

    ended, took = cancelled_within(client, run)

    assert took < CANCEL_WITHIN_SECONDS
    assert (ended["status"], ended["metrics"], ended["failure"]) == ("cancelled", [], None)
    assert raised == [duckdb.InterruptException]


FILE_GONE = "DrivnX can't find this file. It may have moved or been deleted."


def test_a_workbook_that_has_gone_is_refused_before_a_run_starts(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-31, as for a CSV and a Parquet file: a clear message, and no run.
    path = sales(tmp_path, orders=2, customers=2)
    source = connect(client, path)
    path.unlink()

    response = client.post("/api/profile-runs", json={"source_id": source["id"], "mode": "fast"})

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == FILE_GONE
    assert client.get("/api/profile-runs").json() == []


def before_walking(monkeypatch: pytest.MonkeyPatch, change: "callable") -> None:
    """Do something to the workbook once the run has started, just before the job walks a sheet."""
    walk = profile_jobs.sheet_layout

    def change_then_walk(*args, **kwargs):
        change()
        return walk(*args, **kwargs)

    monkeypatch.setattr(profile_jobs, "sheet_layout", change_then_walk)


@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_workbook_removed_during_a_run_fails_and_says_so(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DRIVN-60/AC-31: "the run ends `failed` …, and its results don't appear as current".
    path = sales(tmp_path, orders=2, customers=2)
    source = connect(client, path)
    before_walking(monkeypatch, path.unlink)

    run = finished(client, start(client, source))

    assert (run["status"], run["failure"], run["metrics"]) == ("failed", FILE_GONE, [])


@posix_only
@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_workbook_that_cant_be_read_during_a_run_fails_and_says_so(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DRIVN-60/AC-31, with the CSV profile's message for a file DrivnX may not read.
    path = sales(tmp_path, orders=2, customers=2)
    source = connect(client, path)
    before_walking(monkeypatch, lambda: path.chmod(0))

    try:
        run = finished(client, start(client, source))
    finally:
        path.chmod(0o600)

    assert (run["status"], run["failure"], run["metrics"]) == (
        "failed",
        "DrivnX doesn't have permission to read this file.",
        [],
    )


@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_sheet_damaged_since_it_was_chosen_fails_the_run_as_a_file_that_cant_be_read(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DRIVN-60/AC-31: "DrivnX couldn't read this file.", as the walk finds the sheet damaged.
    source = connect(client, sales(tmp_path, orders=2, customers=2))

    def damaged(*args, **kwargs):
        raise NotAWorkbook

    monkeypatch.setattr(profile_jobs, "sheet_layout", damaged)

    run = finished(client, start(client, source))

    assert (run["status"], run["failure"], run["metrics"]) == ("failed", "DrivnX couldn't read this file.", [])


@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_sheet_whose_header_changed_fails_rather_than_saving_wrong_evidence(
    client: TestClient, tmp_path: Path
) -> None:
    # Observations are matched to columns by position, so a sheet whose columns aren't the saved ones isn't measured.
    path = sales(tmp_path, orders=2, customers=2)
    source = connect(client, path)
    workbook(
        path,
        [("Orders", "worksheet", None), ("Customers", "worksheet", None)],
        content={"Orders": rows_of({"A": "total", "B": "id"}, 2, lambda n: {"A": n, "B": n})},
    )

    run = finished(client, start(client, source))

    assert (run["status"], run["failure"], run["metrics"]) == (
        "failed",
        "The file's columns no longer match the saved ones.",
        [],
    )


def test_a_sheet_chosen_without_its_columns_has_them_found_when_its_profiled(
    client: TestClient, tmp_path: Path, workspace_dir: Path
) -> None:
    # ADR 0012, decision 7: a sheet whose walk failed as it was chosen, or that was chosen before that decision, is
    # kept without columns. Starting a run writes, so it keeps them then, and the sheet is profiled.
    source = connect(client, sales(tmp_path, orders=2, customers=2))
    database = sqlite3.connect(workspace_dir / "workspace.db")
    with database:
        database.execute("DELETE FROM field WHERE dataset_id = ?", (sheet_id(source, "Orders"),))
    database.close()

    run = finished(client, start(client, source))

    assert run["status"] == "completed", run
    assert (read_by_sheet(run), metric(run, "Orders", "id", "missing_count")) == ({"Orders": (2, "full")}, 0)


def values(client: TestClient, run: dict, sheet: str, column: str, confirmed: bool = False) -> "Response":
    return client.get(
        f"/api/profile-runs/{run['id']}/values",
        params={"column": column, "object": sheet, "confirmed": str(confirmed).lower()},
    )


def test_values_on_request_come_from_the_rows_the_run_read_and_are_never_saved(
    client: TestClient, tmp_path: Path, workspace_dir: Path
) -> None:
    # DRIVN-60/AC-14: "computed now from the run's own rows (the sheet's first rows …) and never saved", and "the CSV
    # profile's … sensitive-field rules apply": a column of names is only shown once the user confirms.
    source = connect(client, sales(tmp_path))
    choose_both(client, source)
    run = finished(client, start(client, source))

    ids = values(client, run, "Orders", "id")
    unconfirmed = values(client, run, "Customers", "name")
    names = values(client, run, "Customers", "name", confirmed=True)

    assert (unconfirmed.status_code, unconfirmed.json()["detail"]) == (
        409,
        "This column may hold personal data. Confirm that you want to see its values.",
    )
    assert (ids.status_code, names.status_code) == (200, 200), (ids.text, names.text)
    # `Orders` has 100,050 rows, of which the run read the first 100,000.
    assert (ids.json()["rows_read"], ids.json()["maximum"]["value"]) == (100_000, "100000")
    assert names.json()["rows_read"] == 900
    assert b"Customer 17" not in raw_bytes(workspace_dir)


@pytest.mark.parametrize(("date1904", "serial"), [(False, 46348), (True, 44886)], ids=["1900", "1904"])
def test_a_date_is_profiled_the_same_in_a_1900_and_a_1904_workbook(
    client: TestClient, tmp_path: Path, date1904: bool, serial: int
) -> None:
    # DRIVN-60/AC-05: a cell Excel shows as 22/11/2026 "profiles … as 2026-11-22" in either date system.
    path = workbook(
        tmp_path / "sales.xlsx",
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
    run = finished(client, start(client, source))

    found = values(client, run, "Orders", "ordered")

    assert found.status_code == 200, found.text
    assert (found.json()["minimum"]["value"], found.json()["maximum"]["value"]) == ("2026-11-22", "2026-11-22")
    assert metric(run, "Orders", "ordered", "not_fitting_count") == 0


def test_a_sheets_values_arent_shown_once_it_isnt_chosen(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-02: "When the user previews or profiles a sheet that isn't chosen, then it's refused".
    source = connect(client, sales(tmp_path, orders=2, customers=2))
    choose_both(client, source)
    run = finished(client, start(client, source))
    client.put(f"/api/sources/{source['id']}/sheets", json={"sheet_ids": [sheet_id(source, "Orders")]})

    response = values(client, run, "Customers", "name")

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Choose this sheet to preview or profile it."


def test_a_sheets_values_say_so_when_the_workbook_cant_be_read_any_more(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-31's message, for values asked for after the run: `Orders` is gone from the workbook since.
    path = sales(tmp_path, orders=2, customers=2)
    source = connect(client, path)
    run = finished(client, start(client, source))
    workbook(path, [("Customers", "worksheet", None)])

    response = values(client, run, "Orders", "id")

    assert (response.status_code, response.json()["detail"]) == (409, "DrivnX couldn't read this file.")


@pytest.mark.parametrize("error", [TooLargeToUnpack, SheetUnreadable])
def test_a_sheets_values_say_why_they_cant_be_read_now(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: type[Exception]
) -> None:
    # As a run says it (DRIVN-60 AC-31): these errors' messages are written for the user.
    source = connect(client, sales(tmp_path, orders=2, customers=2))
    run = finished(client, start(client, source))

    def unreadable(*args, **kwargs):
        raise error("This sheet can't be read now.")

    monkeypatch.setattr(profile_jobs, "sheet_layout", unreadable)

    response = values(client, run, "Orders", "id")

    assert (response.status_code, response.json()["detail"]) == (409, "This sheet can't be read now.")


def test_a_sheets_findings_are_the_csv_profiles_and_name_their_sheet(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-14: "the CSV profile's findings and sensitive-field rules apply".
    source = connect(client, sales(tmp_path, orders=2, customers=20))
    choose_both(client, source)
    run = finished(client, start(client, source))

    findings = client.get("/api/findings", params={"profile_run_id": run["id"]}).json()

    assert ("Customers", "possibly_sensitive") in [(found["object"], found["kind"]) for found in findings]
    flagged = next(found for found in findings if found["kind"] == "possibly_sensitive")
    assert {(seen["object"], seen["column"]) for seen in flagged["evidence"]} == {("Customers", "name")}


def test_a_run_says_when_the_workbook_has_changed_since(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-14: "When the file's size or modified time has changed since the run".
    path = sales(tmp_path, orders=2, customers=2)
    source = connect(client, path)
    run = finished(client, start(client, source))
    before = client.get(f"/api/profile-runs/{run['id']}").json()["file_changed"]

    sales(tmp_path, orders=3, customers=2)

    assert (before, client.get(f"/api/profile-runs/{run['id']}").json()["file_changed"]) == (False, True)


def test_a_run_from_before_a_sheet_was_corrected_is_listed_with_its_earlier_settings(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-14: "earlier runs are listed and opened as a CSV's", and a correction is a correction (DRIVN-9
    # AC-36): the run is kept, but its settings aren't current, and the corrected sheet's results are out of date.
    source = connect(client, sales(tmp_path, orders=2, customers=2))
    run = finished(client, start(client, source))
    assert save(client, source, sheet_id(source, "Orders"), range="A1:A3", has_header=True).status_code == 200

    (listed,) = client.get("/api/profile-runs").json()
    opened = client.get(f"/api/profile-runs/{run['id']}").json()

    assert (listed["id"], listed["current_settings"]) == (run["id"], False)
    assert [(found["name"], found["out_of_date"]) for found in opened["objects"]] == [("Orders", True)]
    assert read_by_sheet(opened) == {"Orders": (2, "full")}


def test_a_sheets_values_that_dont_fit_are_those_the_profile_counts_as_written(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-74/AC-16, ADR 0012 decision 3: `n/a` in a number column, and in a date column the plain number 45000,
    # which converted by the column's type would read as a date. Each is shown as the sheet holds it.
    dates = "".join(f'<row r="{n}"><c r="A{n}" s="1"><v>{46340 + n}</v></c></row>' for n in (2, 3, 4))
    path = workbook(
        tmp_path / "sales.xlsx",
        [("Orders", "worksheet", None), ("Days", "worksheet", None)],
        content={
            "Orders": ORDERS,
            "Days": '<dimension ref="A1:A6"/><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>ordered</t></is></c></row>'
            f'{dates}<row r="5"><c r="A5"><v>45000</v></c></row>'
            '<row r="6"><c r="A6" t="s"><v>0</v></c></row></sheetData>',
        },
        formats=[14],
        strings=["soon"],
    )
    source = connect(client, path)
    response = client.put(
        f"/api/sources/{source['id']}/sheets",
        json={"sheet_ids": [sheet_id(source, "Orders"), sheet_id(source, "Days")]},
    )
    assert response.status_code == 200, response.text
    run = finished(client, start(client, source))

    amounts, ids, days = (values(client, run, sheet, column) for sheet, column in [
        ("Orders", "Amount"), ("Orders", "id"), ("Days", "ordered")
    ])

    assert amounts.json()["not_fitting"] == [{"value": {"value": "n/a", "cut": False}, "count": 1}]
    assert ids.json()["not_fitting"] == []
    assert days.json()["not_fitting"] == [
        {"value": {"value": "45000", "cut": False}, "count": 1},
        {"value": {"value": "soon", "cut": False}, "count": 1},
    ]
    assert metric(run, "Days", "ordered", "not_fitting_count") == 2
