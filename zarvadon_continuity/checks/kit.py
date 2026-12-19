"""Recovery-kit coverage check.

A password manager is not a recovery plan if the recovery plan lives inside
the account that got locked.  This check answers three narrow questions:

1. Does an offline kit exist, and does it cover every critical asset?
2. For each covered asset, is there something to authenticate with
   (username plus a secret reference or recovery codes)?
3. Is the kit stored somewhere that a provider outage or a provider lockout
   would take with it (a synced folder on a platform being audited)?

It does not and cannot verify that the secrets work.  Coverage is not
correctness, and the report says so.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

SYNC_MARKERS = (
    "dropbox",
    "google drive",
    "googledrive",
    "onedrive",
    "icloud",
    "box sync",
    "sharepoint",
)


def check_kit(kit_path: str | Path, critical_assets: List[str]) -> Dict[str, object]:
    path = Path(kit_path)
    result: Dict[str, object] = {
        "check": "recovery_kit",
        "kit": str(path),
        "critical_assets": critical_assets,
        "pass": False,
        "covered": [],
        "missing": [],
        "incomplete": [],
        "warnings": [],
        "reasons": [],
    }
    warnings: List[str] = result["warnings"]  # type: ignore[assignment]
    reasons: List[str] = result["reasons"]  # type: ignore[assignment]

    if not path.exists():
        result["error"] = "kit file not found"
        reasons.append("no offline kit exists at the configured path")
        return result

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        reasons.append("the kit could not be parsed")
        return result

    entries: Dict[str, Dict[str, object]] = data.get("assets", {})
    covered: List[str] = result["covered"]  # type: ignore[assignment]
    missing: List[str] = result["missing"]  # type: ignore[assignment]
    incomplete: List[str] = result["incomplete"]  # type: ignore[assignment]

    for asset in critical_assets:
        entry = entries.get(asset)
        if entry is None:
            missing.append(asset)
            continue
        has_user = bool(entry.get("username"))
        has_secret = bool(entry.get("secret_ref") or entry.get("recovery_codes"))
        if has_user and has_secret:
            covered.append(asset)
        else:
            incomplete.append(asset)

    lowered = str(path).lower()
    for marker in SYNC_MARKERS:
        if marker in lowered:
            warnings.append(
                f"the kit sits under {marker!r}; if that platform is one of the audited "
                "dependencies, the kit is inside the blast radius"
            )

    result["per_asset"] = {
        asset: {
            "pass": asset in covered,
            "reason": (
                f"{asset} is covered by the kit with a username and a secret reference"
                if asset in covered
                else f"{asset} has no usable entry in the kit"
            ),
        }
        for asset in critical_assets
    }
    result["pass"] = not missing and not incomplete and bool(critical_assets)
    reasons.append(
        f"{len(covered)}/{len(critical_assets)} critical assets covered by the offline kit"
    )
    if missing:
        reasons.append("no entry for: " + ", ".join(missing))
    if incomplete:
        reasons.append("entry without a usable secret: " + ", ".join(incomplete))
    return result
