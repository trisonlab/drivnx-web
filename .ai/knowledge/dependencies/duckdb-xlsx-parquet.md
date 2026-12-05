---
title: How DuckDB 2.0.0 reads XLSX (excel extension, bundled since DRIVN-65) and Parquet (built in)
status: INFERRED
updated: '2026-12-05'
evidence:
- path: pyproject.toml
  sha256: c71c2ef5b8bce6cf8543d68821b1d79e42f9a92890f05e8787616ccd33f52612
- path: uv.lock
  sha256: 71f0537a186d2156f44af20e562dbb391f880e540b9621813cbcb571906d693f
- path: hatch_extensions.py
  sha256: cc234853bf038b133d5a0ce2b16141414de002b705404896bc28be4f8ae94051
- path: packages/connectors/excel.py
  sha256: 5e93a6defd9f7038087423b14702254ea759451a8605d0deff568d0d48b4f543
- path: tests/integration/test_excel_extension.py
  sha256: 33c51fa8cd1f3ff49fc8df450a99e970134fc8851c236b3c08a798631f6b3cd9
- path: docs/adr/0006-postgres-extension-in-the-wheel.md
  sha256: 6f72f5f21626051f0b340e00ab1a1b9596f1dca722bd181028b6f68a8e20f915
- path: packages/connectors/csv_files.py
  sha256: 03759a088e89787b140d1e076401ccd03d75be94eac82ea5df2188006c6f9150
- path: packages/connectors/parquet_files.py
  sha256: 9722dfa438ff41e74b061172926806c585924d71656990a818bf5e1500e5261c
- path: apps/local-api/local_api/sources_api.py
  sha256: aa47f0c6fde54583c209492268a9ed9aafea298391d86b885cd315609d7b799c
- path: tests/integration/test_parquet_sources.py
  sha256: fd808c9c8f1143e4633de0aa05d5a740a60f9b6956df11040aa289f760ec5dbd
- path: tests/integration/test_parquet_preview_api.py
  sha256: 18a2af9220fad7044c5f572ab9fea0f193bca6cd228c45b743f085e78f563749
- path: tests/integration/test_parquet_profile.py
  sha256: e312831bad5140533daa26f2ff35221d1d13413061a299df2bf28b6e8bb012d1
- path: tests/integration/test_parquet_results.py
  sha256: 9b66a0b4f210c1260e59a4d47db57b4ed92ddc1101ec54953f636b4580b7d629
- path: apps/local-api/local_api/profile_runs_api.py
  sha256: a1209ca454ccfee24809e323e2181b1ecf930b2b170bba34cfc846dcdc1f9f87
- path: docs/adr/0010-parquet-sampling.md
  sha256: a2b002e281db76dda85fb215d57870704fcdbb263ede072a5e0ec70ba082f6a5
- path: docs/adr/0011-excel-extension-in-the-wheel.md
  sha256: 8e316dc6554ad07a04cd43959271fc043b4336642ba0bd737ec0c6756271d230
- path: apps/local-api/local_api/profile_jobs.py
  sha256: e735903a962ba677199621d924ce651512406425d5091cbdf5ac9e6310c9dbce
- path: tests/integration/test_xlsx_sources.py
  sha256: 942797aa45ab2a37e81c5bf85c4d6a80c363b19d97eff3c30f0fa3fa2b744297
- path: packages/artifacts/migrations/versions/0011_workbook_sheets.py
  sha256: b9364b41702a9826b2e1d6034fb5a20c303a3b08c76df79cb98fe61b19e61bfa
- path: packages/artifacts/migrations/versions/0012_sheet_settings.py
  sha256: 2f940059e04d6d38f67688091713e6bf0b96405967dc6295cdc997eb213d8e9c
- path: docs/adr/0012-how-a-sheet-is-typed.md
  sha256: 2cbe54e21261fd569ac838d30b7ed173f77cec2c23b12425803384c36cab50e2
- path: tests/integration/test_xlsx_sheets_api.py
  sha256: 85026ae3ac62f039b796abc7f2d93401c35185480d227250609b93d1df14cd42
- path: tests/integration/test_xlsx_reading.py
  sha256: 597b7d7d65b8054dc946d263987765be1473e38384afd874be0e98ef64ed0dc0
- path: tests/measure_large_xlsx.py
  sha256: 5d26ed9da69a6f89ccb31ff6f0d91596a54ae14266341a8817fc043e07217870
sources:
- https://duckdb.org/docs/2.0/core_extensions/excel.html (retrieved 2026-11-14)
- https://duckdb.org/docs/2.0/guides/file_formats/excel_import.html (retrieved 2026-11-14)
- https://duckdb.org/docs/2.0/data/parquet/overview.html (retrieved 2026-11-14)
- https://duckdb.org/docs/2.0/data/parquet/metadata.html (retrieved 2026-11-14)
- https://github.com/duckdb/duckdb-excel/tree/81bb84b115b97cc4edec4827714cac80da0127e1 (commit "Bump submodules
  for v2.0.0", 2026-10-14)
- https://extensions.duckdb.org/v2.0.0/{linux_amd64,osx_arm64,windows_amd64}/excel.duckdb_extension.gz
  (downloaded 2026-11-14 and again 2026-11-28, identical)
---
# How DuckDB 2.0.0 reads XLSX and Parquet

Researched 2026-11-14 for the M2 "other local sources" spec; the XLSX part was run against the bundled extension on
2026-11-28 (DRIVN-65). DrivnX pins `duckdb==2.0.0` (`pyproject.toml`, `uv.lock`), and loads no extension by name, with
autoinstall and autoload off (`packages/connectors/csv_files.py`, `duckdb_connection`). External behaviour, even
measured, is not project evidence, so this note stays INFERRED.

Labels: **[run]** run on 2026-11-28 here (DuckDB 2.0.0, `linux_amd64`, excel `81bb84b115`), loaded through DrivnX's
`load_excel`, on workbooks written by hand with Python's `zipfile` (no Excel, no openpyxl, nothing of DrivnX's);
**[measured]** run here on 2026-11-14; **[docs]** DuckDB 2.0 docs; **[source]** duckdb-excel at `81bb84b115`;
**[inferred]** a conclusion from those. The scripts were session scratch files, not kept in the repo.

