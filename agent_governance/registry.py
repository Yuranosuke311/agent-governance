"""チェックとケースの登録簿。組み込みと PJ 固有を合わせる。

PJ 固有の参照は2つの書き方を受け付ける。

- "governance/checks.py"            … ファイルパス（属性は CHECKS / CASES）
- "tools.governance.registry:CHECKS" … import できるモジュールと属性
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .builtin_checks import BUILTIN_CHECKS
from .config import Project

CheckFn = Callable[..., list]


@dataclass
class Registry:
    checks: dict[str, CheckFn]
    builtin: set[str] = field(default_factory=set)

    @property
    def project_checks(self) -> set[str]:
        return set(self.checks) - self.builtin


def load_ref(root: Path, ref: str, default_attr: str) -> object:
    """PJ 固有の参照を読み込む。

    Args:
        root: PJ の根（import の起点として sys.path に足す）
        ref: "path/to/file.py[:ATTR]" または "pkg.module[:ATTR]"
        default_attr: 属性を省略したときの名前

    Raises:
        ImportError: 読み込めない場合
        AttributeError: 属性が無い場合
    """
    target, _, attr = ref.partition(":")
    attr = attr or default_attr
    if target.endswith(".py"):
        path = (root / target).resolve()
        name = "agov_project_" + path.stem + "_" + str(abs(hash(path)))
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"{target} を読み込めない")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    else:
        root_str = str(root)
        if root_str not in sys.path:
            sys.path.insert(0, root_str)
        module = importlib.import_module(target)
    return getattr(module, attr)


def load_registry(project: Project) -> Registry:
    """組み込み＋PJ 固有のチェック。同じ id なら PJ 側が優先する。"""
    checks: dict[str, CheckFn] = dict(BUILTIN_CHECKS)
    builtin = set(BUILTIN_CHECKS)
    for ref in project.checks:
        project_checks = load_ref(project.root, ref, "CHECKS")
        checks.update(project_checks)
        builtin -= set(project_checks)
    return Registry(checks=checks, builtin=builtin)
