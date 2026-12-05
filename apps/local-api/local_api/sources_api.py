"""`/api/sources`: connecting a CSV, XLSX or Parquet file by its path, and listing what is connected."""

import os
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import duckdb
from artifacts.profiles import RunInProgress
from artifacts.sources import (
    NoSuchSheet,
    NotChoosable,
    StoredField,
    StoredParquetSource,
    StoredPostgresSource,
    StoredSheet,
    StoredSource,
    StoredXlsxSource,
    add_csv_source,
    add_parquet_source,
    add_xlsx_source,
    find_source,
    find_source_by_path,
    list_sources,
    save_corrected_settings,
    save_selection,
    save_sheet_columns,
    save_sheet_settings,
)
from artifacts.workspace import Workspace
from connectors.csv_files import (
    NOT_REGULAR_FILE,
    CsvError,
    detect_encoding,
    duckdb_connection,
    normalised_type,
    read_columns,
    read_page,
    scan_csv,
)
from connectors.excel import (
    READER_DAMAGED,
    ExcelUnavailable,
    NotAWorkbook,
    Sheet,
    SheetColumn,
    SheetLayout,
    SheetUnreadable,
    TooLargeToUnpack,
    compound_streams,
    is_range,
    is_workbook,
    list_sheets,
    load_excel,
    read_sheet_page,
    sheet_layout,
)
from connectors.parquet_files import (
    NOT_PARQUET,
    ParquetError,
    is_parquet,
    read_metadata,
)
from connectors.parquet_files import read_page as read_parquet_page
from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from local_api.pages import (
    DEFAULT_PAGE_ROWS,
    MAX_OFFSET,
    MAX_PAGE_ROWS,
    PageResponse,
    shown_cell,
)
from local_api.postgres_api import KeptPasswords, PostgresSourceResponse, postgres_response
from local_api.profile_jobs import PROFILE_MEMORY_LIMIT

# A URL such as s3://bucket/events.parquet or file:///data/events.csv. A scheme has two letters
# or more, as Windows reads C://data as a path on drive C.
REMOTE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+://")
RUN_ON_THIS_FILE = (
    "A profile is running on this file. Wait for it to finish, then save your settings."
)
# A database's rows are a chosen object's, at /api/sources/{id}/objects/{object_id}/rows (DRIVN-50).
ONE_OBJECT_AT_A_TIME = "A database is previewed one chosen object at a time."
# And a workbook's are a chosen sheet's (DRIVN-67).
ONE_SHEET_AT_A_TIME = "A workbook is previewed one chosen sheet at a time."
OLDER_EXCEL = (
    "This is an older Excel file (.xls), which DrivnX can't read. Save it as .xlsx in Excel, then"
    " connect it again."
)
PASSWORD_PROTECTED = (
    "This workbook is password-protected, so DrivnX can't read it. Save a copy without a"
    " password, then connect that."
)
NOT_A_WORKBOOK = "This file isn't an Excel workbook, so it can't be read as one."
# Only chart sheets, or none: nothing to choose, preview or profile (DRIVN-60 AC-28).
NO_WORKSHEETS = "This workbook has no sheets with cells to read."
ONLY_A_WORKBOOK = "Only a workbook has sheets."
NOT_A_SHEET = "Some of these aren't sheets of this workbook."
NO_SUCH_SHEET = "There's no such sheet."
# Any profile, not only one of this workbook (DRIVN-60 AC-27).
A_PROFILE_IS_RUNNING = "A profile is running. Wait for it to finish, then save these settings again."
NOT_A_RANGE = "Enter a range like B3:F200, from its top-left cell to its bottom-right cell."
# Only a chosen sheet is previewed or profiled (DRIVN-60 AC-02).
NOT_CHOSEN = "Choose this sheet to preview or profile it."
NO_FILE_SETTINGS = "A database has no file settings."
NO_PARQUET_SETTINGS = "A Parquet file has no file settings."
NO_WORKBOOK_SETTINGS = "A workbook has no file settings."


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("must not contain a NUL character")
    return value