## Which extension is where [measured]

`duckdb_extensions()` in the installed `duckdb` 2.0.0 wheel, with autoinstall and autoload off:

| Extension | State |
|---|---|
| `parquet` | `STATICALLY_LINKED`, loaded. Nothing to bundle. |
| `excel` | `NOT_INSTALLED` in the `duckdb` wheel. Bundled since DRIVN-65 as `postgres_scanner` is (ADR 0006). |
| `spatial` (GDAL `st_read`, the older route to XLSX) | `NOT_INSTALLED`. |

Sizes from `https://extensions.duckdb.org/v2.0.0/<platform>/<name>.duckdb_extension.gz`, downloaded 2026-11-14 with
`User-Agent: build`, and again on 2026-11-28 with the same sizes and hashes, which `hatch_extensions.py` now pins:

| Platform | `excel` `.gz` | `excel` unpacked | sha256 of `.gz` |
|---|---|---|---|
| `linux_amd64` | 4,613,020 | 15,631,366 | `40a170558c7110eed04b631551f9ac13f854747a293986612e9922b6044b3821` |
| `osx_arm64` | 3,233,720 | 11,537,214 | `a9e38c4bf55bd482073f2d40c3a0c1334fadfa819ca1b7a0eb599a38936c4fd1` |
| `windows_amd64` | 14,797,292 | 46,694,934 | `e524d6f66e8d7b546c1038bf402241dc18bd556462f3de677c94f05ceb3a61ec` |

All three binaries' footers name extension version `81bb84b115`, DuckDB `v2.0.0` and carry a `duckdb_signature`. For
comparison, `spatial` on `linux_amd64` is 36,283,733 bytes packed and 108,189,118 unpacked.

**The wheel with it [run]:** 72,893,151 bytes, against 50,310,366 for `main` at `e938d12` built the same day (+22.6
MB); its files unpack to 231,809,758 bytes, against 157,943,853 (+73.9 MB). The `excel` files are 22,581,023 bytes of
it compressed. The 2026-11-14 estimate (about 22.6 MB and 74 MB) held.

**Loading [run]:** `load_excel` loads it by path with DuckDB's signature check on, on a connection whose extension
folder is empty and whose repository is a closed port (`test_excel_extension.py`); a copy with one byte changed is
refused with a signature error. Only `linux_amd64` was run here; macOS and Windows are left to CI.

## XLSX through `read_xlsx` [run unless marked]

- **Options** (`duckdb_functions()`): `header`, `all_varchar`, `ignore_errors`, `range`, `sheet`, `stop_at_empty`,
  `empty_as_varchar`, `normalize_names`. `normalize_names` lowercases and joins words with `_` (`Total Amount` →
  `total_amount`).
- **The path is a glob,** also when passed as a prepared parameter: `read_xlsx('…/we[ir]d.xlsx')` read `weid.xlsx`
  beside it. DrivnX's `literal_path` fixes it (`we[[]ir]d.xlsx` and `a[*]b.xlsx` read the file of that name).
- **Sheets.** With no `sheet`, the first *worksheet* is read, even a hidden one: a workbook of chart sheet `Trend`, then
  hidden `Customers`, then `Orders` read `Customers`. Hidden and very hidden sheets read by name like visible ones. A
  chart sheet isn't a sheet to it: `sheet = 'Trend'` fails as a wrong name does, `Sheet "Trend" not found in xlsx file
  "<path>"`, followed by `Did you mean: "Orders"`, so the message holds the path and a sheet name. Names are
  case-sensitive (`orders` doesn't find `Orders`). There's still no way to list sheets, so DrivnX reads
  `xl/workbook.xml` itself for AC-01 and AC-28 ([source], unchanged; built in DRIVN-66, below).
- **Range sniffing without `range`:**
  - The table may start anywhere: one in `C2` was found.
  - A title in A1 above a table, then a blank row, gives a one-column range named after the title (`Sales report`)
    and **no rows**, as reading stops at the blank row.
  - **Differs from the note:** an empty cell in the header row does *not* cut the table off at the gap. The range
    spans it (`id`, empty, `total` gave three columns), but the header isn't taken as one, as a cell in it is empty:
    the names become `A1`, `B1`, `C1`, the header row comes back as data, and the types come from it, so the read
    failed with `Failed to parse cell 'B2': Could not convert string 'Ann' to DOUBLE`.
  - Cells right of the range are dropped silently: rows wider than the header lost their extra cells.
- **`stop_at_empty`:** without `range` it's on, and reading stops at the first row with no cell (1 of 4 rows read).
  **New:** with a `range` it's off by default, and empty rows inside the range come back as rows of NULLs (the
  same 6 rows as `stop_at_empty = false`); `stop_at_empty = true` with a range stops again. A row whose only cell
  holds an empty string doesn't count as empty: it reads as a row of NULLs and reading goes on.
- **Header detection (MAYBE):** the first row is a header only if every cell in it is a non-empty string. A number in
  it (`id`, 2024, `name`) makes the names `A1`, `B1`, `C1` (with a `range`: `A`, `B`, `C`) and the row data.
  `header = true` forces it, naming that column `2024`. Names are trimmed, including a no-break space, and a
  duplicate becomes `name_1`. A sheet with only a header row reads 0 rows, each column DOUBLE; a sheet with no cells
  fails with `No rows found in xlsx file`.
- **Types come from the first data row only:**
  - number → DOUBLE; string, inline string or error (`#DIV/0!`, `#N/A`) → VARCHAR; boolean cell (`t="b"`) → BOOLEAN;
    built-in formats 14 and 22 → DATE and TIMESTAMP, 20 → TIME; custom `dd/mm/yyyy` → DATE, `hh:mm:ss` → TIME,
    custom `0.00` → DOUBLE.
  - **Differs from the note:** a *string* cell holding `TRUE` or `FALSE` is VARCHAR, not BOOLEAN. Only boolean cells
    give BOOLEAN.
  - An empty first cell gives DOUBLE, so text below it fails the read (`Failed to parse cell 'A3': Could not convert
    string 'text' to DOUBLE`); `empty_as_varchar = true` makes it VARCHAR.
  - A later cell that doesn't cast fails the whole read, and **the message quotes the cell's value** (`Could not
    convert string 'Pl4nted secret' to DOUBLE`). Text below a date says `to DOUBLE` too. `ignore_errors = true`
    makes such a cell NULL, silently.
  - **New: later cells that do cast are converted silently,** whatever kind of cell they are. In a DOUBLE column a
    boolean cell reads 1.0 and the text `7` reads 7.0. In a DATE column a plain number reads as a date serial
    (45300 → 2024-01-09) and a timestamp loses its time. In a BOOLEAN column 0 reads false and the text `yes` reads
    true. A fraction under a date format (45292.75) reads as the date, its time dropped. A VARCHAR column gets each
    later cell's stored text: a number as written (`12.0`), a boolean `1`, a date its serial `45292`.
  - A number keeps only DOUBLE's precision: 123456789012345678 reads 1.2345678901234568e+17.
