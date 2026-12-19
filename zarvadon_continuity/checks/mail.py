"""Mail route check: does the second mailbox actually receive a message?

This is the check that separates a recovery plan from a recovery wish.  It
performs a real SMTP transaction, records the server's own response code at
every stage, then opens IMAP on the destination and searches for the
Message-ID it just sent.  If the message is not there, the route does not
work, whatever the documentation says.

Credentials are read from environment variables named in the config file, so
no secret ever lands in an inventory, a report or a git history.
"""

from __future__ import annotations

import imaplib
import json
import os
import secrets
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Dict, List, Optional


class MailCheckError(RuntimeError):
    pass


@dataclass
class MailRoute:
    """One candidate route: where a probe is sent from, and where it must land."""

    smtp_host: str
    smtp_port: int = 587
    smtp_starttls: bool = True
    smtp_user: str = ""
    smtp_password_env: str = ""
    imap_host: str = ""
    imap_port: int = 993
    imap_ssl: bool = True
    imap_user: str = ""
    imap_password_env: str = ""
    mailbox: str = "INBOX"
    timeout: float = 20.0

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "MailRoute":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})  # type: ignore[arg-type]

    @classmethod
    def from_file(cls, path: str | Path) -> "MailRoute":
        with Path(path).open("r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def smtp_password(self) -> str:
        return os.environ.get(self.smtp_password_env, "") if self.smtp_password_env else ""

    def imap_password(self) -> str:
        return os.environ.get(self.imap_password_env, "") if self.imap_password_env else ""


def send_probe(route: MailRoute, sender: str, recipient: str) -> Dict[str, object]:
    nonce = secrets.token_hex(8)
    message_id = make_msgid(domain="probe.zarvadon.continuity")
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = f"[continuity probe] {nonce}"
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = message_id
    msg["X-Continuity-Probe"] = nonce
    msg.set_content(
        "This is an automated delivery probe sent by zarvadon-continuity.\n"
        f"nonce: {nonce}\n"
        "If you are reading this in a mailbox you did not expect, the probe was "
        "misdelivered, which is itself the finding.\n"
    )

    stages: List[Dict[str, object]] = []
    started = time.monotonic()
    smtp: Optional[smtplib.SMTP] = None
    try:
        smtp = smtplib.SMTP(route.smtp_host, route.smtp_port, timeout=route.timeout)
        stages.append({"stage": "connect", "code": smtp.noop()[0]})
        code, banner = smtp.ehlo()
        stages.append({"stage": "ehlo", "code": code, "detail": banner.decode("utf-8", "replace")[:160]})
        if route.smtp_starttls and smtp.has_extn("starttls"):
            code, detail = smtp.starttls(context=ssl.create_default_context())
            stages.append({"stage": "starttls", "code": code, "detail": detail.decode("utf-8", "replace")[:160]})
            code, _ = smtp.ehlo()
            stages.append({"stage": "ehlo_after_tls", "code": code})
        if route.smtp_user:
            smtp.login(route.smtp_user, route.smtp_password())
            stages.append({"stage": "auth", "code": smtp.noop()[0]})
        refused = smtp.send_message(msg, from_addr=sender, to_addrs=[recipient])
        stages.append({"stage": "data", "code": 250, "detail": f"refused={refused}"})
        smtp.quit()
    except (smtplib.SMTPException, OSError) as exc:
        stages.append({"stage": "failed", "error": f"{type(exc).__name__}: {exc}"})
        if smtp is not None:
            try:
                smtp.close()
            except Exception:  # noqa: BLE001 - closing a broken socket must not mask the error
                pass
        return {
            "check": "mail_delivery",
            "pass": False,
            "stage": "send",
            "message_id": message_id,
            "nonce": nonce,
            "stages": stages,
            "error": f"{type(exc).__name__}: {exc}",
            "reasons": ["the probe message was not accepted by the sending server"],
        }

    return {
        "check": "mail_delivery",
        "pass": True,
        "stage": "sent",
        "message_id": message_id,
        "nonce": nonce,
        "stages": stages,
        "latency_ms": round((time.monotonic() - started) * 1000, 1),
        "reasons": ["the sending server accepted the probe (250)"],
    }


def confirm_delivery(
    route: MailRoute,
    message_id: str,
    timeout: float = 60.0,
    poll_interval: float = 3.0,
) -> Dict[str, object]:
    started = time.monotonic()
    deadline = started + timeout
    attempts = 0
    last_error = ""
    while True:
        attempts += 1
        client: Optional[imaplib.IMAP4] = None
        try:
            if route.imap_ssl:
                client = imaplib.IMAP4_SSL(route.imap_host, route.imap_port, timeout=route.timeout)
            else:
                client = imaplib.IMAP4(route.imap_host, route.imap_port, timeout=route.timeout)
            if route.imap_user:
                client.login(route.imap_user, route.imap_password())
            typ, _ = client.select(route.mailbox, readonly=True)
            if typ != "OK":
                last_error = f"SELECT {route.mailbox} returned {typ}"
            else:
                typ, data = client.search(None, "HEADER", "Message-ID", message_id)
                ids = (data[0] or b"").split() if typ == "OK" and data else []
                if ids:
                    client.logout()
                    return {
                        "check": "mail_delivery",
                        "pass": True,
                        "stage": "delivered",
                        "message_id": message_id,
                        "mailbox": route.mailbox,
                        "found": [i.decode() for i in ids],
                        "attempts": attempts,
                        "seconds": round(time.monotonic() - started, 1),
                        "reasons": [f"the message was found in {route.mailbox}"],
                    }
                last_error = "not in mailbox yet"
            client.logout()
        except (imaplib.IMAP4.error, OSError, ssl.SSLError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if client is not None:
                try:
                    client.shutdown()
                except Exception:  # noqa: BLE001
                    pass
        if time.monotonic() >= deadline:
            break
        time.sleep(poll_interval)
    return {
        "check": "mail_delivery",
        "pass": False,
        "stage": "confirm",
        "message_id": message_id,
        "attempts": attempts,
        "seconds": round(time.monotonic() - started, 1),
        "error": last_error,
        "reasons": ["the message was sent but never appeared in the destination mailbox"],
    }


def check_mail(route: MailRoute, sender: str, recipient: str, confirm_timeout: float = 60.0) -> Dict[str, object]:
    """Send one probe and confirm it landed. Both halves must pass."""
    sent = send_probe(route, sender, recipient)
    if not sent["pass"]:
        return sent
    confirmed = confirm_delivery(route, str(sent["message_id"]), timeout=confirm_timeout)
    merged = dict(sent)
    merged.update({k: v for k, v in confirmed.items() if k != "check"})
    merged["pass"] = bool(sent["pass"] and confirmed["pass"])
    merged["reasons"] = list(sent.get("reasons", [])) + list(confirmed.get("reasons", []))
    return merged
