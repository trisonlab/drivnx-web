"""Reading a sheet: its range, header and each column's type, DRIVN-60 AC-03, AC-04 and AC-05 (DRIVN-67, ADR
0012). The workbooks are written by hand, so the expected types come from the XML each test wrote."""

import tracemalloc
import zipfile
from pathlib import Path

import duckdb
import pytest
from connectors.excel import (
    NotAWorkbook,
    SheetColumn,
    SheetUnreadable,
    TooLargeToUnpack,
    WalkStopped,
    not_fitting_values,
    read_sheet_page,
    sheet_layout,
)

from ..xlsx_writer import workbook
from .test_xlsx_sources import declaring, sales


def cell(ref: str, value: object, *, kind: str | None = None, style: int | None = None) -> str:
    """One cell: a number by default, `kind="inlineStr"` for text written in the cell, or another `t`."""
    shown = f' t="{kind}"' if kind else ""
    styled = f' s="{style}"' if style is not None else ""
    inner = f"<is><t>{value}</t></is>" if kind == "inlineStr" else f"<v>{value}</v>"
    return f'<c r="{ref}"{shown}{styled}>{inner}</c>'


def text(ref: str, value: str) -> str:
    return cell(ref, value, kind="inlineStr")


def rows(*cells_by_row: list[str], first: int = 1) -> str:
    return "".join(
        f'<row r="{number}">{"".join(cells)}</row>'
        for number, cells in enumerate(cells_by_row, start=first)
    )


def sheet(path: Path, data: str, dimension: str | None = None, **options: object) -> Path:
    """A workbook of one worksheet, `Data`, holding these rows."""
    shown = f'<dimension ref="{dimension}"/>' if dimension else ""
    return workbook(
        path,
        [("Data", "worksheet", None)],
        content={"Data": f"{shown}<sheetData>{data}</sheetData>"},
        **options,
    )


def test_a_column_of_numbers_and_text_takes_the_type_most_of_its_cells_share(
    tmp_path: Path,
) -> None:
    # DRIVN-60/AC-04: "a column `Amount` with the cells 10, 12.5, `n/a` and 7 ... a profile counts 1 of its 4
    # cells as not fitting the type `number`".
    path = sheet(
        tmp_path / "amounts.xlsx",
        rows(
            [text("A1", "Amount")],
            [cell("A2", 10)],
            [cell("A3", 12.5)],
            [text("A4", "n/a")],
            [cell("A5", 7)],
        ),
        dimension="A1:A5",
    )

    layout = sheet_layout(path, "Data")

    assert layout.range == "A1:A5"
    assert layout.has_header is True
    assert layout.columns == (SheetColumn("Amount", "mixed", "number", 1),)


# How Excel shows a number under each format (ECMA-376 Part 1, 18.8.30, for the built-in ids), and so the column
# type ADR 0012 gives it. An elapsed time can pass 24 hours, so it's a number, not a time of day.
FORMATS = [
    (14, "date"),  # mm-dd-yy
    (15, "date"),  # d-mmm-yy
    (17, "date"),  # mmm-yy
    (27, "date"),  # an East Asian date, shown by the locale
    (57, "date"),
    (18, "time"),  # h:mm AM/PM
    (21, "time"),  # h:mm:ss
    (45, "time"),  # mm:ss
    (22, "timestamp"),  # m/d/yy h:mm
    (46, "number"),  # [h]:mm:ss
    (0, "number"),  # General
    (2, "number"),  # 0.00
    (49, "number"),  # @
    ((164, "dd/mm/yyyy"), "date"),
    ((165, "[$-409]mmmm d, yyyy"), "date"),
    ((166, "mmm"), "date"),
    ((167, "hh:mm:ss"), "time"),
    ((168, "yyyy-mm-dd hh:mm"), "timestamp"),
    ((169, "[h]:mm"), "number"),
    ((170, "[mm]:ss"), "number"),
    ((171, '"Day "0'), "number"),
    ((172, "[Red]0.00"), "number"),
    ((173, "0.00\\d"), "number"),
    ((174, "General"), "number"),
]


