"""Keep the library used in CI aligned with Home Assistant."""

import json
from pathlib import Path


def test_sagecoffee_pin_matches_manifest() -> None:
    """Dependabot updates the test requirements independently of the HA manifest."""
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads(
        (root / "custom_components/sagecoffee/manifest.json").read_text()
    )
    requirements = (root / "requirements-test.txt").read_text().splitlines()
    library = [line for line in requirements if line.startswith("sagecoffee==")]
    assert len(library) == 1
    assert library[0] in manifest["requirements"]
