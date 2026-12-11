"""What an answer may show (ADR 0016 decisions 1 and 2, spec DRIVN-74): it must meet its action's schema as a whole,
and a statement or pattern citing an ID that wasn't in the context sent is dropped, the others kept and the drops
counted."""

from typing import Any

from .context import item_ids
from .schemas import SCHEMAS, ColumnExplanation, FindingExplanation


def validated(action: str, text: str, context: dict[str, Any]) -> tuple[FindingExplanation | ColumnExplanation, int]:
    """The answer `text` to `action` for `context`, with what it cites that wasn't sent dropped, and how many items
    were dropped. Raises pydantic's `ValidationError` when the answer fails its schema as a whole."""
    answer = SCHEMAS[action].model_validate_json(text)
    known = item_ids(context)
    kept = {
        name: [item for item in getattr(answer, name) if set(item.cites) <= known]
        for name in type(answer).model_fields
        if name != "confidence"
    }
    dropped = sum(len(getattr(answer, name)) - len(items) for name, items in kept.items())
    return answer.model_copy(update=kept), dropped
