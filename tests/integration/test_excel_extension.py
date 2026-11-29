"""DuckDB's `excel` extension, bundled in the wheel as `postgres_scanner` is, DRIVN-60 AC-23 (DRIVN-65)."""

import os
import subprocess
import zipfile
from pathlib import Path

import duckdb
import pytest
from connectors import excel
from connectors.csv_files import duckdb_connection
from fastapi.testclient import TestClient

from ..conftest import posix_only
from .test_postgres_extension import no_way_to_download
from .test_postgres_sources_api import DETAILS

THIS_MACHINE = duckdb.execute("PRAGMA platform").fetchone()[0]


def workbook(path: Path) -> Path:
    """The smallest workbook Excel opens: one sheet, `Orders`, with one cell. Written by hand,
    not by DrivnX or the extension that reads it."""
    parts = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
            ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Orders" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>"
        ),
        "xl/worksheets/sheet1.xml": (
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row r="1"><c r="A1"><v>42</v></c></row></sheetData></worksheet>'
        ),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return path


@pytest.mark.parametrize("name", ["sales.xlsx", "orders.csv"])
def test_a_workbook_on_a_platform_with_no_bundled_extension_is_refused_and_nothing_is_saved(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    # DRIVN-60/AC-23: an empty folder is what a platform the wheel has nothing for, such as
    # linux_arm64, sees; the message names the platform, as PostgreSQL's does (DRIVN-45 AC-07).
    # A workbook is known by its content, whatever its name (ADR 0011).
    monkeypatch.setattr(excel, "EXTENSIONS", tmp_path / "nothing bundled")
    sales = workbook(tmp_path / "data" / name)

    response = client.post("/api/sources", json={"path": str(sales)})

    assert response.status_code == 422
    assert response.json()["detail"] == f"XLSX isn't available on this platform ({THIS_MACHINE})."
    assert client.get("/api/sources").json() == []


def test_csv_parquet_and_postgresql_still_work_on_a_platform_with_no_bundled_extension(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, postgres_server: str
) -> None:
    # DRIVN-60/AC-23: only XLSX is unavailable there.
    monkeypatch.setattr(excel, "EXTENSIONS", tmp_path / "nothing bundled")
    orders = tmp_path / "data" / "orders.csv"
    orders.parent.mkdir()
    orders.write_text("id,total\n1,9.50\n2,12.00\n", encoding="utf-8")
    events = tmp_path / "data" / "events.parquet"
    duckdb.execute(f"COPY (SELECT range AS id FROM range(3)) TO '{events}' (FORMAT parquet)")

    csv = client.post("/api/sources", json={"path": str(orders)})
    parquet = client.post("/api/sources", json={"path": str(events)})
    database = client.post("/api/sources/postgres/test", json=DETAILS)

    assert csv.status_code == 201, csv.text
    assert csv.json()["kind"] == "csv"
    assert parquet.status_code == 201, parquet.text
    assert parquet.json()["row_count"] == 3
    assert database.status_code == 200, database.text


def test_the_bundled_extension_is_found_for_this_machine_and_not_for_others() -> None:
    # DRIVN-60/AC-23: only the tested platforms carry one, as for PostgreSQL (ADR 0006).
    found = excel.extension_file(THIS_MACHINE)

    assert found is not None
    assert found.name == "excel.duckdb_extension"
    assert Path(excel.__file__).parent in found.parents
    assert excel.extension_file("linux_arm64") is None


def test_the_extension_loads_from_the_package_with_no_way_to_download(
    tmp_path: Path, free_port: int
) -> None:
    # DRIVN-60/AC-23: DrivnX downloads no extension (ADR 0006).
    with pytest.raises(duckdb.Error):
        no_way_to_download(tmp_path, free_port).execute("INSTALL excel")
    connection = no_way_to_download(tmp_path, free_port)

    excel.load_excel(connection)

    assert connection.execute(
        "SELECT count(*) FROM duckdb_functions() WHERE function_name = 'read_xlsx'"
    ).fetchone() == (1,)


def test_a_changed_extension_is_refused_by_drivnxs_duckdb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DRIVN-60/AC-23: DuckDB checks the signature of what it loads, so a file changed after
    # the build, in the package or on disk, can't run inside DrivnX.
    bundled = excel.extension_file(THIS_MACHINE)
    changed = tmp_path / "bundle" / THIS_MACHINE / bundled.name
    changed.parent.mkdir(parents=True)
    content = bytearray(bundled.read_bytes())
    content[len(content) // 2] ^= 0xFF
    changed.write_bytes(content)
    monkeypatch.setattr(excel, "EXTENSIONS", tmp_path / "bundle")

    with duckdb_connection(tmp_path / "spill") as connection:
        with pytest.raises(duckdb.Error, match="signature"):
            excel.load_excel(connection)


def test_a_workbook_with_a_damaged_bundled_extension_is_refused_and_nothing_is_saved(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DRIVN-60/AC-23: DuckDB refuses the changed file, and the user is told what to do,
    # not given DuckDB's text, which names the file's path.
    bundled = excel.extension_file(THIS_MACHINE)
    changed = tmp_path / "bundle" / THIS_MACHINE / bundled.name
    changed.parent.mkdir(parents=True)
    content = bytearray(bundled.read_bytes())
    content[len(content) // 2] ^= 0xFF
    changed.write_bytes(content)
    monkeypatch.setattr(excel, "EXTENSIONS", tmp_path / "bundle")
    sales = workbook(tmp_path / "data" / "sales.xlsx")

    response = client.post("/api/sources", json={"path": str(sales)})

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == (
        "DrivnX's XLSX reader is damaged, so this workbook can't be read. Reinstall DrivnX,"
        " then connect it again."
    )
    assert client.get("/api/sources").json() == []



@posix_only
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root can read any file")
def test_a_workbook_with_an_unreadable_bundled_extension_folder_is_refused_and_nothing_is_saved(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DRIVN-60/AC-23: the review of DRIVN-65. A folder DrivnX can't search is as broken as a
    # changed file, and reinstalling mends both.
    bundled = excel.extension_file(THIS_MACHINE)
    copied = tmp_path / "bundle" / THIS_MACHINE / bundled.name
    copied.parent.mkdir(parents=True)
    copied.write_bytes(bundled.read_bytes())
    monkeypatch.setattr(excel, "EXTENSIONS", tmp_path / "bundle")
    sales = workbook(tmp_path / "data" / "sales.xlsx")
    copied.parent.chmod(0)

    try:
        response = client.post("/api/sources", json={"path": str(sales)})
    finally:
        copied.parent.chmod(0o700)

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == (
        "DrivnX's XLSX reader is damaged, so this workbook can't be read. Reinstall DrivnX,"
        " then connect it again."
    )
    assert client.get("/api/sources").json() == []

INSTALLED_READ = """
import sys
import duckdb
from connectors.excel import load_excel

connection = duckdb.connect(config={
    "autoinstall_known_extensions": "false",
    "autoload_known_extensions": "false",
    "extension_directory": sys.argv[1],
    "custom_extension_repository": sys.argv[2],
})
load_excel(connection)
print(connection.execute(
    "SELECT * FROM read_xlsx(?, header = false)", [sys.argv[3]]
).fetchall())
"""


def test_the_installed_wheel_reads_a_workbook_with_no_way_to_download(
    installed_environment: Path, tmp_path: Path, free_port: int
) -> None:
    # DRIVN-60/AC-23: on each tested platform, from the wheel a user installs, the bundled
    # extension does the work, and DuckDB has no other host it could fetch anything from.
    python = installed_environment / ("Scripts" if os.name == "nt" else "bin") / "python"
    sales = workbook(tmp_path / "sales.xlsx")

    result = subprocess.run(
        [
            str(python),
            "-c",
            INSTALLED_READ,
            str(tmp_path / "empty"),
            f"http://127.0.0.1:{free_port}",
            str(sales),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[(42.0,)]"
