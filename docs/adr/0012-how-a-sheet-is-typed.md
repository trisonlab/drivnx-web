# 0012 — How a sheet is read and typed: DuckDB reads the values, DrivnX decides the range, header and types

- **Status:** Accepted 2026-11-30; amended 2026-12-01 (decision 7)
- **Date:** 2026-11-30
- **Source:**
  - Spec `DRIVN-60` revision 1: AC-03, AC-04, AC-05 and AC-10, and its decision "A mixed column takes the type most of
    its non-empty cells share, and a tie is text. Every cell of another type counts as not fitting" (approved
    2026-11-22).
  - Ticket DRIVN-67, whose Notes ask for this ADR. AC-25 checks it in DRIVN-72.
  - The user's choices in chat on 2026-11-30: option 2 of the brainstorm; string `TRUE`/`FALSE` are booleans; types
    from the first 100,000 rows; workbook reads use `PROFILE_MEMORY_LIMIT` with the existing out-of-memory messages;
    and the plan with its eight decisions.
  - The research note `.ai/knowledge/dependencies/duckdb-xlsx-parquet.md`, sections "XLSX through `read_xlsx`" and
    "Typing a sheet: the DRIVN-67 spike", whose runs this ADR quotes.
  - For decision 7: DRIVN-67's verification on 2026-12-01, where `test_session.py`'s
    `test_get_and_head_routes_change_no_workspace_data` (DRIVN-8/AC-13) found that the sheet GET routes saved a
    sheet's columns the first time they read it. The user asked for the options to be compared and the choice
    recorded here.

## Context

The profiler measures a table of text cells against one type for each column. A cell doesn't fit when it doesn't cast
to that type (`FITS`, `packages/profiling/first_rows.py`). A CSV is read that way: DuckDB reads every cell as text,
and its sniffer picks the types.

DuckDB's `read_xlsx` (ADR 0011) can't give a sheet AC-04's types:
- It types a column from its first data row only, and an empty first cell makes the column DOUBLE.
- It converts later cells silently whatever their kind: a number in a DATE column becomes a date, and a 0 in a
  BOOLEAN column becomes false.
- With `all_varchar` it gives each cell's stored text. A date cell then reads as its serial (`45292`), the same as the
  number 45292, and a boolean cell reads as `1`, the same as the number 1.

AC-04's majority rule needs to know each cell's kind, which no read gives. DuckDB also ignores the 1904 date system
(AC-05), and types a string cell holding `TRUE` as VARCHAR.

Without a range, DuckDB guesses where the table is: it stops at the first blank row, and a header with an empty cell
isn't taken as one. With a range, it reads every row and column the range names, even past the sheet's cells:
`A1:XFD1048576` over four rows took 189.65 s.

## Decision

**1. DuckDB reads a sheet's values as text, and DrivnX decides everything else.** Every read is `read_xlsx` with
`all_varchar = true`, `header = false`, `stop_at_empty = false` and an explicit `range`, all passed as prepared
parameters. DrivnX decides the range and the header. So the columns of DrivnX's walk (decision 2) are always DuckDB's
columns.

**2. DrivnX's walk works out each column's type.** It reads the parts it needs with `zipfile` and
`ElementTree.iterparse`:
- `xl/workbook.xml` for `date1904`, and the sheet's part from its relationship, as `list_sheets` does;
- `xl/styles.xml` for each cell style's number format;
- `xl/sharedStrings.xml`, keeping only the positions of strings that read `TRUE` or `FALSE` (any case, trimmed);
- the sheet's XML.

It counts each column's cells by kind:
- `t="b"` → boolean;
- `t="s"`, `str` or `inlineStr` → string, or boolean when its text is `TRUE`/`FALSE`;
- `t="e"` (`#N/A`) → string;
- a number → date, time, timestamp or number, by its style's format.

It keeps no cell's text. It empties `<sheetData>` after each row and `<sst>` after each string, so its memory stays
flat. It counts the first 100,000 data rows, as many as a fast profile measures of a file (`FIRST_ROWS`,
`packages/profiling/first_rows.py`). A CSV's types come from DuckDB's `sniff_csv` and its own sample instead.

Number formats follow how Excel shows them, not how DuckDB types them:
- **Dates:** built-in 14–17, 27–36 and 50–58.
- **Times:** 18–21 and 45–47.
- **Timestamps:** 22.
- **A custom code** is read after removing quoted text, escapes and bracketed parts: `y` or `d` is a date, `h` or `s`
  a time, both a timestamp, and `m` alone a date (`mmm`).
