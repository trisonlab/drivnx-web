# 0013 — How a workbook is profiled: one run over its chosen sheets, each walked and read over the same rows

- **Status:** Accepted 2026-12-01
- **Date:** 2026-12-01
- **Source:**
  - Spec `DRIVN-60` revision 1: AC-02, AC-04, AC-05, AC-11, AC-13, AC-14 and AC-31, its decision "An XLSX fast profile
    reads each chosen sheet's first 100,000 rows, labelled 'first rows, not random' … A full profile reads every row",
    and its starting targets for a 1,000,000-row, 5-column sheet: a fast profile at most 10 s, a full one at most
    120 s.
  - Ticket DRIVN-68, whose notes take the not-fitting count from DRIVN-67's walk (ADR 0012, decision 3).
  - The plan for DRIVN-68, agreed by the user in chat on 2026-12-01 with its two questions answered as proposed: a
    sheet that isn't chosen is never read, and its values are refused with "Choose this sheet to preview or profile
    it."; a start with no sheet chosen is refused with "Choose the sheets to profile first.".
  - The planning spike of 2026-12-01 below, run on an idle machine.

## Context

A workbook is one source with several sheets, each its own dataset (DRIVN-66). DRIVN-60 AC-11 asks for one run that
reads `Orders` and then `Customers`. A database's run already reads several objects in one run, keeping its objects
in its scope as `{"source_id", "objects": [...]}`, which storage lists, opens and checks for replaced datasets
(`artifacts/profiles.py`). A CSV's and a Parquet file's run reads one dataset.

A sheet's not-fitting count can't come from its values. `read_xlsx` gives each cell's stored text, and a date cell
and a plain number both read as a serial, so a plain number in a date column converts to a date and would fit.
DrivnX's walk (`excel.sheet_layout`) knows each cell's kind (ADR 0012, decision 3).

The planning spike, on the 1,048,575-row, 5-column workbook of `tests/measure_large_xlsx.py`, each step in a fresh
process with the file out of the page cache (load average 0.8–1.4):

| Step | Time | Peak RSS |
|---|---|---|
| Walk, first 100,000 rows | 2.72–2.92 s | 47 MiB |
| `read_xlsx` into a table, first 100,000 rows | 3.05–3.34 s | 120 MiB |
| Walk, every row | 30.6–31.9 s | 47 MiB |
| `read_xlsx` into a table, every row | 4.11–4.24 s | 148 MiB |

The 468 s once measured for a whole walk was of the 2.36 GB sheet bomb, which connect now refuses (AC-06).

## Decision

**1. One run over the chosen sheets, as a database's run is.** `start_workbook_profile` saves the scope
`{"source_id", "size_bytes", "modified_at", "objects": [...]}`, one object per chosen sheet in the workbook's order,
each with its dataset, name, range and header as saved, its columns' types, and `first_rows` or `full`. The workbook's
size and modified time tell a run's results when the file has changed since (AC-14). No migration is needed.
`read_chosen_objects` orders by `sheet_position` after the schema, so a database's objects keep their order.

**2. Each sheet is read twice, over the same rows.** The walk counts each column's cells by kind, and `read_xlsx` loads
the values, converted as a page shows them (ADR 0012, decision 4), which the CSV profiler measures. A column's
not-fitting count is the walk's, against its saved type (`excel.not_fitting`). Both reads are bounded by the same row
numbers: from the row below the header, the first `FIRST_ROWS` on a fast profile, or every row on a full one
(`load_sheet_rows`). A fast profile that reaches the sheet's last row read all of it, `whole`.

**3. A sheet's metrics are a CSV's.** Every column gets its counts, lengths and masked patterns, as every cell can be
read as text; patterns come from the first rows (ADR 0004); copies of a row are counted on a full profile only.

**4. A cancel stops the walk too.** A cancel interrupts the job's DuckDB connection, which doesn't reach the walk, plain
Python that takes about 30 s over a million rows. The walk asks `stopped()` every 1,000 rows (`ROWS_BETWEEN_STOPS`) and
raises `WalkStopped`, and the run ends `cancelled`.

**5. A sheet's columns are checked before it's measured.** The walk's column names must be the saved ones, as
observations are matched to fields by position; otherwise the run fails with "The file's columns no longer match the
saved ones.". A sheet damaged since it was chosen fails the run with "DrivnX couldn't read this file." (AC-31).

**6. Values on request read the run's rows again** (`sheet_values_of`): the header only for the layout, then the
same bounded rows. A sheet that isn't chosen now is refused with "Choose this sheet to preview or profile it."
(AC-02), and one corrected since the run with the database's out-of-date message.

## Alternatives considered

- **One run per sheet:** AC-11 asks for one run, and a run per sheet would list several for one click.
- **The profiler's own count from the text:** one read fewer, but a plain number in a date column, or a 1 in a
  boolean one, would fit (ADR 0012, decision 3). `test_a_plain_number_in_a_date_column_doesnt_fit_though_it_reads_as_a_date`
  fails with it.
- **DrivnX reading every value itself and loading the text:** one pass, but a second reader beside DuckDB's, which
  ADR 0012 rejected.
- **The rows `read_xlsx` returns, not row numbers, for a fast profile's first 100,000:** the walk counts by row number,
  so a sheet with empty rows would be counted and measured over different cells.
- **Walking and loading at once, in two threads:** the full profile would take about the walk's 31 s instead of 35 s,
  but two readers would hold the file at once and a cancel would have two to stop. Not needed for the targets.

## Consequences

- **A full profile costs the walk of every row.** Measured end to end with `tests/measure_large_xlsx.py` on
  2026-12-01 (load average 3.1 falling to 1.4), from the start to the run's end:

  | Workbook | Fast profile | Full profile | Cancelled 3 s in, stopped after |
  |---|---|---|---|
  | 1,048,575 rows × 5 columns | 6.57 s (target 10 s) | 35.99 s, 347 MiB (target 120 s) | 0.19 s |
  | 250,000 rows × 6 columns | 5.22 s | 10.20 s | 0.18 s |
  | 546,260 unique 1,000-character shared strings | 11.02 s, 869 MiB | 15.34 s, 2,220 MiB | 1.64 s |

  The shared-strings workbook is adversarial: DuckDB holds its strings, so its full profile peaked at 2.2 GB, under
  `PROFILE_MEMORY_LIMIT`'s 4 GB, and its fast profile has no target to meet.
- **A cancel is noticed within 1,000 rows of the walk, or by DuckDB's interrupt:** runs stopped 0.18–1.64 s after
  their cancel above, against AC-13's 5 s.
- **The not-fitting count is the walk's even where the values are DuckDB's,** so a profile and a sheet's details count
  a column the same way.
- **There's no time limit for a workbook's full profile,** as there is for a database's: a sheet is bounded by AC-06's
  2 GB, and the walk's 47 MiB doesn't grow with it.
