"""PJ に統治の雛形を置く。既にあるファイルは上書きしない。

置いた直後に verify・selftest・run が通る状態にする。最初の成功を見てから
ルールを足していくほうが、空の雛形から書き始めるより続くため。
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from .source import SKIP_DIRS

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

SETTINGS_REL = ".claude/settings.json"

HOOKS = {
    "PreToolUse": [
        {
            "matcher": "Edit|Write|MultiEdit|NotebookEdit",
            "hooks": [{"type": "command", "command": "python -m agent_governance hook protect"}],
        }
    ],
    "Stop": [{"hooks": [{"type": "command", "command": "python -m agent_governance hook gate"}]}],
}

SETTINGS_SNIPPET = (
    f"{SETTINGS_REL} は既にあるので書き換えていません。次の hooks を人が足してください"
    "（既存の hooks と合わせる）:\n\n" + json.dumps({"hooks": HOOKS}, ensure_ascii=False, indent=2)
)

# 秘密情報のチェックを当てる拡張子。PJ に1つでもあるものだけを scope に入れる
# （一致するファイルの無い scope は verify が拒否するため）
SECRET_SCAN_PATTERNS = [
    "**/*.py",
    "**/*.ts",
    "**/*.tsx",
    "**/*.js",
    "**/*.jsx",
    "**/*.mjs",
    "**/*.go",
    "**/*.rb",
    "**/*.java",
    "**/*.kt",
    "**/*.php",
    "**/*.rs",
    "**/*.sh",
]


def _has_file(root: Path, pattern: str) -> bool:
    for path in root.glob(pattern):
        parts = path.relative_to(root).parts
        if path.is_file() and not any(part in SKIP_DIRS for part in parts[:-1]):
            return True
    return False


def detect_scope(root: Path) -> list[str]:
    """秘密情報のチェックを当てる glob のうち、root に一致するファイルがあるもの。

    雛形の governance/checks.py を先に置くので、少なくとも "**/*.py" は残る。
    """
    return [p for p in SECRET_SCAN_PATTERNS if _has_file(root, p)] or ["**/*.py"]


def init(root: Path, tier: int) -> list[str]:
    """段階に必要な雛形を root に置き、置いたファイルの一覧を返す。"""
    base = resources.files("agent_governance") / "templates"
    pending = [
        (name, dest) for name, dest, needed in TEMPLATES if needed <= tier and not (root / dest).exists()
    ]
    # authority.yaml の scope は、checks.py を含む他の雛形を置いた後のファイル構成で決める
    pending.sort(key=lambda item: item[0] == "authority.yaml")

    written: list[str] = []
    for name, dest in pending:
        text = (base / name).read_text(encoding="utf-8").replace("{{TIER}}", str(tier))
        if "{{SCOPE}}" in text:
            text = text.replace("{{SCOPE}}", json.dumps(detect_scope(root)))
        target = root / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        written.append(dest)

    # フックの設定は、init を実行した人が置いたものとして書く。
    # 既にあるなら書き換えない（既存の設定を壊さない）
    settings = root / SETTINGS_REL
    if not settings.exists():
        settings.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps({"hooks": HOOKS}, ensure_ascii=False, indent=2)
        settings.write_text(body + "\n", encoding="utf-8")
        written.append(SETTINGS_REL)
    return written


def settings_message(written: list[str]) -> str:
    """init の後に人へ見せる、フック設定の案内。"""
    if SETTINGS_REL in written:
        return (
            f"{SETTINGS_REL} に Claude Code のフックを書きました。"
            "フックは AI を縛る仕組みなので、以後の変更は人が行ってください。"
        )
    return SETTINGS_SNIPPET
