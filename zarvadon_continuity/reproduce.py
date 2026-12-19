"""The one-command reproduction.

Runs every check that can run without the owner's credentials, records what
each one actually talked to, then runs the drill on three inventories: the
example and the two public cases.

Nothing here is hand-typed.  If a check fails on your machine, the numbers in
the report change, which is the point.
"""

from __future__ import annotations

import json
import os
import secrets
import time
import zipfile
from pathlib import Path
from typing import Dict, List

from .checks.dns import check_domain, check_nameserver_failover, query
from .checks.export import check_export
from .checks.kit import check_kit
from .checks.mail import MailRoute, confirm_delivery, send_probe
from .checks.tls import check_tls
from .drill import run_drill
from .graph import DependencyGraph
from .model import Inventory
from .plan import build_plan
from .report import render_audit, render_drill, render_evidence
from .score import score_inventory
from .testing.servers import IMAPLite, SMTPSink

ROOT = Path(__file__).resolve().parent.parent


def _mail_end_to_end() -> Dict[str, object]:
    """Send a probe through a local SMTP server and find it in a local IMAP store."""
    user = "recovery@secondary.test"
    password = secrets.token_urlsafe(12)
    sink = SMTPSink(users={user: password}).start()
    imap = IMAPLite(users={user: password}).start()
    os.environ["CONTINUITY_PROBE_PASSWORD"] = password
    route = MailRoute(
        smtp_host="127.0.0.1",
        smtp_port=sink.port,
        smtp_starttls=False,
        smtp_user=user,
        smtp_password_env="CONTINUITY_PROBE_PASSWORD",
        imap_host="127.0.0.1",
        imap_port=imap.port,
        imap_ssl=False,
        imap_user=user,
        imap_password_env="CONTINUITY_PROBE_PASSWORD",
        timeout=10.0,
    )
    try:
        sent = send_probe(route, "billing@primary.test", user)
        # The relay step: the mail host hands the accepted message to the mailbox.
        imap.messages = list(sink.messages)
        confirmed = confirm_delivery(route, str(sent["message_id"]), timeout=10, poll_interval=0.5)
        result = dict(sent)
        result.update({k: v for k, v in confirmed.items() if k != "check"})
        result["pass"] = bool(sent.get("pass") and confirmed.get("pass"))
        result["reasons"] = list(sent.get("reasons", [])) + list(confirmed.get("reasons", []))
        result["relay"] = "local SMTP sink handed the accepted message to the local IMAP store"
        result["smtp_port"] = sink.port
        result["imap_port"] = imap.port
        return result
    finally:
        sink.stop()
        imap.stop()
        os.environ.pop("CONTINUITY_PROBE_PASSWORD", None)


def _mail_negative() -> Dict[str, object]:
    """The same confirmation step, pointed at a message that was never sent."""
    user = "recovery@secondary.test"
    password = secrets.token_urlsafe(12)
    sink = SMTPSink(users={user: password}).start()
    imap = IMAPLite(users={user: password}).start()
    os.environ["CONTINUITY_PROBE_PASSWORD"] = password
    route = MailRoute(
        smtp_host="127.0.0.1",
        smtp_port=sink.port,
        smtp_starttls=False,
        imap_host="127.0.0.1",
        imap_port=imap.port,
        imap_ssl=False,
        imap_user=user,
        imap_password_env="CONTINUITY_PROBE_PASSWORD",
        timeout=5.0,
    )
    try:
        imap.messages = []
        return confirm_delivery(route, "<never-sent@probe.zarvadon.continuity>", timeout=2, poll_interval=0.5)
    finally:
        sink.stop()
        imap.stop()
        os.environ.pop("CONTINUITY_PROBE_PASSWORD", None)


