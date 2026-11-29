"""Connecting an XLSX workbook, listing and choosing its sheets, DRIVN-60 AC-01 (DRIVN-66)."""

import sqlite3
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from artifacts.workspace import open_workspace
from fastapi.testclient import TestClient

from ..conftest import StartDrivnX
from .test_credential_store import NO_STORE
from .test_session import sign_in

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RELATIONSHIPS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_RELATIONSHIPS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml"


def workbook(path: Path, sheets: list[tuple[str, str, str | None]]) -> Path:
    """A workbook of these sheets, each `(name, "worksheet" or "chartsheet", state)`, where state
    is None, "hidden" or "veryHidden". Written by hand, not by DrivnX or the reader it uses."""
    overrides, entries, relationships, parts = [], [], [], {}
    for number, (name, kind, state) in enumerate(sheets, start=1):
        part = f"{kind}s/sheet{number}.xml"
        overrides.append(
            f'<Override PartName="/xl/{part}" ContentType="{CONTENT_TYPE}.{kind}+xml"/>'
        )
        shown = f' state="{state}"' if state else ""
        entries.append(f'<sheet name="{name}" sheetId="{number}"{shown} r:id="rId{number}"/>')
        relationships.append(
            f'<Relationship Id="rId{number}" Type="{RELATIONSHIPS}/{kind}" Target="{part}"/>'
        )
        if kind == "worksheet":
            parts[f"xl/{part}"] = (
                f'<worksheet xmlns="{MAIN}"><sheetData>'
                '<row r="1"><c r="A1" t="inlineStr"><is><t>id</t></is></c></row>'
                '<row r="2"><c r="A2"><v>1</v></c></row>'
                "</sheetData></worksheet>"
            )
        else:
            parts[f"xl/{part}"] = (
                f'<chartsheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0"/>'
                "</sheetViews></chartsheet>"
            )
    parts = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            f'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{CONTENT_TYPE}.sheet.main+xml"/>'
            f"{''.join(overrides)}</Types>"
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{PACKAGE_RELATIONSHIPS}">'
            f'<Relationship Id="rId1" Type="{RELATIONSHIPS}/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            f'<workbook xmlns="{MAIN}" xmlns:r="{RELATIONSHIPS}">'
            f"<sheets>{''.join(entries)}</sheets></workbook>"
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<Relationships xmlns="{PACKAGE_RELATIONSHIPS}">{"".join(relationships)}</Relationships>'
        ),
        **parts,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return path


def sales(directory: Path) -> Path:
    """The spec's `sales.xlsx`: `Orders`, then `Customers` hidden, then the chart sheet `Trend`."""
    return workbook(
        directory / "data" / "sales.xlsx",
        [("Orders", "worksheet", None), ("Customers", "worksheet", "hidden"), ("Trend", "chartsheet", None)],
    )


