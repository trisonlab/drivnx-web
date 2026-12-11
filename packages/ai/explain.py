"""Asking for an explanation (ADR 0016 decision 1, spec DRIVN-74): an answer invalid as a whole is asked for once more
with the same approved context, and if that fails too, nothing is shown."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from .provider import Provider
from .schemas import SCHEMAS, ColumnExplanation, FindingExplanation
from .validator import validated

PROMPTS = Path(__file__).parent / "prompts"


def prompt(action: str) -> tuple[int, str]:
    """An action's prompt version and text, from its file's frontmatter and body."""
    _, front, body = (PROMPTS / f"{action}.md").read_text(encoding="utf-8").split("---\n", 2)
    version = next(int(line.split(":")[1]) for line in front.splitlines() if line.startswith("prompt_version:"))
    return version, body.strip()


@dataclass(frozen=True)
class Explained:
    status: Literal["succeeded", "partially_dropped", "failed"]  # as `ai_request.status` records it
    answer: FindingExplanation | ColumnExplanation | None
    dropped: int
    attempts: int


def explain(provider: Provider, action: str, context: dict[str, Any]) -> Explained:
    _, instructions = prompt(action)
    user = f"<context>\n{json.dumps(context, ensure_ascii=False)}\n</context>"
    schema = SCHEMAS[action].model_json_schema()
    for attempt in (1, 2):
        try:
            answer, dropped = validated(action, provider.answer(instructions, user, action, schema), context)
        except ValueError:
            continue
        return Explained("partially_dropped" if dropped else "succeeded", answer, dropped, attempt)
    return Explained("failed", None, 0, 2)