def _make_archive(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in ("fixtures/inventory.example.json", "fixtures/kit.example.json", "README.md"):
            target = ROOT / name
            if target.exists():
                zf.write(target, arcname=name)
        zf.writestr("export/README.txt", "stand-in export archive produced by reproduce\n")
    return path


def reproduce(out_dir: str = "evidence", quiet: bool = False) -> Dict[str, object]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    evidence_path = out / "evidence.json"
    if evidence_path.exists():
        evidence_path.unlink()

    started = time.time()
    live: Dict[str, object] = {"dns": [], "tls": [], "dns_failover": []}
    discrimination: List[Dict[str, object]] = []
    entries: Dict[str, Dict[str, object]] = {}

    def add(control_id: str, result: Dict[str, object], source: str, target: str) -> None:
        raw = out / "raw" / f"{result.get('check')}-{control_id.replace('--', '-')}.json"
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_text(json.dumps(result, indent=2), encoding="utf-8")
        entries[control_id] = {
            "pass": bool(result.get("pass")),
            "check": result.get("check", ""),
            "source": source,
            "target": target,
            "evidence": str(raw.relative_to(out)),
            "summary": "; ".join(str(r) for r in (result.get("reasons") or [])[:3]),
            "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

    # 1. mail route, end to end against local servers
    mail_result = _mail_end_to_end()
    if not quiet:
        print(f"mail: pass={mail_result['pass']} stage={mail_result.get('stage')}")
    add("mail-primary--secondary_mail_route", mail_result, "test-double", "local SMTP + IMAP doubles")

    mail_negative = _mail_negative()
    discrimination.append(
        {
            "check": "mail_delivery",
            "expected": "fail",
            "observed": "pass" if mail_negative.get("pass") else "fail",
            "detail": "confirmation step against a Message-ID that was never sent",
        }
    )

    # 2. live DNS and TLS against public targets
    targets = json.loads((ROOT / "fixtures/live-targets.json").read_text(encoding="utf-8"))
    for domain in targets["domains"]:
        result = check_domain(domain)
        live["dns"].append(result)
        if not quiet:
            print(f"dns {domain}: resolves={result['resolves']} ns_operators={result['ns_operator_count']}")
    for host in targets["hosts"]:
        result = check_tls(host)
        live["tls"].append(result)
        if not quiet:
            print(f"tls {host}: days_left={result.get('days_left')} pass={result['pass']}")

    # 3. nameserver failover: a real authoritative server passes, a recursive
    #    resolver must not be mistaken for one
    first = live["dns"][0] if live["dns"] else {}
    ns_hosts = list(first.get("ns", []))[:1]
    if ns_hosts:
        try:
            ns_ips = query(ns_hosts[0], "A", "1.1.1.1").values("A")
        except Exception:  # noqa: BLE001 - a failed lookup is a result, not a crash
            ns_ips = []
        if ns_ips:
            good = check_nameserver_failover(str(first.get("domain")), (ns_ips[0],))
            live["dns_failover"].append(good)
            bad = check_nameserver_failover(str(first.get("domain")), ("8.8.8.8",))
            live["dns_failover"].append(bad)
            discrimination.append(
                {
                    "check": "dns_failover",
                    "expected": "authoritative server passes, recursive resolver fails",
                    "observed": f"authoritative={'pass' if good['pass'] else 'fail'}, "
                    f"recursive={'pass' if bad['pass'] else 'fail'}",
                    "detail": f"{ns_hosts[0]} -> {ns_ips[0]} vs 8.8.8.8",
                }
            )

    # 4. recovery kit coverage, and a deliberately incomplete kit
    inventory = Inventory.load(ROOT / "fixtures/inventory.example.json")
    critical_ids = [a.id for a in inventory.critical_assets()]
    kit = check_kit(ROOT / "fixtures/kit.example.json", critical_ids)
    for asset_id, detail in (kit.get("per_asset") or {}).items():
        if not detail.get("pass"):
            continue
        per_asset = {
            "check": "recovery_kit",
            "pass": True,
            "kit": kit.get("kit"),
            "asset": asset_id,
            "reasons": [detail.get("reason", "")],
        }
        add(f"{asset_id}--offplatform_credential", per_asset, "fixture", "fixtures/kit.example.json")
    partial = check_kit(ROOT / "fixtures/kit.partial.json", critical_ids)
    discrimination.append(
        {
            "check": "recovery_kit",
            "expected": "fail",
            "observed": "pass" if partial.get("pass") else "fail",
            "detail": f"incomplete kit: missing={len(partial.get('missing', []))}, "
            f"incomplete={len(partial.get('incomplete', []))}",
        }
    )

    # 5. export integrity, and an empty file that must not pass
    archive = _make_archive(out / "raw" / "code-host-export.zip")
    export = check_export(archive, max_age_days=30)
    add("code-host--export_backup", export, "fixture", str(archive.relative_to(out)))
    empty = out / "raw" / "empty-export.zip"
    empty.write_bytes(b"")
    empty_result = check_export(empty)
    discrimination.append(
        {
            "check": "export_integrity",
            "expected": "fail",
            "observed": "pass" if empty_result.get("pass") else "fail",
            "detail": "zero-byte file named like an export",
        }
    )

    evidence_path.write_text(
        json.dumps({"generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "entries": entries}, indent=2),
        encoding="utf-8",
    )

    # 6. drill: before / plan only / after, on the example and the two cases
    example_drill = run_drill(inventory, entries)
    (out / "drill.json").write_text(json.dumps(example_drill.to_dict(), indent=2), encoding="utf-8")

    cases: Dict[str, object] = {}
    for name in ("case-billing-mail", "case-registrar"):
        case_inv = Inventory.load(ROOT / f"fixtures/{name}.json")
        case_drill = run_drill(case_inv)
        cases[name] = {
            "aggregate": case_drill.aggregate(),
            "graph": DependencyGraph(case_inv).to_dict(),
        }
        (out / f"{name}.md").write_text(render_drill(case_drill), encoding="utf-8")

    # 7. write the reports
    graph = DependencyGraph(inventory)
    score = score_inventory(inventory)
    (out / "AUDIT.md").write_text(render_audit(inventory, graph, score), encoding="utf-8")
    (out / "EXIT_PLAN.md").write_text(build_plan(inventory, graph), encoding="utf-8")
    (out / "DRILL.md").write_text(render_drill(example_drill), encoding="utf-8")
    (out / "EVIDENCE.md").write_text(render_evidence(entries), encoding="utf-8")
    (out / "live-checks.json").write_text(json.dumps(live, indent=2), encoding="utf-8")

    aggregate = example_drill.aggregate()
    summary = {
        "seconds": round(time.time() - started, 1),
        "evidence_controls": len(entries),
        "evidence_sources": _mix(entries),
        "before": aggregate.get("before", {}),
        "plan_only": aggregate.get("plan_only", {}),
        "after": aggregate.get("after", {}),
        "cases": {name: data["aggregate"] for name, data in cases.items()},
        "discrimination": discrimination,
        "live_checks": {
            "domains": [
                {
                    "domain": d.get("domain"),
                    "resolves": d.get("resolves"),
                    "ns_operators": d.get("ns_operator_count"),
                    "dns_diversity": d.get("dns_diversity"),
                }
                for d in live["dns"]
            ],
            "tls": [{"host": t.get("host"), "days_left": t.get("days_left"), "pass": t.get("pass")} for t in live["tls"]],
        },
        "out_dir": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def _mix(entries: Dict[str, Dict[str, object]]) -> Dict[str, int]:
    mix: Dict[str, int] = {}
    for entry in entries.values():
        source = str(entry.get("source", "unknown"))
        mix[source] = mix.get(source, 0) + 1
    return mix
