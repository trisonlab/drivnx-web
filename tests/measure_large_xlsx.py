"""Measures reading a sheet (DRIVN-67) and profiling it (DRIVN-68) on large workbooks, through the real API on a
real workspace.

`uv run --frozen python tests/measure_large_xlsx.py <empty directory>`. The directory needs about 3 GB free while
it runs, and should be on the disk being measured. Everything is removed afterwards, also after a failure. Not a
test: pytest doesn't collect this, as the figures depend on the machine.

Each step runs in a fresh process, so its peak memory is its own: connecting (with the walk of the chosen sheet's
first 100,000 rows, then saving its columns, ADR 0012 decision 7), a sheet's details twice (read only as far as its
header), its first page and a page deep in it, then a fast profile, a full profile, and a full profile cancelled 3 s
after it starts (DRIVN-60 AC-13, ADR 0013). The workbook is dropped from the page cache before each step, so the step
reads the disk. Times are from sending the request to its answer, or to the run's end; memory is the process's peak
RSS, the app's own included, so a baseline step that only signs in is measured too.
"""

import json
import os
import random
import shutil
import subprocess
import sys
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path

from measure_large_csv import drop_from_cache
from xlsx_writer import MAIN, workbook

PORT = 8123
ORIGIN = f"http://127.0.0.1:{PORT}"
SHEET = "xl/worksheets/sheet1.xml"
STRINGS = "xl/sharedStrings.xml"
# A row is written to the sheet's part this many at a time.
BATCH = 10_000


def _streamed(path: Path, dimension: str, rows: Iterator[str], strings: Iterator[str] | None, count: int) -> None:
    """The workbook `xlsx_writer.workbook` writes, with its sheet's rows and its shared strings streamed into the
    archive instead of held in memory."""
    small = workbook(path.with_suffix(".small"), [("Data", "worksheet", None)], formats=[14], strings=[])
    with zipfile.ZipFile(small) as source, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry in source.infolist():
            if entry.filename not in (SHEET, STRINGS):
                archive.writestr(entry, source.read(entry))
        with archive.open(SHEET, "w", force_zip64=True) as part:
            part.write(f'<worksheet xmlns="{MAIN}"><dimension ref="{dimension}"/><sheetData>'.encode())
            batch: list[str] = []
            for row in rows:
                batch.append(row)
                if len(batch) == BATCH:
                    part.write("".join(batch).encode())
                    batch.clear()
            part.write(("".join(batch) + "</sheetData></worksheet>").encode())
        with archive.open(STRINGS, "w", force_zip64=True) as part:
            part.write(f'<sst xmlns="{MAIN}" count="{count}" uniqueCount="{count}">'.encode())
            for text in strings or ():
                part.write(f"<si><t>{text}</t></si>".encode())
            part.write(b"</sst>")
    small.unlink()


def _header(names: str) -> str:
    return '<row r="1">' + "".join(
        f'<c r="{column}1" t="inlineStr"><is><t>{name}</t></is></c>' for column, name in zip("ABCDEF", names.split())
    ) + "</row>"


def typed_sheet(path: Path, data_rows: int, columns: int) -> Path:
    """The research note's sheet: an id, a name of 5,000, a date, an amount, a boolean and, with 6 columns, a note
    of 50, from a fixed seed. Names and notes are shared strings."""
    pick = random.Random(42)
    notes = 50 if columns == 6 else 0

    def rows() -> Iterator[str]:
        yield _header("id name ordered amount paid note" if columns == 6 else "id name ordered amount paid")
        for n in range(2, data_rows + 2):
            note = f'<c r="F{n}" t="s"><v>{5_000 + pick.randrange(notes)}</v></c>' if notes else ""
            yield (
                f'<row r="{n}"><c r="A{n}"><v>{n - 1}</v></c><c r="B{n}" t="s"><v>{pick.randrange(5_000)}</v></c>'
                f'<c r="C{n}" s="1"><v>{45_000 + pick.randrange(1_000)}</v></c>'
                f'<c r="D{n}"><v>{pick.randrange(100_000) / 100}</v></c>'
                f'<c r="E{n}" t="b"><v>{pick.randrange(2)}</v></c>{note}</row>'
            )

    strings = [f"Name {n}" for n in range(5_000)] + [f"Note {n}" for n in range(notes)]
    last = "F" if columns == 6 else "E"
    _streamed(path, f"A1:{last}{data_rows + 1}", rows(), iter(strings), len(strings))
    return path


