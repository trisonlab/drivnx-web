# 0011 — DuckDB's `excel` extension ships in the wheel, as its PostgreSQL extension does

- **Status:** Accepted 2026-11-28
- **Date:** 2026-11-28
- **Source:** Spec `DRIVN-60` revision 1, approved by the user in chat on 2026-11-22 ("XLSX is read by DuckDB's `excel`
  extension, bundled in the wheel as ADR 0006 bundles `postgres_scanner`"); ticket DRIVN-65; ADR 0006; the research note
  `.ai/knowledge/dependencies/duckdb-xlsx-parquet.md`, whose runs and measurements this ADR quotes

## Context

DrivnX reads every source through DuckDB (Section 5 of the direction doc). XLSX is read by `read_xlsx`, which DuckDB's
`excel` extension provides. The `duckdb` 2.0.0 wheel doesn't include it (`NOT_INSTALLED`), and DrivnX turns off
DuckDB's downloads: "Nothing may leave the machine or arrive from outside it" (`packages/connectors/csv_files.py`).
`postgres_scanner` has the same problem: it is a native binary for each platform that loads only into the DuckDB
version it was built for. ADR 0006 solved that by bundling it in the wheel. Parquet is built into DuckDB and needs
none of this.

A workbook is a ZIP of XML files. The extension streams a sheet, but it parses the shared-strings table whole before it
returns the first row. A small file can therefore take a lot of memory, so the spec's AC-06 refuses a workbook that
would unpack to more than 2 GB, or to more than 200 times its compressed size.

## Decision

**1. The wheel carries the extension for the platforms that are tested:** `linux_amd64`, `osx_arm64` and
`windows_amd64`. It is unpacked into `packages/connectors/excel_extension/<platform>/excel.duckdb_extension`. Git
ignores that folder, and `pyproject.toml` names it as a wheel artifact. As in ADR 0006, the wheel build fetches all
three, and an editable install (`uv sync`) fetches only this machine's, if it's missing.

**2. One build module handles both extensions.** ADR 0006's `hatch_postgres.py` is now `hatch_extensions.py`. It
describes each extension in a manifest: its name, its folder, its DuckDB version, and the sha256 of each platform's
`.gz`. `EXTENSIONS` lists `POSTGRES_EXTENSION` and `EXCEL_EXTENSION`, and `hatch_build.py` loops over that list.
`EXCEL_EXTENSION` pins DuckDB 2.0.0, extension version `81bb84b115`, and these hashes:
- `linux_amd64`: `40a17055…44b3821`
- `osx_arm64`: `a9e38c4b…936c4fd1`
- `windows_amd64`: `e524d6f6…b61ec`

The full hashes are in the file. Everything else carries over from ADR 0006:
- a download whose hash doesn't match stops the build before anything is written;
- a `uv.lock` with another DuckDB stops it, and the message names the manifest whose hashes need pinning;
- the module uses only the standard library, it is loaded by path, and it isn't shipped.

**3. DrivnX loads the extension by path, never by name.** `load_excel` (`packages/connectors/excel.py`) asks DuckDB for
its platform with `PRAGMA platform`. It then runs `LOAD '<path>'` on that platform's bundled file. DuckDB's signature
check stays on, because `allow_unsigned_extensions` is never set.

**4. A platform with nothing bundled is told so, and only workbooks are affected.** `load_excel` raises
`ExcelUnavailable`, and connecting a workbook is refused with "XLSX isn't available on this platform (<platform>)."
Nothing is saved. A file is recognised as a workbook by its ZIP magic `PK\x03\x04`, not by its name (AC-29), and only
after the Parquet check. CSV, Parquet and PostgreSQL never load the `excel` extension, so they keep working there. A bundled file DuckDB
refuses, such as one changed on disk since it was installed, or a bundled folder DrivnX can't search, is refused as "DrivnX's XLSX reader is damaged, so this
workbook can't be read. Reinstall DrivnX, then connect it again.", without DuckDB's text, which names the file's path.

**5. This ADR doesn't decide what limits a workbook read.** AC-06's 2 GB and 200× rule belongs to DRIVN-66, which reads
workbooks. The measurements below show that DuckDB's `memory_limit` bounds what the 2 GB / 200× rule can't. Whether a
workbook read gets such a limit, and which message it gives, goes to `DRIVN-60` as a new revision.

## Alternatives considered

- **DuckDB's `spatial` extension (`st_read` through GDAL):** the older route to XLSX. Its `linux_amd64` build is 36.3 MB
  packed and 108.2 MB unpacked, against `excel`'s 4.6 MB and 15.6 MB. It also brings GDAL's own readers.
- **A Python reader such as openpyxl:** a normal dependency with no native binaries, but it would be a second reading
  path beside DuckDB's. The spec rejected it when it was approved, as ADR 0006 rejected psycopg.
- **Downloading on first use:** this breaks the no-download rule, as in ADR 0006.
- **A wheel per platform:** rejected by the user in ADR 0006. The reasons still hold, and the extension's three
  binaries total 22.6 MB compressed.
- **A second build module beside `hatch_postgres.py`:** this would copy the fetch, hash and lockfile check.
  Generalising the one module keeps a single place for DuckDB upgrades to change.

## Measured

2026-11-28, DuckDB 2.0.0, `excel` `81bb84b115`, on `linux_amd64` (8 cores, load average about 1). The sizes are from
DuckDB's repository, where the hashes were the same on 2026-11-14 and 2026-11-28:

| | `.gz` downloaded | Unpacked |
|---|---|---|
| `linux_amd64` | 4,613,020 bytes | 15,631,366 bytes |
| `osx_arm64` | 3,233,720 bytes | 11,537,214 bytes |
| `windows_amd64` | 14,797,292 bytes | 46,694,934 bytes |

- **The wheel** grows from 50,310,366 bytes (50.3 MB, `main` at `e938d12`) to 72,893,151 bytes (72.9 MB), an increase of
  22.6 MB. Installed, its files grow from 157,943,853 bytes to 231,809,758 bytes, an increase of 73.9 MB. Both were built
  the same day, and the estimate in the spec held.
- **Loading** was tested on a connection whose extension folder is empty and whose repository is a closed port
  (`tests/integration/test_excel_extension.py`). The file loads by path and adds `read_xlsx`. A copy with one byte
  changed is refused with a signature error. The installed wheel reads a hand-written workbook. Only `linux_amd64` was
  run here; CI runs the load on macOS and Windows.
- **Memory for a workbook read.** Each read ran in a fresh process with one thread. Loading the extension alone peaks at
  92 MiB.

  | Workbook | Compressed → unpacked | Read | Time | Peak memory |
  |---|---|---|---|---|
  | 250,000-row sheet | 9.1 MB → 56 MB (6×) | all rows | 0.92–0.99 s | 97–107 MiB |
  | 1,000,000 unique shared strings | 29 MB → 142 MB (5×) | all rows | 2.48–2.50 s | 217–299 MiB |
  | Sheet bomb | 6.9 MB → 2.36 GB (344×) | all rows | 42 s | 97–102 MiB |
  | Shared strings, identical | 5.1 MB → 2.36 GB (466×) | first row | 12.5 s | 168 MiB |
  | Shared strings, unique | 6.3 MB → 555 MB (88×) | first row | 2.8 s | 654 MiB |
  | Shared strings, unique | 28 MB → 2.51 GB (88×) | first row | 13.7 s | 2,509 MiB |

  - A sheet streams in about 100 MiB, whatever its size.
  - The shared-strings table holds its distinct strings in memory, about 1.1 times their text.
  - The extension doesn't stop a workbook by its unpacked size or its ratio.
  - DuckDB's `memory_limit` does stop it, with DuckDB's own out-of-memory error. At `64MB`, the 555 MB workbook stopped
    after 0.25 s. At `1GB`, the 2.51 GB workbook stopped after 5.67 s, at 1,144 MiB.
  - A workbook whose ZIP headers declare a smaller size than the part holds is read only up to the declared size, and
    then the read fails. This was tried on a sheet, not on shared strings. So AC-06's check can trust the ZIP directory.

## Consequences

- The wheel is 22.6 MB larger, and every wheel build downloads about 73 MB from `extensions.duckdb.org`, with both
  extensions.
- Upgrading DuckDB means pinning six hashes in `hatch_extensions.py`: three for each extension. The build names the
  manifest that's missing them.
- On any other platform, such as Linux on ARM or an Intel Mac, XLSX isn't available and the user is told so. PostgreSQL
  isn't available there either (ADR 0006). CSV and Parquet still work.
- The extension's memory is DuckDB's. Connecting a workbook uses `duckdb_connection`, which sets no `memory_limit`, so
  DuckDB's default of 80% of RAM applies. Profile runs set `PROFILE_MEMORY_LIMIT`, 4 GB (ADR 0004), so the 2.51 GB
  workbook above would still fit. A workbook can stay inside both of AC-06's limits and still take 654 MiB from a
  6.3 MB file. Until `DRIVN-60` decides, that memory is bounded only by these defaults.
- Reading a whole sheet takes about 18 s per GB unpacked, and rows past Excel's 1,048,576 are read too. The spec's
  fast profile reads the first 100,000 rows, which took 0.36–0.47 s for the 250,000-row sheet.
- The following were not measured: macOS and Windows, a cold disk, more than one thread, cancelling a read, and shared
  strings whose declared size is a lie.
