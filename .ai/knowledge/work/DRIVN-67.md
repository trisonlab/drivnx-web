---
id: DRIVN-67
title: "XLSX: a sheet's range, header, types and preview"
feature: DRIVN-60
feature_revision: 1
stories: [US-01, US-03]
criteria: [AC-02, AC-03, AC-04, AC-05, AC-10, AC-26, AC-27]
blocked_by: [DRIVN-66]
state: done
external_key: DRIVN-67
status: CONFIRMED
---

# XLSX: a sheet's range, header, types and preview

Plane: [DRIVN-67](https://app.plane.so/drivnx/browse/DRIVN-67/)

## Outcome
A user corrects a sheet's range and whether its first row is the header, and sees each column typed from more than its first row: a mixed column falls back to text and says so, dates and booleans are typed, and 1904-date workbooks read the same dates as 1900-date ones. They preview a chosen sheet a page at a time, and saving is refused while a profile runs.

## Acceptance checklist
- [x] AC-03 (US-01): Given a sheet with the title "Q3 sales" in A1 and its table in B3:F200, when the user corrects the range to `B3:F200` with the first row as the header and saves, then the columns are the names in B3:F3 and the preview starts at row 4. Given a range that isn't one, such as `F200:B3`, `B3` or `B3:F`, then saving is refused with "Enter a range like B3:F200, from its top-left cell to its bottom-right cell." and the previous settings stay. Given no header, then the columns are named `column0`, `column1` and so on, as a CSV's are.
- [x] AC-04 (US-01, this ticket's part: the column's type and message; a profile's not-fitting count is DRIVN-68's, moved there by the user on 2026-12-01): Given a column `Amount` with the cells 10, 12.5, `n/a` and 7, then it's read as text, its column says "Mixed values, read as text", and a profile counts 1 of its 4 cells as not fitting the type `number`. Given a column of cells formatted as dates, then it's a date column, and a column of TRUE and FALSE is a boolean one. A column whose first cell is empty is typed from the cells that aren't.
- [x] AC-05 (US-01, this ticket's part: showing both dates; profiling them is DRIVN-68's, moved there by the user on 2026-12-01): Given a cell that Excel shows as 22/11/2026 in a 1904-date workbook and one in a 1900-date workbook, then DrivnX shows and profiles both as 2026-11-22.
- [x] AC-10 (US-03, this ticket's part: a sheet; a Parquet file's is DRIVN-62's): Given a chosen sheet or a Parquet file, when the user opens its preview, then 50 rows a page are shown (up to 200 when asked), each cell cut at 1,000 characters, every response sent with `Cache-Control: no-store`, and no row of `workspace.db` holds a value from the preview.
- [x] AC-26 (US-01, this ticket's part: a sheet's corrected range and settings, moved here from DRIVN-66 by the user on 2026-11-29; its sheets and selection are DRIVN-66's): Given `sales.xlsx` already connected with a corrected range, when the user connects the same path again, then the existing source opens with its sheets, selection and settings.
- [x] AC-27 (US-01, this ticket's part: a sheet's range or header; a CSV column's type is DRIVN-69's): Given a profile run in progress, when the user saves a sheet's range or header, or a CSV column's type, then it's refused with "A profile is running. Wait for it to finish, then save these settings again." and the previous settings stay.
- [x] AC-02 (US-01, this ticket's part: refusing a preview of a sheet that isn't chosen): Given `sales.xlsx` with `Orders` and `Customers` chosen and saved, when DrivnX restarts, then both are still chosen. When the user previews or profiles a sheet that isn't chosen, then it's refused with "Choose this sheet to preview or profile it."

## Expected evidence
Integration tests: a range and header correction and the columns and first previewed row it gives; the same path connected again keeping a sheet's corrected range and header (AC-26); each invalid range refused with the settings kept; no header giving `column0`…; the mixed column's type and message; date and boolean columns; a first empty cell; 1900 and 1904 dates; preview limits, `no-store` and a raw scan; a sheet not chosen refused; saving refused during a run. Vitest for the settings and preview. e2e correcting a range.

## Notes
The ADR on how a sheet is typed is written here; AC-25 checks it in DRIVN-72. A header correction replaces saved column names as a CSV's does (DRIVN-9 AC-22).

## Blocked by
DRIVN-66.

## Verification (2026-12-01, on `feat/drivn-67-xlsx-sheet-range-header-types` at `1492712`, 0 commits behind `origin/main`)
| Criterion | Evidence | Result |
|---|---|---|
| AC-02 (this ticket's part): a sheet that isn't chosen refused | `test_xlsx_sheets_api.py`: `test_a_sheet_that_isnt_chosen_has_no_details`, `…_has_no_rows`, `…_has_no_settings_to_save` ("Choose this sheet to preview or profile it."). `test_xlsx_sources.py`: the choice kept after a restart, another workbook's sheet refused. Vitest `SheetDetails`, `XlsxDetails` | PASS |
| AC-03: range and header corrected; an invalid range refused with the settings kept; no header gives `column0`… | `test_xlsx_sheets_api.py` (5 tests, among them `test_a_corrected_range_and_header_give_the_tables_columns_and_rows`, `test_a_range_that_isnt_one_is_refused_and_the_settings_stay`, `test_a_range_without_a_header_names_its_columns_as_a_csvs_are`), `test_xlsx_reading.py` (6), `test_sheet_settings_store.py` (2). e2e `test_correcting_a_sheets_range_and_header_shows_its_table`. Vitest `SheetDetails` | PASS |
| AC-04: mixed column read as text with its message; dates and booleans typed; an empty first cell | `test_xlsx_reading.py`: the majority rule, number formats, booleans stored either way, an empty first cell, a tie and an error. `test_a_chosen_sheets_details_give_its_range_header_and_typed_columns`. e2e, Vitest `SheetDetails` ("Mixed values, read as text") | PASS |
| AC-04: "a profile counts 1 of its 4 cells as not fitting" | The walk counts it (`excel.sheet_layout`, `test_a_column_of_numbers_and_text_takes_the_type_most_of_its_cells_share`). A profile can't count it yet: profiling a workbook is refused until DRIVN-68, whose notes take the walk's count (ADR 0012, decision 3), but whose `criteria` didn't list AC-04 | Moved to DRIVN-68 by the user on 2026-12-01 |
| AC-05: 1900 and 1904 dates read 2026-11-22 | `test_a_date_reads_the_same_from_a_1900_and_a_1904_workbook` (through the API), `test_the_layout_says_which_date_system_the_workbook_counts_from`, `test_a_date_reads_the_same_day_in_either_date_system`. "profiles both" waits on DRIVN-68, as AC-04's count does | PASS (shown); profiling moved to DRIVN-68 by the user on 2026-12-01 |
| AC-10 (a sheet): 50 rows, up to 200, cut at 1,000 characters, `no-store`, nothing kept | `test_a_sheets_cell_is_cut_at_1000_characters_and_nothing_previewed_is_kept`: asserts `Cache-Control: no-store` and scans `workspace.db` and its WAL byte for byte for the previewed value. `test_a_page_of_a_sheet_is_50_rows_or_up_to_200_when_asked`, `…_never_more_than_200_rows`, `test_a_full_last_page_of_a_sheet_says_there_is_no_next`. `no-store` is asserted on 200 responses; `SecurityHeaders` sets it on every `/api` response | PASS |
| AC-26 (this ticket's part): the same path again keeps a sheet's corrected range and header | `test_connecting_the_same_workbook_again_opens_its_corrected_sheet`; `test_xlsx_sources.py`'s two AC-26 tests | PASS |
| AC-27 (a sheet): saving refused while a profile runs, settings kept | `test_saving_a_sheets_settings_while_a_profile_runs_is_refused_and_they_stay`, `test_settings_arent_saved_while_a_profile_runs`; Vitest `SheetDetails` | PASS |
| DRIVN-8/AC-13: no GET changes workspace data (found in verification, below) | `test_session.py::test_get_and_head_routes_change_no_workspace_data`, now reading both sheet routes; `test_a_sheet_with_no_kept_columns_is_read_and_nothing_is_saved` | PASS |

Checks run on `1492712` (PostgreSQL fixture up, `DRIVNX_REQUIRE_POSTGRES=1`):
- `uv run --frozen pytest tests/integration tests/golden`: 2923 passed, 8 skipped (Windows' API, and by design in
  `test_fast_profile.py`), exit 0, in 11 min 30 s.
- `uv run --frozen pytest tests/e2e`: 102 passed, exit 0, in 4 min 27 s.
- `pnpm --dir apps/web test`: 286 passed on 3 runs. A first run failed while the machine's load was 15 on 8 cores;
  its output wasn't kept, so which test and why is UNKNOWN.
- `pnpm --dir apps/web build` (`tsc --noEmit`, then Vite): exit 0.
- detect-secrets on the change: exit 0. `26726f6` and the knowledge refresh change only docs, knowledge and the
  measuring script's step name (`test_ci.py`, 19 passed; the script run on a 200-row workbook).
- `tests/measure_large_xlsx.py` and a one-off choose run: in `duckdb-xlsx-parquet.md`, "Keeping a sheet's columns when
  it's chosen". Connecting walks the first chosen sheet: 2.7–3.4 s typed, 4.8–5.9 s with 555 MB of shared strings,
  over the CSV's 5 s metadata target for that workbook (DRIVN-60 has no criterion for connecting a workbook).

Found in verification (blocker, fixed): the sheet GETs saved a sheet's columns the first time they read it, which broke
DRIVN-8/AC-13. `test_get_and_head_routes_change_no_workspace_data` failed with `KeyError: 'sheet_id'` on the new routes,
and, once it read them, on a `field` row a GET inserted. The user chose to keep the columns when a sheet is chosen (ADR
0012, decision 7). Built test-first: against `6db4f00`'s `sources_api.py` and `sources.py`, 5 of the 7 new or changed
tests fail; the 2 failed-walk tests pass there by construction, as nothing walked at connect or choose then.

## Review (2026-12-01, of `6db4f00..1492712`, the decision 7 change)
Verdict: ready after fixes, both docs, fixed in `26726f6`. No correctness, data or security finding: reconnecting
doesn't walk, a sheet bomb is refused before any walk, every error the walk raises is caught at connect and choose,
and a sheet corrected during choose keeps its corrected columns.
1. ADR 0012 said connecting stays within the 5 s CSV target; the strings workbook took 4.8–5.9 s (risk, fixed with the
   measured times).
2. The measuring script's "details, first" step no longer walks (nit, renamed "details").
3. `_chosen_columns` and `_reading_a_sheet` list the same exceptions (nit, kept).
Judgement calls, not changed: connecting and choosing now wait 3–6 s behind a disabled button with no progress text,
and a sheet whose walk failed for a passing reason is walked on every read until it's chosen again.

Follow-up, resolved after the merge (#59): AC-04's profile count and AC-05's "profiles both" can only be checked once a
workbook is profiled, so the user moved them to DRIVN-68 on 2026-12-01.
