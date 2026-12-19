"""Command line interface.

    zarvadon-continuity audit --inventory inventory.json
    zarvadon-continuity plan  --inventory inventory.json --out EXIT_PLAN.md
    zarvadon-continuity verify dns --domain example.com --evidence-out evidence.json
    zarvadon-continuity drill --inventory inventory.json --evidence evidence.json
    zarvadon-continuity reproduce

`reproduce` runs the whole pipeline on the bundled fixtures and writes the
numbers quoted in the README.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Sequence

from .checks.dns import check_domain, check_nameserver_failover
from .checks.export import check_export
from .checks.kit import check_kit
from .checks.mail import MailRoute, check_mail
from .checks.tls import check_tls
from .drill import load_evidence, run_drill
from .graph import DependencyGraph
from .model import Inventory
from .plan import build_plan
from .report import render_audit, render_drill, render_evidence
from .score import score_inventory


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "target"


def record_evidence(
    path: str | Path,
    control_ids: Sequence[str],
    result: Dict[str, object],
    source: str,
    target: str,
) -> Dict[str, object]:
    """Append one check result to an evidence file, with its raw output kept."""
    evidence_path = Path(path)
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    if evidence_path.exists():
        data = json.loads(evidence_path.read_text(encoding="utf-8"))
    else:
        data = {"entries": {}}
    entries: Dict[str, Dict[str, object]] = data.setdefault("entries", {})

    raw_dir = evidence_path.parent / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / f"{_slug(str(result.get('check', 'check')))}-{_slug(target)}.json"
    raw_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    summary = "; ".join(str(r) for r in (result.get("reasons") or [])[:3]) or str(result.get("error", ""))
    for control_id in control_ids:
        entries[control_id] = {
            "pass": bool(result.get("pass")),
            "check": result.get("check", ""),
            "source": source,
            "target": target,
            "evidence": str(raw_path),
            "summary": summary,
            "recorded_at": _now(),
        }
    data["generated"] = _now()
    evidence_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


# --------------------------------------------------------------------- audit


def cmd_audit(args: argparse.Namespace) -> int:
    inventory = Inventory.load(args.inventory)
    graph = DependencyGraph(inventory)
    score = score_inventory(inventory)
    text = render_audit(inventory, graph, score)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    if args.json:
        print(
            json.dumps(
                {
                    "inventory": inventory.summary(),
                    "score": score.to_dict(),
                    "graph": graph.to_dict(),
                },
                indent=2,
            )
        )
    else:
        print(text)
    return 0


# ---------------------------------------------------------------------- plan


def cmd_plan(args: argparse.Namespace) -> int:
    inventory = Inventory.load(args.inventory)
    graph = DependencyGraph(inventory)
    text = build_plan(inventory, graph)
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


# --------------------------------------------------------------------- drill


def cmd_drill(args: argparse.Namespace) -> int:
    inventory = Inventory.load(args.inventory)
    evidence = load_evidence(args.evidence) if args.evidence else {}
    report = run_drill(inventory, evidence)
    text = render_drill(report)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    print(text)
    if args.json:
        print(json.dumps(report.aggregate(), indent=2))
    return 0


# -------------------------------------------------------------------- verify


def _emit(result: Dict[str, object], args: argparse.Namespace, control_ids: Sequence[str]) -> int:
    print(json.dumps(result, indent=2))
    if args.evidence_out and control_ids:
        record_evidence(args.evidence_out, control_ids, result, args.source, args.target or str(result.get("domain") or result.get("host") or result.get("kit") or result.get("archive") or ""))
        print(f"recorded evidence in {args.evidence_out}")
    return 0 if result.get("pass") else 1


def cmd_verify(args: argparse.Namespace) -> int:
    controls = list(args.control_id or [])
    if args.check == "dns":
        result = check_domain(args.domain, resolvers=tuple(args.resolver or ("1.1.1.1", "8.8.8.8")))
        return _emit(result, args, controls)
    if args.check == "dns-failover":
        result = check_nameserver_failover(args.domain, tuple(args.ns))
        return _emit(result, args, controls)
    if args.check == "tls":
        result = check_tls(args.host, port=args.port)
        return _emit(result, args, controls)
    if args.check == "mail":
        route = MailRoute.from_file(args.route)
        result = check_mail(route, args.sender, args.recipient, confirm_timeout=args.confirm_timeout)
        return _emit(result, args, controls)
    if args.check == "kit":
        result = check_kit(args.kit, list(args.asset))
        if args.evidence_out and args.control_template:
            covered = [str(a) for a in result.get("covered", [])]
            ids = [args.control_template.format(asset=a) for a in covered]
            print(json.dumps(result, indent=2))
            record_evidence(args.evidence_out, ids, result, args.source, str(args.kit))
            print(f"recorded evidence for {len(ids)} covered asset(s) in {args.evidence_out}")
            return 0 if result.get("pass") else 1
        return _emit(result, args, controls)
    if args.check == "export":
        result = check_export(args.archive, max_age_days=args.max_age_days)
        return _emit(result, args, controls)
    raise SystemExit(f"unknown check {args.check!r}")


# ------------------------------------------------------------------ reproduce


def cmd_reproduce(args: argparse.Namespace) -> int:
    from .reproduce import reproduce

    summary = reproduce(out_dir=args.out, quiet=args.quiet)
    print(json.dumps(summary, indent=2))
    return 0


# --------------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zarvadon-continuity",
        description="Tested exit plans for platform dependencies.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="score an inventory and list its single points of failure")
    p_audit.add_argument("--inventory", required=True)
    p_audit.add_argument("--out", default="")
    p_audit.add_argument("--json", action="store_true")
    p_audit.set_defaults(func=cmd_audit)

    p_plan = sub.add_parser("plan", help="write the ordered exit plan")
    p_plan.add_argument("--inventory", required=True)
    p_plan.add_argument("--out", default="EXIT_PLAN.md")
    p_plan.set_defaults(func=cmd_plan)

    p_drill = sub.add_parser("drill", help="run the lockout simulation")
    p_drill.add_argument("--inventory", required=True)
    p_drill.add_argument("--evidence", default="")
    p_drill.add_argument("--out", default="")
    p_drill.add_argument("--json", action="store_true")
    p_drill.set_defaults(func=cmd_drill)

    p_verify = sub.add_parser("verify", help="run one check and optionally record its evidence")
    vsub = p_verify.add_subparsers(dest="check", required=True)

    def evidence_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--evidence-out", default="")
        p.add_argument("--control-id", action="append", default=[])
        p.add_argument("--source", default="live", choices=["live", "test-double", "fixture"])
        p.add_argument("--target", default="")

    p = vsub.add_parser("dns")
    p.add_argument("--domain", required=True)
    p.add_argument("--resolver", action="append")
    evidence_args(p)
    p.set_defaults(func=cmd_verify)

    p = vsub.add_parser("dns-failover")
    p.add_argument("--domain", required=True)
    p.add_argument("--ns", action="append", required=True)
    evidence_args(p)
    p.set_defaults(func=cmd_verify)

    p = vsub.add_parser("tls")
    p.add_argument("--host", required=True)
    p.add_argument("--port", type=int, default=443)
    evidence_args(p)
    p.set_defaults(func=cmd_verify)

    p = vsub.add_parser("mail")
    p.add_argument("--route", required=True)
    p.add_argument("--from", dest="sender", required=True)
    p.add_argument("--to", dest="recipient", required=True)
    p.add_argument("--confirm-timeout", type=float, default=60.0)
    evidence_args(p)
    p.set_defaults(func=cmd_verify)

    p = vsub.add_parser("kit")
    p.add_argument("--kit", required=True)
    p.add_argument("--asset", action="append", required=True)
    p.add_argument("--control-template", default="")
    evidence_args(p)
    p.set_defaults(func=cmd_verify)

    p = vsub.add_parser("export")
    p.add_argument("--archive", required=True)
    p.add_argument("--max-age-days", type=float, default=30.0)
    evidence_args(p)
    p.set_defaults(func=cmd_verify)

    p_rep = sub.add_parser("reproduce", help="run the bundled end-to-end reproduction")
    p_rep.add_argument("--out", default="evidence")
    p_rep.add_argument("--quiet", action="store_true")
    p_rep.set_defaults(func=cmd_reproduce)
    return parser


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
