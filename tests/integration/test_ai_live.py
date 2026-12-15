"""A smoke test against a real endpoint (DRIVN-74/AC-32). Skipped unless one is configured:

    DRIVNX_AI_BASE_URL=... DRIVNX_AI_MODEL=... [DRIVNX_AI_API_KEY=...] uv run pytest -m live
"""

import json
import os

import httpx
import pytest
from ai.context import build_context
from ai.explain import explain
from ai.provider import OpenAICompatible

from ..spike_4a import PROFILES

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not (os.environ.get("DRIVNX_AI_BASE_URL") and os.environ.get("DRIVNX_AI_MODEL")),
        reason="no AI endpoint configured: set DRIVNX_AI_BASE_URL and DRIVNX_AI_MODEL",
    ),
]


def test_a_configured_endpoint_explains_a_finding() -> None:
    profile = json.loads((PROFILES / "orders.json").read_text(encoding="utf-8"))

    with httpx.Client(timeout=120) as client:
        provider = OpenAICompatible(
            os.environ["DRIVNX_AI_BASE_URL"],
            os.environ["DRIVNX_AI_MODEL"],
            client=client,
            api_key=os.environ.get("DRIVNX_AI_API_KEY"),
        )
        explained = explain(provider, "explain_finding", build_context(profile, "explain_finding", 1))

    assert explained.status in ("succeeded", "partially_dropped")
