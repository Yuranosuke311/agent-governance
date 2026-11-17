"""PJ に統治の雛形を置く。既にあるファイルは上書きしない。"""

from __future__ import annotations

from importlib import resources
from pathlib import Path

# (雛形, 置き先, 必要になる段階)
TEMPLATES = [
    ("governance.yaml", "governance/governance.yaml", 1),
    ("authority.yaml", "governance/authority.yaml", 1),
    ("baseline.json", "governance/baseline.json", 1),
    ("selftest.yaml", "governance/selftest.yaml", 1),
    ("checks.py", "governance/checks.py", 1),
    ("constitution.md", "governance/constitution.md", 1),
    ("governance.yml", ".github/workflows/governance.yml", 1),
    ("pull_request_template.md", ".github/pull_request_template.md", 1),
    ("spec.yaml", "governance/spec.yaml", 3),
    ("issue-runner.md", ".claude/skills/issue-runner/SKILL.md", 3),
    ("judiciary-semantic.md", ".claude/agents/judiciary-semantic.md", 3),
]

SETTINGS_SNIPPET = """\
.claude/settings.json に次のフックを足してください（既存の hooks と合わせる）:

  "hooks": {
    "PreToolUse": [{"matcher": "Edit|Write|MultiEdit|NotebookEdit",
      "hooks": [{"type": "command", "command": "python -m agent_governance hook protect"}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "python -m agent_governance hook gate"}]}]
  }
"""


def init(root: Path, tier: int) -> list[str]:
    """段階に必要な雛形を root に置き、置いたファイルの一覧を返す。"""
    base = resources.files("agent_governance") / "templates"
    written: list[str] = []
    for name, dest, needed in TEMPLATES:
        if needed > tier:
            continue
        target = root / dest
        if target.exists():
            continue
        text = (base / name).read_text(encoding="utf-8").replace("{{TIER}}", str(tier))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        written.append(dest)
    return written
