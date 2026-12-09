"""XLSX through DuckDB's `excel` extension, which the wheel carries, as it does PostgreSQL's (ADR 0006)."""

import os
import re
import struct
import zipfile
import zlib
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

import duckdb

from connectors.csv_files import (
    MAX_CELL_CHARACTERS,
    CsvPage,
    duckdb_connection,
    literal_path,
    names_from_row,
)
from connectors.parquet_files import PAGE_OUT_OF_MEMORY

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


@contextmanager
def _opened(path: Path) -> Iterator[zipfile.ZipFile]:
    """The workbook's archive, once its ZIP says it unpacks within AC-06's limits. Raise `TooLargeToUnpack` before
    any part is read if it would unpack too far, and `NotAWorkbook` for damage, in the archive or in what's read
    from it inside the block. `ElementTree` never fetches an external entity, and expat limits how far entities
    expand."""
    try:
        with zipfile.ZipFile(path) as archive:
            # As its central directory says. `zipfile` stops a part at its stated size and then
            # fails its CRC, so a part that understates is refused as damaged. The extension trusts
            # a part's stated size too, so this bounds what `read_xlsx` unpacks (ADR 0012).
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
            yield archive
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


def list_sheets(path: Path) -> tuple[Sheet, ...]:
    """The workbook's worksheets in workbook order, from `xl/workbook.xml`, as DuckDB's reader
    can't list them. A chart sheet holds no cells, so it isn't one. Raise `NotAWorkbook` if the
    archive isn't one, and `TooLargeToUnpack` before reading a part if it would unpack too far."""
    with _opened(path) as archive:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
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


@dataclass(frozen=True)
class SheetColumn:
    name: str
    # The kind of cell Excel holds in it, or "mixed" for more than one (ADR 0012).
    kind: str
    # Its type in ADR 0003's names: the kind most of its non-empty cells share, a tie being "string".
    column_type: str
    not_fitting: int
    # Its cells counted by kind, as the walk found them: what a profile counts as not fitting (ADR 0013).
    counts: tuple[tuple[str, int], ...] = field(default=(), compare=False)


class WalkStopped(Exception):
    """A walk stopped because its caller asked it to, as a profile run that's cancelled does (ADR 0013)."""


# How many rows a walk reads between asking whether to stop: well under a second's work.
ROWS_BETWEEN_STOPS = 1_000


@dataclass(frozen=True)
class SheetLayout:
    range: str
    has_header: bool
    date1904: bool
    columns: tuple[SheetColumn, ...]


CELL_REFERENCE = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})")
# A column is typed from its first rows below the header: as many as a fast profile measures of a file, profiling's
# `FIRST_ROWS` (ADR 0012).
TYPED_ROWS = 100_000
# The types a kind of cell gives a column, in ADR 0003's names; any other kind is text.
TYPES = {kind: kind for kind in ("number", "date", "time", "timestamp", "boolean")}


