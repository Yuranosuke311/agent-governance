"""統治グラフの検査 —「書かれている」を「効いている」に強制する。

検証を持たないルール、実体の無いチェック、どのルールにも使われないチェックを落とす。
段階ごとの要件（tiers.py）と仕様の証明率（spec.py）もここから呼ぶ。

終了コード: 0 = 健全 / 1 = 不整合あり
"""

from __future__ import annotations

import re

from .config import Project
from .model import Authority, Enforcement, Rule, load_baseline
from .registry import Registry
from .source import SourceIndex


def _verify_authority_ref(project: Project, rule: Rule, where: str) -> list[str]:
    """ルールの由来（path#anchor）を機械的に辿れること。"""
    if "#" not in rule.authority:
        return [f"{where}: authority が「ファイル#見出し」の形式でない"]
    path_part, anchor = rule.authority.split("#", 1)
    target = project.root / path_part
    if not target.is_file():
        return [f"{where}: authority の参照先 {path_part} が無い"]
    if anchor not in target.read_text(encoding="utf-8"):
        return [f"{where}: {path_part} に「{anchor}」が見つからない"]
    return []


def _verify_enforcement(project: Project, registry: Registry, e: Enforcement, where: str) -> list[str]:
    if e.kind == "deterministic":
        if not e.check:
            return [f"{where}: deterministic に check が無い"]
        if e.check not in registry.checks:
            return [f"{where}: check `{e.check}` の実体が無い（書かれているだけで効いていない）"]
        return []
    if e.kind == "lint":
        if e.tool != "eslint":
            return [f"{where}: lint の tool は今は eslint だけを扱う（{e.tool}）"]
        if not e.rule or not e.config:
            return [f"{where}: lint に rule と config が要る"]
        config = project.root / e.config
        if not config.is_file():
            return [f"{where}: Lint の設定 {e.config} が無い"]
        if e.rule not in config.read_text(encoding="utf-8"):
            return [
                f"{where}: {e.config} で `{e.rule}` が有効になっていない（書かれているだけで効いていない）"
            ]
        return []
    if e.kind == "command":
        return [] if e.command.strip() else [f"{where}: command が空"]
    if e.kind == "semantic":
        errors = []
        if not e.agent:
            errors.append(f"{where}: semantic に agent が無い")
        elif not (project.path("agents") / f"{e.agent}.md").is_file():
            errors.append(f"{where}: エージェント定義 {project.paths['agents']}/{e.agent}.md が無い")
        if not e.criterion.strip():
            errors.append(f"{where}: semantic の criterion が空。判定基準の無い意味判定は再現しない")
        return errors
    return [f"{where}: enforced_by.kind が deterministic / lint / command / semantic のいずれでもない"]


def verify_rules(project: Project, authority: Authority, registry: Registry) -> list[str]:
    errors: list[str] = []
    index = SourceIndex(project.root)
    id_pattern = re.compile(project.rule_id_pattern)
    seen: set[str] = set()
    for rule in authority.rules:
        where = f"authority[{rule.id or '(id なし)'}]"
        if not id_pattern.match(rule.id):
            errors.append(f"{where}: id が {project.rule_id_pattern} に合わない")
        if rule.id in seen:
            errors.append(f"{where}: id が重複している")
        seen.add(rule.id)
        if not rule.title:
            errors.append(f"{where}: title が空")
        if not rule.rationale.strip():
            errors.append(f"{where}: rationale が空（なぜそのルールなのか無しでは判定できない）")
        errors += _verify_authority_ref(project, rule, where)
        if not rule.scope:
            errors.append(f"{where}: scope が空（どこに効くのか不明なルールは効かない）")
        for pattern in rule.scope:
            if not index.files([pattern], exclude=rule.exclude):
                errors.append(f"{where}: scope `{pattern}` に一致するファイルが無い")
        if not rule.enforced_by:
            errors.append(f"{where}: enforced_by が空。検証を持たないルールは登録できない")
        for enforcement in rule.enforced_by:
            errors += _verify_enforcement(project, registry, enforcement, where)

    # PJ が登録したのに誰も参照していないチェック＝統治の外にある死んだ検証
    for check_id in sorted(registry.project_checks):
        if not authority.rules_for_check(check_id):
            errors.append(f"registry[{check_id}]: どのルールからも参照されていない")
    return errors


def verify_baseline(project: Project, registry: Registry) -> list[str]:
    errors: list[str] = []
    for entry in load_baseline(project.path("baseline")):
        label = f"baseline[{entry.get('check')}/{entry.get('subject')}]"
        check = str(entry.get("check", ""))
        if not (check in registry.checks or check.startswith(("lint:", "command:"))):
            errors.append(f"{label}: check が登録されていない")
        path = entry.get("path", "")
        if not path or not (project.root / path).exists():
            errors.append(f"{label}: path `{path}` が無い")
        if not isinstance(entry.get("issue"), int):
            errors.append(f"{label}: issue 番号（int）が無い。見逃す判断は追跡できなければならない")
        if not entry.get("symbol") or not entry.get("subject"):
            errors.append(f"{label}: symbol / subject が無い（行番号に依存しない同定ができない）")
    return errors
