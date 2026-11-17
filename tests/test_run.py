from __future__ import annotations

import json
import sys
from pathlib import Path

from conftest import write

from agent_governance.config import load_project
from agent_governance.model import load_authority
from agent_governance.registry import load_registry
from agent_governance.run import build_report, failed, run_checks
from agent_governance.selftest import run_selftest


def _report(root: Path, restrict: list[str] | None = None) -> dict:
    project = load_project(root)
    authority = load_authority(project.path("authority"))
    findings = run_checks(project, authority, load_registry(project), restrict)
    return build_report(project, authority, findings, full_scan=restrict is None)


def test_clean_project_passes(project_root: Path) -> None:
    assert not failed(_report(project_root))


def test_violation_is_reported_with_rule_id(project_root: Path) -> None:
    write(project_root, "src/bad.py", "print('x')\n")
    report = _report(project_root)
    assert failed(report)
    assert report["new_findings"][0]["rules"] == ["RULE-LOG-001"]


def test_changed_only_ignores_untouched_files(project_root: Path) -> None:
    write(project_root, "src/bad.py", "print('x')\n")
    assert not failed(_report(project_root, restrict=["src/app.py"]))


def test_baseline_suppresses_and_goes_stale(project_root: Path) -> None:
    write(project_root, "src/bad.py", "print('x')\n")
    entry = {
        "check": "no_print",
        "path": "src/bad.py",
        "symbol": "print",
        "subject": "print('x')",
        "issue": 1,
    }
    write(project_root, "governance/baseline.json", json.dumps({"entries": [entry]}))
    assert not failed(_report(project_root))
    # 直ったのに台帳に残っていれば、全走査は失敗する
    write(project_root, "src/bad.py", "logger.info('x')\n")
    report = _report(project_root)
    assert report["summary"]["stale_baseline"] == 1 and failed(report)


def test_command_enforcement_fails_on_nonzero_exit(project_root: Path) -> None:
    script = write(project_root, "fail.py", "import sys\nprint('型エラー')\nsys.exit(1)\n")
    text = (project_root / "governance/authority.yaml").read_text(encoding="utf-8")
    text += f"      - kind: command\n        command: {Path(sys.executable).as_posix()} {script.as_posix()}\n"
    (project_root / "governance/authority.yaml").write_text(text, encoding="utf-8")
    report = _report(project_root)
    assert any(f["check"] == "command:RULE-LOG-001#0" for f in report["new_findings"])


def test_selftest_passes_and_detects_broken_case(project_root: Path, capsys) -> None:
    project = load_project(project_root)
    authority = load_authority(project.path("authority"))
    assert run_selftest(project, authority, load_registry(project)) == 0
    write(
        project_root,
        "governance/selftest.yaml",
        """
        cases:
          - check: no_print
            label: 本当は検出しないのに検出すると主張する
            should_flag: true
            source: "logger.info(1)\\n"
    """,
    )
    assert run_selftest(project, authority, load_registry(project)) == 1
    assert "検出されるべき" in capsys.readouterr().out
