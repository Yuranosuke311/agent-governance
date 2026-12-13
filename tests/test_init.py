"""agov init の直後に、そのまま verify・selftest・run が通ること。"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from conftest import write

from agent_governance import init
from agent_governance.cli import main


@pytest.mark.parametrize("tier", [1, 2, 3])
def test_init_then_all_commands_pass(tmp_path: Path, tier: int) -> None:
    write(tmp_path, "src/app.ts", "export const apiKey = process.env.API_KEY;\n")
    assert main(["--root", str(tmp_path), "init", "--tier", str(tier)]) == 0
    for command in (["verify"], ["selftest"], ["run", "--no-write"]):
        assert main(["--root", str(tmp_path), *command]) == 0, command


def test_init_scope_follows_project_files(tmp_path: Path) -> None:
    write(tmp_path, "src/app.ts", "export {};\n")
    write(tmp_path, "node_modules/pkg/index.js", "module.exports = {};\n")
    init.init(tmp_path, 1)
    authority = (tmp_path / "governance/authority.yaml").read_text(encoding="utf-8")
    assert '["**/*.py", "**/*.ts"]' in authority  # node_modules の .js は数えない


def test_starter_rule_detects_secret(tmp_path: Path) -> None:
    init.init(tmp_path, 1)
    write(tmp_path, "app.py", 'API_KEY = "a8f3k2m9q7w1z5x0"\n')
    assert main(["--root", str(tmp_path), "run", "--no-write"]) == 1


def test_init_keeps_existing_settings(tmp_path: Path) -> None:
    write(tmp_path, ".claude/settings.json", json.dumps({"permissions": {}}))
    written = init.init(tmp_path, 1)
    assert init.SETTINGS_REL not in written
    assert json.loads((tmp_path / ".claude/settings.json").read_text(encoding="utf-8")) == {"permissions": {}}
    assert "hook gate" in init.settings_message(written)


def test_minimal_example_passes(tmp_path: Path) -> None:
    """README から案内している使用例が、そのまま通ること。"""
    example = Path(__file__).resolve().parents[1] / "examples" / "minimal"
    root = tmp_path / "minimal"
    shutil.copytree(example, root, ignore=shutil.ignore_patterns("reports", "__pycache__"))
    for command in (["verify"], ["selftest"], ["run", "--no-write"]):
        assert main(["--root", str(root), *command]) == 0, command
    write(root, "src/bad.py", 'print("x")\n')
    assert main(["--root", str(root), "run", "--no-write"]) == 1