@pytest.mark.parametrize(("number_format", "column_type"), FORMATS)
def test_a_number_is_typed_by_how_its_format_shows_it(
    tmp_path: Path, number_format: int | tuple[int, str], column_type: str
) -> None:
    # DRIVN-60/AC-04: "Given a column of cells formatted as dates, then it's a date column".
    path = sheet(
        tmp_path / "formatted.xlsx",
        rows(
            [text("A1", "When")],
            [cell("A2", 45292.75, style=1)],
            [cell("A3", 45293.25, style=1)],
        ),
        dimension="A1:A3",
        formats=[number_format],
    )

    (column,) = sheet_layout(path, "Data").columns

    assert column == SheetColumn("When", column_type, column_type, 0)


def test_true_and_false_are_booleans_whether_excel_stores_them_as_booleans_or_as_text(
    tmp_path: Path,
) -> None:
    # DRIVN-60/AC-04: "a column of TRUE and FALSE is a boolean one", in any of the ways a cell holds them: a
    # boolean cell, a shared string, an inline string or a formula's cached text (ADR 0012).
    path = sheet(
        tmp_path / "flags.xlsx",
        rows(
            [text("A1", "Cell"), text("B1", "Shared"), text("C1", "Inline"), text("D1", "Formula"), text("E1", "Yes")],
            [
                cell("A2", 1, kind="b"),
                cell("B2", 0, kind="s"),
                text("C2", "TRUE"),
                cell("D2", "FALSE", kind="str"),
                cell("E2", 3, kind="s"),
            ],
            [
                cell("A3", 0, kind="b"),
                cell("B3", 1, kind="s"),
                text("C3", " false "),
                cell("D3", "true", kind="str"),
                cell("E3", 4, kind="s"),
            ],
            [cell("A4", 1, kind="b"), cell("B4", 2, kind="s"), text("C4", "True"), cell("D4", "TRUE", kind="str"), cell("E4", 3, kind="s")],
        ),
        dimension="A1:E4",
        strings=["TRUE", "false", " True ", "yes", "no"],
    )

    columns = sheet_layout(path, "Data").columns

    assert columns == (
        SheetColumn("Cell", "boolean", "boolean", 0),
        SheetColumn("Shared", "boolean", "boolean", 0),
        SheetColumn("Inline", "boolean", "boolean", 0),
        SheetColumn("Formula", "boolean", "boolean", 0),
        SheetColumn("Yes", "string", "string", 0),
    )


def test_a_header_held_in_shared_strings_names_its_columns(tmp_path: Path) -> None:
    # DRIVN-60/AC-03: "the columns are the names in" the header row. Excel keeps a cell's text in the shared
    # strings, so the header's names are read from there, and no other string is.
    path = sheet(
        tmp_path / "shared.xlsx",
        rows(
            [cell("A1", 1, kind="s"), cell("B1", 0, kind="s")],
            [cell("A2", 7), cell("B2", 2, kind="s")],
        ),
        dimension="A1:B2",
        strings=["Région", "Total", "north"],
    )

    layout = sheet_layout(path, "Data")

    assert layout.has_header is True
    assert [column.name for column in layout.columns] == ["Total", "Région"]


def test_a_first_row_with_a_number_in_it_is_data_and_the_columns_are_numbered(tmp_path: Path) -> None:
    # DRIVN-60/AC-03: "Given no header, then the columns are named `column0`, `column1` and so on, as a CSV's
    # are." A first row is a header only if every cell in it is text (ADR 0012), so `2024` makes it data.
    path = sheet(
        tmp_path / "years.xlsx",
        rows(
            [text("A1", "region"), cell("B1", 2024)],
            [text("A2", "north"), text("B2", "n/a")],
            [text("A3", "south"), cell("B3", 2025)],
        ),
        dimension="A1:B3",
    )

    layout = sheet_layout(path, "Data")

    assert layout.has_header is False
    # Counted, 2024 makes `column1` two numbers to one text; left out, it would be a tie, so text.
    assert layout.columns == (
        SheetColumn("column0", "string", "string", 0),
        SheetColumn("column1", "mixed", "number", 1),
    )


