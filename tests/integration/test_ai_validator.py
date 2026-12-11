"""The validator: only what is schema-valid and cites what was sent is shown (DRIVN-76, ADR 0016)."""

import json

import pytest

from ai.context import build_context
from ai.validator import validated

from ..spike_4a import PROFILES

pytestmark = pytest.mark.usefixtures("no_network")


def orders_finding() -> dict:
    profile = json.loads((PROFILES / "orders.json").read_text(encoding="utf-8"))
    return build_context(profile, "explain_finding", 1)


def statement(text: str, *cites: str) -> dict:
    return {"text": text, "cites": list(cites)}


def test_an_item_citing_an_id_that_wasnt_sent_is_dropped_and_counted_and_the_others_are_kept() -> None:
    # DRIVN-74/AC-21
    answer = json.dumps({
        "means": [
            statement("78 amounts don't fit the number type.", "obs:amount.not_fitting_count"),
            statement("The owner said they are refunds.", "obs:amount.refunds"),
        ],
        "why_it_matters": [statement("Totals may be off.", "finding:1")],
        "check_next": [
            statement("Check the 78 values.", "obs:amount.not_fitting_count", "finding:9"),
            statement("Ask the owner what they mean.", "finding:1"),
        ],
        "patterns": [{"pattern": "Placeholders.", "cites": ["value:1"]}],
        "confidence": {"band": "medium", "reason": "The count is exact."},
    })

    explanation, dropped = validated("explain_finding", answer, orders_finding())

    assert dropped == 3
    assert [item.text for item in explanation.means] == ["78 amounts don't fit the number type."]
    assert [item.text for item in explanation.why_it_matters] == ["Totals may be off."]
    assert [item.text for item in explanation.check_next] == ["Ask the owner what they mean."]
    assert explanation.patterns == []
    assert explanation.confidence.band == "medium"


def test_an_answer_citing_only_what_was_sent_drops_nothing() -> None:
    # DRIVN-74/AC-21
    answer = json.dumps({
        "probably_holds": [statement("Order states.", "column:status")],
        "stands_out": [statement("3 distinct values.", "obs:status.distinct_count", "dataset")],
        "check_next": [statement("List the 3 values.", "obs:status.distinct_count")],
        "confidence": {"band": "low", "reason": "Only the name says so."},
    })
    profile = json.loads((PROFILES / "orders.json").read_text(encoding="utf-8"))

    explanation, dropped = validated("explain_column", answer, build_context(profile, "explain_column", "status"))

    assert dropped == 0
    assert len(explanation.stands_out) == 1


def test_an_answer_whose_every_item_cites_ids_that_werent_sent_fails_as_a_whole() -> None:
    # DRIVN-74/AC-21 with AC-22, decided 2026-12-11: nothing left to show is a failure, retried like a schema failure.
    answer = json.dumps({
        "means": [statement("They are refunds.", "obs:amount.refunds")],
        "why_it_matters": [statement("Totals may be off.", "finding:9")],
        "check_next": [statement("Ask the owner.", "finding:9")],
        "patterns": [],
        "confidence": {"band": "low", "reason": "A guess."},
    })

    with pytest.raises(ValueError, match="every item"):
        validated("explain_finding", answer, orders_finding())
