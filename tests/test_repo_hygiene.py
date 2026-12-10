from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "path, needles",
    [
        ("LICENSE", ["Apache License", "Version 2.0, January 2004"]),
        (
            "CONTRIBUTING.md",
            ["## Commit messages", "Conventional Commits", "## AI-assisted contributions"],
        ),
        ("CODE_OF_CONDUCT.md", ["Contributor Covenant"]),
        ("SECURITY.md", ["## Reporting a vulnerability", "7 days"]),
        (".github/pull_request_template.md", ["Conventional Commits"]),
    ],
)
def test_required_file_contains(path, needles):
    text = (ROOT / path).read_text()
    for n in needles:
        assert n in text, f"{path} missing {n!r}"


@pytest.mark.parametrize("form", ["bug.yml", "adapter-request.yml", "new-adapter.yml"])
def test_issue_forms_are_valid(form):
    data = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE" / form).read_text())
    assert {"name", "description", "body"} <= data.keys()


def test_blank_issues_disabled():
    cfg = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE/config.yml").read_text())
    assert cfg["blank_issues_enabled"] is False