- **An elapsed time** (`[h]`, `[m]`, `[s]`) is a number, as it can pass 24 hours.

**3. A column takes the type most of its non-empty cells share, and a tie is text** (DRIVN-60's decision):
- **Names:** types use ADR 0003's names, `number`, `date`, `time`, `timestamp`, `boolean` and `string`. An Excel number
  is always `number`, never `integer`, as Excel stores every number as a double.
- **A column holding more than one kind** has `physical_type` `mixed`. The screen says "Mixed values, read as text"
  (AC-04), and each of its cells of another kind than its type doesn't fit.
- **The count:** the walk's count of those cells is the not-fitting count a profile saves (DRIVN-68). The profiler
  doesn't recount it from the text, because the conversion (decision 4) turns a plain number in a date column into a
  date that would fit.

**4. Values are converted from what Excel stores, in SQL, by the column's type.** A serial outside Excel's dates (0 to
2,958,465) stays as written, because DuckDB's cast fails the whole read on one like `1e300`. Every other value
follows the column's type:

| Column type | Conversion | Example |
|---|---|---|
| `date`, 1904 workbook | the serial from 1904-01-01 | 44886 → 2026-11-22 |
| `date`, 1900 workbook | the serial from 1899-12-30 from 61; from 1899-12-31 for 1–59, as Excel counts; 60 (Excel's 1900-02-29, which never was) stays as text | 46348 → 2026-11-22 |
| `timestamp` and `time` | from the serial, to the millisecond | 45292.75 → `2024-01-01 18:00:00` and `18:00:00` |
| `boolean` | `1` → `true`, `0` → `false` | string `TRUE`/`FALSE` stay as written |
| `number`, `string` | none: the stored text, as `all_varchar` gives it | |

**5. DrivnX decides the range and the header:**
- **Range:** a sheet's range is its `<dimension ref>`, or the extent of its cells if it has none, until the user
  corrects it.
- **Header:** the first row is the header if every cell in it is a non-empty string, DuckDB's own rule, until the user
  says otherwise.
- **Names:** they come from the header row through CSV's `names_from_row`, so an empty cell becomes `column<n>` and a
  repeat is numbered. With no header, the columns are `column0`, `column1`, … (AC-03).
- **A corrected range is checked by DrivnX before DuckDB sees it:** A1 style, upper case, the top-left cell first, and
  no further than `XFD1048576`. Any other text is refused with AC-03's message. DuckDB accepts `A1:B` and `A1:XFE4`, and
  refuses lower case.
- **What's read:** the range clipped to the sheet's extent, so a generous range doesn't read a million empty rows.
- **Empty rows:** rows whose every cell is empty are left out, in a corrected range too.

**6. Every connection that reads a workbook sets `memory_limit` to `PROFILE_MEMORY_LIMIT` (4 GB, the profile's).**
Running out gives the existing messages: "DrivnX ran out of memory showing this page." for a page or a sheet's details,
and `OUT_OF_MEMORY` for a run. This bounds the shared-strings bomb that AC-06's 2 GB and 200× rule misses. A workbook
under 2 GB holds at most about 2.2 GB of distinct strings (about 1.1 times their text, inferred), so the limit is a
backstop. ADR 0011's decision 5 had sent this question to DRIVN-60 as a new revision. The user decided on 2026-11-30
that reusing the limit and the messages needs none.

**7. A sheet's columns are kept when it's chosen, never when it's read.** DRIVN-8/AC-13 says no GET or HEAD route
under `/api` changes workspace data, and ADR 0001's guard lets those methods through without an `Origin` header
because they don't. The columns aren't a cache either: their field ids are what a profile's results and evidence point
at (DRIVN-68). So they're saved by the requests that already write, as a CSV's are saved when it's connected:
- **Connecting a workbook** walks its first chosen sheet and saves the source with that sheet's columns in one write.
- **Choosing sheets** (`PUT …/sheets`) saves the choice, then walks each chosen sheet that has no columns yet, outside
  the write lock, and keeps its columns with `save_sheet_columns`. If two requests race, the columns saved first stay.
- **Correcting a range or header** (`PUT …/settings`) saves the columns it gives, as before.
- **`GET …/sheets/{id}` and `GET …/sheets/{id}/rows` only read.** A sheet with no kept columns is walked on every read
  and nothing is saved. That happens when its walk failed as it was chosen, or when it was chosen before this
  decision. A sheet whose header has changed in the file since is walked on every read too, as before.
- **A walk that fails when a sheet is chosen** doesn't refuse the connection or the choice. The sheet is kept without
  columns, and its details show the walk's error when they're opened, as before.

## Alternatives considered

- **DrivnX reads every cell itself and hands DuckDB the text:** full control, but a second reader beside the bundled
  extension (ADR 0011). It would hold the shared strings in Python, outside `memory_limit`. And with no pyarrow, rows
  reach DuckDB only through a temporary file or slow inserts.
- **Typing from the text as CSV is typed, with each column's first cell for dates and booleans:** cheaper and as fast as
  DuckDB. But a plain number in a date column, or a 0 in a boolean one, would count as fitting. That breaks DRIVN-60's
  decision, so it would need a spec revision.
- **A new library (openpyxl, python-calamine):** it gives typed cells and handles 1904, but adds a dependency.
  openpyxl is pure Python, so likely slower than the walk. Calamine is native for each platform, and whether it streams
  is unknown. Both hold strings outside `memory_limit`.
- **Every XLSX column as text for now:** AC-04 and AC-05 unmet, so a spec revision.

For decision 7, when a sheet's columns are kept:
- **When its details are first read,** as DRIVN-67 was first built. Only a sheet that's opened costs a walk, but a GET
  writes, which breaks DRIVN-8/AC-13.
- **By a POST that works out and keeps a sheet's columns, which the screen calls before reading it.** It's lazy and
  honest about the write. But the route exists only to fill what a GET then reads, the screen has to call the two in
  order, and the GETs still need decision 7's read-only fallback. That's two requests where one write already
  happens.
- **By amending AC-13 so that a GET may save what it worked out.** This is the smallest change to the code, but it
  revises an approved security criterion. That criterion is what lets ADR 0001's guard pass a GET without an `Origin`,
  and the route check in `test_session.py` would need a list of exceptions that later routes could join.
- **In the process's memory.** Nothing is written, but the columns are lost at each restart, and their field ids have
  to last for DRIVN-68's results to point at them.

## Consequences

- **The walk costs time once for each sheet:** about 5–6 µs a cell, so 3.2–3.8 s for the first 100,000 rows of a
  6-column sheet, and 5.0–5.2 s with 555 MB of shared strings (measured through the API on 2026-12-01, as a sheet's
  first details, `duckdb-xlsx-parquet.md`). Later reads go only as far as its header and the header's shared strings,
  0.02 s, so the walk doesn't run on every page.
- **Decision 7 moves that wait from opening a sheet to choosing it.** Connecting a workbook took 0.06–0.08 s before
  it. With the walk of its first chosen sheet, connecting it, or choosing a sheet with no kept columns, takes 2.7–3.4 s
  for the typed 250,000- and 1,048,575-row sheets, and 4.8–5.9 s with 555 MB of shared strings (measured through the
  API on 2026-12-01: connecting with `tests/measure_large_xlsx.py`, and choosing in a one-off run on its workbooks
  that deleted a sheet's kept columns and chose it again). That large shared-strings table passes the 5 s CSV target, and a
  sheet of 15 or more columns would pass it too (inferred). The user still waits the same time between connecting and
  seeing that sheet's columns. Choosing several sheets at once walks each in turn, so choosing many large sheets at
  once is slow (inferred, not measured).
- **A workspace whose sheets were chosen before decision 7** has no kept columns for them, so each such sheet is
  walked on every read until it's chosen again or corrected. Only development workspaces have such sheets: no release
  has been tagged or published (checked 2026-12-01).
- **A walk of the whole sheet,** which a full profile's not-fitting count needs in DRIVN-68, is slow. 468 s over a
  2.36 GB sheet was measured while another process used 3.5 cores, so that figure is high. DRIVN-68 re-measures it, and
  decides what a full profile counts.
- **A plain number in a date column shows as a date in the preview,** while it's counted as not fitting. Excel would
  show it as a number.
- **DrivnX parses a workbook's XML in Python.** As in `list_sheets`, `ElementTree` fetches no external entity, and
  expat limits how far entities expand. AC-06's limits bound how much there is to parse.
- **Cells and rows without the `r` attribute,** which OOXML allows, and sheets with no `<dimension>`, untried in
  the spike, are read by DRIVN-67's tests.