- **`all_varchar = true` gives the stored text:** a date `45292`, a timestamp `45292.5`, a time `0.75`, a boolean
  `1`/`0`, a number as written in the file (`0.30000000000000004`, `1e+21`, `2`), an error `#DIV/0!`.
  [inferred] So a boolean cell and the number 1, or a date cell and the number 45292, read the same: neither read
  tells DrivnX what kind of cell a value came from, which AC-04's "the type most of its non-empty cells share" needs
  for a column mixing dates and numbers, or booleans and 0/1. See Open.
- **Formulas:** the cached `<v>` is read (`A2+B2` → 3.0, a cached string `pos`); a formula with no cached value reads
  as NULL. The formula's text is never returned.
- **Merged cells:** the value is in the top-left cell; the other cells of the merge read NULL.
- **1904 date system:** not handled. In a workbook with `date1904="1"`, serial 0 (1904-01-01) read 1899-12-30, and
  43830 (2024-01-01) read 2019-12-31: 1,462 days early, so AC-05 needs DrivnX to read `workbookPr` itself.
- **Before 1900-03-01** (1900 system): serial 1 read 1899-12-31 and 59 read 1900-02-27, a day before Excel's
  1900-01-01 and 1900-02-28; 60, Excel's 1900-02-29 that never was, read 1900-02-28; 61 read 1900-03-01, correct.
- **Rich text and phonetic runs:** runs are joined (`Hello world`); an `rPh` run is left out (`東京`, not its reading).
- **Limits:** a 40,000-character cell read whole, over Excel's 32,767. Columns and rows beyond Excel's limits weren't
  tried.
