"""Spike 4a's fixed profiles (DRIVN-75): four synthetic datasets, profiled by the real app, saved as JSON so every
candidate model is asked about the same profiles.

    uv run --frozen python -m tests.spike_4a_profiles

writes `testdata/spike-4a/<dataset>.json`. The datasets are made up and seeded, so a rerun writes the same profiles
byte for byte. Nothing here calls a model.
"""

import csv
import json
import random
import tempfile
from collections.abc import Callable
from pathlib import Path

from artifacts.workspace import open_workspace
from fastapi.testclient import TestClient
from local_api.app import create_app
from local_api.session import LaunchSession


from .integration.test_fast_profile import connect, finished, start

OUT = Path(__file__).resolve().parents[1] / "testdata" / "spike-4a"
PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"
# Past DuckDB's sniffed sample, so values that don't fit can come after it.
SNIFFED = 20_480


def customers(rows: random.Random) -> tuple[list[str], list[list[str]]]:
    """An identifier, an email (possibly sensitive), one country (a single value), a date, and a tier that is
    missing for about a third of customers."""
    tiers = ["gold", "silver", "bronze"]
    return ["customer_id", "email", "country", "signed_up", "loyalty_tier"], [
        [
            f"C{10_000 + n}",
            f"user{n}@example.com",
            "NL",
            f"2025-{rows.randint(1, 12):02d}-{rows.randint(1, 28):02d}",
            "" if rows.random() < 0.33 else rows.choice(tiers),
        ]
        for n in range(400)
    ]


def orders(rows: random.Random) -> tuple[list[str], list[list[str]]]:
    """Amounts typed as numbers from the sniffed sample, with `n/a` and `pending` after it, and its last rows
    repeated."""
    body = [
        [
            f"O{n}",
            f"C{10_000 + rows.randint(0, 399)}",
            f"{rows.uniform(5, 500):.2f}",
            rows.choice(["paid", "paid", "paid", "refunded", "cancelled"]),
        ]
        for n in range(SNIFFED + 600)
    ]
    for n in range(SNIFFED + 100, SNIFFED + 600, 7):
        body[n][2] = rows.choice(["n/a", "n/a", "pending", "TBD"])
    return ["order_id", "customer_id", "amount", "status"], body + body[-40:]


def sensors(rows: random.Random) -> tuple[list[str], list[list[str]]]:
    """Readings from one site, with a gap in the temperature and a humidity column that is mostly missing."""
    return ["reading_at", "site", "temperature_c", "humidity_pct"], [
        [
            f"2026-03-01 {n // 60 % 24:02d}:{n % 60:02d}:00",
            "plant-7",
            "" if 300 <= n < 420 else f"{rows.gauss(21, 2):.1f}",
            "" if rows.random() < 0.7 else f"{rows.uniform(30, 60):.0f}",
        ]
        for n in range(1_200)
    ]


def staff(rows: random.Random) -> tuple[list[str], list[list[str]]]:
    """Names and a birth date (possibly sensitive), a salary, and a department."""
    first = ["Anna", "Bram", "Chen", "Dana", "Eli", "Fatima", "Gus", "Hana"]
    last = ["de Vries", "Jansen", "Okafor", "Nguyen", "Smit", "Kaya"]
    return ["employee_no", "full_name", "birth_date", "department", "salary_eur"], [
        [
            str(5_000 + n),
            f"{rows.choice(first)} {rows.choice(last)}",
            f"19{rows.randint(60, 99)}-{rows.randint(1, 12):02d}-{rows.randint(1, 28):02d}",
            rows.choice(["Sales", "Finance", "Operations", "IT"]),
            str(rows.randint(32, 95) * 1_000),
        ]
        for n in range(250)
    ]


DATASETS: dict[str, Callable[[random.Random], tuple[list[str], list[list[str]]]]] = {
    "customers": customers,
    "orders": orders,
    "sensors": sensors,
    "staff": staff,
}


def profiled(client: TestClient, path: Path) -> dict:
    """The full run of `path`, with its findings and each column's values that don't fit."""
    source = connect(client, path)
    run = finished(client, start(client, source, "full"))
    assert run["status"] == "completed", run
    findings = client.get("/api/findings", params={"profile_run_id": run["id"]}).json()
    columns = sorted({metric["column"] for metric in run["metrics"] if metric["column"] is not None})
    not_fitting = {}
    for column in columns:
        response = client.get(
            f"/api/profile-runs/{run['id']}/values", params={"column": column, "confirmed": "true"}
        )
        assert response.status_code == 200, response.text
        if found := response.json()["not_fitting"]:
            not_fitting[column] = [{"value": item["value"]["value"], "count": item["count"]} for item in found]
    return {
        "dataset": path.stem,
        "mode": run["mode"],
        "columns": [{"name": column["name"], "type": column["normalised_type"]} for column in source["columns"]],
        "metrics": [
            {key: metric[key] for key in ("column", "metric", "value", "scope")} for metric in run["metrics"]
        ],
        "findings": [
            {
                "kind": finding["kind"],
                "interpretation": finding["interpretation"],
                "why_it_matters": finding["why_it_matters"],
                "recommended_action": finding["recommended_action"],
                "evidence": [
                    {key: seen[key] for key in ("column", "metric", "value")} for seen in finding["evidence"]
                ],
            }
            for finding in findings
        ],
        "not_fitting": not_fitting,
    }


def main(out: Path = OUT) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        ui = root / "ui"
        ui.mkdir()
        (ui / "index.html").write_text("<html></html>", encoding="utf-8")
        workspace = open_workspace(root / "workspace")
        session = LaunchSession(PORT)
        try:
            client = TestClient(
                create_app(session, PORT, workspace, ui), base_url=ORIGIN, headers={"Origin": ORIGIN}
            )
            client.post("/api/session", json={"code": session.launch_code})
            for name, make in DATASETS.items():
                header, body = make(random.Random(name))
                path = root / f"{name}.csv"
                with path.open("w", encoding="utf-8", newline="") as file:
                    csv.writer(file).writerows([header, *body])
                profile = profiled(client, path)
                (out / f"{name}.json").write_text(json.dumps(profile, indent=1) + "\n", encoding="utf-8")
                print(name, [finding["kind"] for finding in profile["findings"]], sorted(profile["not_fitting"]))
        finally:
            workspace.close()


if __name__ == "__main__":
    main()
