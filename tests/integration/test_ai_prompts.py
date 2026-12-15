"""The prompts locked by spike 4a and the presets written from its report (DRIVN-75, DRIVN-74/AC-01)."""

import hashlib
import subprocess
from pathlib import Path

import pytest
from ai.presets import PRESETS
from ai.prompt_lock import PROMPT_LOCK

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = ROOT / "packages" / "ai" / "prompts"
REPORT = ROOT / "docs" / "product-research" / "spike-4a.md"


def front_matter_version(text: str) -> int:
    front = text.split("---\n", 2)[1]
    return next(int(line.split(":")[1]) for line in front.splitlines() if line.startswith("prompt_version:"))


@pytest.mark.parametrize("action", ["explain_finding", "explain_column"])
def test_a_prompt_matches_its_locked_version_and_hash(action: str) -> None:
    # DRIVN-74/AC-01, DRIVN-74/AC-27: any wording change must bump prompt_version and the lock together.
    lock = PROMPT_LOCK
    text = (PROMPTS / f"{action}.md").read_bytes()

    assert front_matter_version(text.decode("utf-8")) == lock[action]["prompt_version"]
    assert hashlib.sha256(text).hexdigest() == lock[action]["sha256"], (
        f"{action}.md changed: bump its prompt_version and update packages/ai/prompt_lock.py"
    )


def test_every_preset_is_a_model_that_met_the_bar_in_the_spike_4a_report() -> None:
    # DRIVN-74/AC-01: the presets match the report.
    met = {
        cells[1].strip("`")
        for line in REPORT.read_text(encoding="utf-8").splitlines()
        if line.startswith("| ") and (cells := [cell.strip() for cell in line.strip("|").split("|")])[-1] == "yes"
    }

    assert PRESETS
    assert {preset.model for preset in PRESETS} <= met


def test_git_leaves_the_prompts_line_endings_alone() -> None:
    # A checkout with core.autocrlf on, usual on Windows, would change every prompt's bytes and so its hash.
    listing = subprocess.run(
        ["git", "check-attr", "text", "--", "packages/ai/prompts/explain_finding.md"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )

    assert listing.stdout.strip().endswith("text: unset")