def _column_number(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - ord("A") + 1
    return number


def _column_letters(number: int) -> str:
    letters = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return letters


def _position(reference: str) -> tuple[int, int]:
    """A cell's column and row, from 1, as `B3` gives (2, 3)."""
    found = CELL_REFERENCE.fullmatch(reference)
    if found is None:
        raise NotAWorkbook
    return _column_number(found[1]), int(found[2])


@dataclass(frozen=True)
class _Parts:
    """Where a worksheet and the workbook's styles and shared strings are in the archive."""

    sheet: str
    styles: str | None
    strings: str | None
    # Whether its dates count from 1904-01-01, not 1899-12-30 (`workbookPr`).
    date1904: bool


def _parts(archive: zipfile.ZipFile, sheet: str) -> _Parts:
    """From `xl/workbook.xml` and its relationships. Raise `NotAWorkbook` if there's no such worksheet."""
    workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    # Relative to `xl/`, or from the archive's root when it starts with `/`.
    targets = {
        relationship.get("Id"): (
            relationship.get("Type", "").rpartition("/")[2],
            target[1:] if (target := relationship.get("Target", "")).startswith("/") else f"xl/{target}",
        )
        for relationship in relationships
        if _local(relationship.tag) == "Relationship"
    }
    by_type = {kind: target for kind, target in targets.values()}
    for entry in workbook.iter():
        if _local(entry.tag) == "sheet" and entry.get("name") == sheet:
            found = next(
                (targets.get(value) for key, value in entry.attrib.items() if _local(key) == "id"),
                None,
            )
            if found is None or found[0] != "worksheet":
                break
            properties = next(
                (entry for entry in workbook if _local(entry.tag) == "workbookPr"), None
            )
            date1904 = properties is not None and properties.get("date1904") in ("1", "true")
            return _Parts(found[1], by_type.get("styles"), by_type.get("sharedStrings"), date1904)
    raise NotAWorkbook


# Text that reads as a boolean, in any case and trimmed, as a CSV's would (ADR 0012).
BOOLEAN_TEXT = ("TRUE", "FALSE")


def _shared_strings(
    archive: zipfile.ZipFile, part: str | None, wanted: set[int], find_booleans: bool = True
) -> tuple[frozenset[int], dict[int, str]]:
    """The positions of the shared strings that read TRUE or FALSE, and the text of those `wanted`, the header's.
    No other string is kept, and `<sst>` is emptied after each one, so a table of any size takes no more memory.
    Without `find_booleans`, it reads no further than the last string wanted."""
    booleans, texts = set(), {}
    if part is None or not (wanted or find_booleans):
        return frozenset(), texts
    with archive.open(part) as stream:
        table = None
        position = 0
        for event, element in ElementTree.iterparse(stream, events=("start", "end")):
            name = _local(element.tag)
            if event == "start":
                if name == "sst":
                    table = element
            elif name == "si":
                text = _runs(element)
                if find_booleans and text.strip().upper() in BOOLEAN_TEXT:
                    booleans.add(position)
                if position in wanted:
                    texts[position] = text
                position += 1
                if table is not None:
                    table.clear()
                if not find_booleans and len(texts) == len(wanted):
                    break
    return frozenset(booleans), texts


def _runs(element: ElementTree.Element) -> str:
    """A string's text: its `<t>`, or its rich text runs' joined. A phonetic run (`rPh`) isn't shown."""
    text = []
    for child in element:
        name = _local(child.tag)
        if name == "t":
            text.append(child.text or "")
        elif name == "r":
            text.extend(part.text or "" for part in child if _local(part.tag) == "t")
    return "".join(text)


# Excel's built-in number formats that show a number as a date, a time or both (ECMA-376 Part 1, 18.8.30): 27 to
# 36 and 50 to 58 are East Asian dates, shown by the locale. 46, `[h]:mm:ss`, is an elapsed time (ADR 0012).
BUILT_IN_FORMATS = {
    **dict.fromkeys([*range(14, 18), *range(27, 37), *range(50, 59)], "date"),
    **dict.fromkeys([18, 19, 20, 21, 45, 47], "time"),
    22: "timestamp",
}
# Parts of a format code that show no date or time: quoted text, an escaped character, a bracketed colour, locale
# or condition, and the characters that `_` pads or `*` repeats.
NOT_SHOWN = re.compile(r'"[^"]*"|\\.|\[[^\]]*\]|_.|\*.')
# An elapsed time, as `[h]:mm`, can pass 24 hours, so it's no time of day.
ELAPSED = re.compile(r"\[(?:h+|m+|s+)\]", re.IGNORECASE)


def _format_kind(code: str) -> str:
    """What a custom format code shows a number as: "date", "time", "timestamp" or "number" (ADR 0012)."""
    if ELAPSED.search(code):
        return "number"
    # The first section is for positive numbers, which a date is.
    shown = NOT_SHOWN.sub("", code.split(";")[0]).lower()
    has_time = "h" in shown or "s" in shown
    # `m` is minutes beside an hour or a second, and a month alone.
    has_date = "y" in shown or "d" in shown or ("m" in shown and not has_time)
    if has_date and has_time:
        return "timestamp"
    return "date" if has_date else "time" if has_time else "number"


def _style_kinds(archive: zipfile.ZipFile, part: str | None) -> tuple[str, ...]:
    """What each cell style shows a number as, by its position in `cellXfs`."""
    if part is None:
        return ()
    styles = ElementTree.fromstring(archive.read(part))
    custom = {
        entry.get("numFmtId"): entry.get("formatCode", "")
        for entry in styles.iter()
        if _local(entry.tag) == "numFmt"
    }
    cell_styles = next((entry for entry in styles if _local(entry.tag) == "cellXfs"), [])
    kinds = []
    for style in cell_styles:
        number = style.get("numFmtId", "0")
        if number in custom:
            kinds.append(_format_kind(custom[number]))
        else:
            kinds.append(BUILT_IN_FORMATS.get(int(number), "number") if number.isdecimal() else "number")
    return tuple(kinds)


def _kind(
    cell: ElementTree.Element, styles: tuple[str, ...], booleans: frozenset[int]
) -> str | None:
    """The kind of value a cell holds, or None when it holds none (ADR 0012)."""
    kind = cell.get("t", "n")
    # Empty text, as a formula giving "" saves, is no value: DuckDB reads it as none (DRIVN-60 AC-04).
    if kind == "inlineStr":
        shown = _text(cell)
        if not shown:
            return None
        return "boolean" if shown.strip().upper() in BOOLEAN_TEXT else "string"
    value = _child(cell, "v")
    if value is None or (kind == "str" and not value.text):
        return None
    if kind == "b":
        return "boolean"
    if kind == "s":
        position = (value.text or "").strip()
        return "boolean" if position.isdecimal() and int(position) in booleans else "string"
    if kind == "str":
        return "boolean" if (value.text or "").strip().upper() in BOOLEAN_TEXT else "string"
    # An error, as `#N/A`, reads as its text.
    if kind == "e":
        return "string"
    style = cell.get("s", "0")
    return styles[int(style)] if style.isdecimal() and int(style) < len(styles) else "number"


def _child(element: ElementTree.Element, name: str) -> ElementTree.Element | None:
    return next((child for child in element if _local(child.tag) == name), None)


def _stored(cell: ElementTree.Element) -> str:
    value = _child(cell, "v")
    return (value.text or "") if value is not None else ""


def _text(cell: ElementTree.Element) -> str:
    """An inline string's text, or a cell's stored value."""
    if cell.get("t") == "inlineStr":
        string = _child(cell, "is")
        return _runs(string) if string is not None else ""
    return _stored(cell)


def _shown(cell: ElementTree.Element, strings: dict[int, str]) -> str:
    """A header cell's text, its shared string's when it has one."""
    if cell.get("t") == "s":
        position = _stored(cell).strip()
        return strings.get(int(position), "") if position.isdecimal() else ""
    return _text(cell)


def not_fitting(counts: Mapping[str, int], column_type: str) -> int:
    """How many of a column's cells, counted by kind, don't fit `column_type` (ADR 0012). Text always fits, as every
    value can be read as text."""
    if column_type == "string":
        return 0
    return sum(counts.values()) - counts.get(column_type, 0)


def not_fitting_values(
    connection: duckdb.DuckDBPyConnection,
    path: Path,
    sheet: str,
    layout: SheetLayout,
    position: int,
    column_type: str,
    rows: int | None,
    limit: int,
) -> list[tuple[str, int]]:
    """A column's `limit` most frequent cells that don't fit `column_type`, by kind as `not_fitting` counts them, with
    their counts, ties in order (DRIVN-74 AC-16, ADR 0012). Its first `rows` below the header, as `load_sheet_rows`
    reads them, or every row with `None`. Each reads as its own kind, so a plain number in a date column is the
    number, not a date. Nothing is kept once this returns."""
    if column_type == "string":
        return []
    left, top, _, bottom = _bounds(layout.range)
    first_data = top + 1 if layout.has_header else top
    last = bottom if rows is None else min(bottom, first_data + rows - 1)
    wanted = left + position
    # shortcut: every distinct cell that doesn't fit is held until counted; move the count into DuckDB if a sheet's
    # columns of mostly other kinds turn out too large for memory.
    found: dict[tuple[str, str], int] = {}
    with _opened(path) as archive:
        parts = _parts(archive, sheet)
        styles = _style_kinds(archive, parts.styles)
        booleans, _ = _shared_strings(archive, parts.strings, set())
        for number, cells in _rows(archive, parts.sheet):
            if number > last:
                break
            if number < first_data:
                continue
            for column, cell in cells:
                if column != wanted:
                    continue
                kind = _kind(cell, styles, booleans)
                if kind is not None and kind != column_type:
                    # A shared string by its position until the text of those found is read, below.
                    key = (kind, f"s{_stored(cell).strip()}" if cell.get("t") == "s" else f"v{_text(cell)}")
                    found[key] = found.get(key, 0) + 1
        positions = {int(written[1:]) for _, written in found if written[0] == "s" and written[1:].isdecimal()}
        _, strings = _shared_strings(archive, parts.strings, positions, find_booleans=False)
    if not found:
        return []
    kinds, cells_found, counts = [], [], []
    for (kind, written), count in found.items():
        kinds.append(kind)
        cells_found.append(strings.get(int(written[1:]), "") if written[0] == "s" else written[1:])
        counts.append(count)
    shown = " ".join(
        f"WHEN '{kind}' THEN {_converted('cell', kind, layout.date1904)}"
        for kind in ("date", "time", "timestamp", "boolean")
    )
    return connection.execute(
        f"""
        SELECT shown, sum(found)::BIGINT AS found FROM (
            SELECT CASE kind {shown} ELSE cell END AS shown, found
            FROM (SELECT unnest(?::VARCHAR[]) AS kind, unnest(?::VARCHAR[]) AS cell, unnest(?::BIGINT[]) AS found)
        )
        GROUP BY shown ORDER BY found DESC, shown LIMIT {int(limit)}
        """,
        [kinds, cells_found, counts],
    ).fetchall()


def _typed(counts: dict[str, int]) -> tuple[str, str, int]:
    """A column's kind, type and cells not fitting it, from its cells counted by kind (ADR 0012)."""
    if not counts:
        return "string", "string", 0
    most = max(counts.values())
    leading = [kind for kind, count in counts.items() if count == most]
    column_type = TYPES.get(leading[0], "string") if len(leading) == 1 else "string"
    kind = "mixed" if len(counts) > 1 else leading[0]
    return kind, column_type, not_fitting(counts, column_type)


def sheet_layout(
    path: Path,
    sheet: str,
    chosen_range: str | None = None,
    has_header: bool | None = None,
    typed_rows: int | None = TYPED_ROWS,
    stopped: Callable[[], bool] = lambda: False,
) -> SheetLayout:
    """A worksheet's range, whether its first row is its header, and each column's name and type, from its
    XML (ADR 0012). Keeps no cell's value but the header's. Types come from the first `typed_rows` below the
    header, or every row with `None`; with none, every column is text and nothing past the header is read. Raise
    `NotAWorkbook` if there's no such worksheet or it's damaged, `TooLargeToUnpack` as `list_sheets` does, and
    `WalkStopped` once `stopped()` says so."""
    with _opened(path) as archive:
        parts = _parts(archive, sheet)
        styles = _style_kinds(archive, parts.styles)
        extent = _dimension(archive, parts.sheet) or _extent(archive, parts.sheet, stopped)
        if chosen_range is None:
            reference = extent
        else:
            # Only where the sheet has cells, as DuckDB reads every row and column a range names (ADR 0012).
            clipped = _clipped(chosen_range, extent)
            if clipped is None:
                return SheetLayout(chosen_range, bool(has_header), parts.date1904, ())
            reference = _reference(*clipped)
        left, top, right, bottom = _bounds(reference)
        header = {
            column: cell
            for column, cell in _row(archive, parts.sheet, top)
            if left <= column <= right
        }
        wanted = {
            int(position)
            for cell in header.values()
            if cell.get("t") == "s" and (position := _stored(cell).strip()).isdecimal()
        }
        # Typing no rows needs no booleans: then only the header's strings are read (ADR 0012).
        booleans, header_strings = _shared_strings(archive, parts.strings, wanted, find_booleans=typed_rows is None or typed_rows > 0)
        shown = {column: _shown(cell, header_strings) for column, cell in header.items()}
        # The user's setting, or else every cell of it text, DuckDB's own rule (ADR 0012).
        found_header = (
            has_header
            if has_header is not None
            else all(
                column in header
                and header[column].get("t") in ("s", "str", "inlineStr")
                and shown[column]
                for column in range(left, right + 1)
            )
        )
        first_data = top + 1 if found_header else top
        last_typed = bottom if typed_rows is None else min(bottom, first_data + typed_rows - 1)
        counts = _counts(archive, parts.sheet, (left, first_data, right, last_typed), styles, booleans, stopped)
    columns = range(left, right + 1)
    names = names_from_row(
        tuple(shown.get(column) if found_header else None for column in columns)
    )
    return SheetLayout(
        _reference(left, top, right, bottom),
        found_header,
        parts.date1904,
        tuple(
            SheetColumn(
                name, *_typed(counts.get(column, {})), counts=tuple(sorted(counts.get(column, {}).items()))
            )
            for name, column in zip(names, columns, strict=True)
        ),
    )


def _dimension(archive: zipfile.ZipFile, part: str) -> str | None:
    """The sheet's `<dimension>`, which comes before its cells. Reads no further."""
    with archive.open(part) as stream:
        for event, element in ElementTree.iterparse(stream, events=("start", "end")):
            name = _local(element.tag)
            if event == "end" and name == "dimension":
                return element.get("ref")
            if event == "start" and name == "sheetData":
                return None
    return None


ROW_NUMBER = re.compile(r"[1-9][0-9]{0,6}")


def _rows(
    archive: zipfile.ZipFile, part: str
) -> Iterator[tuple[int, list[tuple[int, ElementTree.Element]]]]:
    """Each row of a sheet in order, as its number and its cells by column. A row or cell without `r` is the one
    after the one before it, as OOXML allows. `<sheetData>` is emptied after each row, so a sheet of any size
    takes no more memory."""
    with archive.open(part) as stream:
        data = None
        previous = 0
        for event, element in ElementTree.iterparse(stream, events=("start", "end")):
            name = _local(element.tag)
            if event == "start":
                if name == "sheetData":
                    data = element
                continue
            if name != "row":
                continue
            reference = element.get("r")
            if reference is None:
                number = previous + 1
            elif ROW_NUMBER.fullmatch(reference):
                number = int(reference)
            else:
                raise NotAWorkbook
            previous = number
            cells, column = [], 0
            for cell in element:
                if _local(cell.tag) != "c":
                    continue
                at = cell.get("r")
                column = _position(at)[0] if at is not None else column + 1
                cells.append((column, cell))
            yield number, cells
            if data is not None:
                data.clear()


def _extent(archive: zipfile.ZipFile, part: str, stopped: Callable[[], bool] = lambda: False) -> str:
    """The range from the top-left of the sheet's cells to their bottom-right, for a sheet with no
    `<dimension>`. Raise `WalkStopped` once `stopped()` says so, as `_counts` does."""
    left = top = right = bottom = None
    for walked, (number, cells) in enumerate(_rows(archive, part), start=1):
        if walked % ROWS_BETWEEN_STOPS == 0 and stopped():
            raise WalkStopped
        for column, _ in cells:
            left = column if left is None else min(left, column)
            right = column if right is None else max(right, column)
            top = number if top is None else min(top, number)
            bottom = number if bottom is None else max(bottom, number)
    if left is None:
        return "A1:A1"
    return _reference(left, top, right, bottom)


def _row(archive: zipfile.ZipFile, part: str, wanted: int) -> list[tuple[int, ElementTree.Element]]:
    """The cells of one row, by column. Reads no further."""
    for number, cells in _rows(archive, part):
        if number == wanted:
            return cells
        if number > wanted:
            break
    return []


def _counts(
    archive: zipfile.ZipFile,
    part: str,
    bounds: tuple[int, int, int, int],
    styles: tuple[str, ...],
    booleans: frozenset[int],
    stopped: Callable[[], bool] = lambda: False,
) -> dict[int, dict[str, int]]:
    """Each column's cells within `bounds`, from its top row, counted by kind. Raise `WalkStopped` once `stopped()`
    says so, which it's asked every `ROWS_BETWEEN_STOPS` rows."""
    left, top, right, bottom = bounds
    counts: dict[int, dict[str, int]] = {}
    for walked, (number, cells) in enumerate(_rows(archive, part), start=1):
        if walked % ROWS_BETWEEN_STOPS == 0 and stopped():
            raise WalkStopped
        if number > bottom:
            break
        if number < top:
            continue
        for column, cell in cells:
            kind = _kind(cell, styles, booleans) if left <= column <= right else None
            if kind is not None:
                by_kind = counts.setdefault(column, {})
                by_kind[kind] = by_kind.get(kind, 0) + 1
    return counts


def _bounds(reference: str) -> tuple[int, int, int, int]:
    """A range's left column, top row, right column and bottom row. One cell, as `A1`, is a range too."""
    first, _, last = reference.partition(":")
    left, top = _position(first)
    right, bottom = _position(last or first)
    return left, top, right, bottom


# Excel's last column, XFD, and its last row.
LAST_COLUMN = 16_384
LAST_ROW = 1_048_576


def is_range(text: str) -> bool:
    """A range as the user may enter one: A1 style in upper case, from its top-left cell to its bottom-right,
    within Excel's last column and row. DuckDB would take `A1:B` and `A1:XFE4` (ADR 0012)."""
    first, colon, last = text.partition(":")
    if not colon or CELL_REFERENCE.fullmatch(first) is None or CELL_REFERENCE.fullmatch(last) is None:
        return False
    left, top = _position(first)
    right, bottom = _position(last)
    return left <= right <= LAST_COLUMN and top <= bottom <= LAST_ROW


def _reference(left: int, top: int, right: int, bottom: int) -> str:
    return f"{_column_letters(left)}{top}:{_column_letters(right)}{bottom}"


# Excel's last day, 9999-12-31, as a serial in each date system. 1904's count starts 1,462 days later.
LAST_SERIAL = 2_958_465
LAST_SERIAL_1904 = LAST_SERIAL - 1_462
# The sheet's cells in a range, its columns by position, so no name from the sheet is written into SQL. A row with
# every cell empty isn't one.
SHEET_CELLS = (
    "SELECT {shown} FROM read_xlsx("
    "?, sheet = ?, range = ?, header = false, all_varchar = true, stop_at_empty = false"
    ") AS cells({columns}) WHERE {not_empty}"
)


class SheetUnreadable(Exception):
    """A sheet's page can't be read. The message is written for the user and holds no cell or path."""


def _as_date(cell: str, date1904: bool) -> str:
    """A date's ISO text from the serial Excel stores. A serial out of Excel's dates stays as written, as the cast
    would fail the whole read (ADR 0012)."""
    serial = f"TRY_CAST({cell} AS DOUBLE)"
    day = f"CAST(floor({serial}) AS INTEGER)"
    if date1904:
        return (
            f"CASE WHEN {serial} >= 0 AND {serial} < {LAST_SERIAL_1904 + 1}"
            f" THEN CAST(DATE '1904-01-01' + {day} AS VARCHAR) ELSE {cell} END"
        )
    # Excel counts 1900-02-29, serial 60, which never was, so the days before it start a day later.
    return (
        f"CASE WHEN {serial} >= 61 AND {serial} < {LAST_SERIAL + 1}"
        f" THEN CAST(DATE '1899-12-30' + {day} AS VARCHAR)"
        f" WHEN {serial} >= 1 AND {serial} < 60 THEN CAST(DATE '1899-12-31' + {day} AS VARCHAR)"
        f" ELSE {cell} END"
    )


def _as_timestamp(cell: str, date1904: bool) -> str:
    """A date and time's text from its serial, to the millisecond, as `_as_date` reads the day."""
    serial = f"TRY_CAST({cell} AS DOUBLE)"
    since = f"to_microseconds(CAST(round({serial} * 86400000) AS BIGINT) * 1000)"
    if date1904:
        return (
            f"CASE WHEN {serial} >= 0 AND {serial} < {LAST_SERIAL_1904 + 1}"
            f" THEN CAST(TIMESTAMP '1904-01-01' + {since} AS VARCHAR) ELSE {cell} END"
        )
    return (
        f"CASE WHEN {serial} >= 61 AND {serial} < {LAST_SERIAL + 1}"
        f" THEN CAST(TIMESTAMP '1899-12-30' + {since} AS VARCHAR)"
        f" WHEN {serial} >= 1 AND {serial} < 60 THEN CAST(TIMESTAMP '1899-12-31' + {since} AS VARCHAR)"
        f" ELSE {cell} END"
    )


def _as_time(cell: str) -> str:
    """A time of day's text from the fraction of its serial, to the millisecond."""
    serial = f"TRY_CAST({cell} AS DOUBLE)"
    # The last millisecond of the day at most, as a fraction that rounds up to a whole day is no time of day.
    milliseconds = f"least(CAST(round(({serial} - floor({serial})) * 86400000) AS BIGINT), 86399999)"
    return (
        f"CASE WHEN {serial} >= 0 AND {serial} < {LAST_SERIAL + 1}"
        f" THEN CAST(TIME '00:00:00' + to_microseconds({milliseconds} * 1000) AS VARCHAR)"
        f" ELSE {cell} END"
    )


def _converted(cell: str, column_type: str, date1904: bool) -> str:
    """A cell as text, converted from what Excel stores by its column's type (ADR 0012)."""
    if column_type == "date":
        return _as_date(cell, date1904)
    if column_type == "timestamp":
        return _as_timestamp(cell, date1904)
    if column_type == "time":
        return _as_time(cell)
    if column_type == "boolean":
        return f"CASE {cell} WHEN '1' THEN 'true' WHEN '0' THEN 'false' ELSE {cell} END"
    return cell


def _clipped(chosen: str, extent: str) -> tuple[int, int, int, int] | None:
    """Where a range and the sheet's cells overlap, or None where they don't."""
    left, top, right, bottom = _bounds(chosen)
    extent_left, extent_top, extent_right, extent_bottom = _bounds(extent)
    clipped = (
        max(left, extent_left),
        max(top, extent_top),
        min(right, extent_right),
        min(bottom, extent_bottom),
    )
    return clipped if clipped[0] <= clipped[2] and clipped[1] <= clipped[3] else None


def read_sheet_page(
    path: Path,
    sheet: str,
    layout: SheetLayout,
    offset: int,
    limit: int,
    temp_directory: Path,
    memory_limit: str,
) -> CsvPage:
    """One page of a sheet's rows below its header, as text, in the layout's range, which `sheet_layout` clipped to
    the sheet's cells. A row with every cell empty isn't one. Nothing is kept once this returns (AC-10). Raise
    `NotAWorkbook` and `TooLargeToUnpack` as `sheet_layout` does, and `SheetUnreadable` with the user's
    message."""
    names = [column.name for column in layout.columns]
    # Checked again, as the file may have changed since its layout was read.
    with _opened(path) as archive:
        _parts(archive, sheet)
    left, top, right, bottom = _bounds(layout.range)
    first_data = top + 1 if layout.has_header else top
    if not names or first_data > bottom:
        return CsvPage(names, [], 0)
    cells = _cells_sql(layout, [column.column_type for column in layout.columns], cut=True)
    with duckdb_connection(temp_directory) as connection:
        connection.execute(f"SET memory_limit = '{memory_limit}'")
        load_excel(connection)
        try:
            rows = connection.execute(
                f"{cells} LIMIT ? OFFSET ?",
                [
                    literal_path(path),
                    sheet,
                    _reference(left, first_data, right, bottom),
                    limit,
                    offset,
                ],
            ).fetchall()
        except duckdb.OutOfMemoryException:
            raise SheetUnreadable(PAGE_OUT_OF_MEMORY) from None
        except duckdb.Error:
            # Changed or damaged since its layout was read. DuckDB's message names the path.
            raise NotAWorkbook from None
    return CsvPage(names, rows, 0)


def _cells_sql(layout: SheetLayout, types: Sequence[str], cut: bool) -> str:
    """`SHEET_CELLS` for the layout's columns, each converted by its type in `types`, and cut as a page shows it
    with `cut`."""
    cells = [f"c{n}" for n in range(len(layout.columns))]
    converted = [_converted(cell, column_type, layout.date1904) for cell, column_type in zip(cells, types, strict=True)]
    return SHEET_CELLS.format(
        shown=", ".join(
            f"left({value}, {MAX_CELL_CHARACTERS + 1}) AS {cell}" if cut else f"{value} AS {cell}"
            for cell, value in zip(cells, converted, strict=True)
        ),
        columns=", ".join(cells),
        not_empty=" OR ".join(f"{cell} IS NOT NULL" for cell in cells),
    )


def load_sheet_rows(
    connection: duckdb.DuckDBPyConnection,
    path: Path,
    sheet: str,
    layout: SheetLayout,
    types: Sequence[str],
    table: str,
    rows: int | None,
) -> bool:
    """A sheet's rows below its header into `table`, as text converted by `types`, its columns named `c0`, `c1` and
    so on, as profiling measures them (ADR 0013). Its first `rows` by row number, as the walk counts them, or every
    row with `None`. True if that's every row the layout's range holds. The connection must have loaded the
    extension."""
    left, top, right, bottom = _bounds(layout.range)
    first_data = top + 1 if layout.has_header else top
    last = bottom if rows is None else min(bottom, first_data + rows - 1)
    columns = [f"c{n}" for n in range(len(layout.columns))]
    if first_data > bottom:
        connection.execute(f"CREATE TABLE {table} ({', '.join(f'{column} VARCHAR' for column in columns)})")
        return True
    connection.execute(
        f"CREATE TABLE {table} AS {_cells_sql(layout, types, cut=False)}",
        [literal_path(path), sheet, _reference(left, first_data, right, last)],
    )
    return last == bottom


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
