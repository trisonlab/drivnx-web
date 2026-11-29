"""What makes `uv build --wheel` the one build command for a release.

Every wheel gets the UI built from this checkout, and pins what running DrivnX needs to `uv.lock`
(Section 7 of the direction doc), so installing the wheel gets the versions that were tested. It
also carries DuckDB's PostgreSQL and `excel` extensions for each tested platform, checked against
pinned hashes (ADR 0006, ADR 0011), as DrivnX itself never downloads one.
Installing from this folder doesn't: uv then reads the ranges in `pyproject.toml`, not these pins.
"""

import importlib.util
import shutil
import subprocess
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface


def _extension_fetcher(root: Path):
    """`hatch_extensions.py`, loaded by its path: the build runs with only hatchling installed."""
    spec = importlib.util.spec_from_file_location("hatch_extensions", root / "hatch_extensions.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _command(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise RuntimeError(f"Building the wheel needs {name}.")
    return found


class WheelBuild(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        root = Path(self.root)
        connectors = root / "packages" / "connectors"
        fetcher = _extension_fetcher(root)
        # An editable install runs from this source tree, and `uv sync` shouldn't need pnpm. It
        # needs this machine's extensions, though, for tests and `uv run` (ADR 0006).
        if version == "editable":
            platform = fetcher.this_platform()
            for manifest in fetcher.EXTENSIONS:
                folder = connectors / manifest["folder"]
                if platform in manifest["sha256"] and not (
                    folder / platform / f"{manifest['name']}.duckdb_extension"
                ).is_file():
                    fetcher.fetch_extension([platform], folder, fetcher.REPOSITORY, manifest)
            return
        pnpm = _command("pnpm")
        web = root / "apps" / "web"
        subprocess.run([pnpm, "install", "--frozen-lockfile"], cwd=web, check=True)
        # An older build's files would otherwise pass the check below, and ship.
        bundle = root / "apps" / "local-api" / "local_api" / "ui"
        shutil.rmtree(bundle, ignore_errors=True)
        subprocess.run([pnpm, "build"], cwd=web, check=True)
        if not (bundle / "index.html").is_file():
            raise RuntimeError(
                "The UI build left no index.html where the wheel picks it up."
            )
        # --locked, as a lockfile behind pyproject.toml would otherwise pin the wrong set.
        pins = subprocess.run(
            [
                _command("uv"),
                "export",
                "--locked",
                "--no-dev",
                "--no-emit-project",
                "--no-hashes",
                "--no-header",
                "--no-annotate",
            ],
            cwd=root,
            check=True,
            stdout=subprocess.PIPE,
            text=True,
        )
        locked = pins.stdout.split("\n")[:-1]
        build_data["dependencies"] += locked
        # One wheel for every tested platform (ADR 0006). Emptied first, as with the UI.
        for manifest in fetcher.EXTENSIONS:
            fetcher.check_locked_duckdb(locked, manifest)
        for manifest in fetcher.EXTENSIONS:
            folder = connectors / manifest["folder"]
            shutil.rmtree(folder, ignore_errors=True)
            fetcher.fetch_extension(manifest["sha256"], folder, fetcher.REPOSITORY, manifest)
