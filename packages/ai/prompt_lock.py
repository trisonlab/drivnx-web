"""The prompt versions spike 4a locked (spec DRIVN-74), each with its file's SHA-256. A test fails on any change to a
prompt file until its `prompt_version` and this lock are bumped together."""

PROMPT_LOCK = {
    "explain_column": {
        "prompt_version": 3,
        # pragma: allowlist nextline secret
        "sha256": "88b569774d68d3ddc994dc7ea2bb8d6b89eb378c4e887d4aa67b29f64e6cdad9",
    },
    "explain_finding": {
        "prompt_version": 3,
        # pragma: allowlist nextline secret
        "sha256": "e8e60ce209fa1be69f2803232abef343c036ad321c86c6f254036992ea9669c7",
    },
}
