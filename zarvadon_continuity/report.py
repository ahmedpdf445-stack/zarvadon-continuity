"""Markdown rendering.  Every report ends with what it does not claim."""

from __future__ import annotations

from typing import Dict, List

from .drill import DrillReport, PHASES
from .graph import DependencyGraph
from .model import Inventory
from .score import InventoryScore

DISCLAIMER = (
    "## What this does not claim\n"
    "\n"
    "- It does not claim any account is safe. It claims that named controls exist and that "
    "specific checks passed on a specific date.\n"
    "- The drill numbers come from a simulation over the dependency graph in the inventory, "
    "not from live accounts. The graph is only as good as the inventory.\n"
    "- A verified control can be revoked tomorrow: a second mailbox can be closed, a second "
    "registrar can lock a name, a card can expire. That is why checks are re-run, not run once.\n"
    "- Coverage is not correctness. A kit that lists a credential proves the credential is "
    "written down, not that it still works.\n"
    "- Nothing here predicts what a provider's support will do. The plan reduces what you "
    "lose; it does not win the argument for you.\n"
)


def render_audit(inventory: Inventory, graph: DependencyGraph, score: InventoryScore) -> str:
    out: List[str] = []
    out.append(f"# Continuity audit - {inventory.owner}")
    out.append("")
    out.append(
        f"Inventory: `{inventory.source or 'inline'}`. {len(inventory.assets)} assets, "
        f"{len(inventory.critical_assets())} of them critical (4/5 or higher), "
        f"{len(inventory.edges)} dependency edges, {len(inventory.controls)} controls "
        f"({len([c for c in inventory.controls if c.verified])} verified)."
    )
    if inventory.notes:
        out.append("")
        out.append(f"> {inventory.notes}")
    out.append("")
    out.append(f"**Weighted readiness: {score.weighted}/100.**")
    out.append("")

    out.append("## Findings")
    out.append("")
    spofs = graph.single_points_of_failure()
    if not spofs:
        out.append("No single points of failure found: every asset that other critical assets "
                   "depend on has a verified way back in.")
    for i, spof in enumerate(spofs, start=1):
        asset = inventory.asset(spof.asset_id)
        radius = graph.blast_radius(spof.asset_id)
        out.append(
            f"**{i}. `{spof.asset_id}` ({asset.provider}) is a single point of failure.** "
            f"{spof.reason}. Losing it affects {len(radius.transitive)} asset(s)"
            + (f": {', '.join('`' + a + '`' for a in radius.transitive)}." if radius.transitive else ".")
        )
        out.append("")
    cycles = graph.cycles()
    if cycles:
        out.append(
            f"**Recovery loops: {len(cycles)}.** Two accounts that each hold the way back into "
            "the other are one account, not two."
        )
        out.append("")
        for cycle in cycles:
            out.append(f"- {cycle}")
        out.append("")

    out.append("## Readiness by asset")
    out.append("")
    out.append("| asset | provider | crit | score | grade | recoverable | survivable | missing |")
    out.append("|-------|----------|------|-------|-------|-------------|------------|---------|")
    for s in score.assets:
        out.append(
            f"| `{s.asset_id}` | {s.provider} | {s.criticality} | {s.score}/{s.max_score} | "
            f"{s.grade} | {'yes' if s.recoverable else 'no'} | {'yes' if s.survivable else 'no'} | "
            f"{', '.join(s.missing) or '-'} |"
        )
    out.append("")
    out.append("## Blast radius, worst first")
    out.append("")
    out.append("| asset | assets affected | critical affected | kinds affected |")
    out.append("|-------|-----------------|-------------------|----------------|")
    for radius in graph.ranked_blast_radius():
        kinds = ", ".join(f"{k}:{v}" for k, v in sorted(radius.by_kind.items()))
        out.append(
            f"| `{radius.asset_id}` | {len(radius.transitive)} | {radius.critical_count} | {kinds or '-'} |"
        )
    out.append("")
    out.append(DISCLAIMER)
    return "\n".join(out)


def render_drill(report: DrillReport) -> str:
    out: List[str] = []
    agg = report.aggregate()
    out.append("# Lockout drill")
    out.append("")
    out.append(
        "**This is a simulation over the dependency graph, not a live test.** Each scenario "
        "revokes one asset and propagates the consequences through the edges. The numbers below "
        "are counts produced by `zarvadon-continuity drill`; anyone can re-run them."
    )
    out.append("")
    out.append(f"{len(report.scenarios)} scenarios, one per critical asset.")
    out.append("")
    out.append("| phase | collateral critical assets unrecoverable (sum) | scenarios with zero collateral loss | mean steps | verified controls by evidence source |")
    out.append("|-------|------------------------------------|-----------------------------------|------------|--------------------------------------|")
    for phase in PHASES:
        if phase not in agg:
            continue
        row = agg[phase]
        mix = row.get("evidence_mix") or {}
        mix_text = ", ".join(f"{k}:{v}" for k, v in sorted(mix.items())) or "none"
        out.append(
            f"| {phase} | {row['collateral_critical_lost']} | "
            f"{row['scenarios_with_no_critical_loss']}/{row['scenarios']} | "
            f"{row['mean_recovery_steps']} | {mix_text} |"
        )
    out.append("")
    out.append("## Per scenario")
    out.append("")
    out.append("| scenario | before | plan only | after |")
    out.append("|----------|--------|-----------|-------|")
    index: Dict[str, Dict[str, int]] = {}
    for result in report.results:
        index.setdefault(result.scenario, {})[result.phase] = result.collateral_lost
    for scenario in report.scenarios:
        row = index.get(scenario.id, {})
        out.append(
            f"| `{scenario.id}` | {row.get('before', '-')} | {row.get('plan_only', '-')} | {row.get('after', '-')} |"
        )
    out.append("")
    out.append(
        "Cells are the number of *other* critical assets that end unrecoverable when the scenario's "
        "asset is revoked. The revoked asset itself is gone by definition, so it is not counted; "
        "the question a drill answers is what it takes with it."
    )
    out.append("")
    out.append("## What the cascade looks like")
    out.append("")
    worst = max(report.results, key=lambda r: (r.collateral_lost, r.steps), default=None)
    if worst is not None:
        out.append(f"Worst case in the `{worst.phase}` phase, scenario `{worst.scenario}`:")
        out.append("")
        for event in worst.events:
            out.append(f"- {event}")
        out.append("")
    out.append(DISCLAIMER)
    return "\n".join(out)


def render_evidence(evidence: Dict[str, Dict[str, object]]) -> str:
    out: List[str] = []
    out.append("# Evidence register")
    out.append("")
    out.append(
        "One row per control that a check passed. `source` says what the check actually talked "
        "to: `live` (public internet or a real account), `test-double` (a local server that "
        "speaks the real protocol), or `fixture` (a file in this repository)."
    )
    out.append("")
    out.append("| control | check | source | target | result |")
    out.append("|---------|-------|--------|--------|--------|")
    for control_id, entry in sorted(evidence.items()):
        out.append(
            f"| `{control_id}` | {entry.get('check', '')} | {entry.get('source', '')} | "
            f"`{entry.get('target', '')}` | {'pass' if entry.get('pass') else 'FAIL'} |"
        )
    out.append("")
    return "\n".join(out)
