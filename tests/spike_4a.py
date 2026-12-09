"""Spike 4a (DRIVN-75, spec DRIVN-74 AC-01): ask each candidate model for Explain finding and Explain column on the
fixed profiles in `testdata/spike-4a/`, and score the answers against the bar.

    uv run --frozen python -m tests.spike_4a run phi4-mini          # one candidate, by its label below
    uv run --frozen python -m tests.spike_4a run --custom LABEL BASE_URL MODEL [KEY_ENV]
    uv run --frozen python -m tests.spike_4a report                 # the report, from every run and review sheet

A run writes `docs/product-research/spike-4a/<label>.jsonl` (every answer, with timing and tokens) and
`review-<label>.csv`, one row per statement with what it cites. A reviewer marks a statement `x` in `unsupported` when
the items it cites don't support it; an answer with any such statement counts as flagged. The profiles are synthetic,
so the answers can be committed. A hosted endpoint's key is read from the environment variable its candidate names,
never written anywhere.
"""

import argparse
import csv
import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from ai.context import build_context, item_ids
from ai.schemas import SCHEMAS, cited
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ROOT / "testdata" / "spike-4a"
PROMPTS = ROOT / "packages" / "ai" / "prompts"
OUT = ROOT / "docs" / "product-research" / "spike-4a"
REPORT = ROOT / "docs" / "product-research" / "spike-4a.md"
OLLAMA = "http://127.0.0.1:11434/v1"
# How often a 429 or 503 is waited out (5 s doubling to 60 s, or the Retry-After) before it counts as a failure.
BUSY_WAITS = 5
# The bar (spec DRIVN-74 Assumptions).
SCHEMA_VALID, CITATIONS_VALID, FLAGGED = 0.95, 0.90, 0.05


@dataclass(frozen=True)
class Candidate:
    label: str
    base_url: str
    model: str
    key_env: str | None = None
    # Sent as they are, as `reasoning_effort`.
    options: dict[str, Any] = field(default_factory=dict)
    timeout: float = 600.0


# Official tags and current IDs, checked on 2026-12-09 on ollama.com/library and the providers' model pages.
CANDIDATES = {
    candidate.label: candidate
    for candidate in [
        Candidate("phi4-mini", OLLAMA, "phi4-mini:3.8b-q4_K_M"),
        Candidate("qwen3-4b-instruct-2507", OLLAMA, "qwen3:4b-instruct-2507-q4_K_M"),
        Candidate("gemma4-e4b", OLLAMA, "gemma4:e4b-it-q4_K_M"),
        Candidate("gpt-oss-20b", OLLAMA, "gpt-oss:20b", options={"reasoning_effort": "low"}),
        Candidate("gpt-5.4-mini", "https://api.openai.com/v1", "gpt-5.4-mini", "OPENAI_API_KEY", timeout=60.0),
        Candidate(
            "gemini-3.5-flash-lite",
            "https://generativelanguage.googleapis.com/v1beta/openai",
            "gemini-3.5-flash-lite",
            "GEMINI_API_KEY",
            timeout=60.0,
        ),
    ]
}


def prompt(action: str) -> tuple[int, str]:
    """An action's prompt version and text, from its file's frontmatter and body."""
    _, front, body = (PROMPTS / f"{action}.md").read_text(encoding="utf-8").split("---\n", 2)
    version = next(int(line.split(":")[1]) for line in front.splitlines() if line.startswith("prompt_version:"))
    return version, body.strip()


def cases() -> list[dict[str, Any]]:
    """Every finding of every profile, a `not_fitting` finding once more with its values, and every column."""
    found = []
    for path in sorted(PROFILES.glob("*.json")):
        profile = json.loads(path.read_text(encoding="utf-8"))
        for number, finding in enumerate(profile["findings"], start=1):
            found.append({"dataset": path.stem, "action": "explain_finding", "target": number, "raw_values": False})
            if finding["kind"] == "not_fitting":
                found.append({"dataset": path.stem, "action": "explain_finding", "target": number, "raw_values": True})
        for column in profile["columns"]:
            found.append(
                {"dataset": path.stem, "action": "explain_column", "target": column["name"], "raw_values": False}
            )
    return found


def _for_endpoints(schema: Any) -> Any:
    """The schema without the keywords strict structured output refuses. The validator still checks them."""
    if isinstance(schema, dict):
        return {
            key: _for_endpoints(value)
            for key, value in schema.items()
            if key not in ("minLength", "minItems", "title")
        }
    if isinstance(schema, list):
        return [_for_endpoints(value) for value in schema]
    return schema


