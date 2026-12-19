"""Exit plan generator.

A plan here is not a checklist of security advice.  Each step is tied to one
control, carries the command that proves it, and states what it does not fix -
because the useful part of an exit plan is knowing where it still fails.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from .graph import DependencyGraph
from .model import APPLICABLE_CONTROLS, CONTROL_WEIGHTS, Inventory
from .score import AssetScore, score_asset


@dataclass(frozen=True)
class StepSpec:
    title: str
    minutes: int
    action: str
    verify: str
    rollback: str
    does_not_fix: str


def _spec(kind: str, asset: str, provider: str, depends: str) -> StepSpec:
    """The prose for one control.  Written per kind, not per asset."""
    if kind == "offplatform_credential":
        return StepSpec(
            title="Hold the credential outside the provider",
            minutes=15,
            action=(
                f"Put the username, password, TOTP secret and any recovery codes for {provider} "
                "into a store that is reachable without that provider and without your primary "
                "mailbox: an offline password database, plus one printed copy kept off-site. "
                "If the only copy of the password lives in the browser profile signed into that "
                "same account, this control does not exist yet."
            ),
            verify=(
                "zarvadon-continuity verify kit --kit kit.json --asset "
                f"{asset}  # must list {asset} under \"covered\""
            ),
            rollback=(
                f"If the store leaks, rotate the password at {provider} first, then re-run the "
                "kit check so the evidence matches the new secret."
            ),
            does_not_fix=(
                "A provider that has already decided you are not you. Credentials prove identity "
                "only while the provider still accepts them; that is why this is one control of "
                "five and not the whole plan."
            ),
        )
    if kind == "secondary_mail_route":
        via = f" (wired to {depends})" if depends else ""
        return StepSpec(
            title="Prove a second mailbox receives mail",
            minutes=45,
            action=(
                "Create a mailbox on a second mail host, on a domain registered at a second "
                "registrar, with DNS at a second provider" + via + ". Add that address as the "
                "recovery address on every account in this inventory. Then send a message to it "
                "and confirm it lands: a recovery address that has never received a message is a "
                "guess, not a route."
            ),
            verify=(
                "zarvadon-continuity verify mail --route route.json --from you@primary --to "
                f"recovery@secondary  # must print \"stage\": \"delivered\""
            ),
            rollback=(
                "If the second host starts bouncing, keep the address but move the mailbox; the "
                "value is the address being outside the first provider, not the host you chose."
            ),
            does_not_fix=(
                "A provider that silently ignores your recovery address, which some do for "
                "accounts under review. Only a drill where you actually recover an account "
                "tests that."
            ),
        )
    if kind == "export_backup":
        return StepSpec(
            title="Take an export that opens",
            minutes=30,
            action=(
                f"Export everything {provider} holds that you could not recreate, write it to a "
                "medium outside the provider, and open one file from the archive. A backup job "
                "that reports success into a zero-byte file is the most common form of no backup."
            ),
            verify=(
                f"zarvadon-continuity verify export --archive {asset}-export.zip  # must report "
                "members > 0, age under 30 days, and a digest"
            ),
            rollback="Keep the previous archive until the new one passes the check.",
            does_not_fix=(
                "What the provider never let you export: history, comments, and anything the "
                "export format quietly omits."
            ),
        )
    if kind == "second_provider":
        return StepSpec(
            title="Keep the function alive without the account",
            minutes=120,
            action=(
                f"Build a path that does not pass through {provider}: for a domain, a second "
                "domain name at a second registrar serving the same content, with the registry "
                "lock on and the auth code in the offline kit; for hosting, a deployable copy in "
                "a second registry plus infrastructure defined in a repository; for payments, a "
                "second processor account opened before it is needed, carrying at least one "
                "recurring charge."
            ),
            verify=(
                "zarvadon-continuity verify dns-failover --domain <your-domain> --ns <ns-ip>  # "
                "the candidate nameserver must answer with the zone's SOA and the AA bit set"
            ),
            rollback=(
                "Keep the second path passive until an incident: two live providers billing you "
                "monthly is its own failure mode."
            ),
            does_not_fix=(
                "A registrar can still hold your name. Nothing removes that except not depending "
                "on the name; the second domain is the actual exit, and it is the step people "
                "skip."
            ),
        )
    if kind == "documented_drill":
        return StepSpec(
            title="Write the procedure and run it once",
            minutes=120,
            action=(
                f"Write down the recovery procedure for {provider}: the exact URL, the exact "
                "support path, the account identifiers, and what to say. Then run it once with "
                "the account owner unavailable, and record every step that failed. An untested "
                "procedure is a paragraph, not a control."
            ),
            verify=(
                "No automated check exists for this one, by design: it stays unverified in the "
                "score until a human drill log exists."
            ),
            rollback="Not applicable.",
            does_not_fix=(
                "The outcome of a real dispute. A drill proves your own steps work; it does not "
                "prove the provider will answer."
            ),
        )
    raise KeyError(f"no step spec for control kind {kind!r}")


def build_plan(inventory: Inventory, graph: DependencyGraph) -> str:
    lines: List[str] = []
    lines.append(f"# Exit plan - {inventory.owner}")
    lines.append("")
    lines.append(
        "Generated from `{}` ({} assets, {} critical). Ordered by what the drill says hurts "
        "most first, not by what is easiest.".format(
            inventory.source or "inventory", len(inventory.assets), len(inventory.critical_assets())
        )
    )
    lines.append("")
    lines.append("## Order of work")
    lines.append("")
    lines.append("| # | asset | provider | criticality | blast radius | readiness | steps |")
    lines.append("|---|-------|----------|-------------|--------------|-----------|-------|")
    order = graph.ranked_blast_radius()
    scores: Dict[str, AssetScore] = {a.id: score_asset(inventory, a.id) for a in inventory.assets.values()}
    for i, radius in enumerate(order, start=1):
        asset = inventory.asset(radius.asset_id)
        s = scores[radius.asset_id]
        steps = len(APPLICABLE_CONTROLS[asset.kind])
        lines.append(
            f"| {i} | `{asset.id}` | {asset.provider} | {asset.criticality} | "
            f"{len(radius.transitive)} asset(s) | {s.score}/{s.max_score} | {steps} |"
        )
    lines.append("")

    for radius in order:
        asset = inventory.asset(radius.asset_id)
        s = scores[radius.asset_id]
        lines.append(f"## {asset.id} - {asset.provider}")
        lines.append("")
        lines.append(f"**Kind.** {asset.kind}, criticality {asset.criticality}/5.")
        lines.append("")
        if radius.transitive:
            lines.append(
                "**Why it matters.** Losing this takes {} other asset(s) with it: {}.".format(
                    len(radius.transitive), ", ".join(f"`{a}`" for a in radius.transitive)
                )
            )
        else:
            lines.append("**Why it matters.** Nothing else depends on it; the loss is contained.")
        lines.append("")
        lines.append(
            "**Readiness.** {}/{} - {}. Recoverable: {}. Survivable: {}.".format(
                s.score, s.max_score, s.grade, "yes" if s.recoverable else "no", "yes" if s.survivable else "no"
            )
        )
        if asset.notes:
            lines.append("")
            lines.append(f"**Note.** {asset.notes}")
        lines.append("")
        for index, kind in enumerate(APPLICABLE_CONTROLS[asset.kind], start=1):
            existing = [c for c in inventory.controls_for(asset.id) if c.kind == kind]
            depends = existing[0].depends_on if existing else ""
            spec = _spec(kind, asset.id, asset.provider, depends)
            state = "verified" if any(c.verified for c in existing) else "not verified"
            lines.append(f"### {index}. {spec.title} ({CONTROL_WEIGHTS[kind]} pts, ~{spec.minutes} min, {state})")
            lines.append("")
            lines.append(spec.action)
            lines.append("")
            lines.append(f"**Verify.** `{spec.verify}`")
            lines.append("")
            lines.append(f"**Rollback.** {spec.rollback}")
            lines.append("")
            lines.append(f"**What this does not fix.** {spec.does_not_fix}")
            lines.append("")
    return "\n".join(lines)
