"""Asking for an explanation: one retry for an answer invalid as a whole, then a failure (DRIVN-76, ADR 0016)."""

import json

import httpx
from ai.context import build_context
from ai.explain import explain
from ai.provider import FakeProvider, OpenAICompatible

from ..spike_4a import PROFILES

INVALID = '{"means": []}'


def context() -> dict:
    profile = json.loads((PROFILES / "orders.json").read_text(encoding="utf-8"))
    return build_context(profile, "explain_finding", 1)


def valid(*extra_cites: str) -> str:
    statement = {"text": "78 amounts don't fit.", "cites": ["obs:amount.not_fitting_count"]}
    return json.dumps({
        "means": [statement, *({"text": "More.", "cites": [cite]} for cite in extra_cites)],
        "why_it_matters": [statement],
        "check_next": [statement],
        "patterns": [],
        "confidence": {"band": "medium", "reason": "The count is exact."},
    })


def test_an_answer_invalid_as_a_whole_is_asked_for_once_more_with_the_same_context() -> None:
    # DRIVN-74/AC-22
    provider = FakeProvider([INVALID, valid()])

    explained = explain(provider, "explain_finding", context())

    assert explained.status == "succeeded"
    assert explained.attempts == 2
    assert explained.answer is not None
    first, second = provider.requests
    assert first == second


def test_two_answers_invalid_as_a_whole_fail_and_show_nothing() -> None:
    # DRIVN-74/AC-22
    provider = FakeProvider([INVALID, INVALID, valid()])

    explained = explain(provider, "explain_finding", context())

    assert explained.status == "failed"
    assert explained.answer is None
    assert len(provider.requests) == 2


def test_an_answer_with_items_dropped_is_shown_as_partially_dropped() -> None:
    # DRIVN-74/AC-21: the status DRIVN-79 records.
    explained = explain(FakeProvider([valid("finding:9")]), "explain_finding", context())

    assert explained.status == "partially_dropped"
    assert explained.dropped == 1
    assert explained.attempts == 1


def test_an_endpoint_refusing_json_schema_is_asked_with_json_object_and_still_retried_only_once() -> None:
    # DRIVN-74/AC-22: "including from an endpoint that refused json_schema".
    sent: list[dict] = []

    def endpoint(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append(body)
        if body["response_format"]["type"] == "json_schema":
            return httpx.Response(400, json={"error": {"message": "response_format json_schema is not supported"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": INVALID}}]})

    with httpx.Client(transport=httpx.MockTransport(endpoint)) as client:
        provider = OpenAICompatible("http://127.0.0.1:11434/v1", "a-model", client=client)
        explained = explain(provider, "explain_finding", context())

    assert explained.status == "failed"
    assert [body["response_format"]["type"] for body in sent] == ["json_schema", "json_object", "json_object"]
    assert "JSON Schema" in sent[1]["messages"][0]["content"]
    assert sent[1]["messages"][1] == sent[2]["messages"][1] == sent[0]["messages"][1]
