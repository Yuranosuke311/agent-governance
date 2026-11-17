from __future__ import annotations

from pathlib import Path

from conftest import write

from agent_governance.config import load_project
from agent_governance.model import load_authority
from agent_governance.registry import load_registry
from agent_governance.selftest import load_cases
from agent_governance.tiers import tier_errors
from agent_governance.verify import verify_rules


def _errors(root: Path) -> list[str]:
    project = load_project(root)
    authority = load_authority(project.path("authority"))
    registry = load_registry(project)
    cases = load_cases(project, authority, registry)
    return verify_rules(project, authority, registry) + tier_errors(project, authority, cases)


def test_healthy_project_has_no_errors(project_root: Path) -> None:
    assert _errors(project_root) == []


def test_rule_without_enforcement_is_rejected(project_root: Path) -> None:
    text = (project_root / "governance/authority.yaml").read_text(encoding="utf-8")
    text = text.replace("    enforced_by:\n      - kind: deterministic\n        check: no_print\n", "")
    (project_root / "governance/authority.yaml").write_text(text, encoding="utf-8")
    errors = _errors(project_root)
    assert any("enforced_by が空" in e for e in errors)
    # 参照されなくなったチェックも死んだ検証として落ちる
    assert any("どのルールからも参照されていない" in e for e in errors)


def test_lint_rule_must_be_enabled_in_config(project_root: Path) -> None:
    write(project_root, "eslint.config.mjs", "export default [];\n")
    text = (project_root / "governance/authority.yaml").read_text(encoding="utf-8")
    text += "      - kind: lint\n        rule: react/no-danger\n        config: eslint.config.mjs\n"
    (project_root / "governance/authority.yaml").write_text(text, encoding="utf-8")
    errors = _errors(project_root)
    assert any("`react/no-danger` が有効になっていない" in e for e in errors)


def test_tier2_requires_both_polarities(project_root: Path) -> None:
    write(
        project_root,
        "governance/selftest.yaml",
        """
        cases:
          - check: no_print
            label: 検出だけ
            should_flag: true
            source: "print(1)\\n"
    """,
    )
    errors = _errors(project_root)
    assert any("沈黙するケースが無い" in e for e in errors)


def test_tier2_requires_protect_hook(project_root: Path) -> None:
    write(
        project_root, ".claude/settings.json", '{"hooks": {"Stop": "python -m agent_governance hook gate"}}'
    )
    assert any("PreToolUse フック" in e for e in _errors(project_root))


def test_tier3_requires_reserved_section_and_spec(project_root: Path) -> None:
    path = project_root / "governance/governance.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("tier: 2", "tier: 3"), encoding="utf-8")
    errors = _errors(project_root)
    assert any("人に留保する事項" in e for e in errors)
    assert any("仕様" in e for e in errors)
    assert any("issue-runner" in e for e in errors)


def test_scope_without_files_is_rejected(project_root: Path) -> None:
    (project_root / "src/app.py").unlink()
    assert any("一致するファイルが無い" in e for e in _errors(project_root))
