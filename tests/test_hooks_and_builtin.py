from __future__ import annotations

from pathlib import Path

import pytest
from conftest import write

from agent_governance.builtin_checks import BUILTIN_CASES, no_hardcoded_secrets
from agent_governance.hooks import protect
from agent_governance.metrics import judge
from agent_governance.source import CheckContext, SourceIndex


def _edit(path: Path) -> dict:
    return {"tool_name": "Edit", "tool_input": {"file_path": str(path)}}


def _decision(result: dict | None) -> str | None:
    return None if result is None else result["hookSpecificOutput"]["permissionDecision"]


def test_protect_denies_legislation(project_root: Path, monkeypatch) -> None:
    monkeypatch.delenv("GOVERNANCE_HUMAN", raising=False)
    assert _decision(protect(_edit(project_root / "governance/authority.yaml"))) == "deny"
    assert _decision(protect(_edit(project_root / "governance/governance.yaml"))) == "deny"


def test_protect_asks_for_checks_and_allows_product_code(project_root: Path) -> None:
    assert _decision(protect(_edit(project_root / "governance/checks.py"))) == "ask"
    assert protect(_edit(project_root / "src/app.py")) is None


def test_protect_allows_human_override(project_root: Path, monkeypatch) -> None:
    monkeypatch.setenv("GOVERNANCE_HUMAN", "1")
    assert protect(_edit(project_root / "governance/authority.yaml")) is None


def test_protect_ignores_files_outside_governed_projects(tmp_path: Path) -> None:
    assert protect(_edit(tmp_path / "elsewhere/authority.yaml")) is None


@pytest.mark.parametrize("case", BUILTIN_CASES, ids=lambda c: c["label"])
def test_builtin_secret_cases(tmp_path: Path, case: dict) -> None:
    write(tmp_path, case["filename"], case["source"])
    findings = no_hardcoded_secrets(CheckContext(index=SourceIndex(tmp_path), files=[case["filename"]]))
    assert bool(findings) is case["should_flag"]


def test_secret_value_is_not_reported_in_plain_text(tmp_path: Path) -> None:
    write(tmp_path, "a.py", 'TOKEN = "q8w7e6r5t4y3u2i1"\n')
    findings = no_hardcoded_secrets(CheckContext(index=SourceIndex(tmp_path), files=["a.py"]))
    assert findings and "q8w7e6r5t4y3u2i1" not in findings[0].subject + findings[0].message


@pytest.mark.parametrize(
    ("total", "human", "revert", "expected"),
    [
        (5, 0.0, 0.0, "判断保留（PR が少なすぎる）"),
        (40, 0.1, 0.01, "継続"),
        (40, 0.6, 0.0, "ルール化の対象を見直す"),
        (40, 0.3, 0.0, "様子見"),
    ],
)
def test_metrics_judgement(total: int, human: float, revert: float, expected: str) -> None:
    h = {"human_edited_max": 0.2, "revert_max": 0.02, "review_rules_over": 0.5, "min_prs": 10}
    assert judge(h, total, human, revert) == expected