def test_connecting_a_workbook_lists_its_sheets_in_order_and_chooses_the_first_visible_one(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-01
    path = sales(tmp_path)

    response = client.post("/api/sources", json={"path": str(path)})

    assert response.status_code == 201, response.text
    source = response.json()
    assert (source["kind"], source["name"], source["path"]) == ("xlsx", "sales.xlsx", str(path))
    assert [
        (sheet["name"], sheet["hidden"], sheet["chosen"]) for sheet in source["sheets"]
    ] == [("Orders", False, True), ("Customers", True, False)]


@pytest.fixture
def database(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """A workspace holding a workbook and its sheet `Orders`, as the code writes them."""
    directory = tmp_path / "workspace"
    open_workspace(directory).close()
    connection = sqlite3.connect(directory / "workspace.db")
    try:
        with connection:
            connection.execute(
                "INSERT INTO source (id, kind, path, size_bytes, modified_at)"
                " VALUES ('x1', 'xlsx', '/data/sales.xlsx', 10, 't')"
            )
            connection.execute(
                "INSERT INTO dataset (id, source_id, name, object_name, object_kind,"
                " sheet_position, hidden, chosen)"
                " VALUES ('d1', 'x1', 'Orders', 'Orders', 'sheet', 0, 0, 1)"
            )
        yield connection
    finally:
        connection.close()


@pytest.mark.parametrize(
    "values",
    [
        # (name, schema_name, object_kind, readable, populated, sheet_position, hidden)
        # A second current dataset for the same sheet.
        "('Orders', NULL, 'sheet', NULL, NULL, 1, 0)",
        # A sheet has no schema, no read access to check, and always a position and a state.
        "('Customers', 's', 'sheet', NULL, NULL, 1, 0)",
        "('Customers', NULL, 'sheet', 1, NULL, 1, 0)",
        "('Customers', NULL, 'sheet', NULL, 1, 1, 0)",
        "('Customers', NULL, 'sheet', NULL, NULL, NULL, 0)",
        "('Customers', NULL, 'sheet', NULL, NULL, 1, NULL)",
        "('Customers', NULL, 'sheet', NULL, NULL, -1, 0)",
        "('Customers', NULL, 'sheet', NULL, NULL, 1, 2)",
        # Only a sheet has a position and a state.
        "('Customers', 's', 'table', 1, 1, 1, 0)",
    ],
)
def test_the_database_refuses_a_sheet_that_isnt_one(
    database: sqlite3.Connection, values: str
) -> None:
    # DRIVN-60/AC-01: each listed sheet is one current dataset, in a place in the workbook.
    with pytest.raises(sqlite3.IntegrityError):
        database.execute(
            "INSERT INTO dataset (id, source_id, name, object_name, schema_name, object_kind,"
            " readable, populated, sheet_position, hidden, chosen)"
            f" SELECT 'd9', 'x1', column1, column1, column2, column3, column4, column5,"
            f" column6, column7, 1 FROM (VALUES {values})"
        )


def test_the_database_accepts_each_sheet_of_a_workbook(database: sqlite3.Connection) -> None:
    # What each refusal above changes one column of, so a refusal can't come from elsewhere.
    database.execute(
        "INSERT INTO dataset (id, source_id, name, object_name, object_kind, sheet_position,"
        " hidden, chosen) VALUES ('d2', 'x1', 'Customers', 'Customers', 'sheet', 1, 1, 0)"
    )


def test_a_workbook_is_previewed_one_chosen_sheet_at_a_time(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-01: a workbook's rows are a chosen sheet's, as a database's are a chosen
    # object's, never the workbook read as one table.
    source = client.post("/api/sources", json={"path": str(sales(tmp_path))}).json()

    response = client.get(f"/api/sources/{source['id']}/rows")

    assert response.status_code == 409
    assert response.json()["detail"] == "A workbook is previewed one chosen sheet at a time."


def test_a_workbook_has_no_file_settings(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-01: a CSV's delimiter, encoding and header mean nothing for a workbook; a
    # sheet's range and header are the sheet's own (DRIVN-67).
    source = client.post("/api/sources", json={"path": str(sales(tmp_path))}).json()

    response = client.put(
        f"/api/sources/{source['id']}/settings",
        json={"delimiter": ",", "encoding": "UTF-8", "has_header": True, "skip_lines": None},
    )

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "A workbook has no file settings."
    assert client.get("/api/sources").json() == [source]


def test_a_workbook_isnt_profiled_until_its_sheets_can_be(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-01: a run of a workbook reads its chosen sheets (DRIVN-68). Until then a
    # start is refused, and no run is saved.
    source = client.post("/api/sources", json={"path": str(sales(tmp_path))}).json()

    response = client.post("/api/profile-runs", json={"source_id": source["id"], "mode": "fast"})

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Profiling a workbook isn't available yet."
    assert client.get("/api/profile-runs").json() == []


def test_chosen_sheets_stay_chosen_after_a_restart(
    start_drivnx: StartDrivnX, tmp_path: Path
) -> None:
    # DRIVN-60/AC-02: the choice is kept in the workspace, so a new process sees it.
    path, directory = sales(tmp_path), tmp_path / "workspace"
    before = start_drivnx("--no-browser", env=NO_STORE, workspace=directory)
    first = sign_in(before.wait_for_launch())
    source = first.post("/api/sources", json={"path": str(path)}).json()
    saved = first.put(
        f"/api/sources/{source['id']}/sheets",
        json={"sheet_ids": [sheet["id"] for sheet in source["sheets"]]},
    )
    assert saved.status_code == 200, saved.text
    before.process.terminate()
    before.process.wait(timeout=30)

    restarted = start_drivnx("--no-browser", env=NO_STORE, workspace=directory)
    after = sign_in(restarted.wait_for_launch())
    (listed,) = after.get("/api/sources").json()

    assert [(sheet["name"], sheet["chosen"]) for sheet in listed["sheets"]] == [
        ("Orders", True),
        ("Customers", True),
    ]


def test_choosing_a_sheet_of_another_workbook_is_refused_and_changes_nothing(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-02: only this workbook's own sheets can be chosen.
    source = client.post("/api/sources", json={"path": str(sales(tmp_path))}).json()
    other = client.post(
        "/api/sources",
        json={"path": str(workbook(tmp_path / "other.xlsx", [("Orders", "worksheet", None)]))},
    ).json()
    (elsewhere,) = other["sheets"]

    response = client.put(
        f"/api/sources/{source['id']}/sheets", json={"sheet_ids": [elsewhere["id"]]}
    )

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == "Some of these aren't sheets of this workbook."
    assert client.get("/api/sources").json() == [source, other]


def test_only_a_workbook_has_sheets_to_choose(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-02: the store accepts an empty choice, so only the source's kind can refuse it.
    path = tmp_path / "orders.csv"
    path.write_text("id\n1\n")
    source = client.post("/api/sources", json={"path": str(path)}).json()

    response = client.put(f"/api/sources/{source['id']}/sheets", json={"sheet_ids": []})

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "Only a workbook has sheets."


def test_choosing_the_sheets_of_no_source_finds_nothing(client: TestClient) -> None:
    # DRIVN-60/AC-02
    response = client.put("/api/sources/missing/sheets", json={"sheet_ids": []})

    assert response.status_code == 404
    assert response.json()["detail"] == "There's no such source."
