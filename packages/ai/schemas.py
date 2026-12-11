"""One schema per action (ADR 0016 decision 1). Every statement and pattern cites at least one context item's ID
(decision 2), and every answer has a confidence band with a reason, never a number (decision 3).

Every field is required and no other is allowed, so the same JSON Schema works as an endpoint's strict structured
output. A finding that isn't `not_fitting`, or is asked about without raw values, gets an empty list of patterns."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Statement(_Strict):
    text: str = Field(min_length=1)
    cites: list[str] = Field(min_length=1)


class Pattern(_Strict):
    pattern: str = Field(min_length=1)
    cites: list[str] = Field(min_length=1)


class Confidence(_Strict):
    band: Literal["low", "medium", "high"]
    reason: str = Field(min_length=1)


class FindingExplanation(_Strict):
    means: list[Statement] = Field(min_length=1)
    why_it_matters: list[Statement] = Field(min_length=1)
    check_next: list[Statement] = Field(min_length=1)
    patterns: list[Pattern]
    confidence: Confidence


class ColumnExplanation(_Strict):
    probably_holds: list[Statement] = Field(min_length=1)
    stands_out: list[Statement] = Field(min_length=1)
    check_next: list[Statement] = Field(min_length=1)
    confidence: Confidence


SCHEMAS: dict[str, type[_Strict]] = {
    "explain_finding": FindingExplanation,
    "explain_column": ColumnExplanation,
}


def cited(answer: FindingExplanation | ColumnExplanation) -> list[tuple[str, list[str]]]:
    """Each statement and pattern of an answer, with what it cites, in the order shown."""
    sections = [
        getattr(answer, name)
        for name in ("means", "probably_holds", "why_it_matters", "stands_out", "check_next")
        if hasattr(answer, name)
    ]
    found = [(statement.text, statement.cites) for section in sections for statement in section]
    if isinstance(answer, FindingExplanation):
        found += [(pattern.pattern, pattern.cites) for pattern in answer.patterns]
    return found