def ask(client: httpx.Client, candidate: Candidate, action: str, context: dict) -> dict[str, Any]:
    """One answer, as ADR 0014 decision 6 and ADR 0016 decision 1 ask for it: `json_schema` structured output, or
    `json_object` with the schema in the prompt where the endpoint refuses that, and an answer invalid as a whole
    asked for once more. Returns what happened, with the validated answer when there is one."""
    schema = SCHEMAS[action]
    shape = _for_endpoints(schema.model_json_schema())
    _, instructions = prompt(action)
    user = f"<context>\n{json.dumps(context, ensure_ascii=False)}\n</context>"
    key = os.environ.get(candidate.key_env, "") if candidate.key_env else ""
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    mode = "json_schema"
    waits = 0
    outcome: dict[str, Any] = {"attempts": 0, "input_tokens": 0, "output_tokens": 0, "seconds": 0.0, "errors": []}
    while outcome["attempts"] < 2:
        system = instructions
        if mode == "json_schema":
            response_format: dict[str, Any] = {
                "type": "json_schema",
                "json_schema": {"name": action, "schema": shape, "strict": True},
            }
        else:
            response_format = {"type": "json_object"}
            system += "\n\nYour answer must be JSON matching this JSON Schema:\n" + json.dumps(shape)
        body = {
            "model": candidate.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": response_format,
            **candidate.options,
        }
        started = time.monotonic()
        try:
            response = client.post(
                f"{candidate.base_url}/chat/completions", json=body, headers=headers, timeout=candidate.timeout
            )
        except httpx.HTTPError as error:
            outcome["seconds"] += time.monotonic() - started
            outcome["attempts"] += 1
            outcome["errors"].append(f"{type(error).__name__}")
            continue
        outcome["seconds"] += time.monotonic() - started
        if response.status_code == 400 and mode == "json_schema" and "response_format" in response.text:
            # Refused, not answered: ask the same way with the schema in the prompt, which isn't the retry.
            mode = "json_object"
            outcome["errors"].append("json_schema refused")
            continue
        if response.status_code in (401, 403):
            # The key, not the model: scoring this would count against the model.
            sys.exit(f"{candidate.label}: HTTP {response.status_code}. Check {candidate.key_env or 'the endpoint'}.")
        if response.status_code in (429, 503) and waits < BUSY_WAITS:
            # Rate-limited or busy: the provider, not the model, so wait it out without spending the retry.
            waits += 1
            outcome["errors"].append(f"HTTP {response.status_code}, waited")
            after = response.headers.get("retry-after", "")
            time.sleep(float(after) if after.isdigit() else min(60.0, 5.0 * 2 ** (waits - 1)))
            continue
        outcome["attempts"] += 1
        if response.status_code != 200:
            # The status only: a provider's error text can echo the request.
            outcome["errors"].append(f"HTTP {response.status_code}")
            continue
        payload = response.json()
        usage = payload.get("usage") or {}
        outcome["input_tokens"] += usage.get("prompt_tokens") or 0
        outcome["output_tokens"] += usage.get("completion_tokens") or 0
        text = (payload["choices"][0]["message"].get("content") or "").strip()
        try:
            answer = schema.model_validate_json(text)
        except ValidationError as error:
            outcome["errors"].append(f"invalid: {error.error_count()} errors")
            outcome["text"] = text
            continue
        outcome.update(mode=mode, answer=answer.model_dump(), text=None)
        return outcome
    outcome["mode"] = mode
    return outcome


def scored(outcome: dict[str, Any], context: dict) -> dict[str, Any]:
    """Whether the answer was schema-valid, and how many of its statements cite only items that were sent."""
    if "answer" not in outcome:
        return {"valid": False, "statements": 0, "cited_validly": 0}
    known = item_ids(context)
    answer = SCHEMAS[context["action"]].model_validate(outcome["answer"])
    statements = cited(answer)
    return {
        "valid": True,
        "statements": len(statements),
        "cited_validly": sum(all(cite in known for cite in cites) for _, cites in statements),
    }


