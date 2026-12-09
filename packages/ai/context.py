"""The context an action sends: a JSON document in which every item has a stable ID that an answer cites (ADR 0016
decision 2, spec DRIVN-74): `column:<name>`, `obs:<column>.<metric>` (`obs:dataset.<metric>` for the whole source),
`finding:<n>` and `value:<n>`.

It's built from a profile as spike 4a's fixtures hold one: the run's metrics, findings and, on request, a column's
values that don't fit. DRIVN-76 builds the same document from a saved run."""

from typing import Any

# The metrics of a column worth sending; the rest repeat these.
_SKIPPED = frozenset({"average_length"})
# Spike 4a: every model read `masked_patterns` as literal values or as hidden data. Sent under a name that says what
# they are, with a key.
_RENAMED = {"masked_patterns": "value_shapes"}
SHAPES = (
    "A value shape writes each letter of a value, of either case, as A and each digit as 9, so `B-12` has the shape "
    "`A-99`."
)


def _metric(metric: str) -> str:
    return _RENAMED.get(metric, metric)


def _observation_id(column: str | None, metric: str) -> str:
    return f"obs:{column if column is not None else 'dataset'}.{_metric(metric)}"


def _value(metric: str, value: Any) -> Any:
    if metric == "masked_patterns":
        return [{"shape": seen["pattern"], "count": seen["count"]} for seen in value]
    return value


def _observations(profile: dict, columns: set[str]) -> list[dict]:
    """The whole source's metrics, then those of `columns`, in the profile's order."""
    return [
        {
            "id": _observation_id(metric["column"], metric["metric"]),
            "about": "dataset" if metric["column"] is None else f"column:{metric['column']}",
            "metric": _metric(metric["metric"]),
            "value": _value(metric["metric"], metric["value"]),
            "scope": metric["scope"],
        }
        for metric in profile["metrics"]
        if (metric["column"] is None or metric["column"] in columns) and metric["metric"] not in _SKIPPED
    ]


def _finding(number: int, finding: dict) -> dict:
    return {
        "id": f"finding:{number}",
        "kind": finding["kind"],
        "about": sorted({f"column:{seen['column']}" for seen in finding["evidence"] if seen["column"]}) or ["dataset"],
        "interpretation": finding["interpretation"],
        "why_it_matters": finding["why_it_matters"],
        "recommended_action": finding["recommended_action"],
        "evidence": [_observation_id(seen["column"], seen["metric"]) for seen in finding["evidence"]],
    }


def build_context(profile: dict, action: str, target: int | str, raw_values: bool = False) -> dict[str, Any]:
    """The context for `explain_finding` of the profile's finding number `target` (from 1), or `explain_column` of
    the column named `target`. With `raw_values`, a `not_fitting` finding's or the column's most frequent values that
    don't fit go too, as the user would approve them in the preview."""
    if action == "explain_finding":
        finding = _finding(int(target), profile["findings"][int(target) - 1])
        columns = {about.removeprefix("column:") for about in finding["about"] if about != "dataset"}
        findings = [finding]
        aimed_at = finding["id"]
    elif action == "explain_column":
        columns = {str(target)}
        findings = [
            _finding(number, found)
            for number, found in enumerate(profile["findings"], start=1)
            if any(seen["column"] == target for seen in found["evidence"])
        ]
        aimed_at = f"column:{target}"
    else:
        raise ValueError(action)
    context: dict[str, Any] = {
        "action": action,
        "target": aimed_at,
        "value_shapes": SHAPES,
        "dataset": {
            "id": "dataset",
            "name": profile["dataset"],
            "columns": [
                {"id": f"column:{column['name']}", "name": column["name"], "type": column["type"]}
                for column in profile["columns"]
            ],
        },
        "observations": _observations(profile, columns),
        "findings": findings,
    }
    if raw_values:
        kinds = {found["kind"] for found in findings}
        values = [
            value
            for column in sorted(columns)
            for value in profile["not_fitting"].get(column, [])
            if action == "explain_column" or "not_fitting" in kinds
        ]
        context["values"] = [
            {"id": f"value:{number}", "value": value["value"][:200], "count": value["count"]}
            for number, value in enumerate(values[:10], start=1)
        ]
    return context


def item_ids(context: dict[str, Any]) -> set[str]:
    """Every ID an answer may cite."""
    return (
        {"dataset"}
        | {column["id"] for column in context["dataset"]["columns"]}
        | {item["id"] for key in ("observations", "findings", "values") for item in context.get(key, [])}
    )
