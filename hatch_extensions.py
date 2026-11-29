"""DuckDB's PostgreSQL and `excel` extensions, fetched when the wheel is built (ADR 0006, ADR 0011).

DrivnX never downloads an extension, so the wheel carries them. Only the standard library is
used, so the build hook and the tests can both load this file by its path.
"""

import gzip
import hashlib
import platform
import sys
import urllib.request
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

REPOSITORY = "https://extensions.duckdb.org"
# The `.gz` files DuckDB's repository served for this version, each unpacked into `folder` under
# `packages/connectors/`. A new DuckDB needs new hashes, and `check_locked_duckdb` stops a build
# that forgot them. They're public checksums, which a secret scanner takes for keys, hence the
# allowlist comments.
POSTGRES_EXTENSION = {
    "name": "postgres_scanner",
    "folder": "postgres_extension",
    "duckdb": "2.0.0",
    # Served on 2026-11-13.
    "sha256": {
        # pragma: allowlist nextline secret
        "linux_amd64": "54b3d751cafc9ffa439886b1607d0ee758dab4dc070f0171e779b95f2f3e554f",
        # pragma: allowlist nextline secret
        "osx_arm64": "496a338695582a99db2826597affc03307a4d7ed7b92c972e261adfe40f03fe3",
        # pragma: allowlist nextline secret
        "windows_amd64": "9b04ad866fd877836342f88913fe008b7e56bd2903dd013a5067f6becaf05d2b",
    },
}
EXCEL_EXTENSION = {
    "name": "excel",
    "folder": "excel_extension",
    "duckdb": "2.0.0",
    # Served on 2026-11-14, and the same again on 2026-11-28.
    "sha256": {
        # pragma: allowlist nextline secret
        "linux_amd64": "40a170558c7110eed04b631551f9ac13f854747a293986612e9922b6044b3821",
        # pragma: allowlist nextline secret
        "osx_arm64": "a9e38c4bf55bd482073f2d40c3a0c1334fadfa819ca1b7a0eb599a38936c4fd1",
        # pragma: allowlist nextline secret
        "windows_amd64": "e524d6f66e8d7b546c1038bf402241dc18bd556462f3de677c94f05ceb3a61ec",
    },
}
EXTENSIONS = (POSTGRES_EXTENSION, EXCEL_EXTENSION)


def fetch_extension(
    platforms: Iterable[str],
    folder: Path,
    base_url: str,
    manifest: Mapping[str, Any],
    timeout: float = 60,
) -> None:
    """Download each platform's extension from DuckDB's repository and unpack it into `folder`.
    A repository that stops answering for `timeout` seconds fails the build, not hangs it."""
    file = f"{manifest['name']}.duckdb_extension"
    for name in platforms:
        url = f"{base_url}/v{manifest['duckdb']}/{name}/{file}.gz"
        # DuckDB's repository refuses Python's own User-Agent (403), so a neutral one is sent.
        request = urllib.request.Request(url, headers={"User-Agent": "build"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            packed = response.read()
        # Before anything is written, so a changed file can't be left behind for a later build.
        if hashlib.sha256(packed).hexdigest() != manifest["sha256"][name]:
            raise RuntimeError(
                f"DuckDB's {manifest['name']} extension for {name} doesn't match the hash pinned"
                " in hatch_extensions.py."
            )
        target = folder / name / file
        target.parent.mkdir(parents=True, exist_ok=True)
        # Renamed into place, so an interrupted write can't leave a part that a later
        # `uv sync` takes for the whole file.
        part = target.with_name(f"{file}.part")
        part.write_bytes(gzip.decompress(packed))
        part.replace(target)


def check_locked_duckdb(pins: Iterable[str], manifest: Mapping[str, Any]) -> None:
    """Stop a build whose locked DuckDB isn't the one the extension was pinned for."""
    locked = next(pin.split("==", 1)[1] for pin in pins if pin.startswith("duckdb=="))
    if locked != manifest["duckdb"]:
        raise RuntimeError(
            f"uv.lock has DuckDB {locked}, but the {manifest['name']} extension in"
            f" hatch_extensions.py is pinned for {manifest['duckdb']}. Pin the new version's"
            " hashes there."
        )


def this_platform() -> str:
    """DuckDB's name for the machine running the build, as `PRAGMA platform` gives it. A machine
    it can't name gets a name no extension is pinned for."""
    systems = {"linux": "linux", "darwin": "osx", "win32": "windows"}
    system = systems.get(sys.platform, sys.platform)
    machine = platform.machine().lower()
    machine = {"x86_64": "amd64", "amd64": "amd64", "arm64": "arm64", "aarch64": "arm64"}.get(
        machine, machine
    )
    return f"{system}_{machine}"
