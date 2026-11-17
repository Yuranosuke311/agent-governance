"""チェックの自己テスト — 違反を「検出できること」を証明する。

通っているだけのチェックは何も保証しない。違反する断片で発火し、守っている断片で
沈黙することを確かめる。

ケースの書き方は2つ。どちらも check・label・source・should_flag・filename を持つ。

- "governance/selftest.yaml"        … YAML の cases リスト
- "tools.governance.selftest:CASES" … 既存 PJ の Python のケース一覧
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from .builtin_checks import BUILTIN_CASES
from .config import Project
from .eslint import LintError, lint_source
from .model import Authority, as_finding
from .registry import Registry, load_ref
from .source import CheckContext, SourceIndex


@dataclass
class Case:
    check: str
    label: str
    source: str
    should_flag: bool
    filename: str = "fixture.py"


def _to_case(raw: object) -> Case:
    get = raw.get if isinstance(raw, dict) else lambda k, d=None: getattr(raw, k, d)
    return Case(
        check=get("check"),
        label=get("label", ""),
        source=get("source", ""),
        should_flag=bool(get("should_flag")),
        filename=get("filename", "fixture.py") or "fixture.py",
    )


def load_cases(project: Project, authority: Authority, registry: Registry) -> list[Case]:
    """PJ のケースと、使っている組み込みチェックのケースを合わせて返す。"""
    cases: list[Case] = []
    for ref in project.selftest_cases:
        if ref.endswith((".yaml", ".yml")):
            raw = yaml.safe_load((project.root / ref).read_text(encoding="utf-8")) or {}
            cases += [_to_case(c) for c in raw.get("cases", []) or []]
        else:
            cases += [_to_case(c) for c in load_ref(project.root, ref, "CASES")]
    used_builtin = registry.builtin & set(authority.ids_of_kind("deterministic"))
    cases += [_to_case(c) for c in BUILTIN_CASES if c["check"] in used_builtin]
    return cases


def run_case(project: Project, registry: Registry, case: Case) -> tuple[bool, str]:
    if case.check.startswith("lint:"):
        rule = case.check.removeprefix("lint:")
        try:
            findings = lint_source(project.eslint_command, project.root, case.filename, case.source, rule)
        except LintError as exc:
            return False, f"ESLint が動かない: {exc}"
    else:
        fn = registry.checks.get(case.check)
        if fn is None:
            return False, f"check `{case.check}` が登録されていない"
        with tempfile.TemporaryDirectory() as tmp:
            workdir = Path(tmp)
            path = workdir / case.filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(case.source, encoding="utf-8")
            index = SourceIndex(workdir)
            findings = [as_finding(f) for f in fn(CheckContext(index=index, files=[case.filename]))]
    flagged = len(findings) > 0
    if flagged != case.should_flag:
        expected = "検出されるべき" if case.should_flag else "検出されないべき"
        return False, f"{expected}だが {len(findings)} 件検出された"
    return True, ""


def run_selftest(project: Project, authority: Authority, registry: Registry) -> int:
    """全ケースを走らせて結果を表示する。終了コードを返す。"""
    cases = load_cases(project, authority, registry)
    failures: list[str] = []
    covered: set[str] = set()
    for case in cases:
        ok, reason = run_case(project, registry, case)
        covered.add(case.check)
        print(f"[{'  ok  ' if ok else ' FAIL '}] {case.check}: {case.label}")
        if not ok:
            failures.append(f"{case.check} / {case.label}: {reason}")

    print(f"\nケース {len(cases)} 件 / チェック {len(covered)} 種")
    required = registry.project_checks | set(authority.ids_of_kind("deterministic"))
    required |= set(authority.ids_of_kind("lint"))
    uncovered = sorted(required - covered)
    if uncovered:
        failures.append("ケースが1件も無いチェック（検出力が未証明）: " + ", ".join(uncovered))

    if failures:
        print(f"\n❌ 失敗 {len(failures)} 件")
        for failure in failures:
            print(f"  {failure}")
        return 1
    print("\n✅ すべてのチェックが違反を検出し、守っている断片では沈黙した")
    return 0