def test_the_users_header_setting_wins_over_the_rule(tmp_path: Path) -> None:
    # DRIVN-60/AC-03: the user says whether the first row is the header. A number in it is then a name, as
    # `names_from_row` names a CSV's, and text in it is then data.
    years = sheet(
        tmp_path / "years.xlsx",
        rows(
            [text("A1", "region"), cell("B1", 2024)],
            [text("A2", "north"), text("B2", "n/a")],
            [text("A3", "south"), cell("B3", 2025)],
        ),
        dimension="A1:B3",
    )
    amounts = sheet(
        tmp_path / "amounts.xlsx",
        rows([text("A1", "Amount")], [cell("A2", 10)], [cell("A3", 12.5)]),
        dimension="A1:A3",
    )

    named = sheet_layout(years, "Data", has_header=True)
    numbered = sheet_layout(amounts, "Data", has_header=False)

    assert named.has_header is True
    assert named.columns == (
        SheetColumn("region", "string", "string", 0),
        SheetColumn("2024", "mixed", "string", 0),
    )
    assert numbered.has_header is False
    assert numbered.columns == (SheetColumn("column0", "mixed", "number", 1),)


def q3_sales(path: Path) -> Path:
    """AC-03's sheet, smaller: the title "Q3 sales" in A1, and its table in B3:D5."""
    return sheet(
        path,
        rows(
            [text("A1", "Q3 sales")],
            [],
            [text("B3", "region"), text("C3", "units"), text("D3", "shipped")],
            [text("B4", "north"), cell("C4", 12), cell("D4", 46348, style=1)],
            [text("B5", "south"), cell("C5", 7), cell("D5", 46349, style=1)],
        ),
        dimension="A1:D5",
        formats=[14],
    )


def test_a_sheet_with_a_title_above_its_table_opens_whole_and_with_no_header(tmp_path: Path) -> None:
    # DRIVN-60/AC-03: before the user corrects it. B1:D1 are empty, so its first row isn't a header: every cell
    # of a header holds text (ADR 0012).
    layout = sheet_layout(q3_sales(tmp_path / "q3.xlsx"), "Data")

    assert layout.range == "A1:D5"
    assert layout.has_header is False
    assert [column.name for column in layout.columns] == ["column0", "column1", "column2", "column3"]


def test_a_corrected_range_reads_its_header_and_cells_and_nothing_outside_it(tmp_path: Path) -> None:
    # DRIVN-60/AC-03: "when the user corrects the range to `B3:F200` with the first row as the header and saves,
    # then the columns are the names in B3:F3".
    layout = sheet_layout(q3_sales(tmp_path / "q3.xlsx"), "Data", "B3:D5", has_header=True)

    assert layout.range == "B3:D5"
    assert layout.columns == (
        SheetColumn("region", "string", "string", 0),
        SheetColumn("units", "number", "number", 0),
        SheetColumn("shipped", "date", "date", 0),
    )


def test_an_empty_first_cell_a_tie_and_an_error_follow_the_majority_rule(tmp_path: Path) -> None:
    # DRIVN-60/AC-04: "A column whose first cell is empty is typed from the cells that aren't." A tie is text
    # (DRIVN-60's decision), and an error such as `#N/A` reads as its text (ADR 0012).
    path = sheet(
        tmp_path / "rules.xlsx",
        rows(
            [text("A1", "Gap"), text("B1", "Tie"), text("C1", "Errors")],
            # An empty cell that only has a style, as Excel writes one.
            ['<c r="A2" s="1"/>', cell("B2", 4), cell("C2", "#N/A", kind="e")],
            [cell("A3", 46348, style=1), text("B3", "x"), cell("C3", 1)],
            [cell("A4", 46349, style=1), cell("C4", "#DIV/0!", kind="e")],
        ),
        dimension="A1:C4",
        formats=[14],
    )

    assert sheet_layout(path, "Data").columns == (
        SheetColumn("Gap", "date", "date", 0),
        SheetColumn("Tie", "mixed", "string", 0),
        SheetColumn("Errors", "mixed", "string", 0),
    )


@pytest.mark.parametrize("date1904", [False, True])
def test_the_layout_says_which_date_system_the_workbook_counts_from(tmp_path: Path, date1904: bool) -> None:
    # DRIVN-60/AC-05: the same serial is a different day in a 1904-date workbook, so a page read needs to know.
    path = sheet(
        tmp_path / "dates.xlsx",
        rows([text("A1", "When")], [cell("A2", 44886, style=1)]),
        dimension="A1:A2",
        formats=[14],
        date1904=date1904,
    )

    assert sheet_layout(path, "Data").date1904 is date1904