- **Not readable:**
  - A file with an OLE header (`D0 CF 11 E0`, as `.xls` and password-protected `.xlsx` start), CSV text named `.xlsx`:
    `IO Error: Failed to open zip for reading`, with no path in the message itself. Only a made-up OLE header was
    tried, not a real `.xls` or an encrypted workbook (NOT RUN: there's no tool here to write them).
  - A ZIP without `[Content_Types].xml`, and a workbook cut short at 300 bytes: `No [Content_Types].xml found in xlsx
    file`.
- **Replacement scan:** `SELECT * FROM '<path>.xlsx'` reads it like `read_xlsx`; DrivnX should call `read_xlsx`.
- **[source], not run here:** cancelling between chunks of 2,048 rows.

## XLSX speed, memory and the decompression limit [run]

Run on 2026-11-28 (DRIVN-65), `linux_amd64`, 8 cores, load average about 1, on a RAM disk. Each read was in a fresh
process with `SET threads = 1`, through `duckdb_connection` and `load_excel`, killed above 3 GiB resident or after
300 s (neither happened). Peak memory is the process's peak RSS; loading the extension and running `SELECT 1` peaks
at 92 MiB. Workbooks were written by streaming with `zipfile`; the scripts were session scratch files.

| Workbook | File | Unpacks to | Read | Time | Peak RSS |
|---|---|---|---|---|---|
| 250,000 rows × 6 columns (number, 5,000 names, date, amount, boolean, 50 notes) | 9.1 MB | 56 MB (6×) | first 50 rows | 0.01–0.02 s | 95–97 MiB |
| | | | first 100,000 rows | 0.36–0.47 s | 97–103 MiB |
| | | | every row (count, distinct, min, max) | 0.92–0.94 s | 107 MiB |
| | | | every row, `all_varchar` | 0.92–0.99 s | 102 MiB |
| 1,000,000 unique 35-character shared strings, a row each | 29.3 MB | 142 MB (5×) | first row | 1.03–1.07 s | 217–219 MiB |
| | | | first 100,000 rows | 1.25–1.28 s | 218–219 MiB |
| | | | every row | 2.48–2.50 s | 298–299 MiB |
| Sheet bomb: identical rows of 3 numbers | 0.9 MB | 315 MB (343×) | every row (5.6 M) | 5.17 s | 102 MiB |
| | 6.9 MB | 2.36 GB (344×) | first row | 0.01 s | 95 MiB |
| | | | first 100,000 rows | 0.11 s | 97 MiB |
| | | | every row (42.2 M) | 41.7–42.2 s | 102 MiB |
| Shared-strings bomb: identical 1,000-character strings, one used | 1.1 MB | 524 MB (465×) | first row | 2.43 s | 110 MiB |
| | 5.1 MB | 2.36 GB (466×) | first row | 12.45 s | 168 MiB |
| The same, every string used by a row | 5.0 MB | 555 MB (111×) | every row (516,000) | 2.86 s | 110 MiB |
| | 22.6 MB | 2.50 GB (111×) | first row | 11.32 s | 166 MiB |
| Shared-strings bomb: **unique** 1,000-character strings (990 `x` and a counter), each used | 6.3 MB | 555 MB (88×) | first row | 2.80 s | 654 MiB |
| | 28.4 MB | 2.51 GB (88×) | first row | 13.73 s | **2,509 MiB** |

What this shows:
- **A sheet streams:** the first rows of any size of sheet cost the same, and memory stays near 100 MiB, even over a
  2.36 GB sheet. A big sheet costs time: about 18 s per GB unpacked on one thread. Rows past Excel's 1,048,576 are
  read (42.2 million here); DuckDB doesn't stop them.
- **The shared strings table is parsed whole before the first row,** about 5 s per GB unpacked, so a first page
  waits for all of it. What it holds in memory is its distinct strings [inferred from the two bombs above: 2.3 million
  identical strings took 74 MiB over the baseline, 516,000 unique ones of the same length 562 MiB]: about 1.1 times
  the text for long strings, and about 125 MiB per million short ones.
- **Memory is DuckDB's, and `memory_limit` stops it:** the 555 MB unique-strings bomb with `memory_limit = '64MB'`
  failed after 0.25 s with `Out of Memory Error: failed to allocate data of size 16.0 MiB (48.0 MiB/61.0 MiB used)`;
  the 2.51 GB one with `'1GB'` failed after 5.67 s at 1,144 MiB. **Connecting sets no limit:** `duckdb_connection`'s
  connections use DuckDB's default, 80% of RAM (12.2 GiB here), so the 2.51 GB one ran to 2,509 MiB, pushing about
  850 MB of this machine into swap, from a 28 MB file. Profile runs set `PROFILE_MEMORY_LIMIT`, 4 GB
  (`apps/local-api/local_api/profile_jobs.py:75`, ADR 0004), which this one fits under (ADR 0011). The 1-million-string workbook fitted under 64 MB's limit, since
  its strings total 35 MB.
- **DuckDB stops none of the bombs by their size or ratio.** Neither the 2 GB nor the 200× rule is in the extension;
  DrivnX has to apply AC-06's limit itself.
- **The extension trusts a part's declared size:** a 300 MB sheet whose local and central headers both declare
  1,000,000 bytes read only that much, then failed with `XML parse error at line 1, column 1003904: no element found`
  after 0.03 s (the honest copy read all 5,357,142 rows in 5.08 s). Python's `zipfile` refuses the same file with
  `Bad CRC-32`. [inferred] So a limit on the sizes the ZIP directory declares also limits what the extension unpacks,
  at least for a sheet (shared strings weren't tried this way). Parts over 2 GiB need ZIP64, which the extension reads.
- **Real compression ratios:** these generated sheets of random values unpack to 5–6× their size; the bombs to 88–466×.
  Python's deflate at level 9 reached 466× here; deflate's limit is about 1,032×.

## What DrivnX does with XLSX since DRIVN-66 [code and tests]

Connecting a workbook (`sources_api.connect_source`, then `_connect_xlsx`) lists its sheets and saves them. Since
DRIVN-67 it also walks its first chosen sheet and saves that sheet's columns (ADR 0012, decision 7; see "Keeping a
sheet's columns when it's chosen" below). DuckDB's `read_xlsx` isn't called at connect: it reads only a sheet's pages.
The extension is only loaded then, so a platform with none bundled, or a damaged one, is refused at connect
(DRIVN-65).

- **Detection is by content, not by suffix (AC-29).** A file starting with the ZIP magic `PK\x03\x04` is a workbook
  (`excel.is_workbook`), and the source's `kind` is `xlsx`, whatever its name. `orders.csv` holding a workbook is read
  as one, and `sales.xlsx` holding CSV text as a CSV, with `kind` `csv`. The user decided on 2026-11-29 that `kind` is
  how a source "says which it was read as".
- **An OLE compound file is looked into, not handed to DuckDB.** `excel.compound_streams` reads only the header, the
  FAT sectors that place the directory, and the directory, with no new dependency ([MS-CFB]). A `Workbook` or `Book`
  stream is an `.xls` and an `EncryptedPackage` stream a password-protected workbook, each refused with its message.
  Refused as not a workbook: a sector size other than 512 or 4096, a chain that leaves the file, or one that comes
  back on itself. The DIFAT is read only as far as the FAT sectors that place the file's sectors. A directory's loop
  is found by counting its steps against the file's sector count, not by keeping every sector, so a crafted `.xls`
  whose directory runs through every sector is read in under 0.1 MB. It still takes about 2 minutes at 2 GB
  (INFERRED, linear from 13,000 sectors). The tests write their compound files by hand; olefile 0.47 lists the same
  streams in them. Stream names are compared case-sensitively (review finding 6, kept).
- **Sheets come from `xl/workbook.xml` and its `.rels`** (`excel.list_sheets`), read with `zipfile` and `ElementTree`.
  Only a sheet whose relationship is a `worksheet` is listed, so a chart sheet isn't. `state` `hidden` and
  `veryHidden` are both "hidden". A sheet with no name, or two sheets with one name, is refused as not a workbook. A
  workbook with no worksheet is refused with "This workbook has no sheets with cells to read." (AC-28).
- **The unpack limit is checked before any part is read,** on the sizes the ZIP's central directory states. More than
  2 GB (2 × 1024³) is refused with AC-06's message. More than 200 times its size on disk gets its own message. The
  ratio is to the size on disk, not the packed sizes the ZIP states, which a file could raise to hide a bomb (review
  finding 4). `zipfile` stops a part at its stated size, then fails its CRC, so a part that understates is refused as
  damaged. Since the extension also trusts a part's stated size (above), this limit should bound what `read_xlsx`
  unpacks too [inferred; for DRIVN-67 to confirm when it reads a sheet].
- **Damage is refused, never a 500.** Each of these is "This file isn't an Excel workbook, so it can't be read as
  one.": a ZIP cut short, missing `xl/workbook.xml` or its `.rels`, garbled, with XML that won't parse, an entry
  flagged encrypted, one packed with Deflate64, or a name flagged UTF-8 that isn't. A file gone or locked between the
  checks is "DrivnX couldn't read this file.", without its path. `ElementTree` never fetches an external entity, and
  nested or external entities are refused as not a workbook in 0.11 s (from the review). After the review's fixes,
  20,000 random mutations each of `sales.xlsx` and a small `.xls` let no other exception through.
- **Storage:** migration `0011_workbook_sheets` rebuilds `dataset`, so a sheet is a dataset with its position and
  hidden flag, as a database's objects are (DRIVN-45). The first visible sheet starts chosen, or the first sheet if all
  are hidden. `PUT /api/sources/{id}/sheets` saves the choice. The downgrade refuses a workspace that holds a
  workbook's sheets: "This workspace has a workbook's sheets, so it stays at 0011." Migration `0012_sheet_settings`
  (DRIVN-67) adds `sheet_range` and `sheet_has_header`, NULL until the user corrects them. Its downgrade refuses a
  workspace with a correction: "This workspace has a sheet's corrected range or header, so it stays at 0012."
- **A workbook is profiled by its chosen sheets** since DRIVN-68 (ADR 0013, `profile_runs_api.py`). With none chosen
  a run is refused with 409, "Choose the sheets to profile first.", and none is saved. The source-level preview
  ("A workbook is previewed one chosen sheet at a time.") and file-settings ("A workbook has no file settings.")
  routes still refuse a workbook.
- **Not verified:** a real `.xls` or a real password-protected `.xlsx` (no tool here writes them); macOS and Windows
  beyond CI, which passed on all three for PR #56.

## Typing a sheet: the DRIVN-67 spike [run 2026-11-30]

Run on 2026-11-30 for DRIVN-67's plan (ADR 0012), on `linux_amd64` with DuckDB 2.0.0 and `excel` `81bb84b115`. The
workbooks were written by hand with `zipfile`, as above. The scripts, including a prototype of the walk, were session
scratch files and aren't kept. The walk is DrivnX's own pass over a sheet's XML with `ElementTree.iterparse`: it
counts each column's cells by kind and keeps no cell's text.

- **`read_xlsx` takes its path and options as prepared parameters,** by position (`?`) or by name (`$range`). With
  `header = false`, the columns are named by letter (`A`, `B`). Empty cells, and empty rows inside the range, come
  back as NULL.
- **A range past the sheet's cells is read in full:**
  - `A1:B1048576` over 4 rows gave 1,048,576 rows, all NULL past row 4, in 0.03 s.
  - `A1:XFD4` gave 16,384 columns in 2.50 s.
  - `A1:XFD1048576` took 189.65 s.

  So DrivnX reads the user's range clipped to the sheet's extent.
- **DuckDB's range check is loose.** It refuses `B3:A1`, `A1`, `a1:b4`, ` A1:B4` and `A0:B4` with `Binder Error:
  Invalid range`. It reads `A1:B` (rows to the end), and `A1:XFE4`, a column past Excel's last (`XFD`). DrivnX checks
  a range itself, before DuckDB sees it.
- **DuckDB types some number formats differently from how Excel shows them.** A cell holding 45292.75, typed by the
  extension:
  - **Same as Excel:** 14, 15 and 17 → DATE; 18, 20 and 21 → TIME; 22 → TIMESTAMP; custom `dd/mm/yyyy` and
    `[$-409]mmmm d, yyyy` → DATE; `yyyy-mm-dd hh:mm` → TIMESTAMP; `hh:mm:ss` → TIME.
  - **Shown as dates or times in Excel, DOUBLE to DuckDB:** the East Asian built-in dates 27–36 and 50–58, the
    times 45–47, and `mmm`.
  - **An elapsed time, `[h]:mm`, is TIME to DuckDB,** although it can run past 24 hours; `[mm]:ss` is DOUBLE.
  - **DOUBLE in both:** 0, 2, 49 and `@`; `"Day "0`, `[Red]0.00`, `0.00\d` and `General`.

  The walk's classifier follows Excel: dates for 14–17, 27–36 and 50–58; times for 18–21 and 45–47; timestamps for
  22. A custom code is read after removing quoted text, escapes and bracketed parts: `y` or `d` is a date, `h` or `s`
  a time, both a timestamp, and `m` alone a date. An elapsed `[h]`, `[m]` or `[s]` is a number.
- **The walk gives AC-04's types:**
  - 10, 12.5, `n/a`, 7 → `mixed`, typed `number`, 1 not fitting.
  - Three dates and a plain number → `mixed`, typed `date`, 1 not fitting.
  - Shared strings `TRUE`, `false` and `True ` → `boolean`.
  - An empty first cell, then dates → `date`.
- **Dates are converted from the stored serial in SQL,** as `all_varchar` gives the serial:
  - 46348 in a 1900 workbook and 44886 in a 1904 one both read 2026-11-22. Serial 0 in a 1904 workbook is 1904-01-01.
  - In the 1900 system, 61 is 1900-03-01, and 1 is 1900-01-01, counting from 1899-12-31 below 60, as Excel does. 60,
    Excel's 1900-02-29, which never was, stays as text.
  - Timestamps and times round to the millisecond: 45292.75 is `2024-01-01 18:00:00` and `18:00:00`, and 0.999999 is
    `23:59:59.914`.
  - A serial out of DATE's range, such as `1e300`, fails the cast with `ConversionException`. So the conversion has to
    leave a serial outside Excel's dates (0 to 2,958,465) as text.
- **The walk's memory stays flat,** measured in fresh processes with peak RSS:
  - **Shared strings:** looking only for `TRUE`/`FALSE` over the 555 MB, 546,260-unique-string bomb (2.6 MB file)
    took 3.88–4.46 s at 14 MiB.
  - **The first 100,000 rows** of a 2.36 GB, 21.7-million-row sheet took 1.51 s at 14 MiB.
  - **The whole of that sheet** took 468 s at 14 MiB, but a virtual machine started during that run, taking 3.5 cores
    and the load average from 3 to 14.8. So the 468 s is high: re-measure it before relying on it.
  - **Why it stays flat:** clearing each row isn't enough on its own, as cleared rows stay in their parent. The walk
    empties `<sheetData>` after each row and `<sst>` after each string.
- **Not tried in the spike:** cells and rows without the `r` attribute, which OOXML allows, and a sheet without
  `<dimension>`. DRIVN-67's tests read both (`test_xlsx_reading.py`).

## Reading a sheet through the API: DRIVN-67 [measured 2026-12-01]

Run with `tests/measure_large_xlsx.py` on `linux_amd64`, 8 cores, on the NVMe disk, each workbook dropped from the
page cache before each step. The load average was 1.5–1.9 throughout, with a virtual machine the user runs taking
about 28% of a core. Each step ran in a fresh process through the real API on a real workspace. Memory is that
process's peak RSS; signing in and listing sources alone peaks at 101 MiB. There were two runs, one before the change
below and one after. A range covers both; the strings workbook's later steps are from the run after.

**These runs are from before ADR 0012's decision 7** (up to commit `6db4f00`), when a sheet's first details walked it
and saved its columns, and connecting read no cell. Since decision 7 the walk runs at connect and choose instead, and a
GET saves nothing: the run after it is in the next section. The rows marked "before decision 7" no longer describe
the code.

| Workbook | File | Unpacks to | Step | Time | Peak RSS |
|---|---|---|---|---|---|
| 250,000 rows × 6 columns, as in the table above | 9.2 MB | 56 MB | connect (before decision 7: no walk) | 0.08 s | 131 MiB |
| | | | details, first (before decision 7: walk of 100,000 rows, columns saved) | 3.18–3.85 s | 102 MiB |
| | | | details, again (header only) | 0.02 s | 102 MiB |
| | | | first page | 0.09–0.13 s | 137 MiB |
| | | | page at row 200,000 | 0.79–0.84 s | 137 MiB |
| 1,048,575 rows × 5 columns (number, name, date, amount, boolean), Excel's most | 32.9 MB | 201 MB | details, first (before decision 7) | 2.77–3.34 s | 102 MiB |
| | | | details, again | 0.02 s | 102 MiB |
| | | | first page | 0.09 s | 137 MiB |
| | | | page at row 1,000,000 | 3.17–3.53 s | 137 MiB |
| 546,260 unique 1,000-character shared strings, each used (88×, within AC-06's limits) | 7.1 MB | 587 MB | details, first (before decision 7) | 4.97–5.20 s | 102 MiB |
| | | | details, again | 0.015 s | 102 MiB |
| | | | first page | 3.42 s | 694 MiB |
| | | | page at row 500,000 | 3.81 s | 694 MiB |
| Sheet bomb, identical rows of 3 numbers | 7.4 MB | 2.54 GB | connect: refused with AC-06's 2 GB message | 0.06–0.07 s | 131 MiB |

What this showed before decision 7, against DRIVN-60's starting targets (the CSV's: metadata within 5 s, the first
page within 2 s):
- **A sheet's first opening was within 5 s** on these sheets. The walk costs about 5–6 µs a cell, so 3.2–3.8 s for
  600,000 cells. [inferred] A sheet of 15 or more columns would take over 5 s the first time; DRIVN-60's target sheet
  has 5.
- **Later openings and first pages take a tenth of a second,** as the columns are kept and only the header is read
  (ADR 0012).
- **A deep page costs DuckDB's reading up to it:** 0.8 s at row 200,000 and 3.2–3.5 s at row 1,000,000. DRIVN-8 lets
  later pages be slower.
- **A table of large distinct shared strings is over the 2 s first-page target:** DuckDB parses the whole table before
  its first row, 3.4 s for 555 MB, holding the strings (694 MiB, under `PROFILE_MEMORY_LIMIT`). It's an adversarial
  workbook, which DrivnX can't make faster while `read_xlsx` reads the values (ADR 0012).
- **The walk's memory is flat at 102 MiB of the process,** whatever the sheet.
- **The change this measuring found:** the header-only walk still read the whole shared-strings table for TRUE and
  FALSE, which it no longer needs: 4.27 s for every later opening of the strings workbook, and 8.17 s for its first
  page. It now stops at the header's last string (`excel._shared_strings`, `find_booleans`), which gave the 0.015 s
  and 3.42 s above.
- **Not measured:** the full walk a full profile's count needs (DRIVN-68), and macOS and Windows.

## Keeping a sheet's columns when it's chosen: ADR 0012 decision 7 [code and tests; measured 2026-12-01]

DRIVN-67's verification found that the sheet GETs saved a sheet's columns the first time they read it, which broke
DRIVN-8/AC-13 (no GET or HEAD under `/api` changes workspace data). ADR 0012's decision 7 moved the save to the
requests that already write (commit `1492712`):
- **Connecting** (`sources_api._connect_xlsx`) walks the first chosen sheet's first 100,000 rows (`_chosen_columns`,
  `excel.sheet_layout`, `TYPED_ROWS`) before the write, and `sources.add_xlsx_source` saves the source and those
  columns in one transaction.
- **Choosing sheets** (`PUT /api/sources/{id}/sheets`, `choose_sheets`) saves the choice, then walks each chosen sheet
  with no kept columns, outside the write lock, and keeps them with `sources.save_sheet_columns`
  (`keep_chosen_columns`, which a workbook's profile run also calls before it starts, since DRIVN-68). Columns saved first
  stay. A sheet whose settings were saved meanwhile has a new id, so the `NoSuchSheet` is suppressed and its corrected
  columns stay.
- **Correcting a range or header** (`PUT …/sheets/{id}/settings`) saves the columns it gives, as before.
- **`GET …/sheets/{id}` and `GET …/sheets/{id}/rows` only read** (`_layout`). With kept columns, only the header is
  read (`typed_rows=0`). With none kept, because the walk failed at choose or the sheet was chosen before decision 7,
  the sheet is walked on every read and nothing is saved.
- **A failed walk refuses nothing:** the connection or choice is saved, the sheet has no columns, and its details give
  the error with 409, as before.
- **Tests:**
  - `test_xlsx_sheets_api.py`: `test_a_sheets_columns_are_kept_when_its_workbook_is_connected_and_used_after`,
    `test_choosing_a_sheet_keeps_its_columns_and_keeps_a_chosen_sheets_own`,
    `test_a_sheet_corrected_while_it_is_chosen_keeps_its_corrected_columns`, the two `…cant_be_walked…` tests and
    `test_a_sheet_with_no_kept_columns_is_read_and_nothing_is_saved`.
  - `test_session.py::test_get_and_head_routes_change_no_workspace_data`, which now reads both sheet routes.
  - Run against `6db4f00`'s `sources_api.py` and `sources.py`, 5 of these tests failed. The two failed-walk tests
    passed there by construction, because nothing walked at connect or choose then.

Measured on `1492712` on the same machine and disk, at load 1.6–2.0, with the virtual machine at about 16% of a core.
Connect, details and pages come from `tests/measure_large_xlsx.py`; its first run on that commit is shown, plus the
connects in the choose runs. Choose was measured by a one-off script on the same workbooks, not kept: it connected,
deleted the sheet's kept columns, and chose the sheet again in a fresh process, so the walk ran. Each workbook has one
sheet, so this is choosing one sheet. Signing in and listing sources alone peaks at 108 MiB.

| Workbook | Step | Time | Peak RSS |
|---|---|---|---|
| 250,000 rows × 6 columns | connect (walk of 100,000 rows, columns saved) | 3.31–3.43 s | 153–157 MiB |
| | choose, with no kept columns (walk, columns saved) | 3.36–3.38 s | 108–109 MiB |
| | details (header only) | 0.019 s | 109 MiB |
| | first page | 0.10 s | 166 MiB |
| | page at row 200,000 | 0.74 s | 170 MiB |
| 1,048,575 rows × 5 columns | connect | 2.71–3.22 s | 157–161 MiB |
| | choose, with no kept columns | 3.00–3.35 s | 108–109 MiB |
| | details | 0.016 s | 109 MiB |
| | first page | 0.08 s | 160 MiB |
| | page at row 1,000,000 | 3.17 s | 170 MiB |
| 555 MB of unique shared strings | connect | 4.80–5.87 s | 155–159 MiB |
| | choose, with no kept columns | 5.16–5.73 s | 109 MiB |
| | details | 0.018 s | 109 MiB |
| | first page | 3.25 s | 724 MiB |
| | page at row 500,000 | 3.59 s | 729 MiB |
| Sheet bomb | connect: refused with AC-06's 2 GB message, before any walk | 0.066 s | 155 MiB |

What this shows:
- **The walk's wait moved and didn't grow:** connecting now takes what a sheet's first details took (2.7–3.4 s on the
  typed sheets), and details take 0.02 s every time. The user waits about as long between connecting and seeing a
  sheet's columns.
- **Connecting a workbook with a large shared-strings table passes 5 s,** DRIVN-60's CSV metadata target: 4.8–5.9 s
  for 555 MB. DRIVN-60 has no criterion for connecting a workbook, so no criterion fails. ADR 0012 records the figures.
  [inferred] A sheet of 15 or more columns would pass 5 s too.
- **Choosing a sheet costs one walk,** as connecting does. [inferred, not measured] Choosing several large sheets at
  once walks each in turn, so the request takes their sum.
- **Not measured:** choosing several sheets at once, the full walk a full profile needs (DRIVN-68), and macOS and
  Windows.

## Parquet through `read_parquet` [measured unless marked]

- **Metadata without scanning:** `parquet_file_metadata` (exact `num_rows`, `num_row_groups`, `created_by`,
  `encryption_algorithm`), `parquet_schema` (physical, converted and logical types, repetition, nesting) and
  `parquet_metadata` (per row group and column: `stats_min`, `stats_max`, `stats_null_count`, `stats_distinct_count`,
  sizes, compression). On a 1.86 GB, 40-million-row, 326-row-group file: metadata 0.005 s, `DESCRIBE` 0.009 s,
  `count(*)` 0.005 s.
- **Statistics hold real values:** `stats_min`/`stats_max` are values from the data (`name0`, `name99999`). Under ADR 0004
  they can't be saved.
- **Native types are kept:** BIGINT, UTINYINT, UBIGINT, DECIMAL(38,2), DATE, TIME, TIME WITH TIME ZONE, TIMESTAMP WITH TIME
  ZONE, TIMESTAMP_NS, INTERVAL, UUID, BLOB, BOOLEAN, FLOAT, lists, nested lists, structs, maps, JSON. An ENUM written by
  DuckDB reads back as VARCHAR, HUGEINT as DOUBLE. Every one casts to VARCHAR (`[[1, 2], [3]]`, `{'a': {'b': [1]}}`).
  Since DRIVN-61, `normalised_type` in `csv_files.py` maps TIMESTAMP_NS to `timestamp`, TIME WITH TIME ZONE to `time`
  and UINTEGER, USMALLINT and UTINYINT to `integer`. Any list (a type containing `[`), struct, map, UUID and BLOB is
  `string`.
- **Reads (warm page cache, same file):** first 100,000 rows into a temp table 0.058 s; a 50-row page at offset 10 million
  0.033 s; `USING SAMPLE reservoir(100000 rows) REPEATABLE (42)` 4.2 s; `0.25% (system, 42)` 3.2 s (90,112 rows);
  `0.25% (bernoulli, 42)` 3.5 s; `count(DISTINCT)` on a 32-character text column 6.5 s. A random sample still reads the
  whole file, as for CSV.
- **Seeded row-group slices are cheap:** filtering `file_row_number` to row ranges in seeded random row groups, using row
  group sizes from `parquet_metadata`, read one 122,880-row group in 0.038 s and eight 12,500-row slices in 0.085 s.
- **Errors:** a truncated file or a non-Parquet file fails with `No magic bytes found at end of file '<path>'`.
  `s3://` and `https://` paths fail because `httpfs` isn't loaded. Invalid UTF-8 fails by default (`utf8_validation =
  'strict'`) [docs].
- **Paths:** globs are expanded (`we[ir]d*.parquet` matched by pattern), several files with different columns fail
  without `union_by_name`, and a directory is read recursively [docs]. `literal_path` and the existing directory check apply.
- **Encryption:** encrypted files need `encryption_config` [docs]; `encryption_algorithm` shows one is encrypted.

## What DrivnX does with this since DRIVN-61 [code and tests]

Connecting a Parquet file (`sources_api.connect_source`) relies on the facts above as follows:

- **Detection is by content, not by suffix.** The file has to start and end with `PAR1`, or with `PARE` (encrypted
  footer), and be at least 12 bytes long (`parquet_files.is_parquet`). Otherwise it's read as a CSV, so a CSV whose
  text happens to start with `PAR1` stays a CSV.
- **What's read:** `parquet_file_metadata` (`num_rows`, `num_row_groups`, `created_by`) and `DESCRIBE read_parquet`
  (`parquet_files.read_metadata`). `parquet_metadata` and its `stats_*` columns are never queried, so no statistic
  reaches a response, a log or `workspace.db`. Tests plant values in the statistics and check that they appear nowhere.
- **Refusals before DuckDB sees the path:**
  - A remote URL (`s3://`, `https://`, `file://`) is refused with "DrivnX reads files on this computer only". `REMOTE`
    needs a scheme of two or more letters, so `C://` stays a path.
  - A folder is refused, so the recursive read of a directory never happens.
  - An encrypted file is refused by its `PARE` magic.
  - A DuckDB error while reading the metadata becomes "This file isn't a Parquet file", without the path in it.
- **Storage:** migration `0010_xlsx_parquet_sources` adds the `parquet` kind and the `row_count`, `row_group_count` and
  `created_by` columns to `source`.
- **Preview (DRIVN-62):** `parquet_files.read_page` reads a page with `LIMIT ? OFFSET ?` over `read_parquet`, columns
  renamed by position so no name from the file enters the SQL, each value cast to text and cut at 1,001 characters in
  DuckDB. A `TIMESTAMP WITH TIME ZONE` is written in UTC (`SET TimeZone = 'UTC'`), not this computer's zone, and a
  `BLOB` as `\x` and lowercase hex, as the database preview writes `bytea`; both decided with the user on
  2026-11-26. A path with `[`, `*` or `?` is read literally (tested beside a file the pattern would match).
- **Profile (DRIVN-63, ADR 0010):** a fast profile reads 8 slices of 12,500 rows, one in each eighth of the file, each
  starting at a row chosen with the run's seed, through a filter on DuckDB's virtual `file_row_number` (no option
  needed in 2.0.0, and with the file's columns renamed it can't be confused with a column of that name). A file of at
  most 100,000 rows is read whole. A full profile reads every row, with masked patterns from the slices. The row count
  is `parquet_file_metadata`'s `num_rows`, saved as `row_count` with the scope `metadata`. On a 1.02 GB, 24.7 M-row
  file through the UI: fast 1.35 s, full 15.7 to 32.2 s, a cancel 3 s in stopped in 1.4 s.
  A run whose file's columns (names, order or DuckDB types) differ from those saved when it was connected ends
  `failed` with "The file's columns no longer match the saved ones." before anything is measured; a file gone or no
  longer Parquet is refused at the start, as a CSV's is (AC-31, confirmed with the user on 2026-11-26).
  A value DuckDB can't read partway (the footer still reads) ends the run with "DrivnX couldn't read this file.".
- **Values on request (DRIVN-64):** read again now through the same `load_rows`, from the run's own slices kept in its
  scope, or every row after a full profile or of a file read whole, then `values_for` with an empty text as a value.
  Never saved. The route checks as a CSV's does (a column it doesn't have, possibly sensitive, a file gone), and the
  file's columns and types against the saved ones, else "The file's columns no longer match the saved ones."; any
  DuckDB error is "DrivnX couldn't read this file.", as its text can quote a value. The values and the findings of a
  sample say "about 100,000 rows, sampled by row group", not "the first 100,000 rows".
- **One file at a time:** every `read_parquet` passes `hive_partitioning = false` (`ONE_FILE`). Otherwise a folder named
  like `id=x` in the path adds a column, or replaces the file's own `id` with `x`, in both the metadata and the preview
  (found in DRIVN-62's review; partitioned datasets are out of scope).
- **A page's errors:** a footer that no longer reads is "isn't a Parquet file"; a value that can't be read on the way to
  the page (for example invalid UTF-8) is the CSV preview's "A row in this file can't be read, so this page can't be
  shown."; running out of memory is "DrivnX ran out of memory showing this page." (wording agreed 2026-11-26).
- **Not verified:**
  - a file written by parquet-cpp-arrow, as pyarrow isn't installed and tests write their files with DuckDB;
  - plaintext-footer encryption, which starts with `PAR1`, so the `PARE` check doesn't catch it;
  - `C://` on Windows.

## Open

- **For DRIVN-60, before DRIVN-67 reads a sheet** (found 2026-11-28). The user decided all four on 2026-11-30, and ADR
  0012 records the decisions; DRIVN-67 builds them:
  - How DrivnX learns a cell's kind, and which cells count as not fitting: DrivnX's own walk counts each column's
    cells by kind, and every cell of another kind than the column's type doesn't fit.
  - String cells `TRUE`/`FALSE` count as booleans, as in a CSV.
  - The header: DrivnX names columns from the header row itself, so an empty header cell becomes `column<n>`, as in a
    CSV. The header and the range are DrivnX's, not DuckDB's.
  - Rows whose every cell is empty are left out, inside a corrected range too.
- A real `.xls` and a real password-protected `.xlsx`. DuckDB was only given a made-up OLE header, and DRIVN-66's
  tests use compound files written by hand.
- XLSX on macOS and Windows (CI runs the load; the behaviours above were run on Linux only).
- **For DRIVN-60 AC-06, from the measurements** (the spec is unchanged): neither of its limits catches the 555 MB
  unique-strings bomb (88×, under 2 GB), which took 654 MiB from a 6.3 MB file. DRIVN-66 checks both limits as
  AC-06 says, but reads no shared strings, so this is DRIVN-67's when it calls `read_xlsx`. The user decided on
  2026-11-30 (ADR 0012) that every connection reading a workbook gets `PROFILE_MEMORY_LIMIT`, 4 GB. Running out gives
  the existing messages: "DrivnX ran out of memory showing this page." for a page, and the profile's own for a run.
  No spec revision. A sheet under both limits can still take about 18 s a GB to read in full.
- XLSX speed on a cold disk, on macOS and Windows, and with several threads (measured on one, on a RAM disk).
- Whether a Parquet read with `utf8_validation = 'strict'` quotes the bad value in its message.
- Parquet timings on a cold disk (measured here with the file just written).
