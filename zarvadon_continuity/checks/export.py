"""Export integrity check: is there a backup, is it recent, does it open?

The failure this catches is the one that only shows up on the bad day: a
backup job that has been "succeeding" for a year into a file that is empty,
truncated, or a format nothing can open.  The check is deliberately blunt -
age, size, digest, and whether the archive actually lists members.
"""

from __future__ import annotations

import hashlib
import tarfile
import time
import zipfile
from pathlib import Path
from typing import Dict


def _sha256(path: Path, chunk: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def check_export(archive: str | Path, max_age_days: float = 30.0) -> Dict[str, object]:
    path = Path(archive)
    result: Dict[str, object] = {
        "check": "export_integrity",
        "archive": str(path),
        "pass": False,
        "reasons": [],
    }
    reasons = result["reasons"]  # type: ignore[assignment]
    if not path.exists():
        result["error"] = "archive not found"
        reasons.append("no export exists at the configured path")
        return result

    stat = path.stat()
    age_days = round((time.time() - stat.st_mtime) / 86400, 2)
    result.update(
        {
            "bytes": stat.st_size,
            "age_days": age_days,
            "sha256": _sha256(path),
        }
    )
    members = 0
    opened = ""
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as zf:
                bad = zf.testzip()
                members = len(zf.namelist())
                opened = "zip"
                if bad is not None:
                    reasons.append(f"corrupt member in archive: {bad}")
                    return result
        elif tarfile.is_tarfile(path):
            with tarfile.open(path) as tf:
                members = len(tf.getmembers())
                opened = "tar"
        else:
            reasons.append("not a zip or tar archive; nothing verified it opens")
            return result
    except (OSError, zipfile.BadZipFile, tarfile.TarError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        reasons.append("the archive could not be opened")
        return result

    result["format"] = opened
    result["members"] = members
    stale = age_days > max_age_days
    empty = members == 0 or stat.st_size == 0
    if stale:
        reasons.append(f"archive is {age_days} days old (limit {max_age_days})")
    if empty:
        reasons.append("archive is empty")
    if not stale and not empty:
        reasons.append(f"{members} members, {stat.st_size} bytes, {age_days} days old, opens as {opened}")
    result["pass"] = bool(opened and not stale and not empty)
    return result
