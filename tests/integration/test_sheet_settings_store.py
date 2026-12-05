"""A sheet's columns, and its corrected range and header, as the workspace keeps them, DRIVN-60 AC-03, AC-26 and
AC-27 (DRIVN-67, migration 0012)."""

import sqlite3
from pathlib import Path

from artifacts.profiles import RunInProgress, start_profile_run
from artifacts.sources import (
    NoSuchSheet,
    StoredField,
    StoredSheet,
    StoredSource,
    StoredXlsxSource,
    add_csv_source,
    add_xlsx_source,
    find_source,
    read_chosen_objects,
    save_sheet_columns,
    save_sheet_settings,
)
from artifacts.schema import read_revision
from artifacts.workspace import Workspace, open_workspace

from .test_parquet_sources import downgrade_to

import pytest

COLUMNS = (
    StoredField("region", "string", "string"),
    StoredField("units", "mixed", "number"),
)


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    opened = open_workspace(tmp_path / "workspace")
    yield opened
    opened.close()


def sales(workspace: Workspace) -> StoredXlsxSource:
    """`sales.xlsx` as DRIVN-66 saves it: `Orders`, chosen, then `Customers`, hidden."""
    source = StoredXlsxSource(
        id="x1",
        path=Path("/data/sales.xlsx"),
        size_bytes=1,
        modified_at="2026-11-30T00:00:00+00:00",
        sheets=(
            StoredSheet("orders", "Orders", hidden=False, chosen=True),
            StoredSheet("customers", "Customers", hidden=True, chosen=False),
        ),
    )
    assert add_xlsx_source(workspace.engine, source)
    return source


def sheet(workspace: Workspace, name: str) -> StoredSheet:
    found = find_source(workspace.engine, "x1")
    assert isinstance(found, StoredXlsxSource)
    (named,) = [sheet for sheet in found.sheets if sheet.name == name]
    return named


def test_a_sheets_columns_are_kept_with_it_and_its_range_and_header_are_its_own_until_corrected(
    workspace: Workspace,
) -> None:
    # DRIVN-60/AC-03: a sheet's columns are worked out when it's chosen (ADR 0012, decision 7), and kept, as a
    # CSV's are. No range or header is saved until the user corrects one.
    sales(workspace)

    save_sheet_columns(workspace.engine, "x1", "orders", COLUMNS)

    assert sheet(workspace, "Orders") == StoredSheet(
        "orders", "Orders", hidden=False, chosen=True, range=None, has_header=None, fields=COLUMNS
    )
    assert sheet(workspace, "Customers").fields == ()


CORRECTED = (
    StoredField("region", "string", "string"),
    StoredField("units", "number", "number"),
    StoredField("shipped", "date", "date"),
)


def dataset_rows(workspace: Workspace) -> list[tuple[object, ...]]:
    connection = sqlite3.connect(workspace.directory / "workspace.db")
    try:
        return connection.execute(
            "SELECT id, object_name, sheet_position, hidden, chosen, replaced_at IS NOT NULL"
            " FROM dataset ORDER BY rowid"
        ).fetchall()
    finally:
        connection.close()


def test_a_corrected_range_and_header_are_kept_on_a_new_dataset_for_the_sheet(tmp_path: Path) -> None:
    # DRIVN-60/AC-03 and AC-26: saved, and still there when the workspace opens again. A new dataset, as a CSV's
    # correction makes, so what an earlier run measured still points at what it read (ADR 0002).
    workspace = open_workspace(tmp_path / "workspace")
    sales(workspace)
    save_sheet_columns(workspace.engine, "x1", "orders", COLUMNS)

    new_id = save_sheet_settings(workspace.engine, "x1", "orders", "B3:D200", True, CORRECTED)
    workspace.close()
    reopened = open_workspace(tmp_path / "workspace")
    try:
        corrected = sheet(reopened, "Orders")
        rows = dataset_rows(reopened)
    finally:
        reopened.close()

    assert new_id not in ("orders", "")
    assert corrected == StoredSheet(
        new_id, "Orders", hidden=False, chosen=True, range="B3:D200", has_header=True, fields=CORRECTED
    )
    assert rows == [
        ("orders", "Orders", 0, 0, 1, 1),
        ("customers", "Customers", 1, 1, 0, 0),
        (new_id, "Orders", 0, 0, 1, 0),
    ]


