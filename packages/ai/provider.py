"""One way to ask any OpenAI-compatible endpoint for a structured answer (ADR 0014 decisions 1 and 6), and a fake that
replays recorded replies so no test contacts an endpoint (spec DRIVN-74)."""

import json
from collections.abc import Iterable
from typing import Any, Protocol

import httpx


class Provider(Protocol):
    def answer(self, system: str, user: str, action: str, schema: dict[str, Any]) -> str:
        """The model's reply to one request for JSON matching `schema`, as text: the validator judges it."""
        ...


def for_endpoints(schema: Any) -> Any:
    """The schema without the keywords strict structured output refuses. The validator still checks them."""
    if isinstance(schema, dict):
        return {key: for_endpoints(value) for key, value in schema.items() if key not in ("minLength", "minItems", "title")}
    if isinstance(schema, list):
        return [for_endpoints(value) for value in schema]
    return schema


class OpenAICompatible:
    """`POST {base_url}/chat/completions`, asking for `json_schema` output. An endpoint that refuses it is asked the
    same way with `json_object` and the schema in the prompt, from then on: that is not the retry."""

    def __init__(self, base_url: str, model: str, *, client: httpx.Client, api_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.mode = "json_schema"
        self._client = client
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    def answer(self, system: str, user: str, action: str, schema: dict[str, Any]) -> str:
        shape = for_endpoints(schema)
        while True:
            if self.mode == "json_schema":
                response_format: dict[str, Any] = {
                    "type": "json_schema",
                    "json_schema": {"name": action, "schema": shape, "strict": True},
                }
                instructions = system
            else:
                response_format = {"type": "json_object"}
                instructions = f"{system}\n\nYour answer must be JSON matching this JSON Schema:\n{json.dumps(shape)}"
            response = self._client.post(
                f"{self.base_url}/chat/completions",
                json={
                    "model": self.model,
                    "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": user}],
                    "response_format": response_format,
                },
                headers=self._headers,
            )
            if response.status_code == 400 and self.mode == "json_schema" and "response_format" in response.text:
                self.mode = "json_object"
                continue
            response.raise_for_status()
            return response.json()["choices"][0]["message"].get("content") or ""


class FakeProvider:
    """Replies with `replies` in order and keeps each request it was given."""

    def __init__(self, replies: Iterable[str]) -> None:
        self._replies = iter(replies)
        self.requests: list[tuple[str, str]] = []

    def answer(self, system: str, user: str, action: str, schema: dict[str, Any]) -> str:
        self.requests.append((system, user))
        return next(self._replies)
