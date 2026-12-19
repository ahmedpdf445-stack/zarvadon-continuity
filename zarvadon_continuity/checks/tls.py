"""TLS certificate check: the one expiry date nobody watches.

A certificate that lapses is a different failure from a lockout, but it is the
same shape of problem: a third party's state silently decides whether your
service exists.  It is cheap to measure, so it is measured.
"""

from __future__ import annotations

import socket
import ssl
from datetime import datetime, timezone
from typing import Dict


def check_tls(host: str, port: int = 443, timeout: float = 8.0) -> Dict[str, object]:
    result: Dict[str, object] = {"check": "tls", "host": host, "port": port, "pass": False}
    context = ssl.create_default_context()
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert()
                cipher = tls.cipher()
    except (OSError, ssl.SSLError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["reasons"] = ["the certificate could not be validated"]
        return result

    not_after = cert.get("notAfter", "")
    days_left = None
    if not_after:
        try:
            expires = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            days_left = (expires - datetime.now(timezone.utc)).days
        except ValueError:
            pass
    subject = {k: v for item in cert.get("subject", ()) for k, v in item}
    issuer = {k: v for item in cert.get("issuer", ()) for k, v in item}

    result.update(
        {
            "not_after": not_after,
            "days_left": days_left,
            "issuer": issuer.get("organizationName") or issuer.get("commonName", ""),
            "subject_cn": subject.get("commonName", ""),
            "san_count": len(cert.get("subjectAltName", ())),
            "cipher": cipher[0] if cipher else "",
            "pass": days_left is not None and days_left > 14,
            "reasons": [
                f"certificate expires in {days_left} day(s)" if days_left is not None else "expiry unknown"
            ],
        }
    )
    return result
