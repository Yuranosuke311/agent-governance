"""テスト用の小さな PJ を tmp_path に組み立てる。"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest

CHECKS_PY = """
from agent_governance import CheckContext, Finding

def no_print(ctx: CheckContext) -> list[Finding]:
    out = []
    for rel, text in ctx.texts():
        for i, line in enumerate(text.splitlines(), start=1):
            if "print(" in line:
                out.append(Finding("no_print", rel, i, "print を使わない", "print", line.strip()))
    return out

CHECKS = {"no_print": no_print}
"""

AUTHORITY = """
version: 1
rules:
  - id: RULE-LOG-001
    title: print を使わない
    authority: governance/constitution.md#第2条
    rationale: ログは logger に出す
    scope: ["src/*.py"]
    enforced_by:
      - kind: deterministic
        check: no_print
"""

SELFTEST = """
cases:
  - check: no_print
    label: print を検出する
    should_flag: true
    source: "print('x')\\n"
  - check: no_print
    label: logger は検出しない
    should_flag: false
    source: "logger.info('x')\\n"
"""

SETTINGS = {
    "hooks": {
        "PreToolUse": [
            {"hooks": [{"type": "command", "command": "python -m agent_governance hook protect"}]}
        ],
        "Stop": [{"hooks": [{"type": "command", "command": "python -m agent_governance hook gate"}]}],
    }
}


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return path


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """段階2の要件をすべて満たす最小の PJ。"""
    write(
        tmp_path,
        "governance/governance.yaml",
        """
        version: 1
        tier: 2
        checks: [governance/checks.py]
        selftest_cases: [governance/selftest.yaml]
    """,
    )
    write(tmp_path, "governance/checks.py", CHECKS_PY)
    write(tmp_path, "governance/authority.yaml", AUTHORITY)
    write(tmp_path, "governance/selftest.yaml", SELFTEST)
    write(tmp_path, "governance/constitution.md", "# 憲法\n\n## 第2条\n\n検証を持たないルールは無い。\n")
    write(tmp_path, "governance/baseline.json", json.dumps({"version": 1, "entries": []}))
    write(tmp_path, ".claude/settings.json", json.dumps(SETTINGS))
    write(
        tmp_path, ".github/workflows/governance.yml", "steps:\n  - run: python -m agent_governance verify\n"
    )
    write(tmp_path, "src/app.py", "logger.info('ok')\n")
    return tmp_path
