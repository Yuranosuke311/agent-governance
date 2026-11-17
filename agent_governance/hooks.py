"""Claude Code のフック。どちらも標準入力の JSON を読み、判定を標準出力に返す。

- protect（PreToolUse）: 立法ファイルの AI による編集を機械的に拒否する
- gate（Stop）:          司法審査を通っていない変更を「完了」にさせない

フックの不具合で作業を壊さないよう、入力が読めないときは素通しする。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .config import Project, find_root, load_project
from .model import load_authority
from .registry import load_registry
from .run import build_report, run_checks

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
HUMAN_ENV = "GOVERNANCE_HUMAN"


def read_payload() -> dict:
    """stdin の JSON。BOM 付きで渡る環境があるので剥がしてから読む。"""
    try:
        raw = sys.stdin.read().lstrip("﻿").strip()
        return json.loads(raw) if raw else {}
    except (json.JSONDecodeError, ValueError, OSError):
        return {}


def protect_decision(project: Project, rel: str) -> tuple[str, str] | None:
    """編集先の相対パスに対する判定（"deny" / "ask" と理由）。対象外なら None。"""
    if rel in project.protect_deny:
        if os.environ.get(HUMAN_ENV) == "1":
            return None
        return "deny", (
            f"{rel} は{project.protect_deny[rel]}にあたり、改正は人に留保されている。\n"
            "AI はこのファイルを編集できない。変えるべきだと判断したら、変更せずに理由を報告し、"
            "rule_change の issue として提案すること。"
        )
    for prefix, why in project.protect_ask.items():
        if rel == prefix or rel.startswith(prefix):
            return "ask", (
                f"{rel} は{why}。人の確認が要る。\n"
                "検証を追加・強化する変更なら承認されるはず。緩和・削除ならその理由を明示すること。"
            )
    return None


def protect(payload: dict) -> dict | None:
    if payload.get("tool_name") not in EDIT_TOOLS:
        return None
    raw_path = (payload.get("tool_input") or {}).get("file_path", "")
    if not raw_path:
        return None
    path = Path(raw_path).resolve()
    root = find_root(path.parent)
    if root is None:
        return None  # 統治の外のファイル
    decision = protect_decision(load_project(root), path.relative_to(root).as_posix())
    if decision is None:
        return None
    kind, reason = decision
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": kind,
            "permissionDecisionReason": reason,
        }
    }


def changed_files(root: Path) -> list[str]:
    """作業ツリーで変更のあったファイル（未追跡を含む）。"""
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=all"],
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    files: list[str] = []
    for line in result.stdout.splitlines() if result.returncode == 0 else []:
        path = line[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        path = path.strip('"')
        if (root / path).is_file():
            files.append(path)
    return files


def gate(payload: dict, cwd: Path) -> dict | None:
    # 一度止めた後の再停止は通す（無限ループの防止）
    if payload.get("stop_hook_active"):
        return None
    root = find_root(cwd)
    if root is None:
        return None
    changed = changed_files(root)
    if not changed:
        return None
    try:
        project = load_project(root)
        authority = load_authority(project.path("authority"))
        findings = run_checks(project, authority, load_registry(project), restrict=changed)
        report = build_report(project, authority, findings, full_scan=False)
    except Exception as exc:  # noqa: BLE001 — 統治側の不具合で作業を止めない
        print(f"[governance] 司法審査を実行できなかった: {exc}", file=sys.stderr)
        return None
    new = report["new_findings"]
    if not new:
        return None
    lines = [f"司法審査で新規違反 {len(new)} 件。修正するか、なぜ違反にならないかを説明すること。", ""]
    for f in new:
        lines.append(f"[{','.join(f['rules']) or '-'}] {f['path']}:{f['line']} {f['symbol']}")
        lines.extend(f"  {m}" for m in f["message"].splitlines())
    lines += [
        "",
        f"ルールの根拠は {project.paths['authority']} にある。",
        "直せない場合は baseline に追記せず、issue を立てて人の判断を待つこと。",
    ]
    return {"decision": "block", "reason": "\n".join(lines)}


def main(name: str) -> int:
    payload = read_payload()
    if not payload:
        return 0
    result = protect(payload) if name == "protect" else gate(payload, Path(payload.get("cwd") or os.getcwd()))
    if result is not None:
        print(json.dumps(result, ensure_ascii=False))
    return 0