class SourceRequest(BaseModel):
    path: Annotated[
        str,
        StringConstraints(min_length=1, max_length=4096),
        AfterValidator(_no_nul),
    ]


class SettingsRequest(BaseModel):
    delimiter: Literal[",", ";", "\t", "|"]
    encoding: Literal["UTF-8", "UTF-16 LE", "UTF-16 BE", "Latin-1", "Windows-1252"]
    has_header: bool
    # None leaves the number to be worked out on every read.
    skip_lines: Annotated[int, Field(ge=0, le=1000)] | None


class ColumnResponse(BaseModel):
    name: str
    physical_type: str
    normalised_type: str


class SourceResponse(BaseModel):
    id: str
    kind: Literal["csv"] = "csv"
    name: str
    path: str
    delimiter: str
    encoding: str
    has_header: bool
    skip_lines: int | None
    size_bytes: int
    modified_at: str
    available: bool
    columns: list[ColumnResponse]


class SheetsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The chosen sheets' ids, as the source listed them. An empty list chooses none.
    sheet_ids: Annotated[
        list[Annotated[str, StringConstraints(min_length=1, max_length=64)]],
        Field(max_length=100_000),
    ]


class SheetSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # From its top-left cell to its bottom-right, as `B3:F200` (DRIVN-60 AC-03).
    range: str
    has_header: bool


class ParquetSourceResponse(BaseModel):
    id: str
    kind: Literal["parquet"] = "parquet"
    name: str
    path: str
    size_bytes: int
    modified_at: str
    available: bool
    row_count: int
    row_group_count: int
    created_by: str | None
    columns: list[ColumnResponse]


class SheetResponse(BaseModel):
    id: str
    name: str
    hidden: bool
    chosen: bool


class XlsxSourceResponse(BaseModel):
    id: str
    kind: Literal["xlsx"] = "xlsx"
    name: str
    path: str
    size_bytes: int
    modified_at: str
    available: bool
    # In workbook order. A chart sheet holds no cells, so it isn't listed (AC-01).
    sheets: list[SheetResponse]


class SheetDetailResponse(SheetResponse):
    # The range read: the user's, or the sheet's own until they correct it (ADR 0012).
    range: str
    range_corrected: bool
    has_header: bool
    # A column of more than one kind of cell has the physical type "mixed" (AC-04).
    columns: list[ColumnResponse]


FileSourceResponse = SourceResponse | ParquetSourceResponse | XlsxSourceResponse