def test_saving_the_same_settings_again_keeps_the_sheets_dataset(workspace: Workspace) -> None:
    # As a CSV's settings saved unchanged keep its dataset: nothing was read another way, so earlier runs are
    # still of the current settings.
    sales(workspace)
    first = save_sheet_settings(workspace.engine, "x1", "orders", "B3:D200", True, CORRECTED)
    before = dataset_rows(workspace)

    again = save_sheet_settings(workspace.engine, "x1", first, "B3:D200", True, CORRECTED)

    assert again == first
    assert dataset_rows(workspace) == before


def raw_bytes(workspace: Workspace) -> bytes:
    """The database as anyone copying the files would get it, with freed space and the WAL."""
    database = workspace.directory / "workspace.db"
    wal = workspace.directory / "workspace.db-wal"
    return database.read_bytes() + (wal.read_bytes() if wal.exists() else b"")


def field_rows(workspace: Workspace) -> list[tuple[object, ...]]:
    connection = sqlite3.connect(workspace.directory / "workspace.db")
    try:
        return connection.execute("SELECT id, dataset_id, position, name FROM field ORDER BY rowid").fetchall()
    finally:
        connection.close()


def test_names_a_correction_replaces_leave_the_workspace_and_their_fields_keep_their_ids(
    workspace: Workspace,
) -> None:
    # As DRIVN-9/AC-04 does for a CSV: a header read from the wrong row can be a row of data, which may hold
    # personal data (ADR 0004). Evidence points at a field's id, so that stays.
    sales(workspace)
    planted = (StoredField("ZanzibarAnn", "string", "string"), StoredField("ZanzibarParis", "string", "string"))
    save_sheet_columns(workspace.engine, "x1", "orders", planted)
    before = field_rows(workspace)
    assert b"Zanzibar" in raw_bytes(workspace)

    save_sheet_settings(workspace.engine, "x1", "orders", None, False, COLUMNS)

    assert b"Zanzibar" not in raw_bytes(workspace)
    assert [row[:3] + ("column0" if row[2] == 0 else "column1",) for row in before] == field_rows(workspace)[:2]


def test_settings_arent_saved_while_a_profile_runs(workspace: Workspace) -> None:
    # DRIVN-60/AC-27: "Given a profile run in progress, when the user saves a sheet's range or header ... the
    # previous settings stay." Any run, as its message names none (DRIVN-67's plan, decision 6).
    sales(workspace)
    save_sheet_columns(workspace.engine, "x1", "orders", COLUMNS)
    start_profile_run(workspace.engine, scope={}, mode="fast")
    before = (dataset_rows(workspace), field_rows(workspace))

    with pytest.raises(RunInProgress):
        save_sheet_settings(workspace.engine, "x1", "orders", "B3:D200", True, CORRECTED)

    assert (dataset_rows(workspace), field_rows(workspace)) == before


@pytest.mark.parametrize("which", ["replaced", "another source's", "a csv's dataset", "unknown"])
def test_only_a_current_sheet_of_the_source_takes_columns_or_settings(workspace: Workspace, which: str) -> None:
    # The API names a sheet by the id it last listed. A correction replaces that id, and another source's
    # datasets aren't this one's sheets.
    sales(workspace)
    add_csv_source(
        workspace.engine,
        StoredSource("c1", Path("/data/a.csv"), ",", "UTF-8", True, 1, "t", (StoredField("a", "BIGINT", "integer"),)),
    )
    replaced = "orders"
    save_sheet_settings(workspace.engine, "x1", "orders", "A1:B2", True, COLUMNS)
    csv_dataset = find_csv_dataset(workspace)
    source_id, sheet_id = {
        "replaced": ("x1", replaced),
        "another source's": ("c1", "customers"),
        "a csv's dataset": ("x1", csv_dataset),
        "unknown": ("x1", "nothing"),
    }[which]
    before = (dataset_rows(workspace), field_rows(workspace))

    with pytest.raises(NoSuchSheet):
        save_sheet_settings(workspace.engine, source_id, sheet_id, "B3:D200", True, CORRECTED)
    with pytest.raises(NoSuchSheet):
        save_sheet_columns(workspace.engine, source_id, sheet_id, CORRECTED)

    assert (dataset_rows(workspace), field_rows(workspace)) == before


