"""Lockout drill: revoke a platform and see what actually survives.

This is the measurement part of the package, and it is a *simulation*.  It
runs on the dependency graph you supplied, not on live accounts.  That limit
is stated in every report it produces, because a simulation that is presented
as a live test is worse than no test.

What it measures, per scenario (one asset revoked):

* how many critical assets stop working, directly or by cascade,
* how many of those are *unrecoverable* - no verified control gets you back in,
* how many steps of recovery had to be taken,
* which assets recovered, and through which control.

Three phases are run over the same graph and the same scenarios:

``before``      no controls at all: the state of someone who has never planned.
``plan_only``   every applicable control written down, none tested.
``after``       the same controls, verified only where a check actually passed.

``plan_only`` exists to make one point with numbers instead of adjectives: a
plan nobody tested performs exactly like no plan.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .model import (
    CRITICAL_THRESHOLD,
    RECOVERY_CONTROLS,
    Control,
    Inventory,
)

OK = "ok"
DEGRADED = "degraded"
LOCKED = "locked"
LOST = "lost"

PHASES: Tuple[str, ...] = ("before", "plan_only", "after")


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    lock: Tuple[str, ...]
    origin: str = "auto"

    def to_dict(self) -> Dict[str, object]:
        return {"id": self.id, "title": self.title, "lock": list(self.lock), "origin": self.origin}


@dataclass
class PhaseResult:
    scenario: str
    phase: str
    statuses: Dict[str, str] = field(default_factory=dict)
    steps: int = 0
    events: List[str] = field(default_factory=list)
    critical_affected: int = 0
    critical_lost: int = 0
    collateral_lost: int = 0
    recovered: List[str] = field(default_factory=list)
    evidence_mix: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return {
            "scenario": self.scenario,
            "phase": self.phase,
            "statuses": self.statuses,
            "steps": self.steps,
            "events": self.events,
            "critical_affected": self.critical_affected,
            "critical_lost": self.critical_lost,
            "collateral_lost": self.collateral_lost,
            "recovered": self.recovered,
            "evidence_mix": self.evidence_mix,
        }


def scenarios_for(inventory: Inventory, extra: Sequence[Scenario] = ()) -> List[Scenario]:
    """One lockout per critical asset, plus any named case scenarios."""
    auto = [
        Scenario(
            id=f"lock-{asset.id}",
            title=f"{asset.provider} revokes {asset.id}",
            lock=(asset.id,),
        )
        for asset in inventory.sorted_assets()
        if asset.criticality >= CRITICAL_THRESHOLD
    ]
    known = {s.id: s for s in auto}
    for scenario in extra:
        known.setdefault(scenario.id, scenario)
    return sorted(known.values(), key=lambda s: s.id)


def _usable_controls(
    inventory: Inventory,
    asset_id: str,
    kinds: Iterable[str],
    statuses: Dict[str, str],
) -> List[Control]:
    """Verified controls whose own dependency is still standing."""
    out = []
    for control in inventory.verified_controls(asset_id, kinds):
        if control.depends_on and statuses.get(control.depends_on, OK) != OK:
            continue
        out.append(control)
    return out


def run_phase(
    inventory: Inventory,
    scenario: Scenario,
    phase: str,
    evidence: Optional[Dict[str, Dict[str, object]]] = None,
) -> PhaseResult:
    statuses: Dict[str, str] = {aid: OK for aid in inventory.assets}
    result = PhaseResult(scenario=scenario.id, phase=phase)
    for asset_id in scenario.lock:
        if asset_id not in statuses:
            raise KeyError(f"scenario {scenario.id!r} locks unknown asset {asset_id!r}")
        statuses[asset_id] = LOCKED
        result.events.append(f"revoked: {asset_id}")
        result.steps += 1

    def is_down(aid: str) -> bool:
        return statuses.get(aid) in (LOCKED, LOST)

    changed = True
    guard = 0
    while changed and guard < 200:
        changed = False
        guard += 1
        for edge in inventory.edges:
            src, dst, kind = edge.src, edge.dst, edge.kind
            if not is_down(dst) or statuses[src] != OK:
                continue
            result.steps += 1
            if kind == "auth_recovery":
                usable = _usable_controls(inventory, src, RECOVERY_CONTROLS, statuses)
                if usable:
                    result.recovered.append(f"{src} via {usable[0].kind}")
                    result.events.append(f"recovered: {src} ({usable[0].kind})")
                else:
                    statuses[src] = LOCKED
                    result.events.append(f"cascaded: {src} lost its only reset path ({dst})")
                    changed = True
            elif kind == "sso":
                usable = _usable_controls(inventory, src, ("offplatform_credential",), statuses)
                if usable:
                    result.recovered.append(f"{src} via {usable[0].kind}")
                else:
                    statuses[src] = LOCKED
                    result.events.append(f"cascaded: {src} front door gone ({dst})")
                    changed = True
            elif kind == "dns":
                if _usable_controls(inventory, src, ("second_provider",), statuses):
                    statuses[src] = DEGRADED
                    result.events.append(f"degraded: {src} served by a second provider")
                else:
                    statuses[src] = LOST
                    result.events.append(f"lost: {src} has no name without {dst}")
                changed = True
            elif kind == "billing":
                if _usable_controls(inventory, src, ("second_provider",), statuses):
                    statuses[src] = DEGRADED
                    result.events.append(f"degraded: {src} moved to a second payment rail")
                else:
                    statuses[src] = LOST
                    result.events.append(f"lost: {src} unpaid and gone")
                changed = True
            elif kind == "deploy":
                if _usable_controls(inventory, src, ("second_provider", "export_backup"), statuses):
                    statuses[src] = DEGRADED
                    result.events.append(f"degraded: {src} deployable from an off-platform copy")
                else:
                    statuses[src] = LOST
                    result.events.append(f"lost: {src} cannot be shipped")
                changed = True

    result.statuses = statuses
    revoked = set(scenario.lock)
    for asset in inventory.assets.values():
        if asset.criticality < CRITICAL_THRESHOLD:
            continue
        if statuses[asset.id] != OK:
            result.critical_affected += 1
        if statuses[asset.id] in (LOST, LOCKED):
            result.critical_lost += 1
            if asset.id not in revoked:
                # The revoked asset is gone by definition; what matters is what
                # it took with it.
                result.collateral_lost += 1
    if evidence:
        mix: Dict[str, int] = {}
        for control in inventory.controls:
            if not control.verified:
                continue
            source = str(evidence.get(control.id, {}).get("source", "unknown"))
            mix[source] = mix.get(source, 0) + 1
        result.evidence_mix = mix
    return result


@dataclass
class DrillReport:
    inventory: str
    scenarios: List[Scenario]
    results: List[PhaseResult]

    def by_phase(self, phase: str) -> List[PhaseResult]:
        return [r for r in self.results if r.phase == phase]

    def aggregate(self) -> Dict[str, Dict[str, object]]:
        out: Dict[str, Dict[str, object]] = {}
        for phase in PHASES:
            rows = self.by_phase(phase)
            if not rows:
                continue
            out[phase] = {
                "scenarios": len(rows),
                "critical_assets_unrecoverable": sum(r.critical_lost for r in rows),
                "collateral_critical_lost": sum(r.collateral_lost for r in rows),
                "critical_assets_affected": sum(r.critical_affected for r in rows),
                "scenarios_with_no_critical_loss": sum(1 for r in rows if r.collateral_lost == 0),
                "mean_recovery_steps": round(sum(r.steps for r in rows) / len(rows), 1),
                "evidence_mix": rows[0].evidence_mix if rows else {},
            }
        return out

    def to_dict(self) -> Dict[str, object]:
        return {
            "inventory": self.inventory,
            "simulation": True,
            "scenarios": [s.to_dict() for s in self.scenarios],
            "aggregate": self.aggregate(),
            "results": [r.to_dict() for r in self.results],
        }

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")


def run_drill(
    inventory: Inventory,
    evidence: Optional[Dict[str, Dict[str, object]]] = None,
    extra_scenarios: Sequence[Scenario] = (),
) -> DrillReport:
    scenarios = scenarios_for(inventory, extra_scenarios)
    before = inventory.without_controls()
    plan_only = inventory.with_plan_controls()
    after = inventory.with_plan_controls()
    if evidence:
        after = after.with_evidence(evidence)

    results: List[PhaseResult] = []
    for scenario in scenarios:
        results.append(run_phase(before, scenario, "before"))
        results.append(run_phase(plan_only, scenario, "plan_only"))
        results.append(run_phase(after, scenario, "after", evidence=evidence))
    return DrillReport(inventory=inventory.owner, scenarios=scenarios, results=results)


def load_evidence(path: str | Path) -> Dict[str, Dict[str, object]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return data.get("entries", data)
