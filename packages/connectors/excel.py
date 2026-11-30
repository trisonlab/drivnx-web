"""XLSX through DuckDB's `excel` extension, which the wheel carries, as it does PostgreSQL's (ADR 0006)."""

import os
import struct
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

import duckdb

# Filled by the wheel build for each tested platform, and by `uv sync` for this machine.
EXTENSIONS = Path(__file__).parent / "excel_extension"
# Every XLSX workbook is a ZIP archive, whatever it is named (AC-29).
ZIP_MAGIC = b"PK\x03\x04"
# And an .xls file, or a password-protected workbook, is an OLE compound file ([MS-CFB]).
COMPOUND_MAGIC = bytes.fromhex("D0CF11E0A1B11AE1")
# Sector numbers above this one mean the end of a chain, a free sector and so on.
LAST_SECTOR = 0xFFFFFFFA
STREAM = 2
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


class NotAWorkbook(Exception):
    """A damaged ZIP archive or compound file, or a ZIP without a workbook's parts."""


# A workbook is a ZIP of XML parts, and the reader holds a sheet's shared strings in memory, so
# one that would unpack to more is refused before any part is read (DRIVN-60's decision).
UNPACK_LIMIT = 2 * 1024**3
# Or to more than this many times its parts' packed size, as a ZIP bomb does.
UNPACK_RATIO = 200


class TooLargeToUnpack(Exception):
    """The workbook's ZIP says it would unpack to more than DrivnX reads. The message is the user's."""


def is_workbook(path: Path) -> bool:
    with path.open("rb") as file:
        return file.read(len(ZIP_MAGIC)) == ZIP_MAGIC


def compound_streams(path: Path) -> frozenset[str]:
    """The names of the streams in an OLE compound file's directory, or none if it isn't one.
    Reads only the header, the FAT sectors that place the directory, and the directory. Raise
    `NotAWorkbook` if the file is cut short, or its chains lead outside it or never end."""
    with path.open("rb") as file:
        header = file.read(512)
        if len(header) < 512 or not header.startswith(COMPOUND_MAGIC):
            return frozenset()
        shift = struct.unpack_from("<H", header, 30)[0]
        # Version 3's sectors or version 4's: never one so large that reading it costs memory.
        if shift not in (9, 12):
            raise NotAWorkbook
        size = 1 << shift
        # The sectors after the header: no chain can name another.
        sectors = os.fstat(file.fileno()).st_size // size - 1
        per_sector = size // 4

        def read(sector: int) -> bytes:
            if sector >= sectors:
                raise NotAWorkbook
            file.seek((sector + 1) * size)
            return file.read(size)

        # Where each FAT sector is: the first 109 in the header, the rest in a chain of their own.
        # Only a sector in the file is ever looked up, so no more FAT sectors are needed than
        # place each one, nor more DIFAT sectors than those, however long the chain says it is.
        needed = -(-sectors // per_sector)
        fat = [at for at in struct.unpack_from("<109I", header, 76) if at <= LAST_SECTOR]
        more = struct.unpack_from("<I", header, 68)[0]
        visited = set()
        while more <= LAST_SECTOR and len(fat) < needed and len(visited) < needed:
            # A chain that comes back to a sector never ends.
            if more in visited:
                raise NotAWorkbook
            visited.add(more)
            *listed, more = struct.unpack(f"<{per_sector}I", read(more))
            fat += [at for at in listed if at <= LAST_SECTOR]
        names = set()
        sector = struct.unpack_from("<I", header, 48)[0]
        steps = 0
        while sector <= LAST_SECTOR:
            # A chain longer than the file has sectors has come back to one, so never ends. Counted,
            # not kept, as a directory can run through every sector.
            steps += 1
            if steps > sectors:
                raise NotAWorkbook
            entries = read(sector)
            for at in range(0, size, 128):
                length, kind = struct.unpack_from("<HB", entries, at + 64)
                if kind == STREAM:
                    names.add(entries[at : at + min(length, 64) - 2].decode("utf-16-le", "replace"))
            index, slot = divmod(sector, per_sector)
            if index >= len(fat):
                raise NotAWorkbook
            sector = struct.unpack_from("<I", read(fat[index]), slot * 4)[0]
        return frozenset(names)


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
    an external entity, and expat limits how far entities expand. Raise `NotAWorkbook` if the
    archive isn't one, and `TooLargeToUnpack` before reading a part if it would unpack too far."""
    try:
        with zipfile.ZipFile(path) as archive:
            # As its central directory says. `zipfile` stops a part at its stated size and then
            # fails its CRC, so a part that understates is refused as damaged. DuckDB's reader,
            # which reads the sheets, unzips on its own (DRIVN-67).
            unpacked = sum(part.file_size for part in archive.infolist())
            if unpacked > UNPACK_LIMIT:
                raise TooLargeToUnpack(
                    "This workbook would take more than 2 GB to unpack, so DrivnX won't read it."
                )
            # To its size on disk, as the packed sizes are only what the ZIP says they are.
            if unpacked > UNPACK_RATIO * path.stat().st_size:
                raise TooLargeToUnpack(
                    "This workbook would take far more space to unpack than its size on disk, so"
                    " DrivnX won't read it."
                )
            workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
            relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    except (
        zipfile.BadZipFile,
        KeyError,
        zlib.error,
        ElementTree.ParseError,
        RuntimeError,
        UnicodeDecodeError,
    ):
        # Cut short, missing a workbook's parts, garbled, not XML where a workbook has it, a part
        # `zipfile` won't open as the ZIP says it's encrypted or packed in a way it can't unpack
        # (`NotImplementedError` is a `RuntimeError`), or a name the ZIP says is UTF-8 and isn't.
        raise NotAWorkbook from None
    kinds = {
        relationship.get("Id"): relationship.get("Type", "").rpartition("/")[2]
        for relationship in relationships
        if _local(relationship.tag) == "Relationship"
    }
    sheets, names = [], set()
    for entry in workbook.iter():
        if _local(entry.tag) != "sheet":
            continue
        target = next(
            (value for key, value in entry.attrib.items() if _local(key) == "id"), None
        )
        if kinds.get(target) == "worksheet":
            name = entry.get("name")
            # Excel names every sheet, and no two alike.
            if name is None or name in names:
                raise NotAWorkbook
            names.add(name)
            sheets.append(Sheet(name, entry.get("state") in ("hidden", "veryHidden")))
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