def test_a_sheet_with_no_dimension_is_read_over_the_extent_of_its_cells(tmp_path: Path) -> None:
    # OOXML doesn't require `<dimension>`, and writers other than Excel leave it out (ADR 0012).
    path = sheet(
        tmp_path / "undimensioned.xlsx",
        rows(
            [],
            [text("B2", "id"), text("C2", "name")],
            [cell("B3", 1)],
            [cell("B4", 2), text("D4", "late")],
        ),
    )

    layout = sheet_layout(path, "Data")

    assert layout.range == "B2:D4"
    assert [column.name for column in layout.columns] == ["column0", "column1", "column2"]
    assert layout.has_header is False


def test_rows_and_cells_without_a_reference_follow_the_one_before(tmp_path: Path) -> None:
    # OOXML lets a row leave out `r`, being the row after the one before it, and a cell too, being the column
    # after the one before it in its row. Some writers leave both out (ADR 0012).
    path = sheet(
        tmp_path / "unreferenced.xlsx",
        "<row>"
        '<c t="inlineStr"><is><t>id</t></is></c><c t="inlineStr"><is><t>when</t></is></c>'
        "</row>"
        '<row><c><v>1</v></c><c s="1"><v>46348</v></c></row>'
        '<row r="4"><c r="B4" s="1"><v>46349</v></c></row>'
        '<row><c><v>3</v></c><c t="inlineStr"><is><t>soon</t></is></c></row>',
        formats=[14],
    )

    layout = sheet_layout(path, "Data")

    assert layout.range == "A1:B5"
    assert layout.columns == (
        SheetColumn("id", "number", "number", 0),
        SheetColumn("when", "mixed", "date", 1),
    )


def test_only_the_first_100000_rows_below_the_header_are_counted(tmp_path: Path) -> None:
    # The user's choice for DRIVN-67 (ADR 0012): types come from the first 100,000 data rows, as a fast profile
    # measures a file's first 100,000. Below them, 100,001 text cells would outnumber the numbers if counted.
    numbers = "".join(f'<row r="{n}"><c r="A{n}"><v>{n}</v></c></row>' for n in range(2, 100_002))
    texts = "".join(
        f'<row r="{n}"><c r="A{n}" t="inlineStr"><is><t>x</t></is></c></row>'
        for n in range(100_002, 200_003)
    )
    path = sheet(
        tmp_path / "long.xlsx",
        rows([text("A1", "n")]) + numbers + texts,
        dimension="A1:A200002",
    )

    layout = sheet_layout(path, "Data")

    assert layout.range == "A1:A200002"
    assert layout.columns == (SheetColumn("n", "number", "number", 0),)


def test_a_walk_that_types_no_rows_reads_no_further_than_the_header(tmp_path: Path) -> None:
    # ADR 0012: once a sheet's columns are kept, a page needs only its range and header. Row 3 would refuse the
    # whole sheet if it were read.
    path = sheet(
        tmp_path / "header.xlsx",
        rows([text("A1", "id"), text("B1", "name")], [cell("A2", 1), text("B2", "Ann")])
        + '<row r="x"><c><v>1</v></c></row>',
        dimension="A1:B3",
    )

    layout = sheet_layout(path, "Data", typed_rows=0)

    assert (layout.range, layout.has_header) == ("A1:B3", True)
    assert [column.name for column in layout.columns] == ["id", "name"]
    with pytest.raises(NotAWorkbook):
        sheet_layout(path, "Data")


