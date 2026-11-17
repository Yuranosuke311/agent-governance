"""チェックに渡すソースの索引と入力。

既存 PJ のチェックがそのまま動くよう、`trees()`・`scope_trees()`・`defines()`・
`index.text()` を同じ名前で提供する。Python 以外のファイルは text() で読む。
"""

from __future__ import annotations

import ast
import fnmatch
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

# glob が辿っても意味のないディレクトリ。scope を広く書いても依存物を審査しない
SKIP_DIRS = {"node_modules", ".git", ".next", "dist", "build", "out", "__pycache__", ".venv", "venv"}


def _skipped(rel: str) -> bool:
    return any(part in SKIP_DIRS for part in rel.split("/")[:-1])


class SourceIndex:
    """scope の解決とパースを1回に抑える索引。"""

    def __init__(self, root: Path, restrict: list[str] | None = None):
        self.root = root.resolve()
        # restrict があれば、その集合（フックなら変更ファイル）だけを審査対象にする
        self.restrict = {self._rel(Path(p)) for p in restrict} if restrict is not None else None
        self._trees: dict[str, ast.Module | None] = {}
        self._texts: dict[str, str] = {}

    def _rel(self, path: Path) -> str:
        absolute = path if path.is_absolute() else self.root / path
        try:
            return absolute.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def files(
        self,
        patterns: list[str],
        ignore_restrict: bool = False,
        exclude: list[str] | None = None,
    ) -> list[str]:
        """scope に一致するファイル（PJ の根からの相対）。

        Args:
            patterns: glob（例: "app/**/*.tsx"）
            ignore_restrict: True なら変更ファイルで絞らず、PJ 全体を見る
            exclude: 除外する glob（fnmatch で照合）
        """
        found: list[str] = []
        for pattern in patterns:
            for path in sorted(self.root.glob(pattern)):
                if not path.is_file():
                    continue
                rel = self._rel(path)
                if _skipped(rel) or rel in found:
                    continue
                if exclude and any(fnmatch.fnmatch(rel, ex) for ex in exclude):
                    continue
                if not ignore_restrict and self.restrict is not None and rel not in self.restrict:
                    continue
                found.append(rel)
        return found

    def text(self, rel: str) -> str:
        if rel not in self._texts:
            self._texts[rel] = (self.root / rel).read_text(encoding="utf-8")
        return self._texts[rel]

    def tree(self, rel: str) -> ast.Module | None:
        """Python の AST。構文エラーや Python 以外のファイルは None。"""
        if not rel.endswith(".py"):
            return None
        if rel not in self._trees:
            try:
                self._trees[rel] = ast.parse(self.text(rel), filename=rel)
            except SyntaxError:
                self._trees[rel] = None
        return self._trees[rel]


@dataclass
class CheckContext:
    """1つのチェックに渡す入力。

    `files` は審査の対象で、フックからなら変更ファイルに絞られている。
    `scope` はルールが宣言した範囲そのもの。「ある関数がどこかに定義されているか」は
    絞った集合ではなく scope 全体で見る（絞ると他ファイルの定義を見落とす）。
    """

    index: SourceIndex
    files: list[str]
    scope: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)

    def texts(self) -> Iterator[tuple[str, str]]:
        for rel in self.files:
            yield rel, self.index.text(rel)

    def trees(self) -> Iterator[tuple[str, ast.Module]]:
        for rel in self.files:
            tree = self.index.tree(rel)
            if tree is not None:
                yield rel, tree

    def scope_trees(self) -> Iterator[tuple[str, ast.Module]]:
        if not self.scope:
            yield from self.trees()
            return
        for rel in self.index.files(self.scope, ignore_restrict=True, exclude=self.exclude):
            tree = self.index.tree(rel)
            if tree is not None:
                yield rel, tree

    def defines(self, name: str) -> bool:
        for _rel, tree in self.scope_trees():
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                    return True
        return False
