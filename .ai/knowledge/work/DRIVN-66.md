---
id: DRIVN-66
title: "XLSX: connect, list and choose sheets"
feature: DRIVN-60
feature_revision: 1
stories: [US-01]
criteria: [AC-01, AC-02, AC-06, AC-26, AC-28, AC-29]
blocked_by: [DRIVN-61, DRIVN-65]
state: done
external_key: DRIVN-66
status: CONFIRMED
---

# XLSX: connect, list and choose sheets

Plane: [DRIVN-66](https://app.plane.so/drivnx/browse/DRIVN-66/)

## Outcome
A user connects a workbook and sees its sheets in workbook order, hidden ones marked and chart sheets left out, and chooses which to profile; the choice stays after a restart. Connecting the same path again opens the existing source. An `.xls` file, a password-protected workbook, a file that isn't one, one over the unpack limit and one with no sheets of cells are refused with their messages, and nothing is saved.

## Acceptance checklist
- [x] AC-01 (US-01): Given `sales.xlsx`, when the user connects it, then the Data Explorer shows the source `sales.xlsx` with the sheets `Orders` and `Customers (hidden)` in workbook order, `Trend` isn't listed, and only `Orders` is chosen.
- [x] AC-02 (US-01, this ticket's part: choosing sheets and keeping them after a restart; refusing a preview is DRIVN-67's and a profile DRIVN-68's): Given `sales.xlsx` with `Orders` and `Customers` chosen and saved, when DrivnX restarts, then both are still chosen. When the user previews or profiles a sheet that isn't chosen, then it's refused with "Choose this sheet to preview or profile it."
- [x] AC-06 (US-01): Given one of these files, when the user connects it, then it's refused with its message and nothing is saved: an `.xls` file, "This is an older Excel file (.xls), which DrivnX can't read. Save it as .xlsx in Excel, then connect it again."; a password-protected workbook, "This workbook is password-protected, so DrivnX can't read it. Save a copy without a password, then connect that."; a file named `.xlsx` that isn't a workbook, "This file isn't an Excel workbook, so it can't be read as one."; a workbook over the decompression limit, "This workbook would take more than 2 GB to unpack, so DrivnX won't read it."
- [x] AC-26 (US-01, this ticket's part: its sheets and selection; a sheet's corrected range and settings are DRIVN-67's, moved there by the user on 2026-11-29): Given `sales.xlsx` already connected with a corrected range, when the user connects the same path again, then the existing source opens with its sheets, selection and settings.
- [x] AC-28 (US-01): Given a workbook with no worksheet, only chart sheets, when the user connects it, then it's refused with "This workbook has no sheets with cells to read." and nothing is saved.
- [x] AC-29 (US-01, this ticket's part: a workbook told apart by content; CSV text and Parquet are DRIVN-61's): Given a file named `orders.csv` whose content is an XLSX workbook, or `sales.xlsx` whose content is CSV text, then DrivnX reads it by what its content is, not its name, and the source says which it was read as.

## Expected evidence
Integration tests: the sheet list from `xl/workbook.xml` with hidden and chart sheets; the selection saved and kept after a restart with real processes; the same path opening the existing source; each refusal with nothing saved; a workbook named `.csv` read as a workbook. Vitest for listing and choosing sheets. e2e connecting `sales.xlsx` against the installed wheel, with axe.

## Notes
Each chosen sheet is a dataset, as a database's objects are (DRIVN-45).

## Blocked by
DRIVN-61, DRIVN-65.

## Verification (2026-11-29, on `feat/drivn-66-xlsx-sheets` from `d5a4b51` with the AC-29 and e2e tests, the review's fixes and the directory fix below, then uncommitted; its code is `6bf5a24`'s)
| Criterion | Evidence | Result |
|---|---|---|
| AC-01: sheets in workbook order, hidden marked, chart sheet left out, only `Orders` chosen | `test_xlsx_sources.py::test_connecting_a_workbook_lists_its_sheets_in_order_and_chooses_the_first_visible_one`, on a `sales.xlsx` written by hand from `xl/workbook.xml` (`Orders`, `Customers` hidden, chart sheet `Trend`). `XlsxDetails.test.tsx`, the two AC-01 tests. e2e `test_connect_xlsx.py::test_connecting_a_workbook_lists_its_sheets_and_chooses_the_first_visible_one` on the installed wheel: `Orders`, `Customers (hidden)`, 2 checkboxes, only `Choose Orders` ticked, no `Trend`, axe clean; failed with the hidden sheet chosen first | PASS |
| AC-02 (this ticket's part): the choice kept after a restart | `test_chosen_sheets_stay_chosen_after_a_restart`: two real `drivnx` processes on one workspace. `test_choosing_a_sheet_of_another_workbook_is_refused_and_changes_nothing`, `test_only_a_workbook_has_sheets_to_choose`, `test_choosing_the_sheets_of_no_source_finds_nothing`. `XlsxDetails.test.tsx`, the three AC-02 tests. A sheet not chosen refused on preview or profile is DRIVN-67's and DRIVN-68's | PASS |
| AC-06: `.xls`, password-protected, not a workbook, over 2 GB unpacked; each message, nothing saved | `test_an_xls_file_is_refused` (Excel 97-2003 and 5/95 streams), `test_a_large_xls_file_is_refused`, `test_a_password_protected_workbook_is_refused`, `test_a_file_named_xlsx_that_isnt_one_is_refused`, `test_a_zip_that_isnt_a_workbook_is_refused` (4 kinds of damage), `test_a_compound_file_with_sectors_no_version_has_is_refused`, the four unpack-limit tests: exact message, 422, empty source list, no path in the message (`refused()`). After the review: `test_a_zip_that_isnt_a_workbook_is_refused` with 5 more kinds of damage (an encrypted entry, Deflate64, a name that isn't UTF-8, a sheet with no name, two of one name), `test_a_workbook_gone_before_its_sheets_are_listed_is_refused_without_its_path`, `test_a_compound_file_whose_difat_loops_is_refused`, `test_a_compound_file_whose_directory_loops_is_refused`, `test_a_long_difat_chain_is_read_without_holding_its_every_entry`, `test_a_workbook_that_overstates_its_packed_size_is_still_refused`. After verification: `test_a_long_directory_is_read_without_holding_its_every_sector` | PASS |
| AC-26: the same path again opens the saved source with its sheets and selection | `test_connecting_a_workbook_again_opens_it_with_its_sheets_and_choice`: another spelling of the path, 200, the saved choice, the file not read again (replaced with bytes that would be refused). `test_saving_the_same_workbook_twice_keeps_the_first` | PASS |
| AC-26: "with a corrected range … and settings" | Not this ticket's: a sheet's range and header don't exist until DRIVN-67, so the user moved this part there on 2026-11-29 | Moved to DRIVN-67 |
| AC-28: only chart sheets, or none, refused, nothing saved | `test_a_workbook_with_no_sheets_with_cells_is_refused` (parametrised), exact message via `refused()` | PASS |
| AC-29 (this ticket's part): a workbook told apart by content | `test_a_workbook_named_csv_is_read_as_a_workbook` (`kind` `xlsx`, its sheets listed), `test_csv_text_named_xlsx_is_read_as_a_csv` (`kind` `csv`, its columns). Each failed when the reader was chosen by suffix | PASS |
| AC-29: "the source says which it was read as" | `kind` in the API response, as accepted for DRIVN-61. The page shows a workbook's sheets or a CSV's delimiter, encoding and header, but names no format | PASS: `kind` is enough, the user decided on 2026-11-29 |

The AC-01, AC-02, AC-06, AC-26 and AC-28 tests were written in earlier sessions; this session saw them pass, not fail.

Checks run after the review's fixes and the directory fix below, on one tree (its diff's hash the same before and after; PostgreSQL fixture up,
`DRIVNX_REQUIRE_POSTGRES=1`, 0 commits behind `origin/main`):
- `uv run --frozen pytest tests/integration tests/golden`: 2795 passed, 8 skipped (Windows' API, and by design in
  `test_fast_profile.py`; none in the xlsx files, 53 passed alone), exit 0, in 12 min 3 s.
- `uv run --frozen pytest tests/e2e`: 101 passed, exit 0, in 5 min 1 s.
- `pnpm --dir apps/web test`: 10 files, 278 passed, exit 0. `pnpm --dir apps/web exec tsc --noEmit`: exit 0.
- `python3 .ai/hooks/run.py pre-commit`: exit 0.
- CI's scans: detect-secrets exit 0; pip-audit and `pnpm audit`, "No known vulnerabilities found".

Found in verification, after the review's fixes (risk, fixed): the directory's chain kept every sector it had read in
a set, to see it come back. A crafted `.xls` whose directory runs through every sector, which the loop before the fixes
also walked, held one entry per sector as well: 0.9 MB and 0.42 s at 13,000 sectors (6.7 MB), about 300 MB and 2
minutes at 2 GB (INFERRED, linear). Fixed: the chain's steps are counted, and one longer than the file has sectors is
refused as a loop. `test_a_long_directory_is_read_without_holding_its_every_sector` (13,900 sectors, its stream in the
last) failed at 915,158 bytes and now peaks under 256 KB, with the stream still found; the same 13,000-sector file
peaks under 0.1 MB. A refusal turned into a silent stop fails `test_a_compound_file_whose_directory_loops_is_refused`.
The time is as before the review's fixes, about 2 minutes at 2 GB (INFERRED); no bound on a directory's length was
added, as nothing in [MS-CFB] gives one.

## Review (2026-11-29, by the independent reviewer, on `d5a4b51` with the AC-29 and e2e tests staged)
Verdict: ready after fixes, for finding 1. The XML parsing was found safe: nested and external entities are refused as
not a workbook in 0.11 s. The migration's up and down keep CSV, Parquet and database datasets. Findings 1, 2 and 4
were reproduced before acting on them, and 3 confirmed from the code. Each fix was driven by a test seen failing,
except where noted.
1. A damaged ZIP raised past `list_sheets`, a 500 (blocker, as it breaks AC-06's refusal): an entry flagged encrypted
   (`RuntimeError`), one packed with Deflate64 (`NotImplementedError`), a name flagged UTF-8 that isn't
   (`UnicodeDecodeError`). A file gone before its sheets were listed raised `FileNotFoundError`, whose text holds the
   path, as DRIVN-61's finding 2. Fixed: each is refused as not a workbook, and an `OSError` while listing the sheets
   or reading the size with "DrivnX couldn't read this file." The Deflate64 test passed at once, as
   `NotImplementedError` is a `RuntimeError`; it failed with that removed from the refusal. Afterwards 20,000 random
   changes to `sales.xlsx`, and 20,000 to an `.xls`, let no other exception through.
2. A sheet with no name, or two of one name, broke a constraint on save, a 500 (risk). Fixed: refused as not a
   workbook. Names are compared exactly, as the database's index does; Excel never writes two that differ only in case.
3. A DIFAT or directory chain that came back on itself ran once per sector, and a long DIFAT chain held 127 entries
   for each of its sectors: 44 MB at 40,000 sectors (risk). Fixed: a chain that comes back to a sector is refused,
   and the DIFAT is read only as far as the FAT sectors that place each sector in the file, so the same file now
   peaks under 5 MB.
4. The 200-times ratio divided by the packed sizes the ZIP states, which a file can raise to hide a bomb (risk).
   Fixed: it divides by the size on disk, as its message says; the boundary test now counts from that size.
5. No test of the downgrade refusing a workspace with sheets (nit). Added `test_a_workspace_with_a_workbooks_sheets_stays_at_0011`.
   It passed at once, as the guard was there, and failed with the guard removed.
6. Stream names are compared case-sensitively and in any storage, so an `.xls` naming its stream `WORKBOOK` would get
   the CSV path's message, a Word `.doc` holding a sheet is called an older Excel file, and an encrypted `.docx` a
   password-protected workbook (question). Kept: wrong words for files that aren't workbooks, never a crash; not
   reproduced with a real file.
7. No constraint keeps one current sheet per position (nit, judgement call). Kept: only `enumerate` writes positions.
