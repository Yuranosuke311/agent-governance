"""統治の段階。PJ の重さに合わせて選び、段階ごとの要件を verify で強制する。

全 PJ に同じ重さを課すと、小さい PJ では運用が回らなくなる。段階は上ほど重く、
下の段階の要件をすべて含む。
"""

from __future__ import annotations

from .config import Project
from .model import Authority

TIERS = {
    1: {
        "name": "軽量",
        "for": "個人の試作・学習用。外部に影響しない",
        "requires": [
            "authority.yaml に検証つきのルールが1件以上ある",
            "Stop フックで司法審査を強制している（.claude/settings.json）",
            "CI で verify・selftest・run を走らせている",
        ],
    },
    2: {
        "name": "標準",
        "for": "公開している・利用者のデータを持つ",
        "requires": [
            "段階1のすべて",
            "PreToolUse フックで立法ファイルを AI の編集から守っている",
            "決定性チェックと Lint ルールのすべてに、検出するケースと沈黙するケースが両方ある",
        ],
    },
    3: {
        "name": "対外接触",
        "for": "実在の相手に連絡する・お金や法令が絡む",
        "requires": [
            "段階2のすべて",
            "憲法に人へ留保する事項の節がある",
            "spec.yaml で要件と証明を対応づけている（証明率を毎回表示する）",
            "issue-runner のスキルがある（ラベルで状態を持つ自動処理）",
        ],
    },
}


def _contains(project: Project, rel_dir_or_file: str, marker: str) -> bool:
    target = project.root / rel_dir_or_file
    files = sorted(target.glob("*.y*ml")) if target.is_dir() else [target]
    return any(f.is_file() and marker in f.read_text(encoding="utf-8") for f in files)


def tier_errors(project: Project, authority: Authority, cases: list) -> list[str]:
    """選んだ段階の要件のうち、満たしていないものを返す。

    Args:
        project: PJ の設定
        authority: 読み込んだルール
        cases: selftest のケース（check・should_flag 属性を持つもの）
    """
    errors: list[str] = []
    tag = f"段階{project.tier}（{TIERS[project.tier]['name']}）"

    if not authority.rules:
        errors.append(f"{tag}: authority.yaml にルールが1件も無い")
    if not _contains(project, project.paths["settings"], project.gate_marker):
        errors.append(f"{tag}: {project.paths['settings']} に Stop フック（{project.gate_marker}）が無い")
    if not _contains(project, project.paths["workflows"], project.ci_marker):
        errors.append(f"{tag}: {project.paths['workflows']} に CI（{project.ci_marker}）が無い")
    if project.tier < 2:
        return errors

    if not _contains(project, project.paths["settings"], project.protect_marker):
        errors.append(
            f"{tag}: {project.paths['settings']} に PreToolUse フック（{project.protect_marker}）が無い"
        )
    polarity: dict[str, set[bool]] = {}
    for case in cases:
        polarity.setdefault(case.check, set()).add(bool(case.should_flag))
    for check_id in authority.ids_of_kind("deterministic") + authority.ids_of_kind("lint"):
        missing = {True, False} - polarity.get(check_id, set())
        if missing:
            which = "検出するケース" if True in missing else "沈黙するケース"
            errors.append(f"{tag}: `{check_id}` に{which}が無い（検出力が片側しか証明されていない）")
    if project.tier < 3:
        return errors

    constitution = project.path("constitution")
    if not constitution.is_file():
        errors.append(f"{tag}: 憲法 {project.paths['constitution']} が無い")
    elif project.reserved_heading not in constitution.read_text(encoding="utf-8"):
        errors.append(f"{tag}: 憲法に「{project.reserved_heading}」の節が無い")
    if not project.path("spec").is_file():
        errors.append(f"{tag}: 仕様 {project.paths['spec']} が無い")
    if not project.path("issue_runner").is_file():
        errors.append(f"{tag}: issue-runner のスキル {project.paths['issue_runner']} が無い")
    return errors


def describe() -> str:
    lines: list[str] = []
    for tier, info in TIERS.items():
        lines.append(f"段階{tier}（{info['name']}）— {info['for']}")
        lines.extend(f"  - {r}" for r in info["requires"])
    return "\n".join(lines)
