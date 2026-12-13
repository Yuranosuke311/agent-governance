"""この PJ 固有の決定性チェック。

1つのチェックは CheckContext を受け取り、Finding のリストを返す関数。
ここに足したチェックは、authority.yaml のどれかのルールから参照されなければならない。
"""

from __future__ import annotations

import ast

from agent_governance import CheckContext, Finding


def no_print(ctx: CheckContext) -> list[Finding]:
    """print() の呼び出しを検出する。文字列やコメント中の "print(" は数えない。"""
    findings: list[Finding] = []
    for rel, tree in ctx.trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
                findings.append(
                    Finding("no_print", rel, node.lineno, "print ではなく logging を使う", "print", rel)
                )
    return findings


CHECKS = {"no_print": no_print}
