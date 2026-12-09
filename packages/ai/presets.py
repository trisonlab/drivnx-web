"""The recommended presets (spec DRIVN-74): the models that met spike 4a's bar, as `docs/product-research/spike-4a.md`
records them. A test holds this list to that report. Changing it needs a release. Any other endpoint and model is a
custom entry, labelled "Not evaluated by DrivnX"."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Preset:
    label: str
    base_url: str
    model: str
    mode: str  # "external" or "local"
    policy_url: str


# No local model met the bar (spike 4a), so there is no local preset yet: a local endpoint is a custom entry.
PRESETS: tuple[Preset, ...] = (
    Preset(
        label="Gemini 3.5 Flash-Lite",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        model="gemini-3.5-flash-lite",
        mode="external",
        policy_url="https://ai.google.dev/gemini-api/terms",
    ),
)
