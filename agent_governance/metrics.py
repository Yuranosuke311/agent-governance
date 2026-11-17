"""成果仮説の計測。「人が手で直した PR の割合」と「revert 率」を期間ごとに集計する。

判断の基準（既定値は仮置き。governance.yaml の hypothesis で変えられる）:
- 手で直した割合 ≤ human_edited_max かつ revert 率 ≤ revert_max → 継続
- 手で直した割合 >  review_rules_over                         → ルール化の対象を見直す
- それ以外                                                    → 様子見
- PR が min_prs 件未満                                        → 判断保留（数が少なすぎる）

手で直した PR には、人が `human-edited` ラベルを付ける。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import yaml

from .config import Project
from .model import load_authority

HUMAN_LABEL = "human-edited"


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
    return result.stdout.strip() if result.returncode == 0 else ""


def _merged_prs(root: Path, since: str, until: str) -> list[dict] | None:
    gh = shutil.which("gh")
    if gh is None:
        return None
    result = subprocess.run(
        [
            gh,
            "pr",
            "list",
            "--state",
            "merged",
            "--search",
            f"merged:{since}..{until}",
            "--limit",
            "1000",
            "--json",
            "number,title,labels,mergedAt",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        return None
    return json.loads(result.stdout or "[]")


def _rules_at(root: Path, rel: str, date: str) -> int | None:
    rev = _git(root, "rev-list", "-1", f"--before={date}", "HEAD")
    if not rev:
        return None
    text = _git(root, "show", f"{rev}:{rel}")
    return len((yaml.safe_load(text) or {}).get("rules", []) or []) if text else 0


def judge(h: dict, total: int, human_ratio: float, revert_ratio: float) -> str:
    if total < h["min_prs"]:
        return "判断保留（PR が少なすぎる）"
    if human_ratio <= h["human_edited_max"] and revert_ratio <= h["revert_max"]:
        return "継続"
    if human_ratio > h["review_rules_over"]:
        return "ルール化の対象を見直す"
    return "様子見"


def collect(project: Project, since: str, until: str) -> dict:
    """期間の指標を集める。gh が使えない PJ では PR 指標を null にする。"""
    prs = _merged_prs(project.root, since, until)
    rules_now = len(load_authority(project.path("authority")).rules)
    rules_before = _rules_at(project.root, project.paths["authority"], since)
    report: dict = {
        "period": {"since": since, "until": until},
        "rules": {
            "now": rules_now,
            "at_since": rules_before,
            "added": None if rules_before is None else rules_now - rules_before,
        },
        "hypothesis": project.hypothesis,
    }
    if prs is None:
        report["prs"] = None
        report["judgement"] = "計測できない（gh が使えないか、GitHub のリポジトリではない）"
        return report
    total = len(prs)
    human = sum(1 for p in prs if any(lb.get("name") == HUMAN_LABEL for lb in p.get("labels", [])))
    reverted = sum(1 for p in prs if p.get("title", "").startswith("Revert"))
    human_ratio = round(human / total, 3) if total else 0.0
    revert_ratio = round(reverted / total, 3) if total else 0.0
    report["prs"] = {
        "merged": total,
        "human_edited": human,
        "reverted": reverted,
        "human_edited_ratio": human_ratio,
        "revert_ratio": revert_ratio,
    }
    report["judgement"] = judge(project.hypothesis, total, human_ratio, revert_ratio)
    return report


def write(project: Project, report: dict) -> Path:
    period = report["period"]
    path = project.path("report").parent / f"metrics-{period['since']}_{period['until']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
