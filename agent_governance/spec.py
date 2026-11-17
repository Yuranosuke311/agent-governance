"""仕様（spec.yaml）の検査。Feature → Requirement → Proof を辿り、証明率を出す。

証明率は「AI に任せられる範囲の上限」の目安になる。受け入れ条件を機械で確かめ
られない要件に関わる作業は、人に残るからである。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import Project
from .model import Authority, load_spec
from .registry import Registry
from .source import SourceIndex


@dataclass
class SpecResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    requirements: int = 0
    proven: int = 0

    @property
    def ratio(self) -> float:
        return round(self.proven / self.requirements, 3) if self.requirements else 0.0


def _proof_ok(project, authority, registry, rid, proof, result: SpecResult) -> bool:
    kind, ref = proof.get("kind"), proof.get("id", "")
    if kind == "check":
        known = ref in registry.checks or ref.startswith("lint:")
        if not known:
            result.errors.append(f"spec[{rid}]: proof の check `{ref}` が登録されていない")
        elif not authority.rules_for_check(ref):
            result.errors.append(f"spec[{rid}]: check `{ref}` がどのルールにも紐づいていない")
        else:
            return True
    elif kind == "test":
        if (project.root / ref.split("::", 1)[0]).exists():
            return True
        result.errors.append(f"spec[{rid}]: proof のテスト `{ref}` が無い")
    elif kind == "manual":
        if proof.get("evidence", "").strip():
            result.warnings.append(f"spec[{rid}]: 人手検証のみ（自動化されていない）")
        else:
            result.errors.append(f"spec[{rid}]: manual の proof に evidence が無い")
    else:
        result.errors.append(f"spec[{rid}]: proof.kind が check / test / manual のいずれでもない")
    return False


def verify_spec(project: Project, authority: Authority, registry: Registry) -> SpecResult:
    result = SpecResult()
    spec = load_spec(project.path("spec"))
    index = SourceIndex(project.root)
    seen_features: set[str] = set()
    seen_reqs: set[str] = set()

    for feature in spec.get("features", []) or []:
        fid = feature.get("id", "")
        if not fid:
            result.errors.append("spec: id の無い feature がある")
        if fid in seen_features:
            result.errors.append(f"spec[{fid}]: feature id が重複している")
        seen_features.add(fid)
        for path in feature.get("implemented_by", []) or []:
            if not index.files([path]):
                result.errors.append(f"spec[{fid}]: implemented_by `{path}` が無い")
        requirements = feature.get("requirements", []) or []
        if not requirements:
            result.errors.append(f"spec[{fid}]: requirements が空")

        for req in requirements:
            rid = req.get("id", "")
            result.requirements += 1
            if rid in seen_reqs:
                result.errors.append(f"spec[{rid}]: requirement id が重複している")
            seen_reqs.add(rid)
            if not req.get("text", "").strip():
                result.errors.append(f"spec[{rid}]: text が空")
            proofs = req.get("proofs", []) or []
            if not proofs:
                # 未証明は禁止しない。隠すことを禁止する
                result.warnings.append(f"spec[{rid}]: 証明が無い（未証明の要件は統治されていない）")
                continue
            # 全 proof を検査する（途中で打ち切ると後ろの不整合を見逃す）
            oks = [_proof_ok(project, authority, registry, rid, p, result) for p in proofs]
            if any(oks):
                result.proven += 1
    return result
