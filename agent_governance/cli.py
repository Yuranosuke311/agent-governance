"""コマンドの入口。`python -m agent_governance <サブコマンド>` または `agov <サブコマンド>`。

verify     統治グラフ・段階の要件・仕様の証明率を検査する
selftest   チェックが違反を検出し、守っている断片で沈黙するかを確かめる
run        司法審査（--changed で変更ファイルだけ）
hook       Claude Code のフック（protect / gate）
init       雛形を置く
metrics    成果仮説の指標を集計する
tiers      段階の定義を表示する
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import hooks, init, metrics, tiers
from .config import find_root, load_project
from .model import load_authority
from .registry import load_registry
from .run import build_report, failed, render_text, run_checks, write_report
from .selftest import load_cases, run_selftest
from .spec import verify_spec
from .verify import verify_baseline, verify_rules


def _load(args):
    root = Path(args.root).resolve() if args.root else find_root(Path.cwd())
    if root is None:
        raise SystemExit("governance/governance.yaml が見つからない（agov init で作る）")
    project = load_project(root)
    return project, load_authority(project.path("authority")), load_registry(project)


def cmd_verify(args) -> int:
    project, authority, registry = _load(args)
    errors = verify_rules(project, authority, registry) + verify_baseline(project, registry)
    errors += tiers.tier_errors(project, authority, load_cases(project, authority, registry))
    spec = verify_spec(project, authority, registry)
    errors += spec.errors

    tier_name = tiers.TIERS[project.tier]["name"]
    print(f"統治グラフ検査（段階{project.tier}・{tier_name}）: ルール {len(authority.rules)} 件")
    if spec.requirements:
        print(
            f"仕様: 要件 {spec.requirements} 件 / 証明済み {spec.proven} 件（証明率 {spec.ratio * 100:.1f}%）"
        )
    if spec.warnings:
        print(f"\n⚠️  警告 {len(spec.warnings)} 件")
        print("\n".join(f"  {w}" for w in spec.warnings))
    if errors:
        print(f"\n❌ 不整合 {len(errors)} 件")
        print("\n".join(f"  {e}" for e in errors))
        return 1
    print("\n✅ グラフは健全（すべてのルールに実行可能な検証が紐づき、段階の要件を満たしている）")
    return 0


def cmd_selftest(args) -> int:
    project, authority, registry = _load(args)
    return run_selftest(project, authority, registry)


def cmd_run(args) -> int:
    project, authority, registry = _load(args)
    restrict = args.changed if args.changed else None
    report = build_report(
        project, authority, run_checks(project, authority, registry, restrict), restrict is None
    )
    if not args.no_write:
        write_report(project, report)
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.format == "json" else render_text(report))
    return 1 if failed(report) else 0


def cmd_init(args) -> int:
    root = Path(args.root or ".").resolve()
    written = init.init(root, args.tier)
    print("\n".join(f"作成: {w}" for w in written) or "置くファイルは無かった（既にある）")
    print("\n" + init.settings_message(written))
    print("\n次に `python -m agent_governance verify` を実行してください。")
    return 0


def cmd_metrics(args) -> int:
    project, _authority, _registry = _load(args)
    report = metrics.collect(project, args.since, args.until)
    path = metrics.write(project, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\n保存: {project.rel(path)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agov", description="AI エージェントの統治レイヤー")
    parser.add_argument("--root", help="PJ の根（既定: カレントから governance/governance.yaml を探す）")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify").set_defaults(fn=cmd_verify)
    sub.add_parser("selftest").set_defaults(fn=cmd_selftest)
    p_run = sub.add_parser("run")
    p_run.add_argument("--changed", nargs="*", default=None, help="審査を変更ファイルに限る")
    p_run.add_argument("--format", choices=["text", "json"], default="text")
    p_run.add_argument("--no-write", action="store_true", help="レポートをファイルに書かない")
    p_run.set_defaults(fn=cmd_run)
    p_hook = sub.add_parser("hook")
    p_hook.add_argument("name", choices=["protect", "gate"])
    p_hook.set_defaults(fn=lambda a: hooks.main(a.name))
    p_init = sub.add_parser("init")
    p_init.add_argument("--tier", type=int, choices=[1, 2, 3], default=1)
    p_init.set_defaults(fn=cmd_init)
    p_metrics = sub.add_parser("metrics")
    p_metrics.add_argument("--since", required=True, help="YYYY-MM-DD")
    p_metrics.add_argument("--until", required=True, help="YYYY-MM-DD")
    p_metrics.set_defaults(fn=cmd_metrics)
    sub.add_parser("tiers").set_defaults(fn=lambda a: print(tiers.describe()) or 0)
    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows の既定コードページでも日本語を出せるようにする
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    return int(args.fn(args) or 0)
