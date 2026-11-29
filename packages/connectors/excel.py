"""XLSX through DuckDB's `excel` extension, which the wheel carries, as it does PostgreSQL's (ADR 0006)."""

import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

import duckdb

# Filled by the wheel build for each tested platform, and by `uv sync` for this machine.
EXTENSIONS = Path(__file__).parent / "excel_extension"
# Every XLSX workbook is a ZIP archive, whatever it is named (AC-29).
ZIP_MAGIC = b"PK\x03\x04"
# DuckDB refused the bundled file, most likely changed on disk since it was installed, or
# DrivnX can't search the bundled folder. Reinstalling mends both.
READER_DAMAGED = (
    "DrivnX's XLSX reader is damaged, so this workbook can't be read. Reinstall DrivnX, then"
    " connect it again."
)


class ExcelUnavailable(Exception):
    """No extension is bundled for this machine's platform, so XLSX can't be read here."""

    def __init__(self, platform: str) -> None:
        super().__init__(f"XLSX isn't available on this platform ({platform}).")
        self.platform = platform


def is_workbook(path: Path) -> bool:
    with path.open("rb") as file:
        return file.read(len(ZIP_MAGIC)) == ZIP_MAGIC


@dataclass(frozen=True)
class Sheet:
    name: str
    hidden: bool


def _local(tag: str) -> str:
    # Transitional and Strict OOXML name the same elements in different namespaces.
    return tag.rpartition("}")[2]


def list_sheets(path: Path) -> tuple[Sheet, ...]:
    """The workbook's worksheets in workbook order, from `xl/workbook.xml`, as DuckDB's reader
    can't list them. A chart sheet holds no cells, so it isn't one. `ElementTree` never fetches
    an external entity, and expat limits how far entities expand."""
    with zipfile.ZipFile(path) as archive:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    kinds = {
        relationship.get("Id"): relationship.get("Type", "").rpartition("/")[2]
        for relationship in relationships
        if _local(relationship.tag) == "Relationship"
    }
    sheets = []
    for entry in workbook.iter():
        if _local(entry.tag) != "sheet":
            continue
        target = next(
            (value for key, value in entry.attrib.items() if _local(key) == "id"), None
        )
        if kinds.get(target) == "worksheet":
            sheets.append(
                Sheet(entry.get("name"), entry.get("state") in ("hidden", "veryHidden"))
            )
    return tuple(sheets)


def extension_file(platform: str) -> Path | None:
    """The bundled extension for a DuckDB platform name, or None where none is bundled."""
    found = EXTENSIONS / platform / "excel.duckdb_extension"
    return found if found.is_file() else None


def load_excel(connection: duckdb.DuckDBPyConnection) -> None:
    """Load the bundled extension into a connection. DuckDB still checks its signature."""
    platform = connection.execute("PRAGMA platform").fetchone()[0]
    found = extension_file(platform)
    # Never a name, which DuckDB would look up in its own folder and repository.
    if found is None:
        raise ExcelUnavailable(platform)
    quoted = str(found).replace("'", "''")
    connection.execute(f"LOAD '{quoted}'")
