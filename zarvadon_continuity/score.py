"""Readiness scoring.

Two different questions, kept apart because conflating them is how audits
turn into reassurance:

``recoverable``
    Can the owner get back into the account if the provider locks it?

``survivable``
    Does the underlying function keep running while the account is gone?

An account can be unrecoverable and still survivable (a domain held at a bad
registrar with a second domain serving the same site), or recoverable and
unsurvivable (you can log back into the ad account, but every campaign died
with it).  Both are reported.

Only *verified* controls count.  An unverified control is worth zero, not
half: a recovery route that has never carried a message is a hypothesis.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from .model import (
    APPLICABLE_CONTROLS,
    CONTINUITY_CONTROLS,
    CONTROL_WEIGHTS,
    RECOVERY_CONTROLS,
    Inventory,
)


@dataclass(frozen=True)
class AssetScore:
    asset_id: str
    kind: str
    provider: str
    criticality: int
    score: int
    max_score: int
    recoverable: bool
    survivable: bool
    verified: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    unverified: List[str] = field(default_factory=list)

    @property
    def grade(self) -> str:
        if self.score == self.max_score:
            return "ready"
        if self.score >= 60:
            return "partial"
        if self.score > 0:
            return "weak"
        return "exposed"

    def to_dict(self) -> Dict[str, object]:
        return {
            "asset": self.asset_id,
            "kind": self.kind,
            "provider": self.provider,
            "criticality": self.criticality,
            "score": self.score,
            "max_score": self.max_score,
            "grade": self.grade,
            "recoverable": self.recoverable,
            "survivable": self.survivable,
            "verified": self.verified,
            "unverified": self.unverified,
            "missing": self.missing,
        }


@dataclass(frozen=True)
class InventoryScore:
    assets: List[AssetScore]
    weighted: int
    worst: List[AssetScore]

    def to_dict(self) -> Dict[str, object]:
        return {
            "weighted_readiness": self.weighted,
            "assets": [a.to_dict() for a in self.assets],
            "worst": [a.asset_id for a in self.worst],
        }


def score_asset(inventory: Inventory, asset_id: str) -> AssetScore:
    asset = inventory.asset(asset_id)
    applicable = APPLICABLE_CONTROLS[asset.kind]
    max_score = sum(CONTROL_WEIGHTS[k] for k in applicable)

    verified_kinds = {
        c.kind for c in inventory.controls_for(asset_id) if c.verified
    }
    present_kinds = {c.kind for c in inventory.controls_for(asset_id)}

    verified = [k for k in applicable if k in verified_kinds]
    unverified = [k for k in applicable if k in present_kinds and k not in verified_kinds]
    missing = [k for k in applicable if k not in present_kinds]

    score = sum(CONTROL_WEIGHTS[k] for k in verified)
    return AssetScore(
        asset_id=asset_id,
        kind=asset.kind,
        provider=asset.provider,
        criticality=asset.criticality,
        score=score,
        max_score=max_score,
        recoverable=any(k in verified_kinds for k in RECOVERY_CONTROLS),
        survivable=any(k in verified_kinds for k in CONTINUITY_CONTROLS),
        verified=verified,
        missing=missing,
        unverified=unverified,
    )


def score_inventory(inventory: Inventory) -> InventoryScore:
    scores = [score_asset(inventory, a.id) for a in inventory.sorted_assets()]
    total_weight = sum(s.criticality for s in scores) or 1
    weighted = round(sum(s.score * s.criticality for s in scores) / total_weight)
    worst = sorted(
        [s for s in scores if s.criticality >= 4],
        key=lambda s: (s.score, -s.criticality, s.asset_id),
    )
    return InventoryScore(assets=scores, weighted=weighted, worst=worst)
