"""Spike 4a's runner (DRIVN-75, DRIVN-74/AC-01), against a fake endpoint: nothing here calls a model."""

import json

import httpx
import pytest
from ai.context import build_context

from .. import spike_4a
from ..spike_4a import PROFILES, Candidate, ask, cases, scored

CANDIDATE = Candidate("fake", "http://fake.test/v1", "fake-model")


def profile(name: str) -> dict:
    return json.loads((PROFILES / f"{name}.json").read_text(encoding="utf-8"))


def answered(content: str, tokens: int = 10) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": tokens, "completion_tokens": tokens},
        },
    )


def explanation(*cites: str) -> str:
    statement = [{"text": "A statement.", "cites": list(cites)}]
    return json.dumps({
        "means": statement,
        "why_it_matters": statement,
        "check_next": [{"text": "Check it.", "cites": ["finding:1"]}],
        "patterns": [],
        "confidence": {"band": "medium", "reason": "The counts say so."},
    })


def test_an_endpoint_refusing_json_schema_is_asked_with_the_schema_in_the_prompt_and_an_invalid_answer_once_more() -> None:
    # DRIVN-74/AC-01: as ADR 0014 decision 6 and ADR 0016 decision 1 ask for it.
    asked: list[dict] = []

    def endpoint(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        asked.append(body)
        if body["response_format"]["type"] == "json_schema":
            return httpx.Response(400, text="response_format json_schema is not supported")
        return answered("not json") if len(asked) == 2 else answered(explanation("obs:amount.not_fitting_count"))

    context = build_context(profile("orders"), "explain_finding", 1)
    with httpx.Client(transport=httpx.MockTransport(endpoint)) as client:
        outcome = ask(client, CANDIDATE, "explain_finding", context)

    assert [body["response_format"]["type"] for body in asked] == ["json_schema", "json_object", "json_object"]
    assert "JSON Schema" in asked[1]["messages"][0]["content"]
    assert asked[1]["messages"][1] == asked[2]["messages"][1]
    assert (outcome["mode"], outcome["attempts"], outcome["input_tokens"]) == ("json_object", 2, 20)
    assert scored(outcome, context) == {"valid": True, "statements": 3, "cited_validly": 3}


def test_a_statement_citing_an_item_not_sent_counts_against_the_citations() -> None:
    # DRIVN-74/AC-01: valid citations are those of items in the context sent.
    context = build_context(profile("orders"), "explain_finding", 1)
    with httpx.Client(transport=httpx.MockTransport(lambda _: answered(explanation("obs:made.up")))) as client:
        outcome = ask(client, CANDIDATE, "explain_finding", context)

    assert scored(outcome, context) == {"valid": True, "statements": 3, "cited_validly": 1}


def test_two_invalid_answers_score_as_not_schema_valid() -> None:
    # DRIVN-74/AC-01: one retry, no more.
    context = build_context(profile("customers"), "explain_column", "email")
    with httpx.Client(transport=httpx.MockTransport(lambda _: answered('{"means": []}'))) as client:
        outcome = ask(client, CANDIDATE, "explain_column", context)

    assert outcome["attempts"] == 2
    assert scored(outcome, context) == {"valid": False, "statements": 0, "cited_validly": 0}


def test_every_finding_and_column_of_the_fixed_profiles_is_a_case_and_values_go_only_when_asked() -> None:
    # DRIVN-74/AC-01: the same fixed profiles for every candidate.
    found = cases()
    with_values = build_context(profile("orders"), "explain_finding", 1, raw_values=True)

    # 15 findings, the `not_fitting` one again with its values, and 18 columns.
    assert len(found) == 34
    assert {case["action"] for case in found} == {"explain_finding", "explain_column"}
    assert [value["value"] for value in with_values["values"]] == ["n/a", "TBD", "pending"]
    assert "values" not in build_context(profile("orders"), "explain_finding", 1)


def test_a_rejected_key_stops_the_run_instead_of_scoring_the_model() -> None:
    # DRIVN-74/AC-01: a 401 says nothing about the model.
    context = build_context(profile("orders"), "explain_finding", 1)
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(401))) as client:
        with pytest.raises(SystemExit, match="HTTP 401"):
            ask(client, CANDIDATE, "explain_finding", context)


def test_a_rate_limited_or_busy_endpoint_is_waited_out_without_spending_the_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    # DRIVN-74/AC-01: a provider's 429 or 503 says nothing about the model.
    slept: list[float] = []
    monkeypatch.setattr(spike_4a.time, "sleep", slept.append)
    replies = iter([httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(503)])
    context = build_context(profile("orders"), "explain_finding", 1)

    with httpx.Client(transport=httpx.MockTransport(lambda _: next(replies, None) or answered(explanation("finding:1")))) as client:
        outcome = ask(client, CANDIDATE, "explain_finding", context)

    assert "answer" in outcome
    assert outcome["attempts"] == 1
    assert slept == [7.0, 10.0]