def is_available(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        # is_file() only answers False for a missing file. A folder that has lost its permissions
        # or a dead network drive raises, and must not take the whole source list down with it.
        return False


def _columns(fields: tuple[StoredField, ...]) -> list[ColumnResponse]:
    return [
        ColumnResponse(
            name=field.name,
            physical_type=field.physical_type,
            normalised_type=field.normalised_type,
        )
        for field in fields
    ]


def _parquet_response(source: StoredParquetSource) -> ParquetSourceResponse:
    return ParquetSourceResponse(
        id=source.id,
        name=source.path.name,
        path=str(source.path),
        size_bytes=source.size_bytes,
        modified_at=source.modified_at,
        available=is_available(source.path),
        row_count=source.row_count,
        row_group_count=source.row_group_count,
        created_by=source.created_by,
        columns=_columns(source.fields),
    )


def _xlsx_response(source: StoredXlsxSource) -> XlsxSourceResponse:
    return XlsxSourceResponse(
        id=source.id,
        name=source.path.name,
        path=str(source.path),
        size_bytes=source.size_bytes,
        modified_at=source.modified_at,
        available=is_available(source.path),
        sheets=[
            SheetResponse(id=sheet.id, name=sheet.name, hidden=sheet.hidden, chosen=sheet.chosen)
            for sheet in source.sheets
        ],
    )


def _file_response(
    source: StoredSource | StoredParquetSource | StoredXlsxSource,
) -> FileSourceResponse:
    if isinstance(source, StoredXlsxSource):
        return _xlsx_response(source)
    if isinstance(source, StoredParquetSource):
        return _parquet_response(source)
    return _response(source)


def first_chosen(sheets: tuple[Sheet, ...]) -> int:
    """The first visible sheet starts chosen, or the first sheet when every one is hidden."""
    return next((index for index, sheet in enumerate(sheets) if not sheet.hidden), 0)


def _response(source: StoredSource) -> SourceResponse:
    return SourceResponse(
        id=source.id,
        name=source.path.name,
        path=str(source.path),
        delimiter=source.delimiter,
        encoding=source.encoding,
        has_header=source.has_header,
        skip_lines=source.skip_lines,
        size_bytes=source.size_bytes,
        modified_at=source.modified_at,
        available=is_available(source.path),
        columns=_columns(source.fields),
    )


def _refuse(message: str) -> HTTPException:
    # The message never repeats the path, so a path can't end up in a log or an error report.
    return HTTPException(status_code=422, detail=message)


def cannot_read(message: str) -> HTTPException:
    # The request was fine, and the file is no longer in a state that can answer it.
    return HTTPException(status_code=409, detail=message)


def modified_at(stat: os.stat_result) -> str:
    return datetime.fromtimestamp(stat.st_mtime, UTC).isoformat()


def current_encoding(source: StoredSource) -> str:
    """Read with the saved encoding unless the file changed, because detecting reads all of it.

    An encoding the user chose always stays.
    """
    if source.corrected:
        return source.encoding
    stat = source.path.stat()
    unchanged = (
        stat.st_size == source.size_bytes and modified_at(stat) == source.modified_at
    )
    return source.encoding if unchanged else detect_encoding(source.path)


@contextmanager
def _reading_a_sheet() -> Iterator[None]:
    """A sheet's file read as the user is told: changed, damaged or too large since it was connected."""
    try:
        yield
    except NotAWorkbook:
        raise cannot_read(NOT_A_WORKBOOK) from None
    except (TooLargeToUnpack, SheetUnreadable) as error:
        raise cannot_read(str(error)) from None
    except PermissionError:
        raise cannot_read("DrivnX doesn't have permission to read this file.") from None
    except OSError:
        raise cannot_read("DrivnX couldn't read this file.") from None


def _stored_fields(layout: SheetLayout) -> tuple[StoredField, ...]:
    return tuple(
        StoredField(column.name, column.kind, column.column_type) for column in layout.columns
    )


def keep_chosen_columns(workspace: Workspace, source: StoredXlsxSource) -> None:
    """Each chosen sheet's columns, kept when it's chosen or profiled and outside the write lock, for a sheet that has
    none yet (ADR 0012, decision 7). One whose walk fails again stays without them."""
    for sheet in source.sheets:
        if sheet.chosen and not sheet.fields:
            fields = _chosen_columns(source.path, sheet.name, sheet.range, sheet.has_header)
            with suppress(NoSuchSheet):
                # Unless its settings were saved meanwhile, with the columns they give.
                save_sheet_columns(workspace.engine, source.id, sheet.id, fields)


def _chosen_columns(
    path: Path, sheet: str, chosen_range: str | None = None, has_header: bool | None = None
) -> tuple[StoredField, ...]:
    """A sheet's columns as it's chosen, or none when its walk fails. The choice stands, and its details say why when
    they're read (ADR 0012, decision 7)."""
    try:
        return _stored_fields(sheet_layout(path, sheet, chosen_range, has_header))
    except (NotAWorkbook, TooLargeToUnpack, SheetUnreadable, OSError):
        return ()


def _sheet_response(sheet: StoredSheet, layout: SheetLayout) -> SheetDetailResponse:
    return SheetDetailResponse(
        id=sheet.id,
        name=sheet.name,
        hidden=sheet.hidden,
        chosen=sheet.chosen,
        # As the user entered it, though only the part holding cells is read.
        range=sheet.range or layout.range,
        range_corrected=sheet.range is not None,
        has_header=layout.has_header,
        columns=[
            ColumnResponse(
                name=column.name,
                physical_type=column.kind,
                normalised_type=column.column_type,
            )
            for column in layout.columns
        ],
    )


def _readable_file(text: str) -> Path:
    if REMOTE.match(text):
        raise _refuse(
            "DrivnX reads files on this computer only. Enter the full path to a file."
        )
    try:
        expanded = Path(text).expanduser()
    except RuntimeError:
        raise _refuse(
            "DrivnX couldn't work out your home directory. Enter the full path."
        ) from None
    if not expanded.is_absolute():
        raise _refuse("Enter the full path to the file, not a relative one.")
    try:
        path = expanded.resolve()
        # A link can lead to a name that isn't valid text, which can't be stored or sent back.
        str(path).encode()
        if path.is_dir():
            raise _refuse(
                "This path is a folder. Enter the path to a CSV, XLSX or Parquet file; "
                "a folder of Parquet files isn't supported yet."
            )
        if not path.exists():
            raise _refuse("There's no file at this path.")
        if not path.is_file():
            raise _refuse(NOT_REGULAR_FILE)
        with path.open("rb"):
            pass
    except UnicodeEncodeError:
        raise _refuse(
            "This path has characters that aren't valid text. "
            "Rename the file or folder and connect it again."
        ) from None
    except PermissionError:
        raise _refuse("DrivnX doesn't have permission to read this file.") from None
    except (OSError, RuntimeError):
        # Python 3.12's resolve() raises RuntimeError on a symlink loop.
        raise _refuse("DrivnX couldn't read this path.") from None
    return path


def sources_router(workspace: Workspace, kept: KeptPasswords) -> APIRouter:
    router = APIRouter(prefix="/api/sources")

    @router.get("")
    def get_sources() -> list[FileSourceResponse | PostgresSourceResponse]:
        return [
            postgres_response(source, kept)
            if isinstance(source, StoredPostgresSource)
            else _file_response(source)
            for source in list_sources(workspace.engine)
        ]

    @router.post("", status_code=201)
    def connect_source(body: SourceRequest, response: Response) -> FileSourceResponse:
        path = _readable_file(body.path)
        existing = find_source_by_path(workspace.engine, path)
        if existing is not None:
            response.status_code = 200
            return _file_response(existing)
        try:
            parquet = is_parquet(path)
            workbook = is_workbook(path)
            streams = compound_streams(path)
        except OSError:
            # Gone or locked since the checks. The error's text holds the path.
            raise _refuse("DrivnX couldn't read this file.") from None
        except NotAWorkbook:
            raise _refuse(NOT_A_WORKBOOK) from None
        # Excel 97-2003's cells, or Excel 5 and 95's.
        if streams & {"Workbook", "Book"}:
            raise _refuse(OLDER_EXCEL)
        # A workbook Excel encrypted with a password ([MS-OFFCRYPTO]).
        if "EncryptedPackage" in streams:
            raise _refuse(PASSWORD_PROTECTED)
        if parquet:
            return _connect_parquet(path, response)
        if workbook:
            with duckdb_connection(workspace.temp_directory) as connection:
                try:
                    load_excel(connection)
                except ExcelUnavailable as error:
                    raise _refuse(str(error)) from None
                except (duckdb.Error, OSError):
                    # A bundled file DuckDB refuses, or a folder DrivnX can't search. Either
                    # error's text names the file's path.
                    raise _refuse(READER_DAMAGED) from None
            return _connect_xlsx(path, response)
        try:
            scan = scan_csv(path, workspace.temp_directory)
            stat = path.stat()
        except CsvError as error:
            # Named as Parquet or a workbook, and neither that nor text.
            if path.suffix.lower() == ".parquet":
                raise _refuse(NOT_PARQUET) from None
            if path.suffix.lower() == ".xlsx":
                raise _refuse(NOT_A_WORKBOOK) from None
            raise _refuse(str(error)) from None
        except OSError:
            raise _refuse("DrivnX couldn't read this file.") from None
        source = StoredSource(
            id=uuid.uuid4().hex,
            path=path,
            delimiter=scan.detection.delimiter,
            encoding=scan.detection.encoding,
            has_header=scan.detection.has_header,
            size_bytes=stat.st_size,
            modified_at=modified_at(stat),
            fields=tuple(
                StoredField(
                    column.name, column.duckdb_type, normalised_type(column.duckdb_type)
                )
                for column in scan.columns
            ),
        )
        if not add_csv_source(workspace.engine, source):
            # Someone connected the same path while this one was being scanned.
            response.status_code = 200
            existing = find_source_by_path(workspace.engine, path)
            assert existing is not None
            return _file_response(existing)
        return _response(source)

    def _connect_parquet(path: Path, response: Response) -> ParquetSourceResponse:
        try:
            metadata = read_metadata(path, workspace.temp_directory)
            stat = path.stat()
        except ParquetError as error:
            raise _refuse(str(error)) from None
        except OSError:
            raise _refuse("DrivnX couldn't read this file.") from None
        source = StoredParquetSource(
            id=uuid.uuid4().hex,
            path=path,
            size_bytes=stat.st_size,
            modified_at=modified_at(stat),
            row_count=metadata.row_count,
            row_group_count=metadata.row_group_count,
            created_by=metadata.created_by,
            fields=tuple(
                StoredField(
                    column.name, column.duckdb_type, normalised_type(column.duckdb_type)
                )
                for column in metadata.columns
            ),
        )
        if not add_parquet_source(workspace.engine, source):
            # Someone connected the same path while this one was being read.
            response.status_code = 200
            existing = find_source_by_path(workspace.engine, path)
            assert existing is not None
            return _file_response(existing)
        return _parquet_response(source)

    def _connect_xlsx(path: Path, response: Response) -> XlsxSourceResponse:
        try:
            sheets = list_sheets(path)
            stat = path.stat()
        except NotAWorkbook:
            raise _refuse(NOT_A_WORKBOOK) from None
        except TooLargeToUnpack as error:
            raise _refuse(str(error)) from None
        except OSError:
            # Gone or locked since the checks. The error's text holds the path.
            raise _refuse("DrivnX couldn't read this file.") from None
        if not sheets:
            raise _refuse(NO_WORKSHEETS)
        chosen = first_chosen(sheets)
        source = StoredXlsxSource(
            id=uuid.uuid4().hex,
            path=path,
            size_bytes=stat.st_size,
            modified_at=modified_at(stat),
            sheets=tuple(
                StoredSheet(
                    uuid.uuid4().hex,
                    sheet.name,
                    sheet.hidden,
                    index == chosen,
                    # Kept as it's chosen (ADR 0012, decision 7).
                    fields=_chosen_columns(path, sheet.name) if index == chosen else (),
                )
                for index, sheet in enumerate(sheets)
            ),
        )
        if not add_xlsx_source(workspace.engine, source):
            # Someone connected the same path while this one was being read.
            response.status_code = 200
            existing = find_source_by_path(workspace.engine, path)
            assert existing is not None
            return _file_response(existing)
        return _xlsx_response(source)

    @router.put("/{source_id}/sheets")
    def choose_sheets(source_id: str, body: SheetsRequest) -> XlsxSourceResponse:
        """Choose exactly these sheets of a workbook to preview and profile (DRIVN-60 AC-02)."""
        source = find_source(workspace.engine, source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="There's no such source.")
        if not isinstance(source, StoredXlsxSource):
            raise cannot_read(ONLY_A_WORKBOOK)
        try:
            save_selection(workspace.engine, source_id, frozenset(body.sheet_ids))
        except NotChoosable:
            raise HTTPException(status_code=422, detail=NOT_A_SHEET) from None
        chosen = find_source(workspace.engine, source_id)
        assert isinstance(chosen, StoredXlsxSource)
        keep_chosen_columns(workspace, chosen)
        return _xlsx_response(chosen)

    def _chosen_sheet(source_id: str, sheet_id: str) -> tuple[StoredXlsxSource, StoredSheet]:
        source = find_source(workspace.engine, source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="There's no such source.")
        if not isinstance(source, StoredXlsxSource):
            raise cannot_read(ONLY_A_WORKBOOK)
        sheet = next((sheet for sheet in source.sheets if sheet.id == sheet_id), None)
        if sheet is None:
            raise HTTPException(status_code=404, detail=NO_SUCH_SHEET)
        if not sheet.chosen:
            raise cannot_read(NOT_CHOSEN)
        if not is_available(source.path):
            raise cannot_read(
                "DrivnX can't find this file. It may have moved or been deleted."
            )
        return source, sheet

    def _layout(source: StoredXlsxSource, sheet: StoredSheet) -> SheetLayout:
        """The sheet's range and header, with its kept columns. A GET saves nothing (DRIVN-8 AC-13), so a sheet
        with none kept is walked on each read (ADR 0012, decision 7)."""
        kept = tuple(
            SheetColumn(field.name, field.physical_type, field.normalised_type, 0)
            for field in sheet.fields
        )
        with _reading_a_sheet():
            if kept:
                # Its range and header only, which reads no further than the header.
                found = sheet_layout(
                    source.path, sheet.name, sheet.range, sheet.has_header, typed_rows=0
                )
                # Unless the file's header has changed since.
                if [column.name for column in kept] == [column.name for column in found.columns]:
                    return replace(found, columns=kept)
            return sheet_layout(source.path, sheet.name, sheet.range, sheet.has_header)

    @router.get("/{source_id}/sheets/{sheet_id}")
    def get_sheet(source_id: str, sheet_id: str) -> SheetDetailResponse:
        """A chosen sheet's range, header and typed columns (DRIVN-60 AC-03, AC-04)."""
        source, sheet = _chosen_sheet(source_id, sheet_id)
        return _sheet_response(sheet, _layout(source, sheet))

    @router.put("/{source_id}/sheets/{sheet_id}/settings")
    def save_sheet(source_id: str, sheet_id: str, body: SheetSettingsRequest) -> SheetDetailResponse:
        """Correct a chosen sheet's range and header. It's saved as a new sheet, so its id changes, as a CSV's
        does (DRIVN-60 AC-03)."""
        source, sheet = _chosen_sheet(source_id, sheet_id)
        if not is_range(body.range):
            raise _refuse(NOT_A_RANGE)
        with _reading_a_sheet():
            layout = sheet_layout(source.path, sheet.name, body.range, body.has_header)
        try:
            corrected_id = save_sheet_settings(
                workspace.engine,
                source_id,
                sheet_id,
                body.range,
                body.has_header,
                _stored_fields(layout),
            )
        except RunInProgress:
            raise HTTPException(status_code=409, detail=A_PROFILE_IS_RUNNING) from None
        except NoSuchSheet:
            # Corrected by another request meanwhile, so it's another sheet now.
            raise HTTPException(status_code=404, detail=NO_SUCH_SHEET) from None
        corrected = replace(sheet, id=corrected_id, range=body.range, has_header=body.has_header)
        return _sheet_response(corrected, layout)

    @router.get("/{source_id}/sheets/{sheet_id}/rows")
    def get_sheet_rows(
        source_id: str,
        sheet_id: str,
        offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE_ROWS)] = DEFAULT_PAGE_ROWS,
    ) -> PageResponse:
        """A page of a chosen sheet's rows, read from the file and never saved (DRIVN-60 AC-10)."""
        source, sheet = _chosen_sheet(source_id, sheet_id)
        layout = _layout(source, sheet)
        with _reading_a_sheet():
            # One row more than the page shows whether there is a next page, without counting rows.
            page = read_sheet_page(
                source.path,
                sheet.name,
                layout,
                offset,
                limit + 1,
                workspace.temp_directory,
                PROFILE_MEMORY_LIMIT,
            )
        return PageResponse(
            columns=[shown_cell(name) for name in page.columns],
            rows=[[shown_cell(value) for value in row] for row in page.rows[:limit]],
            offset=offset,
            has_next=len(page.rows) > limit,
            skipped_lines=0,
        )

    @router.put("/{source_id}/settings")
    def save_settings(source_id: str, body: SettingsRequest) -> SourceResponse:
        source = find_source(workspace.engine, source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="There's no such source.")
        if isinstance(source, StoredPostgresSource):
            raise cannot_read(NO_FILE_SETTINGS)
        if isinstance(source, StoredParquetSource):
            raise cannot_read(NO_PARQUET_SETTINGS)
        if isinstance(source, StoredXlsxSource):
            raise cannot_read(NO_WORKBOOK_SETTINGS)
        if not is_available(source.path):
            raise cannot_read(
                "DrivnX can't find this file. It may have moved or been deleted."
            )
        try:
            columns = read_columns(
                source.path,
                body.encoding,
                body.delimiter,
                body.has_header,
                body.skip_lines,
                workspace.temp_directory,
            )
            stat = source.path.stat()
        except CsvError as error:
            raise _refuse(str(error)) from None
        except PermissionError:
            raise cannot_read(
                "DrivnX doesn't have permission to read this file."
            ) from None
        except OSError:
            raise cannot_read("DrivnX couldn't read this file.") from None
        corrected = replace(
            source,
            delimiter=body.delimiter,
            encoding=body.encoding,
            has_header=body.has_header,
            skip_lines=body.skip_lines,
            size_bytes=stat.st_size,
            modified_at=modified_at(stat),
            fields=tuple(
                StoredField(
                    column.name, column.duckdb_type, normalised_type(column.duckdb_type)
                )
                for column in columns
            ),
        )
        try:
            save_corrected_settings(workspace.engine, corrected)
        except RunInProgress:
            raise HTTPException(status_code=409, detail=RUN_ON_THIS_FILE) from None
        return _response(corrected)

    @router.get("/{source_id}/rows")
    def get_rows(
        source_id: str,
        offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE_ROWS)] = DEFAULT_PAGE_ROWS,
    ) -> PageResponse:
        source = find_source(workspace.engine, source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="There's no such source.")
        if isinstance(source, StoredPostgresSource):
            raise cannot_read(ONE_OBJECT_AT_A_TIME)
        if isinstance(source, StoredXlsxSource):
            raise cannot_read(ONE_SHEET_AT_A_TIME)
        if not is_available(source.path):
            raise cannot_read(
                "DrivnX can't find this file. It may have moved or been deleted."
            )
        # One row more than the page shows whether there is a next page, without counting rows.
        try:
            if isinstance(source, StoredParquetSource):
                page = read_parquet_page(
                    source.path, offset, limit + 1, workspace.temp_directory
                )
            else:
                page = read_page(
                    source.path,
                    current_encoding(source),
                    source.delimiter,
                    source.has_header,
                    offset,
                    limit + 1,
                    workspace.temp_directory,
                    source.skip_lines,
                )
        except (CsvError, ParquetError) as error:
            raise cannot_read(str(error)) from None
        except PermissionError:
            raise cannot_read(
                "DrivnX doesn't have permission to read this file."
            ) from None
        except OSError:
            raise cannot_read("DrivnX couldn't read this file.") from None
        return PageResponse(
            columns=[shown_cell(name) for name in page.columns],
            rows=[[shown_cell(value) for value in row] for row in page.rows[:limit]],
            offset=offset,
            has_next=len(page.rows) > limit,
            skipped_lines=page.skipped_lines,
        )

    return router
