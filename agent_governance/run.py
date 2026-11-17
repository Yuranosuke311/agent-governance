"""司法レイヤーの実行。決定性チェック・Lint・コマンドをまとめて審査する。

終了コード: 0 = 新規違反なし / 1 = 新規違反あり、または baseline が陳腐化
"""

from __future__ import annotations

import json
import shutil
import subprocess

from .config import Project
from .eslint import LintError, lint_files
from .model import Authority, Finding, as_finding, baseline_key, command_id, load_baseline
from .registry import Registry
from .source import CheckContext, SourceIndex

COMMAND_TIMEOUT_S = 900


def _registry_missing(project: Project, check_id: str) -> Finding:
    return Finding(
        check=check_id,
        path=project.paths["authority"],
        line=1,
        symbol="registry",
        subject=check_id,
        message=f"check `{check_id}` の実体が無い（ルールが書かれているだけで効いていない）",
    )


def _run_deterministic(project, authority, registry, index) -> list[Finding]:
    findings: list[Finding] = []
    for check_id in authority.ids_of_kind("deterministic"):
        fn = registry.checks.get(check_id)
        if fn is None:
            findings.append(_registry_missing(project, check_id))
            continue
        scope, exclude = authority.scope_for(check_id), authority.exclude_for(check_id)
        files = index.files(scope, exclude=exclude)
        if files:
            ctx = CheckContext(index=index, files=files, scope=scope, exclude=exclude)
            findings.extend(as_finding(f) for f in fn(ctx))
    return findings


def _run_lint(project: Project, authority: Authority, index: SourceIndex) -> list[Finding]:
    lint_ids = authority.ids_of_kind("lint")
    files: list[str] = []
    for lint_id in lint_ids:
        for rel in index.files(authority.scope_for(lint_id), exclude=authority.exclude_for(lint_id)):
            if rel not in files:
                files.append(rel)
    if not files:
        return []
    rules = {lint_id.removeprefix("lint:") for lint_id in lint_ids}
    try:
        found = lint_files(project.eslint_command, project.root, files, rules)
    except LintError as exc:
        return [Finding("lint", project.paths["authority"], 1, f"ESLint が動かない: {exc}", "eslint", "run")]
    # 同じ Lint ルールでも、そのファイルを scope に持つルールの違反だけを残す
    scoped = {
        lint_id: set(index.files(authority.scope_for(lint_id), exclude=authority.exclude_for(lint_id)))
        for lint_id in lint_ids
    }
    return [f for f in found if f.path in scoped.get(f.check, set())]


def _run_commands(project: Project, authority: Authority, index: SourceIndex) -> list[Finding]:
    findings: list[Finding] = []
    for rule in authority.rules:
        for i, enforcement in enumerate(rule.of_kind("command")):
            # 変更ファイルだけの審査なら、そのルールの範囲に触れたときだけ走らせる
            if index.restrict is not None and not index.files(rule.scope, exclude=rule.exclude):
                continue
            cid = command_id(rule.id, i)
            parts = enforcement.command.split()
            exe = shutil.which(parts[0]) or parts[0]
            try:
                result = subprocess.run(
                    [exe, *parts[1:]],
                    cwd=project.root,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=COMMAND_TIMEOUT_S,
                )
                ok, output = result.returncode == 0, (result.stdout + result.stderr).strip()
            except (OSError, subprocess.SubprocessError) as exc:
                ok, output = False, f"起動できない: {exc}"
            if not ok:
                tail = "\n".join(output.splitlines()[-15:])
                message = f"`{enforcement.command}` が失敗した\n{tail}"
                findings.append(
                    Finding(cid, project.paths["authority"], 1, message, rule.id, enforcement.command)
                )
    return findings


def run_checks(
    project: Project, authority: Authority, registry: Registry, restrict: list[str] | None = None
) -> list[Finding]:
    """全種類の検証を走らせ、違反を集める。restrict を渡すとそのファイルだけを審査する。"""
    index = SourceIndex(project.root, restrict=restrict)
    return (
        _run_deterministic(project, authority, registry, index)
        + _run_lint(project, authority, index)
        + _run_commands(project, authority, index)
    )


def build_report(project: Project, authority: Authority, findings: list[Finding], full_scan: bool) -> dict:
    """新規違反・既知違反・台帳の陳腐化に分けたレポートを作る。"""
    baseline = load_baseline(project.path("baseline"))
    by_key = {baseline_key(e): e for e in baseline}
    rules_of = {f.check: [r.id for r in authority.rules_for_check(f.check)] for f in findings}

    new = [f for f in findings if f.key not in by_key]
    known = [f for f in findings if f.key in by_key]
    seen = {f.key for f in findings}
    # 直ったのに台帳に残っている＝死んだ文書。全走査のときだけ失敗させる
    stale = [e for e in baseline if baseline_key(e) not in seen] if full_scan else []

    return {
        "scan": "full" if full_scan else "changed-only",
        "tier": project.tier,
        "summary": {
            "new": len(new),
            "known": len(known),
            "stale_baseline": len(stale),
            "rules": len(authority.rules),
        },
        "new_findings": [{**f.to_dict(), "rules": rules_of[f.check]} for f in new],
        "known_findings": [
            {**f.to_dict(), "rules": rules_of[f.check], "issue": by_key[f.key].get("issue")} for f in known
        ],
        "stale_baseline": stale,
    }


def render_text(report: dict) -> str:
    s = report["summary"]
    lines = [f"司法審査（{report['scan']}・段階{report['tier']}）: ルール {s['rules']} 件", ""]
    if report["new_findings"]:
        lines.append(f"❌ 新規違反 {s['new']} 件")
        for f in report["new_findings"]:
            lines.append(f"  [{','.join(f['rules']) or '-'}] {f['path']}:{f['line']}  {f['symbol']}")
            lines.extend(f"    {m}" for m in f["message"].splitlines())
    else:
        lines.append("✅ 新規違反なし")
    if report["known_findings"]:
        lines.append(f"\n既知違反 {s['known']} 件（baseline 登録済み）")
        for f in report["known_findings"]:
            issue = f"#{f['issue']}" if f.get("issue") else "issue 未登録"
            lines.append(f"  [{issue}] {f['path']}:{f['line']}  {f['symbol']} / {f['subject']}")
    if report["stale_baseline"]:
        lines.append(f"\n❌ baseline の陳腐化 {s['stale_baseline']} 件（直っているので台帳から消すこと）")
        for e in report["stale_baseline"]:
            lines.append(f"  {e.get('check')} {e.get('path')} {e.get('symbol')}/{e.get('subject')}")
    return "\n".join(lines)


def write_report(project: Project, report: dict) -> None:
    path = project.path("report")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def failed(report: dict) -> bool:
    return report["summary"]["new"] > 0 or report["summary"]["stale_baseline"] > 0
