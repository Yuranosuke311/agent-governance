"""この PJ 固有の決定性チェック。

1つのチェックは CheckContext を受け取り、Finding のリストを返す関数。
ここに足したチェックは、authority.yaml のどれかのルールから参照されなければならない。
selftest.yaml に「検出するケース」と「沈黙するケース」を両方書くこと。
"""

from __future__ import annotations

from agent_governance import CheckContext, Finding

CHECKS: dict = {}


def _example(ctx: CheckContext) -> list[Finding]:
    """例: TODO コメントを残さない。使うときは CHECKS に登録する。"""
    findings = []
    for rel, text in ctx.texts():
        for lineno, line in enumerate(text.splitlines(), start=1):
            if "TODO" in line:
                findings.append(Finding("no_todo", rel, lineno, "TODO が残っている", "todo", line.strip()))
    return findings