def find_csv_dataset(workspace: Workspace) -> str:
    connection = sqlite3.connect(workspace.directory / "workspace.db")
    try:
        (dataset_id,) = connection.execute("SELECT id FROM dataset WHERE source_id = 'c1'").fetchone()
        return dataset_id
    finally:
        connection.close()


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE dataset SET sheet_range = 'A1:B2' WHERE source_id = 'c1'",
        "UPDATE dataset SET sheet_has_header = 1 WHERE source_id = 'c1'",
        "UPDATE dataset SET sheet_has_header = 2 WHERE id = 'orders'",
    ],
)
def test_only_a_sheet_has_a_range_or_header_and_a_header_is_yes_or_no(
    workspace: Workspace, change: str
) -> None:
    # Migration 0012's CHECKs: a CSV's header is its source's setting, and a file's dataset has no range.
    sales(workspace)
    add_csv_source(
        workspace.engine,
        StoredSource("c1", Path("/data/a.csv"), ",", "UTF-8", True, 1, "t", (StoredField("a", "BIGINT", "integer"),)),
    )
    connection = sqlite3.connect(workspace.directory / "workspace.db")
    try:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(change)
    finally:
        connection.close()


def test_a_workspace_with_a_corrected_sheet_stays_at_0012(workspace: Workspace) -> None:
    # A correction has nowhere to go at 0011, so the downgrade is refused, and none of it is done.
    sales(workspace)
    save_sheet_settings(workspace.engine, "x1", "orders", "B3:D200", True, CORRECTED)
    database = workspace.directory / "workspace.db"
    before = (dataset_rows(workspace), field_rows(workspace))

    with pytest.raises(RuntimeError, match="stays at 0012"):
        downgrade_to(database, "0011")

    assert read_revision(database) == "0012"
    assert (dataset_rows(workspace), field_rows(workspace)) == before


def test_a_workspace_without_one_goes_back_to_0011_and_up_again_with_its_sheets(tmp_path: Path) -> None:
    workspace = open_workspace(tmp_path / "workspace")
    sales(workspace)
    save_sheet_columns(workspace.engine, "x1", "orders", COLUMNS)
    expected = (dataset_rows(workspace), field_rows(workspace))
    workspace.close()
    database = tmp_path / "workspace" / "workspace.db"

    downgrade_to(database, "0011")
    at_0011 = read_revision(database)
    connection = sqlite3.connect(database)
    try:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(dataset)")}
    finally:
        connection.close()
    assert not {"sheet_range", "sheet_has_header"} & columns
    reopened = open_workspace(tmp_path / "workspace")
    try:
        assert (at_0011, read_revision(database)) == ("0011", "0012")
        assert (dataset_rows(reopened), field_rows(reopened)) == expected
        assert sheet(reopened, "Orders").fields == COLUMNS
    finally:
        reopened.close()


def test_chosen_sheets_are_read_for_a_run_in_workbook_order_with_their_columns(workspace: Workspace) -> None:
    # DRIVN-60/AC-11: one run reads `Orders` and then `Customers`, the workbook's order, not the names'.
    source = StoredXlsxSource(
        id="x1",
        path=Path("/data/sales.xlsx"),
        size_bytes=1,
        modified_at="2026-11-30T00:00:00+00:00",
        sheets=(
            StoredSheet("orders", "Orders", hidden=False, chosen=True, fields=COLUMNS),
            StoredSheet("notes", "Notes", hidden=False, chosen=False),
            StoredSheet("customers", "Customers", hidden=False, chosen=True, fields=COLUMNS[:1]),
        ),
    )
    assert add_xlsx_source(workspace.engine, source)

    chosen = read_chosen_objects(workspace.engine, "x1")

    assert [(found.name, found.kind) for found in chosen] == [("Orders", "sheet"), ("Customers", "sheet")]
    assert [[field.name for field in found.dataset.fields] for found in chosen] == [["region", "units"], ["region"]]
