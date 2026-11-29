---
id: DRIVN-65
title: "Bundled excel extension and XLSX checks"
feature: DRIVN-60
feature_revision: 1
stories: [US-07]
criteria: [AC-23]
blocked_by: []
state: done
external_key: DRIVN-65
status: CONFIRMED
---

# Bundled excel extension and XLSX checks

Plane: [DRIVN-65](https://app.plane.so/drivnx/browse/DRIVN-65/)

## Outcome
The wheel carries DuckDB's signed `excel` extension for Linux x86-64, macOS arm64 and Windows x86-64, loaded from the package with signature checks on and never downloaded, as `postgres_scanner` is. On any other platform, connecting a workbook says XLSX isn't available there, and CSV, Parquet and PostgreSQL still work. The XLSX behaviours the spec relies on are checked against the loaded extension, and the decompression limit and a large shared-strings table's memory are measured.

## Acceptance checklist
- [x] AC-23 (US-07): Given the wheel, then it holds DuckDB's signed `excel` extension for Linux x86-64, macOS arm64 and Windows x86-64, loaded from the package with signature checks on and never downloaded, and the wheel's size with it is recorded. On another platform, connecting a workbook is refused with "XLSX isn't available on this platform (linux_arm64)." and CSV, Parquet and PostgreSQL still work.

## Expected evidence
The build hook's pinned checksums re-downloaded and checked; the extension loaded and its signature checked on each OS CI runs; a test that nothing is downloaded; the refusal on an unsupported platform with CSV, Parquet and PostgreSQL still working; the wheel's size before and after recorded. Each XLSX behaviour in the research note checked by a run and the note updated; the unpack limit and memory measured and recorded.

## Notes
A behaviour that differs from the research note goes back to DRIVN-60 as a new revision before DRIVN-66 builds on it. The ADR on the bundled extension is written here; AC-25 checks it in DRIVN-72.

## Blocked by
None, it can start now.

## Verification (2026-11-28, on `feat/drivn-65-bundled-excel-extension` from `e938d12`, uncommitted, after the review and re-review; macOS and Windows from PR #54's CI on `63e286a`, 2026-11-29)
| Criterion | Evidence | Result |
|---|---|---|
| AC-23: the wheel holds the signed `excel` extension for Linux x86-64, macOS arm64 and Windows x86-64 | `test_wheel.py::test_the_wheel_carries_each_extension_for_each_tested_platform[excel_extension-excel.duckdb_extension]` builds the wheel and finds `excel.duckdb_extension` under each of the three platforms. It fails with the artifacts line taken out of `pyproject.toml`, and then only the excel case fails | PASS |
| AC-23: the pinned checksums, re-downloaded and checked | All six `.gz` files (`excel` and `postgres_scanner`, three platforms each) were downloaded again from `extensions.duckdb.org` on 2026-11-28 and match the sha256 pinned in `hatch_extensions.py`. `test_extension_build.py`: a matching download is unpacked, a mismatch stops the build and writes nothing, and a locked DuckDB other than 2.0.0 stops it. Each is parametrized over `postgres_scanner` and `excel`, and the last two match the extension's name, which the build's message gives (after the review; they fail with the name taken out of both messages) | PASS |
| AC-23: loaded from the package with signature checks on, never downloaded | `test_excel_extension.py::test_the_extension_loads_from_the_package_with_no_way_to_download`: the extension folder is empty and the repository is a closed port. Loading by name fails, and `load_excel` adds `read_xlsx` (failed first with `(0,)`). `test_a_changed_extension_is_refused_by_drivnxs_duckdb`: a copy with one byte changed is refused with a signature error. `test_the_installed_wheel_reads_a_workbook_with_no_way_to_download`: the wheel installed in its own venv reads A1 = 42 (fails with ExcelUnavailable when the artifacts line is removed). All of this ran on `linux_amd64` | PASS (Linux) |
| AC-23: the same load on macOS and Windows | PR #54's CI, run 46208712026 on `63e286a`, green. `macos-latest`: `test_excel_extension.py` passed 9 of 9, `test_extension_build.py` 9, `test_wheel.py` 13; the suite 2734 passed, 16 skipped. `windows-latest`: `test_excel_extension.py` passed 8 and skipped 1 (`.......s.`), `test_extension_build.py` 9, `test_wheel.py` 13; the suite 2666 passed, 84 skipped. The skip is the 8th test collected, the unreadable-folder test, the file's only one with a skip marker (`posix_only`, `os.name == "nt"`). So the load with no way to download, the signature refusal, the damaged-extension refusal and the installed wheel's read passed on both | PASS |
| AC-23: the wheel's size with it is recorded | 72,893,151 bytes, against 50,310,366 for `main` at `e938d12`. Installed, 231,809,758 bytes against 157,943,853. Both are in ADR 0011 and the research note | PASS |
| AC-23: on another platform, connecting a workbook is refused with "XLSX isn't available on this platform (linux_arm64)." | `test_a_workbook_on_a_platform_with_no_bundled_extension_is_refused_and_nothing_is_saved`: with no extension bundled for the machine's platform, the answer is 422 with "XLSX isn't available on this platform (linux_amd64).", and `GET /api/sources` is `[]`. It failed first with the CSV message. Run for `sales.xlsx` and for `orders.csv` with workbook content (after the review; a suffix check fails the second). `test_the_bundled_extension_is_found_for_this_machine_and_not_for_others`: nothing is found for `linux_arm64`. A real `linux_arm64` machine wasn't run | PASS (simulated) |
| AC-23: a damaged bundled extension | `test_a_workbook_with_a_damaged_bundled_extension_is_refused_and_nothing_is_saved` (after the review): one byte changed gives 422 "DrivnX's XLSX reader is damaged, so this workbook can't be read. Reinstall DrivnX, then connect it again.", and nothing is saved. It failed first with DuckDB's `IOException`, unhandled (a 500), whose text names the file's path. `test_a_workbook_with_an_unreadable_bundled_extension_folder_is_refused_and_nothing_is_saved` (the re-review): a folder DrivnX can't search gives the same message (failed first with an unhandled `PermissionError`; POSIX only, not as root) | PASS |
| AC-23: CSV, Parquet and PostgreSQL still work there | `test_csv_parquet_and_postgresql_still_work_on_a_platform_with_no_bundled_extension`, on the same empty folder: a CSV connects (201), a Parquet file connects with 3 rows (201), and a PostgreSQL test connection succeeds (200). It passed at once. It fails when `duckdb_connection` is made to load `excel` | PASS |
| Expected evidence: each XLSX behaviour in the research note checked by a run | `.ai/knowledge/dependencies/duckdb-xlsx-parquet.md`, "XLSX through `read_xlsx`", run on 2026-11-28 with hand-written workbooks. Behaviours that differ from the note, and new ones, are listed for DRIVN-60 under Open | PASS |
| Expected evidence: the unpack limit and memory measured | The research note, "XLSX speed, memory and the decompression limit", and ADR 0011, "Measured": a 250,000-row sheet, 1 million unique shared strings, and sheet and shared-strings bombs up to 2.51 GB and 466×. DuckDB stops none of them by size or ratio. `memory_limit` bounds them | PASS |

Checks run, all on one tree: the uncommitted change after both reviews' fixes. Its fingerprint (the diff and the new files) was the same before the first run and after the last. Only this file changed after the runs:
- `uv run --frozen pytest tests/integration tests/golden` with `DRIVNX_REQUIRE_POSTGRES=1`: 2742 passed, 8 skipped, exit 0, in 10 min 32 s. The skips are the two Windows credential-store tests and six files that can't be connected, by design. The PostgreSQL fixture was the local PostgreSQL 18.6 (`PGBIN`); CI pins 18.7. `PATH` had a `docker` that fails, as in DRIVN-73. A QEMU virtual machine (not DrivnX's) was using about two cores throughout, so the timings are slower than earlier runs.
- `uv run --frozen pytest tests/e2e` (same `PATH`): 100 passed, exit 0, in 4 min 32 s.
- `pnpm --dir apps/web test`: 273 passed. `pnpm --dir apps/web exec tsc --noEmit`: exit 0. No web code changed.
- The ci.yml scans: detect-secrets 1.5.0 over the tracked and the new untracked files, exit 0. pip-audit 2.10.1 and `pnpm audit`: no known vulnerabilities.
- `python3 .ai/hooks/run.py pre-commit`: exit 0. `ai-skills knowledge check`: no warning for the research note. `index/graph.yaml` and three facts predate the change, and the ADR index doesn't list 0011 yet. These are refreshed in their own PR, as after DRIVN-73.
- Seen failing before their fix, earlier the same day: the refusal (the CSV message), the load (`(0,)`), the damaged extension (an unhandled `IOException`) and the unreadable folder (an unhandled `PermissionError`). Mutations, each restored afterwards: no artifacts line fails the excel wheel case and the installed read; a suffix check fails the `orders.csv` case; dropping the extension's name from the build's messages fails 4 build tests; `duckdb_connection` loading `excel` fails the CSV, Parquet and PostgreSQL test.
- No Python linter or type checker is set up in the project, so none was run.
- 2026-11-29, PR #54's CI on `63e286a` (the tree above plus a comment in `excel.py`): scans, `ubuntu-latest`, `macos-latest` and `windows-latest` green. macOS: e2e 100 passed, web 273 passed. Windows: e2e 95 passed, 5 skipped, web 273 passed. The log doesn't name skipped tests; the Windows skip was placed by collection order (`pytest --co`).

Not verified / known limits:
- The unreadable-folder refusal on Windows: its test is POSIX only. The catch is the same `OSError` on every OS.
- A real `linux_arm64` machine. The refusal was simulated with an empty extension folder.
- Connecting a workbook on a supported platform still goes to the CSV reader. Reading workbooks is DRIVN-66.
- For DRIVN-60 revision 2, before DRIVN-66: the research note's Open list. It covers AC-04's cell counting, text TRUE/FALSE, a header with an empty cell, empty rows in a corrected range, and a `memory_limit` for workbook reads, since a 6.3 MB workbook inside both of AC-06's limits took 654 MiB.