def unique_strings(path: Path) -> Path:
    """The research note's 555 MB bomb: 546,260 distinct 1,000-character strings, 990 `x` and a counter, each used
    once. 88 times its size, so it passes AC-06's limits."""
    count = 546_260

    def rows() -> Iterator[str]:
        yield _header("s")
        for n in range(count):
            yield f'<row r="{n + 2}"><c r="A{n + 2}" t="s"><v>{n}</v></c></row>'

    _streamed(path, f"A1:A{count + 1}", rows(), (f"{'x' * 990}{n:010d}" for n in range(count)), count)
    return path


def sheet_bomb(path: Path) -> Path:
    """The research note's 2.36 GB sheet: identical rows of 3 numbers, about 344 times its size."""
    count = 45_400_000

    def rows() -> Iterator[str]:
        yield _header("a b c")
        cells = "<c><v>1</v></c><c><v>2</v></c><c><v>3</v></c>"
        for _ in range(count):
            yield f"<row>{cells}</row>"

    _streamed(path, f"A1:C{count + 1}", rows(), iter(()), 0)
    return path


def _client(workspace_dir: Path):
    from artifacts.workspace import open_workspace
    from fastapi.testclient import TestClient
    from local_api.app import create_app
    from local_api.session import LaunchSession

    ui_dir = workspace_dir.parent / "ui"
    ui_dir.mkdir(exist_ok=True)
    (ui_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    workspace = open_workspace(workspace_dir)
    session = LaunchSession(PORT)
    client = TestClient(create_app(session, PORT, workspace, ui_dir), base_url=ORIGIN, headers={"Origin": ORIGIN})
    client.post("/api/session", json={"code": session.launch_code})
    return workspace, client


def _peak_mib() -> float:
    # Here, not at the top: Windows has no `resource`, and a test file importing it stops collection there.
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Kilobytes on Linux, bytes on macOS.
    return peak / 1024 / (1024 if sys.platform == "darwin" else 1)


# A cancelled run is asked to stop this long after it starts, as AC-13 says.
CANCEL_AFTER_SECONDS = 3


def _profiled(client, source: str, mode: str, cancel: bool = False) -> dict:
    """A run of the workbook, from its start to its end, or from its cancel to its end."""
    started = time.perf_counter()
    run = client.post("/api/profile-runs", json={"source_id": source, "mode": mode}).json()
    if cancel:
        time.sleep(CANCEL_AFTER_SECONDS)
        started = time.perf_counter()
        client.post(f"/api/profile-runs/{run['id']}/cancel")
    while (ended := client.get(f"/api/profile-runs/{run['id']}").json())["status"] == "running":
        time.sleep(0.05)
    rows = [metric["value"] for metric in ended["metrics"] if metric["metric"] == "rows_read"]
    return {
        "status": ended["status"],
        "seconds": round(time.perf_counter() - started, 3),
        "peak_mib": round(_peak_mib()),
        "rows": rows[0] if rows else None,
        **({"failure": ended["failure"]} if ended["failure"] else {}),
    }


def step(workspace_dir: Path, path: Path, name: str, state: dict) -> dict:
    """One step, in this process, which is fresh."""
    workspace, client = _client(workspace_dir)
    try:
        if name in PROFILES:
            return _profiled(client, state["source"], *PROFILES[name])
        source, sheet = state.get("source"), state.get("sheet")
        address = f"/api/sources/{source}/sheets/{sheet}"
        request = {
            "baseline": lambda: client.get("/api/sources"),
            "connect": lambda: client.post("/api/sources", json={"path": str(path)}),
            "details": lambda: client.get(address),
            "details, again": lambda: client.get(address),
            "first page": lambda: client.get(f"{address}/rows?offset=0"),
            "a deep page": lambda: client.get(f"{address}/rows?offset={state.get('deep', 0)}"),
        }[name]
        started = time.perf_counter()
        response = request()
        seconds = time.perf_counter() - started
        body = response.json()
        result = {"status": response.status_code, "seconds": round(seconds, 3), "peak_mib": round(_peak_mib())}
        if name == "connect" and response.status_code == 201:
            result["source"] = body["id"]
            result["sheet"] = body["sheets"][0]["id"]
        elif response.status_code >= 400:
            result["detail"] = body["detail"]
        elif "rows" in body:
            result["rows"] = len(body["rows"])
            result["first"] = body["rows"][0][0]["value"] if body["rows"] else None
        return result
    finally:
        client.close()
        workspace.close()


# Each profile step's mode, and whether it's cancelled.
PROFILES = {"fast profile": ("fast",), "full profile": ("full",), "full profile, cancelled": ("full", True)}


def in_fresh_process(directory: Path, path: Path, name: str, state: dict) -> dict:
    drop_from_cache(path)
    found = subprocess.run(
        [sys.executable, __file__, "--step", str(directory / "workspace"), str(path), name, json.dumps(state)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "HOME": str(directory / "home")},
    )
    if found.returncode != 0:
        raise RuntimeError(f"{name} on {path.name} failed:\n{found.stderr}")
    return json.loads(found.stdout.strip().splitlines()[-1])


def measure(directory: Path, path: Path, deep: int) -> list[tuple[str, dict]]:
    shutil.rmtree(directory / "workspace", ignore_errors=True)
    state: dict = {"deep": deep}
    results = []
    for name in ("baseline", "connect", "details", "details, again", "first page", "a deep page", *PROFILES):
        result = in_fresh_process(directory, path, name, state)
        results.append((name, result))
        if name == "connect":
            if result["status"] != 201:
                break
            state.update(source=result["source"], sheet=result["sheet"])
    return results


def main(directory: Path) -> None:
    if any(directory.iterdir()):
        raise SystemExit("Give an empty directory.")
    print(f"Load average before: {os.getloadavg()}", flush=True)
    try:
        workbooks = [
            ("250,000 rows × 6 columns", typed_sheet(directory / "rows250k.xlsx", 250_000, 6), 200_000),
            ("1,048,575 rows × 5 columns", typed_sheet(directory / "rows1m.xlsx", 1_048_575, 5), 1_000_000),
            ("555 MB of unique shared strings", unique_strings(directory / "strings.xlsx"), 500_000),
            ("2.36 GB sheet bomb", sheet_bomb(directory / "bomb.xlsx"), 0),
        ]
        for label, path, deep in workbooks:
            with zipfile.ZipFile(path) as archive:
                unpacked = sum(entry.file_size for entry in archive.infolist())
            print(f"\n{label}: {path.stat().st_size / 1e6:.1f} MB, unpacks to {unpacked / 1e6:.0f} MB", flush=True)
            for name, result in measure(directory, path, deep):
                print(f"  {name}: {json.dumps(result)}", flush=True)
        print(f"\nLoad average after: {os.getloadavg()}")
    finally:
        for entry in directory.iterdir():
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()


if __name__ == "__main__":
    if sys.argv[1] == "--step":
        workspace_dir, path, name, state = sys.argv[2:6]
        print(json.dumps(step(Path(workspace_dir), Path(path), name, json.loads(state))))
    else:
        # Absolute, as DrivnX refuses a relative path.
        main(Path(sys.argv[1]).resolve())
