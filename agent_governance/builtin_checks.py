"""どの PJ でも使える決定性チェック。

PJ 側で同じ id のチェックを登録すれば、そちらが優先される。
"""

from __future__ import annotations

import re

from .model import Finding, digest
from .source import CheckContext

# (名前, パターン)。値そのものは報告に出さず、ハッシュで同定する
_SECRET_PATTERNS = [
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("openai_style_key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b")),
    (
        "assigned_secret",
        re.compile(
            r"""(?i)\b[\w-]*(?:api[_-]?key|secret|token|password|passwd)[\w-]*\b["']?\s*[:=]\s*["']([^"'\s]{8,})["']"""
        ),
    ),
]

# 例示や雛形の値は秘密ではない
_PLACEHOLDER = re.compile(r"(?i)(your|example|changeme|dummy|placeholder|xxx|<|\$\{|process\.env|test)")


def no_hardcoded_secrets(ctx: CheckContext) -> list[Finding]:
    """API キー・トークン・秘密鍵がソースに直接書かれていないか。"""
    findings: list[Finding] = []
    for rel, text in ctx.texts():
        for lineno, line in enumerate(text.splitlines(), start=1):
            for name, pattern in _SECRET_PATTERNS:
                match = pattern.search(line)
                if not match:
                    continue
                value = match.group(1) if match.groups() else match.group(0)
                if name == "assigned_secret" and _PLACEHOLDER.search(value):
                    continue
                findings.append(
                    Finding(
                        check="no_hardcoded_secrets",
                        path=rel,
                        line=lineno,
                        symbol=name,
                        subject=digest(value),
                        message=f"秘密情報らしき値（{name}）が直接書かれている。環境変数から読むこと",
                    )
                )
                break
    return findings


BUILTIN_CHECKS = {"no_hardcoded_secrets": no_hardcoded_secrets}

# 組み込みチェックの検出力の証明。PJ 側でケースを書かなくても selftest に含まれる
BUILTIN_CASES = [
    {
        "check": "no_hardcoded_secrets",
        "label": "代入された API キーを検出する",
        "filename": "fixture.py",
        "should_flag": True,
        "source": 'API_KEY = "a8f3k2m9q7w1z5x0"\n',
    },
    {
        "check": "no_hardcoded_secrets",
        "label": "TS のオブジェクトに書かれたトークンを検出する",
        "filename": "fixture.ts",
        "should_flag": True,
        "source": 'const cfg = { slackToken: "xoxb-1234567890-abcdefghij" };\n',
    },
    {
        "check": "no_hardcoded_secrets",
        "label": "環境変数から読む形は検出しない",
        "filename": "fixture.ts",
        "should_flag": False,
        "source": "const apiKey = process.env.API_KEY;\n",
    },
    {
        "check": "no_hardcoded_secrets",
        "label": "雛形の値は検出しない",
        "filename": "fixture.py",
        "should_flag": False,
        "source": 'password = "your-password-here"\n',
    },
]