def test_a_walk_that_types_no_rows_reads_no_more_shared_strings_than_its_headers(tmp_path: Path) -> None:
    # ADR 0012: the header's names are the first two strings. The third is cut short, which only a walk that reads
    # on, looking for TRUE and FALSE, would find; on a large table that reading takes seconds.
    path = sheet(
        tmp_path / "strings.xlsx",
        rows([cell("A1", 0, kind="s"), cell("B1", 1, kind="s")], [cell("A2", 1), cell("B2", 2, kind="s")]),
        dimension="A1:B2",
        strings=["id", "name", "Ann"],
    )
    with zipfile.ZipFile(path) as archive:
        parts = {entry.filename: archive.read(entry) for entry in archive.infolist()}
    parts["xl/sharedStrings.xml"] = parts["xl/sharedStrings.xml"].replace(b"<t>Ann</t></si>", b"<t>Ann</si>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, part in parts.items():
            archive.writestr(name, part)

    layout = sheet_layout(path, "Data", typed_rows=0)

    assert [column.name for column in layout.columns] == ["id", "name"]
    with pytest.raises(NotAWorkbook):
        sheet_layout(path, "Data")


@pytest.mark.parametrize("name", ["Missing", "orders", "Trend"])
def test_a_sheet_the_workbook_doesnt_have_isnt_read(tmp_path: Path, name: str) -> None:
    # A name it doesn't hold, the right name in the wrong case (Excel's names are case-sensitive to
    # DuckDB), and a chart sheet, which holds no cells. The workbook may have changed since it was connected.
    path = sales(tmp_path)

    with pytest.raises(NotAWorkbook):
        sheet_layout(path, name)


@pytest.mark.parametrize(
    "data",
    [
        '<row r="1"><c r="A1"><v>1</v></c>',  # cut off mid-sheet
        '<row r="1"><c r="1A"><v>1</v></c></row>',  # a cell reference that isn't one
        '<row r="0"><c r="A1"><v>1</v></c></row>',  # row 0, which Excel never numbers
        '<row r="x"><c><v>1</v></c></row>',
    ],
)
def test_a_damaged_sheet_is_refused_as_not_a_workbook(tmp_path: Path, data: str) -> None:
    # Never a parse error that would reach the user as a 500, as DRIVN-66 refuses a damaged workbook.
    path = workbook(
        tmp_path / "damaged.xlsx",
        [("Data", "worksheet", None)],
        content={"Data": f"<sheetData>{data}</sheetData>"},
    )

    with pytest.raises(NotAWorkbook):
        sheet_layout(path, "Data")


def test_a_workbook_grown_past_the_unpack_limit_since_it_was_connected_isnt_read(tmp_path: Path) -> None:
    # DRIVN-60/AC-06: checked again whenever a sheet is read, as the file can change after it's connected.
    path = declaring(sales(tmp_path), "xl/worksheets/sheet1.xml", 3_000_000_000)

    with pytest.raises(TooLargeToUnpack):
        sheet_layout(path, "Orders")


def test_a_shared_string_position_that_isnt_a_number_is_text_not_an_error(tmp_path: Path) -> None:
    # `²` passes `str.isdigit()` but not `int()`, so a crafted file could raise a ValueError, a 500 for the user.
    path = sheet(
        tmp_path / "crafted.xlsx",
        rows([cell("A1", "²", kind="s")], [cell("A2", "²", kind="s"), cell("B2", 1, style="²")]),
        dimension="A1:B2",
        strings=["n"],
    )

    layout = sheet_layout(path, "Data")

    assert layout.has_header is False
    assert layout.columns == (
        SheetColumn("column0", "string", "string", 0),
        SheetColumn("column1", "number", "number", 0),
    )


def test_the_walk_holds_no_more_memory_for_a_larger_sheet_or_more_strings(tmp_path: Path) -> None:
    # ADR 0012: the walk keeps no cell's value but the header's, and empties `<sheetData>` and `<sst>` as it
    # goes, so its memory stays flat. Kept, 60,000 rows and 60,000 strings would hold tens of MB of elements.
    count = 60_000
    data = rows([text("A1", "id"), text("B1", "name"), text("C1", "when")]) + "".join(
        f'<row r="{n}"><c r="A{n}"><v>{n}</v></c><c r="B{n}" t="s"><v>{n - 2}</v></c>'
        f'<c r="C{n}" s="1"><v>46348</v></c></row>'
        for n in range(2, count + 2)
    )
    path = sheet(
        tmp_path / "large.xlsx",
        data,
        dimension=f"A1:C{count + 1}",
        formats=[14],
        strings=[f"customer {n:010d}" for n in range(count)],
    )

    tracemalloc.start()
    try:
        layout = sheet_layout(path, "Data")
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert [column.column_type for column in layout.columns] == ["number", "string", "date"]
    assert peak < 5 * 1024**2, f"{peak:,} bytes"


MEMORY = "4GB"


def page(
    path: Path,
    tmp_path: Path,
    chosen_range: str | None = None,
    has_header: bool | None = None,
    offset: int = 0,
    limit: int = 50,
    memory_limit: str = MEMORY,
) -> list[tuple[str | None, ...]]:
    """A page of the sheet `Data`, read as the API reads it: its layout first, then its rows."""
    layout = sheet_layout(path, "Data", chosen_range, has_header)
    return read_sheet_page(path, "Data", layout, offset, limit, tmp_path, memory_limit).rows


@pytest.mark.parametrize(("date1904", "serial"), [(False, 46348), (True, 44886)])
def test_a_date_reads_the_same_day_in_either_date_system(
    tmp_path: Path, date1904: bool, serial: int
) -> None:
    # DRIVN-60/AC-05: "Given a cell that Excel shows as 22/11/2026 in a 1904-date workbook and one in a 1900-date
    # workbook, then DrivnX shows ... both as 2026-11-22." 2026-11-22 is 46,348 days after 1899-12-30 and 44,886
    # after 1904-01-01.
    path = sheet(
        tmp_path / "dates.xlsx",
        rows([text("A1", "When")], [cell("A2", serial, style=1)]),
        dimension="A1:A2",
        formats=[(164, "dd/mm/yyyy")],
        date1904=date1904,
    )

    assert page(path, tmp_path) == [("2026-11-22",)]


@pytest.mark.parametrize(("date1904", "serial"), [(False, 45292.75), (True, 43830.75)])
def test_timestamps_and_times_read_as_excel_shows_them_to_the_millisecond(
    tmp_path: Path, date1904: bool, serial: float
) -> None:
    # ADR 0012: from the serial, in the workbook's date system. 0.75 of a day is 18:00, and 0.999999 of one is
    # 86,399.9136 s, so 23:59:59.914 to the millisecond.
    path = sheet(
        tmp_path / "moments.xlsx",
        rows(
            [text("A1", "When"), text("B1", "At")],
            [cell("A2", serial, style=1), cell("B2", 0.75, style=2)],
            [cell("A3", serial, style=1), cell("B3", 0.999999, style=2)],
        ),
        dimension="A1:B3",
        formats=[22, 21],
        date1904=date1904,
    )

    assert page(path, tmp_path) == [
        ("2024-01-01 18:00:00", "18:00:00"),
        ("2024-01-01 18:00:00", "23:59:59.914"),
    ]


def test_a_boolean_cell_reads_true_or_false_and_text_stays_as_written(tmp_path: Path) -> None:
    # ADR 0012: Excel stores a boolean cell as 1 or 0. String cells holding TRUE or FALSE are booleans too, and
    # are shown as the user wrote them.
    path = sheet(
        tmp_path / "flags.xlsx",
        rows(
            [text("A1", "Paid")],
            [cell("A2", 1, kind="b")],
            [cell("A3", 0, kind="b")],
            [text("A4", "TRUE")],
        ),
        dimension="A1:A4",
    )

    assert page(path, tmp_path) == [("true",), ("false",), ("TRUE",)]


def test_a_serial_outside_excels_dates_stays_as_written(tmp_path: Path) -> None:
    # ADR 0012: Excel's dates run from 1900-01-01 (1) to 9999-12-31 (2,958,465). It counts 1900-02-29 (60), which
    # never was, so 1 to 59 are a day later than counting from 1899-12-30 gives. A serial out of DATE's range,
    # such as 1e300, would fail the whole read if cast.
    serials = ["1", "59", "60", "61", "2958465", "2958466", "-1", "1e300"]
    path = sheet(
        tmp_path / "edges.xlsx",
        rows([text("A1", "When")], *[[cell(f"A{n}", value, style=1)] for n, value in enumerate(serials, start=2)]),
        dimension=f"A1:A{len(serials) + 1}",
        formats=[14],
    )

    assert page(path, tmp_path) == [
        ("1900-01-01",),
        ("1900-02-28",),
        ("60",),
        ("1900-03-01",),
        ("9999-12-31",),
        ("2958466",),
        ("-1",),
        ("1e300",),
    ]


def test_rows_with_every_cell_empty_are_left_out_and_pages_count_only_the_others(tmp_path: Path) -> None:
    # ADR 0012: a range reads its empty rows as rows of nothing, which aren't rows of the table. Row 3 is empty,
    # row 5 has only a cell with no value, and the corrected range runs past the last row.
    path = sheet(
        tmp_path / "gaps.xlsx",
        rows(
            [text("A1", "id"), text("B1", "name")],
            [cell("A2", 1), text("B2", "Ann")],
            [],
            [cell("A4", 2), text("B4", "Bo")],
            ['<c r="A5" s="1"/>'],
            [text("B6", "Cy")],
        ),
        dimension="A1:B6",
    )

    assert page(path, tmp_path, "A1:B9", has_header=True) == [("1", "Ann"), ("2", "Bo"), (None, "Cy")]
    assert page(path, tmp_path, "A1:B9", has_header=True, offset=1, limit=1) == [("2", "Bo")]


def test_a_range_larger_than_the_sheets_cells_is_read_only_where_it_has_them(tmp_path: Path) -> None:
    # ADR 0012: DuckDB reads every row and column a range names, so `A1:XFD1048576` took 190 s over four rows in
    # DRIVN-67's spike. The range read is the user's clipped to the sheet's cells.
    path = sheet(
        tmp_path / "small.xlsx",
        rows([text("A1", "id"), text("B1", "name")], [cell("A2", 1), text("B2", "Ann")]),
        dimension="A1:B2",
    )

    layout = sheet_layout(path, "Data", "A1:XFD1048576", has_header=True)

    assert layout.range == "A1:B2"
    assert [column.name for column in layout.columns] == ["id", "name"]
    assert page(path, tmp_path, "A1:XFD1048576", has_header=True) == [("1", "Ann")]


def test_a_range_off_the_sheets_cells_or_only_its_header_has_no_rows(tmp_path: Path) -> None:
    # DRIVN-60/AC-03: a range the user may save. Off the cells, it has no columns either; a header alone
    # names its columns.
    path = sheet(
        tmp_path / "small.xlsx",
        rows([text("A1", "id"), text("B1", "name")], [cell("A2", 1), text("B2", "Ann")]),
        dimension="A1:B2",
    )

    off = sheet_layout(path, "Data", "D5:E9", has_header=True)

    assert (off.range, off.columns) == ("D5:E9", ())
    assert page(path, tmp_path, "D5:E9", has_header=True) == []
    assert [column.name for column in sheet_layout(path, "Data", "A1:B1", has_header=True).columns] == [
        "id",
        "name",
    ]
    assert page(path, tmp_path, "A1:B1", has_header=True) == []


def test_a_page_that_needs_more_memory_than_allowed_says_so_without_a_cell_or_the_path(tmp_path: Path) -> None:
    # ADR 0012: DuckDB parses a sheet's shared strings whole before its first row, so a workbook of many long,
    # distinct strings can take far more memory than its size, under AC-06's limits. `memory_limit` stops it,
    # with the message a Parquet page gives. 60,000 strings of 1,000 characters are about 60 MB.
    strings = [f"{'x' * 990}{n:010d}" for n in range(60_000)]
    path = sheet(
        tmp_path / "strings.xlsx",
        rows([text("A1", "s")], [cell("A2", 0, kind="s")], [cell("A3", 59_999, kind="s")]),
        dimension="A1:A3",
        strings=strings,
    )

    with pytest.raises(SheetUnreadable) as raised:
        page(path, tmp_path, memory_limit="32MB")

    assert str(raised.value) == "DrivnX ran out of memory showing this page."
    assert str(path) not in str(raised.value) and strings[0] not in str(raised.value)
    # And with room enough, the same page reads.
    assert page(path, tmp_path) == [(strings[0],), (strings[-1],)]


def test_a_path_like_a_glob_and_a_sheet_name_with_a_quote_read_that_file_and_sheet(tmp_path: Path) -> None:
    # `read_xlsx` reads its path as a glob, so `we[ir]d.xlsx` would read `weid.xlsx` beside it (DRIVN-65's note).
    # The path and the sheet's name reach DuckDB only as parameters, never in the SQL.
    def one_sheet(path: Path, value: str) -> Path:
        return workbook(
            path,
            [("It's", "worksheet", None)],
            content={"It's": f"<sheetData>{rows([text('A1', 'v')], [text('A2', value)])}</sheetData>"},
        )

    one_sheet(tmp_path / "weid.xlsx", "decoy")
    path = one_sheet(tmp_path / "we[ir]d.xlsx", "real")

    layout = sheet_layout(path, "It's")

    assert read_sheet_page(path, "It's", layout, 0, 50, tmp_path, MEMORY).rows == [("real",)]


def test_a_walk_stops_when_asked_even_while_finding_a_sheets_extent(tmp_path: Path) -> None:
    # DRIVN-60/AC-13: a sheet with no `<dimension>` is walked once to find its extent before its cells are counted,
    # and a cancel must stop that walk too (ADR 0013). Row 5,000 is damaged, so a walk that doesn't stop reaches it.
    path = sheet(
        tmp_path / "undimensioned.xlsx",
        rows([text("A1", "id")], *([cell(f"A{n}", n)] for n in range(2, 5_000)))
        + '<row r="x"><c><v>9</v></c></row>',
    )

    with pytest.raises(WalkStopped):
        sheet_layout(path, "Data", typed_rows=None, stopped=lambda: True)


@pytest.mark.parametrize(
    "empty",
    ['<c r="A5" t="str"><f>IF(1,"",1)</f><v></v></c>', '<c r="A5" t="inlineStr"><is><t></t></is></c>'],
    ids=["formula_giving_empty_text", "empty_inline_text"],
)
def test_a_cell_whose_saved_value_is_empty_text_is_empty(tmp_path: Path, empty: str) -> None:
    # DRIVN-60: a cell's value is its saved result, and a column is typed from its non-empty cells (AC-04, ADR 0012
    # decision 3). DuckDB reads empty text as no value, so its row isn't one a profile measures either.
    path = sheet(
        tmp_path / "amounts.xlsx",
        rows([text("A1", "amount")], [cell("A2", 1)], [cell("A3", 2)], [cell("A4", 3)]) + f'<row r="5">{empty}</row>',
        dimension="A1:A5",
    )

    assert sheet_layout(path, "Data").columns == (SheetColumn("amount", "number", "number", 0),)


def test_a_columns_cells_that_dont_fit_its_type_are_counted_as_the_sheet_holds_them(tmp_path: Path) -> None:
    # DRIVN-74/AC-16, ADR 0012 decision 3: in a date column, a plain number, text in the cell and in shared strings,
    # a boolean and a date and time don't fit. Each reads as what it is: the number as written, not as a date.
    path = sheet(
        tmp_path / "days.xlsx",
        rows(
            [text("A1", "ordered")],
            [cell("A2", 46341, style=1)],
            [cell("A3", 46342, style=1)],
            [cell("A4", 46343, style=1)],
            [cell("A5", 46344, style=1)],
            [cell("A6", 45000)],
            [text("A7", "soon")],
            [cell("A8", 0, kind="s")],
            [cell("A9", 1, kind="b")],
            [cell("A10", 46341.5, style=2)],
            [cell("A11", 45000)],
        ),
        dimension="A1:A11",
        formats=[14, 22],
        strings=["soon"],
    )
    layout = sheet_layout(path, "Data")
    assert layout.columns[0].column_type == "date"

    with duckdb.connect() as connection:
        found = not_fitting_values(connection, path, "Data", layout, 0, "date", None, 10)

    assert found == [("45000", 2), ("soon", 2), ("2026-11-15 12:00:00", 1), ("true", 1)]
    assert sum(count for _, count in found) == layout.columns[0].not_fitting


def test_only_the_rows_asked_for_and_the_10_most_frequent_are_given(tmp_path: Path) -> None:
    # DRIVN-74/AC-16: a fast run's first rows; text always fits.
    path = sheet(
        tmp_path / "codes.xlsx",
        rows([text("A1", "n")], *([cell(f"A{n}", n)] for n in range(2, 6)), *(
            [text(f"A{n}", f"x{n:02d}")] for n in range(6, 20)
        )),
        dimension="A1:A19",
    )
    layout = sheet_layout(path, "Data")

    with duckdb.connect() as connection:
        first = not_fitting_values(connection, path, "Data", layout, 0, "number", 6, 10)
        every = not_fitting_values(connection, path, "Data", layout, 0, "number", None, 10)
        text_column = not_fitting_values(connection, path, "Data", layout, 0, "string", None, 10)

    assert first == [("x06", 1), ("x07", 1)]
    assert every == [(f"x{n:02d}", 1) for n in range(6, 16)]
    assert text_column == []
