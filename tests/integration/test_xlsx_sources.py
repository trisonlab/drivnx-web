"""Connecting an XLSX workbook, listing and choosing its sheets, DRIVN-60 AC-01, AC-02, AC-06, AC-26,
AC-28, AC-29 (DRIVN-66)."""

import sqlite3
import struct
import tracemalloc
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from artifacts.schema import read_revision
from artifacts.sources import StoredSheet, StoredXlsxSource, add_xlsx_source
from artifacts.workspace import open_workspace
from connectors.excel import compound_streams
from fastapi.testclient import TestClient
from local_api import sources_api

from ..conftest import StartDrivnX
from .test_credential_store import NO_STORE
from .test_parquet_sources import downgrade_to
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


NOT_A_WORKBOOK = "This file isn't an Excel workbook, so it can't be read as one."


def refused(client: TestClient, path: Path) -> str:
    """Connecting the file is refused, nothing is saved, and the reason never names the path."""
    response = client.post("/api/sources", json={"path": str(path)})
    assert response.status_code == 422, response.text
    assert client.get("/api/sources").json() == []
    detail = response.json()["detail"]
    assert str(path.parent) not in detail
    return detail


def test_a_file_named_xlsx_that_isnt_one_is_refused(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-06: neither a workbook nor text.
    path = tmp_path / "sales.xlsx"
    path.write_bytes(bytes(range(256)) * 4)

    assert refused(client, path) == NOT_A_WORKBOOK


def without_workbook(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("notes.txt", "a ZIP, not a workbook")


def cut_short(path: Path) -> None:
    whole = sales(path.parent).read_bytes()
    path.write_bytes(whole[: len(whole) // 2])


def rewritten(path: Path, workbook_xml: Callable[[bytes], bytes]) -> None:
    """`sales.xlsx` with its `xl/workbook.xml` changed."""
    whole = sales(path.parent)
    with zipfile.ZipFile(whole) as source, zipfile.ZipFile(path, "w") as archive:
        for item in source.infolist():
            content = source.read(item)
            archive.writestr(
                item, workbook_xml(content) if item.filename == "xl/workbook.xml" else content
            )
    whole.unlink()


def broken_xml(path: Path) -> None:
    rewritten(path, lambda content: b"<workbook")


def garbled(path: Path) -> None:
    """`xl/workbook.xml`'s packed bytes replaced with ones no deflate stream starts with."""
    whole = sales(path.parent)
    data = bytearray(whole.read_bytes())
    with zipfile.ZipFile(whole) as archive:
        part = archive.getinfo("xl/workbook.xml")
    name_length, extra_length = struct.unpack_from("<HH", data, part.header_offset + 26)
    start = part.header_offset + 30 + name_length + extra_length
    data[start : start + part.compress_size] = b"\xff" * part.compress_size
    path.write_bytes(data)
    whole.unlink()


def with_central(path: Path, part: str, offset: int, form: str, value: int) -> Path:
    """The ZIP, with a field of `part`'s central directory entry, `offset` bytes into it, set."""
    data = bytearray(path.read_bytes())
    at = 0
    while True:
        at = data.index(b"PK\x01\x02", at)
        name_length = struct.unpack_from("<H", data, at + 28)[0]
        if data[at + 46 : at + 46 + name_length].decode() == part:
            struct.pack_into(form, data, at + offset, value)
            path.write_bytes(data)
            return path
        at += 46


def encrypted_part(path: Path) -> None:
    """`xl/workbook.xml` flagged as encrypted with a ZIP password, which Excel never does."""
    sales(path.parent).rename(path)
    with_central(path, "xl/workbook.xml", 8, "<H", 0x1)


def deflate64_part(path: Path) -> None:
    """`xl/workbook.xml` said to be packed with Deflate64 (method 9), which `zipfile` can't
    unpack and Excel doesn't write."""
    sales(path.parent).rename(path)
    with_central(path, "xl/workbook.xml", 10, "<H", 9)


def garbled_name(path: Path) -> None:
    """A part whose name the ZIP says is UTF-8 and isn't."""
    sales(path.parent).rename(path)
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("notes.txt", "")
    with_central(path, "notes.txt", 8, "<H", 0x800)
    data = bytearray(path.read_bytes())
    at = data.rindex(b"notes.txt")
    data[at] = 0xFF
    path.write_bytes(data)


def unnamed_sheet(path: Path) -> None:
    """A sheet with no name, which Excel can't write."""
    rewritten(path, lambda content: content.replace(b' name="Orders"', b""))


def repeated_sheet(path: Path) -> None:
    """Two sheets of one name, which Excel can't write."""
    workbook(path, [("Orders", "worksheet", None), ("Orders", "worksheet", None)])


@pytest.mark.parametrize(
    "damage",
    [
        without_workbook,
        cut_short,
        broken_xml,
        garbled,
        encrypted_part,
        deflate64_part,
        garbled_name,
        unnamed_sheet,
        repeated_sheet,
    ],
)
def test_a_zip_that_isnt_a_workbook_is_refused(
    client: TestClient, tmp_path: Path, damage: Callable[[Path], None]
) -> None:
    # DRIVN-60/AC-06
    path = tmp_path / "data" / "damaged.xlsx"
    path.parent.mkdir(exist_ok=True)
    damage(path)

    assert refused(client, path) == NOT_A_WORKBOOK


def test_a_workbook_gone_before_its_sheets_are_listed_is_refused_without_its_path(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # DRIVN-60/AC-06: removed after its first bytes were read and before its sheets are listed
    # (review of DRIVN-66, finding 1). An unhandled error would answer 500 and log the path.
    path = sales(tmp_path)
    read = sources_api.compound_streams

    def read_then_removed(checked: Path) -> frozenset[str]:
        streams = read(checked)
        checked.unlink()
        return streams

    monkeypatch.setattr(sources_api, "compound_streams", read_then_removed)

    detail = refused(client, path)

    assert detail == "DrivnX couldn't read this file."
    assert "sales" not in detail


FREE, END_OF_CHAIN, FAT_SECTOR, DIFAT_SECTOR = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFC
NO_STREAM = 0xFFFFFFFF


def compound(path: Path, streams: list[str], directory_at: int | None = None) -> Path:
    """An OLE compound file, the container of an .xls file and of a password-protected workbook,
    holding these empty streams. Version 3, 512-byte sectors of 128 FAT entries or four directory
    entries: the FAT sectors first, then the DIFAT sectors listing those past the header's 109,
    then free sectors up to `directory_at`, then the directory. Written by hand from [MS-CFB]."""
    entries = ["Root Entry", *streams]
    directory_sectors = -(-len(entries) // 4)
    fat_sectors = 1
    while True:
        difat_sectors = -(-max(fat_sectors - 109, 0) // 127)
        first = fat_sectors + difat_sectors if directory_at is None else directory_at
        if fat_sectors * 128 >= first + directory_sectors:
            break
        fat_sectors += 1
    assert first >= fat_sectors + difat_sectors
    kinds = [FREE] * (fat_sectors * 128)
    kinds[:fat_sectors] = [FAT_SECTOR] * fat_sectors
    kinds[fat_sectors : fat_sectors + difat_sectors] = [DIFAT_SECTOR] * difat_sectors
    for at in range(first, first + directory_sectors):
        kinds[at] = at + 1 if at < first + directory_sectors - 1 else END_OF_CHAIN
    listed = list(range(fat_sectors))
    difat = b""
    for index in range(difat_sectors):
        chunk = listed[109 + index * 127 : 109 + (index + 1) * 127]
        following = fat_sectors + index + 1 if index < difat_sectors - 1 else END_OF_CHAIN
        difat += struct.pack("<128I", *chunk, *[FREE] * (127 - len(chunk)), following)
    header = b"".join(
        [
            bytes.fromhex("D0CF11E0A1B11AE1"),
            bytes(16),
            struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6),
            bytes(6),
            struct.pack(
                "<IIIIIIIII",
                0,
                fat_sectors,
                first,
                0,
                0x1000,
                END_OF_CHAIN,
                0,
                fat_sectors if difat_sectors else END_OF_CHAIN,
                difat_sectors,
            ),
            struct.pack("<109I", *listed[:109], *[FREE] * (109 - len(listed[:109]))),
        ]
    )
    directory = b""
    for index, name in enumerate(entries):
        encoded = (name + "\0").encode("utf-16-le")
        kind = 5 if index == 0 else 2
        child = 1 if index == 0 and streams else NO_STREAM
        sibling = index + 1 if 0 < index < len(entries) - 1 else NO_STREAM
        directory += b"".join(
            [
                encoded.ljust(64, b"\0"),
                struct.pack("<HBB", len(encoded), kind, 1),
                struct.pack("<III", NO_STREAM, sibling, child),
                bytes(16 + 4 + 8 + 8),
                struct.pack("<IQ", END_OF_CHAIN, 0),
            ]
        )
    free = bytes(512 * (first - fat_sectors - difat_sectors))
    fat = struct.pack(f"<{len(kinds)}I", *kinds)
    path.write_bytes(header + fat + difat + free + directory.ljust(512 * directory_sectors, b"\0"))
    return path


@pytest.mark.parametrize(
    "streams",
    [
        # Excel 97-2003 keeps its cells in a compound file's `Workbook` stream,
        ["Workbook", "\x05SummaryInformation", "\x05DocumentSummaryInformation"],
        # and Excel 5 and 95 in its `Book` stream.
        ["Book"],
        # Past the directory's first sector, which holds four entries.
        ["\x01CompObj", "\x01Ole", "\x05SummaryInformation", "Workbook"],
    ],
)
def test_an_xls_file_is_refused(client: TestClient, tmp_path: Path, streams: list[str]) -> None:
    # DRIVN-60/AC-06
    path = compound(tmp_path / "sales.xls", streams)

    assert refused(client, path) == (
        "This is an older Excel file (.xls), which DrivnX can't read. Save it as .xlsx in Excel,"
        " then connect it again."
    )


def test_a_large_xls_file_is_refused(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-06: in a file over about 7 MB, the FAT sectors past the header's 109 are listed
    # in a chain of DIFAT sectors, two here, and the directory can be placed by any of them.
    path = compound(tmp_path / "sales.xls", ["Workbook"], directory_at=300 * 128)

    assert refused(client, path) == (
        "This is an older Excel file (.xls), which DrivnX can't read. Save it as .xlsx in Excel,"
        " then connect it again."
    )


def test_a_compound_file_whose_difat_loops_is_refused(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-06: a DIFAT chain that points back to itself before it has listed every FAT
    # sector never ends, and listing it again and again would fill memory with its FAT sectors
    # (review of DRIVN-66, finding 3).
    path = compound(tmp_path / "sales.xls", ["Workbook"], directory_at=300 * 128)
    data = bytearray(path.read_bytes())
    first, count = struct.unpack_from("<II", data, 68)
    assert count == 2
    # A DIFAT sector's last entry names the next one: here, the first names itself, so the 65
    # FAT sectors the second lists are never reached.
    struct.pack_into("<I", data, (first + 1) * 512 + 508, first)
    path.write_bytes(data)

    assert refused(client, path) == NOT_A_WORKBOOK


def test_a_compound_file_whose_directory_loops_is_refused(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-06: a directory whose chain in the FAT comes back to itself never ends
    # (review of DRIVN-66, finding 3).
    path = compound(tmp_path / "sales.xls", ["Workbook"])
    data = bytearray(path.read_bytes())
    directory = struct.unpack_from("<I", data, 48)[0]
    # The FAT, in sector 0 just past the header, says the directory sector is followed by itself.
    struct.pack_into("<I", data, 512 + directory * 4, directory)
    path.write_bytes(data)

    assert refused(client, path) == NOT_A_WORKBOOK


def test_a_long_difat_chain_is_read_without_holding_its_every_entry(tmp_path: Path) -> None:
    # DRIVN-60/AC-06: a DIFAT chain through every sector lists 127 FAT sectors in each, far more
    # than the file has, which would cost memory as the file grows (review of DRIVN-66, finding
    # 3). 40,000 sectors need only 313 FAT sectors to place each one.
    count = 40_000
    directory = count - 1
    # Sector 0 is the FAT; 1 to 39,998 are the DIFAT, each naming sector 0 127 times and the
    # next one; the last is the directory, whose FAT entry, in sector 0, ends its chain.
    fat = [FREE] * 128
    fat[0], fat[directory % 128] = FAT_SECTOR, END_OF_CHAIN
    difat = b"".join(
        struct.pack("<128I", *[0] * 127, at + 1 if at < directory - 1 else END_OF_CHAIN)
        for at in range(1, directory)
    )
    entries = b"".join(
        (name + "\0").encode("utf-16-le").ljust(64, b"\0")
        + struct.pack("<HBB", len((name + "\0").encode("utf-16-le")), kind, 1)
        + struct.pack("<III", NO_STREAM, NO_STREAM, 1 if kind == 5 else NO_STREAM)
        + bytes(36)
        + struct.pack("<IQ", END_OF_CHAIN, 0)
        for name, kind in [("Root Entry", 5), ("Workbook", 2)]
    )
    header = b"".join(
        [
            bytes.fromhex("D0CF11E0A1B11AE1"),
            bytes(16),
            struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6),
            bytes(6),
            struct.pack("<IIIIIIIII", 0, 1, directory, 0, 0x1000, END_OF_CHAIN, 0, 1, directory - 1),
            struct.pack("<109I", 0, *[FREE] * 108),
        ]
    )
    path = tmp_path / "sales.xls"
    path.write_bytes(header + struct.pack("<128I", *fat) + difat + entries.ljust(512, b"\0"))
    assert path.stat().st_size == 512 * (count + 1)

    tracemalloc.start()
    try:
        streams = compound_streams(path)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert streams == {"Workbook"}
    assert peak < 5 * 1024**2, f"{peak:,} bytes"


def test_a_long_directory_is_read_without_holding_its_every_sector(tmp_path: Path) -> None:
    # DRIVN-60/AC-06: a directory whose chain runs through every sector is followed to its end,
    # without keeping each sector it has read to see the chain come back (verification of the
    # review's fixes). 13,900 sectors fit the 109 FAT sectors the header lists.
    count = 13_900
    fat_sectors = -(-count // 128)
    fat = [FREE] * (fat_sectors * 128)
    fat[:fat_sectors] = [FAT_SECTOR] * fat_sectors
    for at in range(fat_sectors, count):
        fat[at] = at + 1 if at < count - 1 else END_OF_CHAIN
    # Every directory sector is empty but the last, which names the workbook's stream.
    last = b"".join(
        (name + "\0").encode("utf-16-le").ljust(64, b"\0")
        + struct.pack("<HBB", len((name + "\0").encode("utf-16-le")), kind, 1)
        + struct.pack("<III", NO_STREAM, NO_STREAM, 1 if kind == 5 else NO_STREAM)
        + bytes(36)
        + struct.pack("<IQ", END_OF_CHAIN, 0)
        for name, kind in [("Root Entry", 5), ("Workbook", 2)]
    )
    header = b"".join(
        [
            bytes.fromhex("D0CF11E0A1B11AE1"),
            bytes(16),
            struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6),
            bytes(6),
            struct.pack(
                "<IIIIIIIII", 0, fat_sectors, fat_sectors, 0, 0x1000, END_OF_CHAIN, 0, END_OF_CHAIN, 0
            ),
            struct.pack("<109I", *range(fat_sectors), *[FREE] * (109 - fat_sectors)),
        ]
    )
    directory = bytes(512 * (count - fat_sectors - 1)) + last.ljust(512, b"\0")
    path = tmp_path / "sales.xls"
    path.write_bytes(header + struct.pack(f"<{len(fat)}I", *fat) + directory)
    assert path.stat().st_size == 512 * (count + 1)

    tracemalloc.start()
    try:
        streams = compound_streams(path)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert streams == {"Workbook"}
    assert peak < 256 * 1024, f"{peak:,} bytes"


def test_a_compound_file_with_sectors_no_version_has_is_refused(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-06: [MS-CFB] sectors are 512 or 4,096 bytes. A header asking for 64 KB ones,
    # or a gigabyte, would have DrivnX read that much at once.
    path = compound(tmp_path / "sales.xls", ["Workbook"])
    data = bytearray(path.read_bytes())
    struct.pack_into("<H", data, 30, 16)
    path.write_bytes(data)

    assert refused(client, path) == NOT_A_WORKBOOK


def test_a_password_protected_workbook_is_refused(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-06: Excel encrypts the whole workbook into a compound file's `EncryptedPackage`
    # stream, with the key's details in `EncryptionInfo` ([MS-OFFCRYPTO]).
    path = compound(
        tmp_path / "sales.xlsx", ["\x06DataSpaces", "EncryptionInfo", "EncryptedPackage"]
    )

    assert refused(client, path) == (
        "This workbook is password-protected, so DrivnX can't read it. Save a copy without a"
        " password, then connect that."
    )


def declaring(path: Path, part: str, unpacked: int) -> Path:
    """The workbook, with its ZIP's central directory saying `part` unpacks to this many bytes."""
    return with_central(path, part, 24, "<I", unpacked)


def test_a_workbook_over_2_gb_unpacked_is_refused(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-06: from the sizes its ZIP says, before any part is unpacked.
    path = declaring(sales(tmp_path), "xl/worksheets/sheet1.xml", 3_000_000_000)

    assert refused(client, path) == (
        "This workbook would take more than 2 GB to unpack, so DrivnX won't read it."
    )


FAR_MORE_THAN_ITS_SIZE = (
    "This workbook would take far more space to unpack than its size on disk, so DrivnX won't"
    " read it."
)


def test_a_workbook_over_200_times_its_size_unpacked_is_refused(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-06: 20 MB of spaces packs to a few KB, as a ZIP bomb's parts do.
    path = sales(tmp_path)
    with zipfile.ZipFile(path, "a", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/padding.xml", " " * 20_000_000)

    assert refused(client, path) == FAR_MORE_THAN_ITS_SIZE


def test_a_workbook_that_overstates_its_packed_size_is_still_refused(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-06: the ratio is to its size on disk, not to the packed sizes its ZIP says,
    # which a file can raise to hide how far it unpacks (review of DRIVN-66, finding 4).
    path = sales(tmp_path)
    with zipfile.ZipFile(path, "a", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/padding.xml", " " * 20_000_000)
    with zipfile.ZipFile(path) as archive:
        packed = archive.getinfo("xl/padding.xml").compress_size
    with_central(path, "xl/padding.xml", 20, "<I", packed * 200)

    assert refused(client, path) == FAR_MORE_THAN_ITS_SIZE


@pytest.mark.parametrize(("over", "status"), [(0, 201), (1, 422)])
def test_the_unpack_ratio_refuses_only_more_than_200_times(
    client: TestClient, tmp_path: Path, over: int, status: int
) -> None:
    # DRIVN-60/AC-06: exactly 200 times its size on disk is still read.
    path = sales(tmp_path)
    with zipfile.ZipFile(path) as archive:
        parts = archive.infolist()
    others = sum(part.file_size for part in parts if part.filename != "xl/workbook.xml")
    declaring(path, "xl/workbook.xml", 200 * path.stat().st_size - others + over)

    response = client.post("/api/sources", json={"path": str(path)})

    assert response.status_code == status, response.text


@pytest.mark.parametrize(
    ("over", "reason"),
    [
        # Not over 2 GB, though far over 200 times its packed size,
        (0, FAR_MORE_THAN_ITS_SIZE),
        (1, "This workbook would take more than 2 GB to unpack, so DrivnX won't read it."),
    ],
)
def test_the_unpack_limit_refuses_only_more_than_2_gb(
    client: TestClient, tmp_path: Path, over: int, reason: str
) -> None:
    # DRIVN-60/AC-06: 2 GB as DrivnX shows sizes, 2 × 1024³ bytes.
    path = sales(tmp_path)
    with zipfile.ZipFile(path) as archive:
        others = sum(part.file_size for part in archive.infolist() if part.filename != "xl/workbook.xml")
    declaring(path, "xl/workbook.xml", 2 * 1024**3 - others + over)

    assert refused(client, path) == reason


@pytest.mark.parametrize(
    "sheets",
    [
        # Only chart sheets, which hold no cells,
        [("Trend", "chartsheet", None), ("Share", "chartsheet", "hidden")],
        # or no sheet at all.
        [],
    ],
)
def test_a_workbook_with_no_sheets_with_cells_is_refused(
    client: TestClient, tmp_path: Path, sheets: list[tuple[str, str, str | None]]
) -> None:
    # DRIVN-60/AC-28
    path = workbook(tmp_path / "charts.xlsx", sheets)

    assert refused(client, path) == "This workbook has no sheets with cells to read."


def test_connecting_a_workbook_again_opens_it_with_its_sheets_and_choice(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-26: the source as it was saved, never read again. As for a CSV, reading it
    # again could fail or change what was reviewed (DRIVN-8).
    path = sales(tmp_path)
    first = client.post("/api/sources", json={"path": str(path)}).json()
    chosen = client.put(
        f"/api/sources/{first['id']}/sheets",
        json={"sheet_ids": [sheet["id"] for sheet in first["sheets"]]},
    ).json()
    # Neither a workbook nor text now, so reading it again could only be refused.
    path.write_bytes(bytes(range(256)) * 4)

    # The same file, written another way.
    again = client.post("/api/sources", json={"path": str(path.parent / ".." / "data" / path.name)})

    assert again.status_code == 200, again.text
    assert again.json() == chosen
    assert [(sheet["name"], sheet["chosen"]) for sheet in again.json()["sheets"]] == [
        ("Orders", True),
        ("Customers", True),
    ]
    assert client.get("/api/sources").json() == [chosen]


def test_saving_the_same_workbook_twice_keeps_the_first(
    client: TestClient, tmp_path: Path
) -> None:
    # DRIVN-60/AC-26: two requests can both list the sheets before either saves.
    path = sales(tmp_path)
    first = client.post("/api/sources", json={"path": str(path)}).json()
    duplicate = StoredXlsxSource(
        id="another-id",
        path=path,
        size_bytes=1,
        modified_at="2020-01-01T00:00:00+00:00",
        sheets=(StoredSheet("another-sheet", "Elsewhere", hidden=False, chosen=True),),
    )

    assert add_xlsx_source(client.app.state.workspace.engine, duplicate) is False
    assert client.get("/api/sources").json() == [first]


def test_a_workbook_named_csv_is_read_as_a_workbook(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-29: what the file is, not what it's called. The source says which it was.
    named_csv = sales(tmp_path).rename(tmp_path / "data" / "orders.csv")

    response = client.post("/api/sources", json={"path": str(named_csv)})

    assert response.status_code == 201, response.text
    source = response.json()
    assert (source["kind"], source["name"]) == ("xlsx", "orders.csv")
    assert [(sheet["name"], sheet["hidden"]) for sheet in source["sheets"]] == [
        ("Orders", False),
        ("Customers", True),
    ]


def test_csv_text_named_xlsx_is_read_as_a_csv(client: TestClient, tmp_path: Path) -> None:
    # DRIVN-60/AC-29
    path = tmp_path / "sales.xlsx"
    path.write_text("id,amount\n1,10.5\n2,7\n", encoding="utf-8", newline="")

    response = client.post("/api/sources", json={"path": str(path)})

    assert response.status_code == 201, response.text
    source = response.json()
    assert (source["kind"], source["name"]) == ("csv", "sales.xlsx")
    assert source["columns"] == [
        {"name": "id", "physical_type": "BIGINT", "normalised_type": "integer"},
        {"name": "amount", "physical_type": "DOUBLE", "normalised_type": "number"},
    ]


def dataset_rows(database: Path) -> list[tuple[object, ...]]:
    connection = sqlite3.connect(database)
    try:
        return connection.execute("SELECT * FROM dataset ORDER BY rowid").fetchall()
    finally:
        connection.close()


def test_a_workspace_with_a_workbooks_sheets_stays_at_0011(
    client: TestClient, tmp_path: Path, workspace_dir: Path
) -> None:
    # A sheet has nowhere to go in the 0010 table, so the workspace is refused, not emptied, as
    # 0010 refuses a Parquet source (review of DRIVN-66, finding 5).
    client.post("/api/sources", json={"path": str(sales(tmp_path))}).raise_for_status()
    database = workspace_dir / "workspace.db"
    expected = dataset_rows(database)
    assert [row for row in expected if "sheet" in row]

    with pytest.raises(RuntimeError, match="stays at 0011"):
        downgrade_to(database, "0010")

    assert read_revision(database) == "0011"
    assert dataset_rows(database) == expected