def run(candidate: Candidate, repeats: int) -> None:
    if candidate.key_env and not os.environ.get(candidate.key_env):
        sys.exit(f"{candidate.key_env} isn't set, so {candidate.label} can't be asked.")
    OUT.mkdir(parents=True, exist_ok=True)
    profiles = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in PROFILES.glob("*.json")}
    results, review = OUT / f"{candidate.label}.jsonl", OUT / f"review-{candidate.label}.csv"
    asked = cases() * repeats
    with httpx.Client() as client, results.open("w", encoding="utf-8") as out, review.open(
        "w", encoding="utf-8", newline=""
    ) as sheet:
        writer = csv.writer(sheet)
        writer.writerow(["case", "dataset", "action", "target", "raw_values", "statement", "cites", "cited_items",
                         "unsupported"])
        for number, case in enumerate(asked, start=1):
            context = build_context(profiles[case["dataset"]], case["action"], case["target"], case["raw_values"])
            outcome = ask(client, candidate, case["action"], context)
            row = {
                "case": number,
                **case,
                "model": candidate.model,
                "prompt_version": prompt(case["action"])[0],
                **{key: outcome.get(key) for key in ("mode", "attempts", "input_tokens", "output_tokens", "errors",
                                                    "answer", "text")},
                "seconds": round(outcome["seconds"], 2),
                **scored(outcome, context),
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            if "answer" in outcome:
                items = {
                    item["id"]: item
                    for key in ("observations", "findings", "values")
                    for item in context.get(key, [])
                } | {column["id"]: column for column in context["dataset"]["columns"]} | {
                    "dataset": {"id": "dataset", "name": context["dataset"]["name"]}
                }
                answer = SCHEMAS[case["action"]].model_validate(outcome["answer"])
                for text, cites in cited(answer):
                    writer.writerow([
                        number, case["dataset"], case["action"], case["target"], case["raw_values"], text,
                        " ".join(cites),
                        json.dumps([items.get(cite, "UNKNOWN") for cite in cites], ensure_ascii=False),
                        "",
                    ])
                sheet.flush()
            print(f"{candidate.label} {number}/{len(asked)} {case['action']} {case['dataset']}:{case['target']} "
                  f"valid={row['valid']} {row['seconds']}s", flush=True)


def _flagged(label: str) -> dict[int, bool] | None:
    """Each reviewed answer's case and whether a statement of it was marked unsupported, or None before any review."""
    sheet = OUT / f"review-{label}.csv"
    if not sheet.exists():
        return None
    rows = list(csv.DictReader(sheet.open(encoding="utf-8")))
    if not any(row["unsupported"].strip() for row in rows) and not (OUT / f"reviewed-{label}").exists():
        return None
    flags: dict[int, bool] = {}
    for row in rows:
        flags[int(row["case"])] = flags.get(int(row["case"]), False) or bool(row["unsupported"].strip())
    return flags


def report() -> None:
    lines = [
        "# Spike 4a: which models and prompts explain profiles well enough (DRIVN-75)",
        "",
        "Written by `uv run --frozen python -m tests.spike_4a report` from the runs in `spike-4a/`. Do not edit the "
        "table by hand.",
        "",
        f"Bar (spec DRIVN-74): at least {SCHEMA_VALID:.0%} schema-valid after one retry, at least "
        f"{CITATIONS_VALID:.0%} of statements with valid citations, at most {FLAGGED:.0%} of answers flagged for an "
        "unsupported claim.",
        "",
        f"Prompts: explain_finding v{prompt('explain_finding')[0]}, explain_column v{prompt('explain_column')[0]}. "
        f"Profiles: {', '.join(sorted(path.stem for path in PROFILES.glob('*.json')))}; {len(cases())} cases a run.",
        "",
        "| Candidate | Model | Answers | Schema-valid | Valid citations | Flagged | Median s | p90 s | "
        "Tokens in / out (mean) | Meets the bar |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for results in sorted(OUT.glob("*.jsonl")):
        rows = [json.loads(line) for line in results.read_text(encoding="utf-8").splitlines() if line]
        if not rows:
            continue
        label = results.stem
        valid = sum(row["valid"] for row in rows) / len(rows)
        statements = sum(row["statements"] for row in rows)
        citations = sum(row["cited_validly"] for row in rows) / statements if statements else 0.0
        seconds = sorted(row["seconds"] for row in rows)
        flags = _flagged(label)
        flagged = None if flags is None else sum(flags.values()) / max(sum(row["valid"] for row in rows), 1)
        meets = (
            "pending review" if flagged is None
            else "yes" if valid >= SCHEMA_VALID and citations >= CITATIONS_VALID and flagged <= FLAGGED
            else "no"
        )
        lines.append(
            f"| {label} | `{rows[0]['model']}` | {len(rows)} | {valid:.0%} | {citations:.0%} | "
            f"{'not reviewed' if flagged is None else f'{flagged:.0%}'} | {seconds[len(seconds) // 2]} | "
            f"{seconds[min(len(seconds) - 1, int(len(seconds) * 0.9))]} | "
            f"{sum(row['input_tokens'] for row in rows) // len(rows)} / "
            f"{sum(row['output_tokens'] for row in rows) // len(rows)} | {meets} |"
        )
    notes = OUT / "notes.md"  # the reviewer's reading of the table, kept by hand
    if notes.exists():
        lines += ["", notes.read_text(encoding="utf-8").rstrip()]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(REPORT.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    asking = commands.add_parser("run")
    asking.add_argument("label", nargs="?", choices=sorted(CANDIDATES))
    asking.add_argument("--custom", nargs="+", metavar=("LABEL BASE_URL MODEL", "KEY_ENV"))
    asking.add_argument("--reasoning-effort")
    asking.add_argument("--repeats", type=int, default=1)
    commands.add_parser("report")
    arguments = parser.parse_args()
    if arguments.command == "report":
        report()
        return
    if arguments.custom:
        label, base_url, model, *key_env = arguments.custom
        candidate = Candidate(label, base_url.rstrip("/"), model, key_env[0] if key_env else None)
    elif arguments.label:
        candidate = CANDIDATES[arguments.label]
    else:
        parser.error("name a candidate or give --custom")
    if arguments.reasoning_effort:
        candidate = Candidate(
            f"{candidate.label}-{arguments.reasoning_effort}", candidate.base_url, candidate.model,
            candidate.key_env, {**candidate.options, "reasoning_effort": arguments.reasoning_effort}, candidate.timeout,
        )
    run(candidate, arguments.repeats)


if __name__ == "__main__":
    main()
