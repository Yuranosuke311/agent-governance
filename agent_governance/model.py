"""立法（authority.yaml）と既知違反台帳の読み込み、司法の検出結果のモデル。

検証の種類は4つ。どれも「書かれているルール」を「効いているルール」にするためのもの。

- deterministic: Python で書いた決定性チェック（registry に実体があること）
- lint:          ESLint のルール（設定ファイルに有効化されていること）
- command:       終了コードで合否を返すコマンド（tsc・テスト一式など）
- semantic:      LLM による意味判定（判定基準とエージェント定義があること）
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

KINDS = ("deterministic", "lint", "command", "semantic")


@dataclass(frozen=True)
class Finding:
    """ルール違反1件。

    baseline との照合は行番号ではなく key（check + path + symbol + subject）で行う。
    行番号で照合すると、無関係な編集で既知違反が「新規」に化ける。
    """

    check: str
    path: str
    line: int
    message: str
    symbol: str = ""
    subject: str = ""

    @property
    def key(self) -> str:
        return f"{self.check}|{self.path}|{self.symbol}|{self.subject}"

    def to_dict(self) -> dict:
        return {
            "check": self.check,
            "path": self.path,
            "line": self.line,
            "symbol": self.symbol,
            "subject": self.subject,
            "message": self.message,
            "key": self.key,
        }


def as_finding(obj: object) -> Finding:
    """PJ 固有のチェックが返した結果を Finding にそろえる。

    既存の PJ は自前の Finding 型を持っていることがある。属性名が同じなら受け入れる。
    """
    if isinstance(obj, Finding):
        return obj
    return Finding(
        check=str(getattr(obj, "check", "")),
        path=str(getattr(obj, "path", "")),
        line=int(getattr(obj, "line", 0) or 0),
        message=str(getattr(obj, "message", "")),
        symbol=str(getattr(obj, "symbol", "") or ""),
        subject=str(getattr(obj, "subject", "") or ""),
    )


def digest(text: str) -> str:
    """秘密情報などを、中身を出さずに同定するための短いハッシュ。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


@dataclass
class Enforcement:
    kind: str
    check: str | None = None
    agent: str | None = None
    criterion: str = ""
    command: str = ""
    tool: str = "eslint"
    rule: str = ""
    config: str = ""


@dataclass
class Rule:
    id: str
    title: str
    authority: str
    scope: list[str]
    enforced_by: list[Enforcement]
    exclude: list[str] = field(default_factory=list)
    origin: dict = field(default_factory=dict)
    rationale: str = ""
    scope_note: str = ""

    def of_kind(self, kind: str) -> list[Enforcement]:
        return [e for e in self.enforced_by if e.kind == kind]

    def check_ids(self) -> list[str]:
        """このルールの違反に付く check id。lint・command は接頭辞で区別する。"""
        ids = [e.check for e in self.of_kind("deterministic") if e.check]
        ids += [f"lint:{e.rule}" for e in self.of_kind("lint") if e.rule]
        ids += [command_id(self.id, i) for i, _ in enumerate(self.of_kind("command"))]
        return ids


def command_id(rule_id: str, index: int) -> str:
    return f"command:{rule_id}#{index}"


@dataclass
class Authority:
    rules: list[Rule]

    def rules_for_check(self, check_id: str) -> list[Rule]:
        return [r for r in self.rules if check_id in r.check_ids()]

    def _union(self, check_id: str, attr: str) -> list[str]:
        """同じチェックを複数のルールが使う場合、範囲は和集合になる。"""
        merged: list[str] = []
        for rule in self.rules_for_check(check_id):
            for pattern in getattr(rule, attr):
                if pattern not in merged:
                    merged.append(pattern)
        return merged

    def scope_for(self, check_id: str) -> list[str]:
        return self._union(check_id, "scope")

    def exclude_for(self, check_id: str) -> list[str]:
        return self._union(check_id, "exclude")

    def ids_of_kind(self, kind: str) -> list[str]:
        """deterministic なら check 名、lint なら lint:ルール名の重複なし一覧。"""
        seen: list[str] = []
        for rule in self.rules:
            for enforcement in rule.of_kind(kind):
                cid = enforcement.check if kind == "deterministic" else f"lint:{enforcement.rule}"
                if cid and cid not in seen:
                    seen.append(cid)
        return seen


def _enforcement(raw: dict) -> Enforcement:
    return Enforcement(
        kind=raw.get("kind", ""),
        check=raw.get("check"),
        agent=raw.get("agent"),
        criterion=raw.get("criterion", "") or "",
        command=raw.get("command", "") or "",
        tool=raw.get("tool", "eslint") or "eslint",
        rule=raw.get("rule", "") or "",
        config=raw.get("config", "") or "",
    )


def load_authority(path: Path) -> Authority:
    """authority.yaml を読む。既存 PJ の形式（scope・enforced_by）と互換。"""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    rules = [
        Rule(
            id=item.get("id", ""),
            title=item.get("title", ""),
            authority=item.get("authority", ""),
            scope=list(item.get("scope", []) or []),
            exclude=list(item.get("exclude", []) or []),
            enforced_by=[_enforcement(e) for e in item.get("enforced_by", []) or []],
            origin=item.get("origin", {}) or {},
            rationale=item.get("rationale", "") or "",
            scope_note=item.get("scope_note", "") or "",
        )
        for item in raw.get("rules", []) or []
    ]
    return Authority(rules=rules)


def load_spec(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_baseline(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return (json.loads(path.read_text(encoding="utf-8")) or {}).get("entries", []) or []


def baseline_key(entry: dict) -> str:
    return "{check}|{path}|{symbol}|{subject}".format(
        check=entry.get("check", ""),
        path=entry.get("path", ""),
        symbol=entry.get("symbol", ""),
        subject=entry.get("subject", ""),
    )
