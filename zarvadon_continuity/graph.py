"""Dependency graph: blast radius, circular recovery, single points of failure.

The graph is the part that turns a list of accounts into an argument.  A list
says "I have eight accounts".  The graph says "four of them are unreachable if
this one goes, and two of those are unreachable even if I have the password,
because the reset goes through the account that is gone".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Set, Tuple

from .model import CRITICAL_THRESHOLD, Inventory


@dataclass(frozen=True)
class BlastRadius:
    asset_id: str
    direct: Tuple[str, ...]
    transitive: Tuple[str, ...]
    critical_count: int
    by_kind: Dict[str, int]


@dataclass(frozen=True)
class Cycle:
    path: Tuple[str, ...]

    def __str__(self) -> str:
        return " -> ".join(self.path + (self.path[0],))


@dataclass(frozen=True)
class SinglePointOfFailure:
    asset_id: str
    critical_dependents: Tuple[str, ...]
    reason: str


class DependencyGraph:
    """Directed graph over assets, with edges read as "src needs dst"."""

    def __init__(self, inventory: Inventory) -> None:
        self.inventory = inventory
        self._dependents: Dict[str, List[Tuple[str, str]]] = {a: [] for a in inventory.assets}
        self._dependencies: Dict[str, List[Tuple[str, str]]] = {a: [] for a in inventory.assets}
        for edge in inventory.edges:
            self._dependents[edge.dst].append((edge.src, edge.kind))
            self._dependencies[edge.src].append((edge.dst, edge.kind))

    # ------------------------------------------------------------ traversal

    def direct_dependents(self, asset_id: str) -> List[Tuple[str, str]]:
        return list(self._dependents.get(asset_id, []))

    def dependencies(self, asset_id: str) -> List[Tuple[str, str]]:
        return list(self._dependencies.get(asset_id, []))

    def blast_radius(self, asset_id: str) -> BlastRadius:
        """Everything that stops working, or becomes unrecoverable, without it."""
        self.inventory.asset(asset_id)
        direct = tuple(sorted({src for src, _ in self._dependents.get(asset_id, [])}))
        seen: Set[str] = set()
        frontier = list(direct)
        while frontier:
            current = frontier.pop()
            if current in seen:
                continue
            seen.add(current)
            for nxt, _ in self._dependents.get(current, []):
                if nxt not in seen:
                    frontier.append(nxt)
        # A cycle can walk back to the asset itself; the blast radius is what
        # else goes with it, so the asset is never its own dependent.
        seen.discard(asset_id)
        by_kind: Dict[str, int] = {}
        for aid in seen:
            kind = self.inventory.asset(aid).kind
            by_kind[kind] = by_kind.get(kind, 0) + 1
        critical = len(
            [a for a in seen if self.inventory.asset(a).criticality >= CRITICAL_THRESHOLD]
        )
        return BlastRadius(
            asset_id=asset_id,
            direct=direct,
            transitive=tuple(sorted(seen)),
            critical_count=critical,
            by_kind=by_kind,
        )

    def ranked_blast_radius(self) -> List[BlastRadius]:
        """Every asset, worst first.  This is the priority order of the audit."""
        radii = [self.blast_radius(a) for a in self.inventory.assets]
        return sorted(
            radii,
            key=lambda r: (
                -r.critical_count,
                -len(r.transitive),
                -self.inventory.asset(r.asset_id).criticality,
                r.asset_id,
            ),
        )

    def cycles(self, max_length: int = 6) -> List[Cycle]:
        """Recovery loops: A needs B to recover, B needs A to recover.

        A loop is not a cosmetic finding.  When the reset path for two assets
        runs through each other, losing either one loses both, and neither
        control the other was supposed to provide can be used.
        """
        found: Dict[Tuple[str, ...], Cycle] = {}
        nodes = sorted(self.inventory.assets)

        def walk(start: str, path: List[str]) -> None:
            if len(path) > max_length:
                return
            tail = path[-1]
            for nxt, _ in self._dependents.get(tail, []):
                if nxt == start and len(path) >= 2:
                    canonical = self._canonical(path)
                    found.setdefault(canonical, Cycle(path=tuple(path)))
                elif nxt not in path and nxt > start:
                    walk(start, path + [nxt])

        for node in nodes:
            walk(node, [node])
        return sorted(found.values(), key=lambda c: (len(c.path), c.path))

    @staticmethod
    def _canonical(path: List[str]) -> Tuple[str, ...]:
        """Rotate a cycle so the same loop is only reported once."""
        smallest = min(range(len(path)), key=lambda i: path[i])
        rotated = path[smallest:] + path[:smallest]
        return tuple(rotated)

    # ------------------------------------------------------------ structural

    def single_points_of_failure(self) -> List[SinglePointOfFailure]:
        """Critical assets that are both widely depended on and unrecoverable.

        Two conditions, both required:

        1. losing the asset takes at least one other *critical* asset with it,
        2. the asset has no verified control that gets the owner back in.

        A widely depended-on asset that can be recovered is a nuisance.  One
        that cannot is the story in every "the platform decided and there was
        nobody to call" thread.
        """
        from .model import RECOVERY_CONTROLS

        out: List[SinglePointOfFailure] = []
        for radius in self.ranked_blast_radius():
            asset = self.inventory.asset(radius.asset_id)
            if radius.critical_count == 0:
                continue
            recovery = self.inventory.verified_controls(asset.id, RECOVERY_CONTROLS)
            if recovery:
                continue
            reasons = []
            if asset.critical:
                reasons.append(f"{asset.provider} is itself critical ({asset.criticality}/5)")
            reasons.append(
                f"losing it takes {radius.critical_count} other critical asset(s) with it"
            )
            reasons.append("no verified off-platform way back in")
            out.append(
                SinglePointOfFailure(
                    asset_id=asset.id,
                    critical_dependents=tuple(
                        a for a in radius.transitive if self.inventory.asset(a).critical
                    ),
                    reason="; ".join(reasons),
                )
            )
        return out

    def recovery_depth(self, asset_id: str) -> int:
        """Shortest chain of accounts needed to get back into ``asset_id``.

        Depth 0 means the asset is recoverable with something held outside all
        providers.  Depth 1 means one other account stands between the owner
        and recovery, and so on.  The number is a count of hops, not minutes.
        """
        from .model import RECOVERY_CONTROLS

        if self.inventory.verified_controls(asset_id, RECOVERY_CONTROLS):
            return 0
        seen = {asset_id}
        frontier = [(asset_id, 0)]
        while frontier:
            current, depth = frontier.pop(0)
            for dst, kind in self._dependencies.get(current, []):
                if kind != "auth_recovery" or dst in seen:
                    continue
                if self.inventory.verified_controls(dst, RECOVERY_CONTROLS):
                    return depth + 1
                seen.add(dst)
                frontier.append((dst, depth + 1))
        return -1  # no chain of accounts ends somewhere held outside

    def to_dict(self) -> Dict[str, object]:
        return {
            "ranked": [
                {
                    "asset": r.asset_id,
                    "critical_dependents": r.critical_count,
                    "transitive": list(r.transitive),
                    "by_kind": r.by_kind,
                }
                for r in self.ranked_blast_radius()
            ],
            "cycles": [list(c.path) for c in self.cycles()],
            "spofs": [
                {
                    "asset": s.asset_id,
                    "critical_dependents": list(s.critical_dependents),
                    "reason": s.reason,
                }
                for s in self.single_points_of_failure()
            ],
        }
