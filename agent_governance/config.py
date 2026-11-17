"""プロジェクトごとの統治設定（governance/governance.yaml）の読み込み。

共通の核は、どの PJ でも同じコードで動く。PJ ごとに違うのは、この設定と
PJ 固有のチェックだけにする。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONFIG_REL = "governance/governance.yaml"

# 改正を人に留保するファイル。AI の編集を PreToolUse フックで拒否する
DEFAULT_DENY = {
    CONFIG_REL: "統治の設定（段階と保護範囲）",
    "governance/constitution.md": "憲法",
    "governance/authority.yaml": "ルールと検証の対応",
    "governance/spec.yaml": "要件と証明の対応",
    "governance/baseline.json": "既知違反の台帳",
    ".github/CODEOWNERS": "レビュー権限の割り当て",
}

# 強める変更は歓迎するが、弱めると統治が空洞化するので人の確認を挟む
DEFAULT_ASK = {
    "governance/checks": "PJ 固有の司法の実装",
    "governance/selftest.yaml": "チェックの検出力の証明",
    ".claude/settings.json": "ガードレールの設定そのもの",
    "eslint.config": "Lint ルールの設定",
}

DEFAULT_HYPOTHESIS = {
    "human_edited_max": 0.2,
    "revert_max": 0.02,
    "review_rules_over": 0.5,
    "min_prs": 10,
}


@dataclass
class Project:
    """1つの PJ の統治設定。パスはすべて PJ の根からの相対で持つ。"""

    root: Path
    tier: int
    paths: dict[str, str]
    checks: list[str] = field(default_factory=list)
    selftest_cases: list[str] = field(default_factory=list)
    rule_id_pattern: str = r"^RULE-[A-Z]+-\d{3}$"
    protect_deny: dict[str, str] = field(default_factory=dict)
    protect_ask: dict[str, str] = field(default_factory=dict)
    gate_marker: str = "agent_governance hook gate"
    protect_marker: str = "agent_governance hook protect"
    ci_marker: str = "agent_governance verify"
    reserved_heading: str = "人に留保する事項"
    eslint_command: list[str] = field(default_factory=lambda: ["npx", "--no-install", "eslint"])
    hypothesis: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_HYPOTHESIS))

    def path(self, key: str) -> Path:
        """設定上の名前（authority など）から絶対パスを返す。"""
        return self.root / self.paths[key]

    def rel(self, path: Path) -> str:
        """絶対パスを PJ の根からの相対（/ 区切り）にする。根の外ならそのまま返す。"""
        try:
            return path.resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return path.as_posix()


DEFAULT_PATHS = {
    "authority": "governance/authority.yaml",
    "spec": "governance/spec.yaml",
    "baseline": "governance/baseline.json",
    "constitution": "governance/constitution.md",
    "report": "governance/reports/latest.json",
    "agents": ".claude/agents",
    "settings": ".claude/settings.json",
    "workflows": ".github/workflows",
    "issue_runner": ".claude/skills/issue-runner/SKILL.md",
}


def find_root(start: Path) -> Path | None:
    """start から親を辿り、governance/governance.yaml を持つ最初のディレクトリを返す。

    フックの置き場所から根を決めると、git worktree の中を守れない。
    設定ファイルの在りかを根の目印にする。
    """
    start = start.resolve()
    for candidate in [start, *start.parents]:
        if (candidate / CONFIG_REL).is_file():
            return candidate
    return None


def load_project(root: Path) -> Project:
    """PJ の根から設定を読む。

    Args:
        root: governance/governance.yaml を持つディレクトリ

    Returns:
        既定値を補った Project

    Raises:
        FileNotFoundError: 設定ファイルが無い場合
        ValueError: tier が 1〜3 でない場合
    """
    raw = yaml.safe_load((root / CONFIG_REL).read_text(encoding="utf-8")) or {}
    tier = int(raw.get("tier", 1))
    if tier not in (1, 2, 3):
        raise ValueError(f"{CONFIG_REL}: tier は 1〜3 のいずれか（今は {tier}）")

    protect = raw.get("protect", {}) or {}
    hooks = raw.get("hooks", {}) or {}
    project = Project(
        root=root.resolve(),
        tier=tier,
        paths={**DEFAULT_PATHS, **(raw.get("paths", {}) or {})},
        checks=list(raw.get("checks", []) or []),
        selftest_cases=list(raw.get("selftest_cases", []) or []),
        protect_deny={**DEFAULT_DENY, **(protect.get("deny", {}) or {})},
        protect_ask={**DEFAULT_ASK, **(protect.get("ask", {}) or {})},
        hypothesis={**DEFAULT_HYPOTHESIS, **(raw.get("hypothesis", {}) or {})},
    )
    if "rule_id_pattern" in raw:
        project.rule_id_pattern = raw["rule_id_pattern"]
    for key in ("gate_marker", "protect_marker"):
        if key in hooks:
            setattr(project, key, hooks[key])
    for key in ("ci_marker", "reserved_heading"):
        if key in raw:
            setattr(project, key, raw[key])
    if "eslint_command" in raw:
        project.eslint_command = list(raw["eslint_command"])
    return project
