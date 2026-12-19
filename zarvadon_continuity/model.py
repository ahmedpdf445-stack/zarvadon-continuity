"""Inventory model: assets, dependency edges and recovery controls.

An inventory describes the places where a person or a company can lose access
to something it needs, and what is held outside those places to get back in.

Three nouns, deliberately small:

``Asset``
    Something that can be taken away by a third party: a mailbox, a domain, a
    cloud account, an app-store account, an ad account, a payment processor,
    a code host.  ``criticality`` is 1-5 and describes what stops if it is
    lost, not how much it costs.

``Edge``
    A dependency, read as "``src`` needs ``dst``".  The ``kind`` says *how* it
    needs it, because the way out differs per kind:
    ``auth_recovery`` (dst is how you get back into src), ``dns`` (dst serves
    src's name), ``billing`` (dst pays for src), ``deploy`` (dst ships src),
    ``sso`` (dst is the front door to src).

``Control``
    Something held outside a provider that lets you recover an asset or keep
    it running.  ``verified`` is not an opinion: it is set only by a check
    that ran and passed, and the evidence it points at is stored.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ASSET_KINDS: Tuple[str, ...] = (
    "mail",
    "domain",
    "cloud",
    "appstore",
    "ads",
    "payments",
    "code",
)

EDGE_KINDS: Tuple[str, ...] = (
    "auth_recovery",
    "dns",
    "billing",
    "deploy",
    "sso",
)

CONTROL_KINDS: Tuple[str, ...] = (
    "offplatform_credential",
    "secondary_mail_route",
    "export_backup",
    "second_provider",
    "documented_drill",
)

#: How much of an asset's readiness each control is worth, when applicable.
CONTROL_WEIGHTS: Dict[str, int] = {
    "offplatform_credential": 30,
    "secondary_mail_route": 25,
    "export_backup": 20,
    "second_provider": 15,
    "documented_drill": 10,
}

#: Which controls can exist at all for a given asset kind.  Scoring only ever
#: divides by the controls that apply, so a payment processor is not punished
#: for lacking a DNS failover.
APPLICABLE_CONTROLS: Dict[str, Tuple[str, ...]] = {
    "mail": ("offplatform_credential", "secondary_mail_route", "documented_drill"),
    "domain": ("offplatform_credential", "second_provider", "documented_drill"),
    "cloud": ("offplatform_credential", "export_backup", "second_provider", "documented_drill"),
    "appstore": ("offplatform_credential", "export_backup", "documented_drill"),
    "ads": ("offplatform_credential", "documented_drill"),
    "payments": ("offplatform_credential", "second_provider", "documented_drill"),
    "code": ("offplatform_credential", "export_backup", "second_provider", "documented_drill"),
}

#: Controls that let you get back *into* an asset that has been locked.
RECOVERY_CONTROLS: Tuple[str, ...] = ("offplatform_credential", "secondary_mail_route")

#: Controls that keep the underlying function alive while the asset is gone.
CONTINUITY_CONTROLS: Tuple[str, ...] = ("second_provider", "export_backup")

CRITICAL_THRESHOLD = 4


class ModelError(ValueError):
    """The inventory is not internally consistent."""


@dataclass(frozen=True)
class Asset:
    id: str
    kind: str
    provider: str
    criticality: int
    notes: str = ""

    def __post_init__(self) -> None:
        if self.kind not in ASSET_KINDS:
            raise ModelError(f"asset {self.id!r}: unknown kind {self.kind!r}")
        if not 1 <= self.criticality <= 5:
            raise ModelError(f"asset {self.id!r}: criticality must be 1-5, got {self.criticality}")

    @property
    def critical(self) -> bool:
        return self.criticality >= CRITICAL_THRESHOLD


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    kind: str

    def __post_init__(self) -> None:
        if self.kind not in EDGE_KINDS:
            raise ModelError(f"edge {self.src}->{self.dst}: unknown kind {self.kind!r}")


@dataclass(frozen=True)
class Control:
    id: str
    asset: str
    kind: str
    verified: bool = False
    evidence: str = ""
    detail: str = ""
    depends_on: str = ""

    def __post_init__(self) -> None:
        if self.kind not in CONTROL_KINDS:
            raise ModelError(f"control {self.id!r}: unknown kind {self.kind!r}")


@dataclass
class Inventory:
    """A complete picture of one owner's platform dependencies."""

    owner: str
    assets: Dict[str, Asset] = field(default_factory=dict)
    edges: List[Edge] = field(default_factory=list)
    controls: List[Control] = field(default_factory=list)
    notes: str = ""
    source: str = ""

    # ---------------------------------------------------------------- loading

    @classmethod
    def from_dict(cls, data: Dict[str, Any], source: str = "") -> "Inventory":
        inv = cls(
            owner=data.get("owner", "unnamed"),
            notes=data.get("notes", ""),
            source=source or data.get("source", ""),
        )
        for raw in data.get("assets", []):
            asset = Asset(
                id=raw["id"],
                kind=raw["kind"],
                provider=raw.get("provider", ""),
                criticality=int(raw.get("criticality", 3)),
                notes=raw.get("notes", ""),
            )
            if asset.id in inv.assets:
                raise ModelError(f"duplicate asset id {asset.id!r}")
            inv.assets[asset.id] = asset
        for raw in data.get("depends_on", []):
            inv.edges.append(Edge(src=raw["from"], dst=raw["to"], kind=raw["kind"]))
        for raw in data.get("controls", []):
            inv.controls.append(
                Control(
                    id=raw["id"],
                    asset=raw["asset"],
                    kind=raw["kind"],
                    verified=bool(raw.get("verified", False)),
                    evidence=raw.get("evidence", "") or "",
                    detail=raw.get("detail", "") or "",
                    depends_on=raw.get("depends_on", "") or "",
                )
            )
        inv.validate()
        return inv

    @classmethod
    def load(cls, path: str | Path) -> "Inventory":
        p = Path(path)
        with p.open("r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh), source=str(p))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "owner": self.owner,
            "notes": self.notes,
            "source": self.source,
            "assets": [
                {
                    "id": a.id,
                    "kind": a.kind,
                    "provider": a.provider,
                    "criticality": a.criticality,
                    "notes": a.notes,
                }
                for a in self.assets.values()
            ],
            "depends_on": [{"from": e.src, "to": e.dst, "kind": e.kind} for e in self.edges],
            "controls": [
                {
                    "id": c.id,
                    "asset": c.asset,
                    "kind": c.kind,
                    "verified": c.verified,
                    "evidence": c.evidence,
                    "detail": c.detail,
                    "depends_on": c.depends_on,
                }
                for c in self.controls
            ],
        }

    # ------------------------------------------------------------- validation

    def validate(self) -> None:
        for e in self.edges:
            if e.src not in self.assets:
                raise ModelError(f"edge references unknown asset {e.src!r}")
            if e.dst not in self.assets:
                raise ModelError(f"edge references unknown asset {e.dst!r}")
            if e.src == e.dst:
                raise ModelError(f"self-dependency on {e.src!r}")
        seen: set[str] = set()
        for c in self.controls:
            if c.id in seen:
                raise ModelError(f"duplicate control id {c.id!r}")
            seen.add(c.id)
            if c.asset not in self.assets:
                raise ModelError(f"control {c.id!r} references unknown asset {c.asset!r}")
            if c.depends_on and c.depends_on not in self.assets:
                raise ModelError(
                    f"control {c.id!r} depends on unknown asset {c.depends_on!r}"
                )
            if c.kind not in APPLICABLE_CONTROLS[self.assets[c.asset].kind]:
                raise ModelError(
                    f"control {c.id!r}: {c.kind!r} does not apply to a "
                    f"{self.assets[c.asset].kind!r} asset"
                )
            if c.verified and not c.evidence:
                raise ModelError(
                    f"control {c.id!r} is marked verified with no evidence reference"
                )

    # ---------------------------------------------------------------- queries

    def asset(self, asset_id: str) -> Asset:
        try:
            return self.assets[asset_id]
        except KeyError as exc:
            raise ModelError(f"unknown asset {asset_id!r}") from exc

    def controls_for(self, asset_id: str) -> List[Control]:
        return [c for c in self.controls if c.asset == asset_id]

    def verified_controls(self, asset_id: str, kinds: Iterable[str] | None = None) -> List[Control]:
        allowed = set(kinds) if kinds is not None else None
        return [
            c
            for c in self.controls_for(asset_id)
            if c.verified and (allowed is None or c.kind in allowed)
        ]

    def critical_assets(self) -> List[Asset]:
        return [a for a in self.assets.values() if a.critical]

    def sorted_assets(self) -> List[Asset]:
        return sorted(self.assets.values(), key=lambda a: (-a.criticality, a.id))

    # --------------------------------------------------------------- variants

    def copy(self) -> "Inventory":
        return Inventory.from_dict(self.to_dict())

    def without_controls(self) -> "Inventory":
        """The same world as it stands before anyone wrote a plan."""
        clone = self.copy()
        clone.controls = []
        return clone

    def with_plan_controls(self) -> "Inventory":
        """The same world with every applicable control present but unverified.

        This is the state a plan leaves you in: the steps are written down,
        nothing has been tested.  It exists to show that documentation alone
        does not move the numbers.
        """
        clone = self.copy()
        existing = {(c.asset, c.kind) for c in clone.controls}
        for asset in clone.sorted_assets():
            for kind in APPLICABLE_CONTROLS[asset.kind]:
                if (asset.id, kind) in existing:
                    continue
                depends = ""
                if kind == "secondary_mail_route":
                    others = [
                        a.id
                        for a in clone.assets.values()
                        if a.kind == "mail" and a.id != asset.id
                    ]
                    depends = sorted(others)[0] if others else ""
                clone.controls.append(
                    Control(
                        id=f"{asset.id}--{kind}",
                        asset=asset.id,
                        kind=kind,
                        verified=False,
                        evidence="",
                        detail="generated by plan",
                        depends_on=depends,
                    )
                )
        return clone

    def with_evidence(self, evidence: Dict[str, Any]) -> "Inventory":
        """Return a copy where ``verified`` comes from measured check results.

        ``evidence`` maps control id -> ``{"pass": bool, ...}``.  A control
        with no entry, or an entry that did not pass, stays unverified.  This
        is the only path by which a control becomes verified in a drill, which
        is what stops the after-numbers from being asserted.
        """
        clone = self.copy()
        updated: List[Control] = []
        for c in clone.controls:
            entry = evidence.get(c.id)
            if entry is None:
                updated.append(c if not c.verified else Control(c.id, c.asset, c.kind, False, c.evidence, c.detail))
                continue
            passed = bool(entry.get("pass"))
            ref = entry.get("evidence", "")
            updated.append(Control(c.id, c.asset, c.kind, passed, ref if passed else "", c.detail, c.depends_on))
        clone.controls = updated
        return clone

    # ----------------------------------------------------------------- report

    def summary(self) -> Dict[str, Any]:
        by_kind: Dict[str, int] = {}
        for a in self.assets.values():
            by_kind[a.kind] = by_kind.get(a.kind, 0) + 1
        return {
            "owner": self.owner,
            "assets": len(self.assets),
            "critical_assets": len(self.critical_assets()),
            "edges": len(self.edges),
            "controls": len(self.controls),
            "verified_controls": len([c for c in self.controls if c.verified]),
            "by_kind": by_kind,
        }
