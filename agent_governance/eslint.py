"""ESLint を司法として使うための薄い橋渡し。

Lint ルールは「教訓を決定論的な制約に落とす」一番安い手段。authority.yaml の
ルールに ESLint のルール名を紐づけ、違反にルール ID を付けて報告する。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .model import Finding

CHUNK = 80  # Windows のコマンドライン長の上限を超えないよう分けて渡す
TIMEOUT_S = 600


class LintError(RuntimeError):
    """ESLint 自体が動かなかった（設定の誤り・未インストールなど）。"""


def _resolve(command: list[str]) -> list[str]:
    exe = shutil.which(command[0])
    return [exe or command[0], *command[1:]]


def _parse(stdout: str, root: Path, rules: set[str]) -> list[Finding]:
    try:
        results = json.loads(stdout or "[]")
    except json.JSONDecodeError as exc:
        raise LintError(f"ESLint の出力を読めない: {stdout[:200]}") from exc
    findings: list[Finding] = []
    for result in results:
        try:
            rel = Path(result["filePath"]).resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            rel = Path(result["filePath"]).as_posix()
        for message in result.get("messages", []):
            if message.get("fatal"):
                raise LintError(f"{rel}: {message.get('message')}")
            rule = message.get("ruleId")
            if rule not in rules:
                continue
            findings.append(
                Finding(
                    check=f"lint:{rule}",
                    path=rel,
                    line=int(message.get("line", 0) or 0),
                    symbol=rule,
                    subject=message.get("message", ""),
                    message=message.get("message", ""),
                )
            )
    return findings


def _run(command: list[str], root: Path, stdin: str | None = None) -> str:
    try:
        result = subprocess.run(
            _resolve(command),
            cwd=root,
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise LintError(f"ESLint を起動できない: {exc}") from exc
    # 0 = 違反なし / 1 = 違反あり / 2 = 設定の誤りなど
    if result.returncode not in (0, 1):
        raise LintError((result.stderr or result.stdout).strip()[:500])
    return result.stdout


def lint_files(command: list[str], root: Path, files: list[str], rules: set[str]) -> list[Finding]:
    """files を ESLint にかけ、rules に含まれるルールの違反だけを返す。"""
    findings: list[Finding] = []
    for start in range(0, len(files), CHUNK):
        chunk = files[start : start + CHUNK]
        args = [*command, "--format", "json", "--no-warn-ignored", *chunk]
        findings.extend(_parse(_run(args, root), root, rules))
    return findings


def lint_source(command: list[str], root: Path, filename: str, source: str, rule: str) -> list[Finding]:
    """断片を標準入力で ESLint にかける（selftest 用）。filename で設定の適用範囲が決まる。"""
    args = [*command, "--format", "json", "--stdin", "--stdin-filename", filename]
    return _parse(_run(args, root, stdin=source), root, {rule})
