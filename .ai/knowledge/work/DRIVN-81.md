---
id: DRIVN-81
legacy_id: DRIVN-74-T07
title: "Not-fitting values on request, without AI"
feature: DRIVN-74
feature_revision: 3
stories: [US-03]
criteria: [AC-16]
blocked_by: []
state: done
external_key: DRIVN-81
status: CONFIRMED
---

# Not-fitting values on request, without AI

Plane: [DRIVN-81](https://app.plane.so/drivnx/browse/DRIVN-81/) · was `DRIVN-74-T07`

## Outcome
For a column with values that don't fit its type, a user can see the 10 most frequent non-fitting values with their counts, computed fresh and never saved, whether AI is on or off.

## Acceptance checklist
- [x] AC-16 (US-03): Given a column with values that don't fit its type, when the user asks for its values, then the 10 most frequent non-fitting values are shown with their counts, computed fresh and not saved, with AI on or off.

## Expected evidence
API tests for each source type, including nothing written to `workspace.db`; Vitest for the list.

## Notes
Split from the spec's planned ticket 7 so it can start now: it builds on the existing values on request and needs nothing from AI. T08 uses these values for patterns.

## Blocked by
None, it can start now.

## Verification (2026-12-09, on `feat/drivn-81-not-fitting-values` from `50c2751`, PR #69)
| Criterion | Evidence | Result |
|---|---|---|
| AC-16, CSV: the 10 most frequent values that don't fit, with counts | `test_values_on_request.py::test_a_columns_values_that_dont_fit_its_type_are_the_10_most_frequent_with_counts` (ties in order, only 10), `test_a_column_whose_values_all_fit_has_none_that_dont`, `test_a_date_fits_as_the_file_writes_its_dates`; all failed first | PASS |
| AC-16, CSV: computed now and not saved | `test_values_api.py::test_a_columns_values_that_dont_fit_its_type_are_shown_with_their_counts_and_never_saved`: values past the sniffed sample, a new `computed_at` each time, and none of them in `workspace.db` or its WAL | PASS |
| AC-16, XLSX: as the run counts them, by each cell's kind | `test_xlsx_reading.py::test_a_columns_cells_that_dont_fit_its_type_are_counted_as_the_sheet_holds_them` (a plain number in a date column reads as the number; the total equals the layout's `not_fitting`), `test_only_the_rows_asked_for_and_the_10_most_frequent_are_given`; `test_xlsx_profile.py::test_a_sheets_values_that_dont_fit_are_those_the_profile_counts_as_written` through the API | PASS locally for the walk; the API test runs in CI only (below) |
| AC-16, Parquet and PostgreSQL: none, as their profiles count none | `test_parquet_results.py::test_a_small_files_values_are_of_every_row_as_its_type`, `test_postgres_values_api.py::test_a_columns_values_are_read_from_the_database_labelled_with_how_and_when`: `not_fitting` is `null` | PASS for Parquet locally; PostgreSQL in CI only |
| AC-16: shown, with AI on or off | `ProfileTab.test.tsx`: the table with its counts, and none when the run counts none. No AI code exists yet, so nothing depends on the AI mode | PASS |

Decided in building it (2026-12-08): the list is a `not_fitting` field on the existing values route, not a new route, so the route's run checks and its possibly-sensitive confirmation apply as they are. A sheet's list comes from a walk of its cells by kind (option A), as the run counts them, rather than from the converted text, which reads a plain number in a date column as a date (the user's choice).

Checks run, on the tree above, on an Intel Mac (`osx_amd64`, for which no Excel or PostgreSQL extension is bundled):
- `uv run --frozen pytest tests/integration tests/golden`: 2552 passed, 282 skipped, 132 failed, in 17 min 22 s. Every failure is in a test that needs the Excel or PostgreSQL extension (`isn't available on this platform (osx_amd64)`); a sample of three fails the same way on `main`. The XLSX and PostgreSQL API tests are left to CI on PR #69, which runs on Linux, Apple-silicon macOS and Windows.
- `uv run --frozen pytest tests/e2e`: NOT RUN locally.
- `pnpm --dir apps/web test` (Node 22, as CI): 292 passed. `pnpm --dir apps/web exec tsc --noEmit`: exit 0.

Known limit: for a full run of a very large sheet, the walk holds every distinct value that doesn't fit until counted, and isn't interrupted as a DuckDB read is (`shortcut:` in `not_fitting_values`).
