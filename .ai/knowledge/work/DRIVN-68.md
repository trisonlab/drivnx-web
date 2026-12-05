---
id: DRIVN-68
title: "XLSX: profile chosen sheets, end to end"
feature: DRIVN-60
feature_revision: 1
stories: [US-01, US-03]
criteria: [AC-02, AC-04, AC-05, AC-11, AC-13, AC-14, AC-31]
blocked_by: [DRIVN-67, DRIVN-64]
state: done
external_key: DRIVN-68
status: CONFIRMED
---

# XLSX: profile chosen sheets, end to end

Plane: [DRIVN-68](https://app.plane.so/drivnx/browse/DRIVN-68/)

## Outcome
A user profiles a workbook's chosen sheets in one run, fast (each sheet's first 100,000 rows, labelled first rows) or full (every row), and cancels it within 5 s. A completed run shows the CSV profile's metrics, findings, values on request and earlier runs for each sheet, and a moved or unreadable workbook fails the run with its message.

## Acceptance checklist
- [x] AC-11 (US-03): Given `sales.xlsx` with both sheets chosen, when the user starts a fast profile, then one run reads `Orders`' first 100,000 rows and then all 900 of `Customers`, each labelled "first rows, not random". When the user starts a full profile, then the run reads every row and shows "250,000 rows" and "900 rows".
- [x] AC-13 (US-03, this ticket's part: a sheet; a Parquet file's is DRIVN-63's): Given a full profile of a 1,000,000-row sheet or a 1 GB Parquet file, when the user cancels it 3 s after it starts, then it stops within 5 s, its status is `cancelled`, and none of its results or findings appear as current.
- [x] AC-14 (US-03, this ticket's part: a sheet; a Parquet file's is DRIVN-64's): Given a completed run of `Orders` or `events.parquet`, then each column shows the CSV profile's metrics with their scope and precision; the CSV profile's findings and sensitive-field rules apply; values on request are computed now from the run's own rows (the sheet's first rows, or the same seeded row groups) and never saved; and earlier runs are listed and opened as a CSV's. When the file's size or modified time has changed since the run, then the Profile tab says "This file has changed since this profile ran, so these results may be out of date."
- [x] AC-31 (US-03, this ticket's part: a sheet; a Parquet file's is DRIVN-63's): Given a sheet or a Parquet file that moved, was deleted or can't be read, when a run starts or fails partway, then the run ends `failed` with "DrivnX can't find this file. It may have moved or been deleted." or "DrivnX couldn't read this file.", and its results don't appear as current.
- [x] AC-02 (US-01, this ticket's part: refusing a profile of a sheet that isn't chosen): Given `sales.xlsx` with `Orders` and `Customers` chosen and saved, when DrivnX restarts, then both are still chosen. When the user previews or profiles a sheet that isn't chosen, then it's refused with "Choose this sheet to preview or profile it."
- [x] AC-04 (US-01, this ticket's part: a profile's not-fitting count; the column's type and message are DRIVN-67's, the count moved here by the user on 2026-12-01): Given a column `Amount` with the cells 10, 12.5, `n/a` and 7, then it's read as text, its column says "Mixed values, read as text", and a profile counts 1 of its 4 cells as not fitting the type `number`. Given a column of cells formatted as dates, then it's a date column, and a column of TRUE and FALSE is a boolean one. A column whose first cell is empty is typed from the cells that aren't.
- [x] AC-05 (US-01, this ticket's part: profiling both dates; showing them is DRIVN-67's, moved here by the user on 2026-12-01): Given a cell that Excel shows as 22/11/2026 in a 1904-date workbook and one in a 1900-date workbook, then DrivnX shows and profiles both as 2026-11-22.

## Expected evidence
Integration tests: one run over two sheets, fast and full, with their row counts and labels; a cancel 3 s into a full run of a 1,000,000-row sheet; metrics, findings and sensitive fields; values on request from the sheet's first rows, never saved; earlier runs; the changed-file message; a deleted workbook failing the run; a sheet not chosen refused; `Amount` profiled with 1 of its 4 cells not fitting `number`, counted by the walk (AC-04); a date in a 1900 and a 1904 workbook both profiled as 2026-11-22 (AC-05). Vitest and an e2e of a completed run. The performance targets for a 1,000,000-row, 5-column sheet measured and recorded (fast at most 10 s, full at most 120 s).

## Notes
Blocked by DRIVN-64 too, as a workbook's run reuses the Parquet ticket's file-run changes (the changed-file message, values on request for a file read another way).

A sheet's not-fitting count is the one DRIVN-67's walk counts by cell kind (ADR 0012, decision 3), not one the
profiler recounts from the text. The text recount would let a plain number in a date column fit, as it's converted to
a date. A full profile needs the walk over every row it reads. Over a whole 2.36 GB sheet it took 468 s on a loaded
machine, so re-measure it before deciding what a full profile counts.

## Blocked by
DRIVN-67, DRIVN-64.

## Verification (2026-12-05, on `feat/drivn-68-xlsx-profile-sheets` over `a27617f`; rebased onto `a7fcf98` (#60), which changes only `.ai/knowledge/`)
| Criterion | Evidence | Result |
|---|---|---|
| AC-11: one run reads each chosen sheet, fast (first 100,000 rows, "first rows, not random") or full (every row), with its row counts | `test_xlsx_profile.py`: `test_a_fast_profile_reads_each_chosen_sheets_first_rows_in_workbook_order`, `test_a_full_profile_reads_every_row_of_each_chosen_sheet`, `test_a_sheet_whose_range_holds_no_cells_reads_no_rows_and_the_next_sheet_is_still_read`; `test_sheet_settings_store.py::test_chosen_sheets_are_read_for_a_run_in_workbook_order_with_their_columns`; e2e `test_profile_xlsx.py`; Vitest `WorkbookProfile` | PASS |
| AC-13 (a sheet): a full profile cancelled 3 s in stops within 5 s, `cancelled`, nothing current | `test_a_full_profile_of_a_million_row_sheet_stops_within_5_s_of_a_cancel`, `test_a_cancel_while_a_sheets_rows_are_loading_interrupts_the_load`; `test_xlsx_reading.py::test_a_walk_stops_when_asked_even_while_finding_a_sheets_extent`; measured: 0.19 s on 1,048,575 rows, 1.24 s with 555 MB of shared strings | PASS |
| AC-14 (a sheet): the CSV profile's metrics, findings and sensitive-field rules; values on request from the run's rows, never saved; a changed workbook said | `test_a_sheets_findings_are_the_csv_profiles_and_name_their_sheet`, `test_values_on_request_come_from_the_rows_the_run_read_and_are_never_saved`, `test_a_run_says_when_the_workbook_has_changed_since`, `test_a_run_from_before_a_sheet_was_corrected_is_listed_with_its_earlier_settings`; e2e `test_profile_xlsx.py`; Vitest `WorkbookProfile` (4 tests) | PASS |
| AC-31 (a sheet): moved, deleted or unreadable fails the run with its message, nothing current | `test_a_workbook_that_has_gone_is_refused_before_a_run_starts`, `test_a_workbook_removed_during_a_run_fails_and_says_so`, `test_a_workbook_that_cant_be_read_during_a_run_fails_and_says_so`, `test_a_sheet_damaged_since_it_was_chosen_fails_the_run_as_a_file_that_cant_be_read`, `test_a_sheets_values_say_so_when_the_workbook_cant_be_read_any_more`, `test_a_sheets_values_say_why_they_cant_be_read_now` | PASS |
| AC-02 (this ticket's part): profiling a sheet that isn't chosen refused | `test_a_workbook_with_no_sheet_chosen_isnt_profiled_and_no_run_is_saved`, `test_a_sheets_values_arent_shown_once_it_isnt_chosen` | PASS |
| AC-04 and AC-05 (this ticket's parts, moved from DRIVN-67 in #60): the not-fitting count and "profiles both" | `test_a_mixed_column_counts_its_cells_that_dont_fit_its_type`, `test_a_plain_number_in_a_date_column_doesnt_fit_though_it_reads_as_a_date`, `test_a_date_is_profiled_the_same_in_a_1900_and_a_1904_workbook` | PASS |

Checks run on the working tree over `a27617f` (PostgreSQL fixture up):
- `uv run --frozen pytest tests/integration tests/golden`: 2951 passed, 8 skipped, exit 0, in 11 min 20 s.
- `DRIVNX_REQUIRE_POSTGRES=1 uv run --frozen pytest tests/e2e`: 103 passed, exit 0, in 4 min 27 s.
- `pnpm --dir apps/web test`: 290 passed (12 files), exit 0.
- `pnpm --dir apps/web build`: exit 0.
- detect-secrets 1.5.0 as CI runs it, over tracked and new files: exit 0.
- `uv run --frozen python tests/measure_large_xlsx.py`: 1,048,575 rows × 5 columns, fast 6.62 s (target 10 s), full 33.69 s
  and 350 MiB (target 120 s), cancelled 0.19 s; 250,000 rows, full 9.78 s; 555 MB of shared strings, fast 10.46 s,
  full 14.75 s and 1,914 MiB, cancelled 1.24 s; the 2.36 GB sheet bomb refused at connect. Within ADR 0013's recorded
  figures. Load average after: 1.6.
- Not run: `pip-audit` and `pnpm audit` (no dependency changed).

## Review (2026-12-05, of the working tree over `a27617f`)
Verdict: ready. No correctness, data or security finding.
- A walk raises `WalkStopped` only when its job is stopped (every 1,000 rows, also while finding a sheet's extent), and
  `_run_profile` ends such a run `cancelled` under the lock a cancel takes, with no findings.
- A sheet's not-fitting count is the walk's (`excel.not_fitting`), not one recounted from DuckDB's text (ADR 0012,
  decision 3), and its columns are checked against the saved fields before any observation is matched by position.
- `read_chosen_objects` orders by `sheet_position` after the schema: a sheet has no schema and a database object no
  position, so database runs keep their order.
- A damaged or gone workbook gives "DrivnX couldn't read this file." from both a run and values on request.
Judgement call, not changed: a full profile of the shared-strings workbook peaks at 1.9 GB, under
`PROFILE_MEMORY_LIMIT`'s 4 GB, as ADR 0013 records.

Not run: the PR and the Plane update (DRIVN-68 to Done with the PR link); both wait for the user.

