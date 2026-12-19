"""A minimal SMTP sink and a minimal IMAP server, for end-to-end tests.

Deliberately small: enough protocol for ``smtplib`` to deliver a message and
for ``imaplib`` to log in, select a mailbox and search by Message-ID.  They
speak the real wire formats, which is the point - the check under test is not
mocked, only the server it talks to is local.
"""

from __future__ import annotations

import base64
import re
import socket
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


def _readline(conn: socket.socket, buf: bytearray) -> bytes:
    while b"\r\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            raise ConnectionError("peer closed")
        buf.extend(chunk)
    line, _, rest = bytes(buf).partition(b"\r\n")
    buf.clear()
    buf.extend(rest)
    return line


@dataclass
class SMTPSink:
    """Accepts mail over SMTP and keeps it in memory."""

    host: str = "127.0.0.1"
    port: int = 0
    users: Dict[str, str] = field(default_factory=dict)
    require_auth: bool = False
    messages: List[Dict[str, object]] = field(default_factory=list)
    _sock: Optional[socket.socket] = None
    _thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------ life

    def start(self) -> "SMTPSink":
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self.port = self._sock.getsockname()[1]
        self._sock.listen(8)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None

    def __enter__(self) -> "SMTPSink":
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def _serve(self) -> None:
        while self._sock is not None:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    # -------------------------------------------------------------- protocol

    def _handle(self, conn: socket.socket) -> None:
        buf = bytearray()
        authed = not self.require_auth
        sender = ""
        recipients: List[str] = []
        try:
            conn.sendall(b"220 localhost zarvadon-continuity test sink\r\n")
            while True:
                line = _readline(conn, buf)
                if not line:
                    continue
                upper = line.upper()
                if upper.startswith(b"EHLO"):
                    conn.sendall(
                        b"250-localhost\r\n"
                        b"250-AUTH PLAIN LOGIN\r\n"
                        b"250-8BITMIME\r\n"
                        b"250 SIZE 10485760\r\n"
                    )
                elif upper.startswith(b"HELO"):
                    conn.sendall(b"250 localhost\r\n")
                elif upper.startswith(b"AUTH PLAIN"):
                    parts = line.split(b" ")
                    blob = parts[2] if len(parts) > 2 else b""
                    ok = self._check_plain(blob)
                    authed = ok
                    conn.sendall(b"235 2.7.0 authenticated\r\n" if ok else b"535 5.7.8 bad credentials\r\n")
                elif upper.startswith(b"AUTH LOGIN"):
                    conn.sendall(b"334 VXNlcm5hbWU6\r\n")
                    user = base64.b64decode(_readline(conn, buf)).decode()
                    conn.sendall(b"334 UGFzc3dvcmQ6\r\n")
                    password = base64.b64decode(_readline(conn, buf)).decode()
                    ok = self.users.get(user) == password
                    authed = ok
                    conn.sendall(b"235 2.7.0 authenticated\r\n" if ok else b"535 5.7.8 bad credentials\r\n")
                elif upper.startswith(b"MAIL FROM"):
                    if not authed:
                        conn.sendall(b"530 5.7.0 authentication required\r\n")
                        continue
                    sender = _addr(line)
                    recipients = []
                    conn.sendall(b"250 2.1.0 ok\r\n")
                elif upper.startswith(b"RCPT TO"):
                    recipient = _addr(line)
                    if self.require_auth and not authed:
                        conn.sendall(b"530 5.7.0 authentication required\r\n")
                    elif not recipient:
                        conn.sendall(b"550 5.1.1 no such user\r\n")
                    else:
                        recipients.append(recipient)
                        conn.sendall(b"250 2.1.5 ok\r\n")
                elif upper.startswith(b"DATA"):
                    if not recipients:
                        conn.sendall(b"503 5.5.1 need RCPT first\r\n")
                        continue
                    conn.sendall(b"354 end with <CRLF>.<CRLF>\r\n")
                    body = bytearray()
                    while True:
                        chunk = _readline(conn, buf)
                        if chunk == b".":
                            break
                        if chunk.startswith(b".."):
                            chunk = chunk[1:]
                        body.extend(chunk + b"\r\n")
                    self.messages.append(
                        {
                            "from": sender,
                            "to": recipients,
                            "raw": bytes(body),
                            "message_id": _header(body.decode("utf-8", "replace"), "Message-ID"),
                            "subject": _header(body.decode("utf-8", "replace"), "Subject"),
                        }
                    )
                    conn.sendall(b"250 2.0.0 queued\r\n")
                elif upper.startswith(b"RSET"):
                    sender, recipients = "", []
                    conn.sendall(b"250 2.0.0 reset\r\n")
                elif upper.startswith(b"NOOP"):
                    conn.sendall(b"250 2.0.0 ok\r\n")
                elif upper.startswith(b"QUIT"):
                    conn.sendall(b"221 2.0.0 bye\r\n")
                    break
                else:
                    conn.sendall(b"502 5.5.2 not implemented\r\n")
        except (ConnectionError, OSError):
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _check_plain(self, blob: bytes) -> bool:
        try:
            decoded = base64.b64decode(blob).split(b"\x00")
        except Exception:  # noqa: BLE001
            return False
        if len(decoded) < 3:
            return False
        user = decoded[1].decode()
        password = decoded[2].decode()
        return self.users.get(user) == password

    # --------------------------------------------------------------- helpers

    def message_ids(self) -> List[str]:
        return [str(m["message_id"]) for m in self.messages]


@dataclass
class IMAPLite:
    """Serves a fixed message list so ``imaplib`` can search it."""

    host: str = "127.0.0.1"
    port: int = 0
    users: Dict[str, str] = field(default_factory=dict)
    messages: List[Dict[str, object]] = field(default_factory=list)
    _sock: Optional[socket.socket] = None

    def start(self) -> "IMAPLite":
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind((self.host, self.port))
        self.port = self._sock.getsockname()[1]
        self._sock.listen(8)
        threading.Thread(target=self._serve, daemon=True).start()
        return self

    def stop(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None

    def __enter__(self) -> "IMAPLite":
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def _serve(self) -> None:
        while self._sock is not None:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        buf = bytearray()
        authed = False
        try:
            conn.sendall(b"* OK [CAPABILITY IMAP4rev1] zarvadon-continuity test imap ready\r\n")
            while True:
                line = _readline(conn, buf)
                if not line:
                    continue
                text = line.decode("utf-8", "replace")
                parts = _split_imap(text)
                if len(parts) < 2:
                    conn.sendall(b"* BAD malformed\r\n")
                    continue
                tag, verb = parts[0], parts[1].upper()
                if verb == "CAPABILITY":
                    conn.sendall(b"* CAPABILITY IMAP4rev1\r\n" + f"{tag} OK CAPABILITY completed\r\n".encode())
                elif verb == "LOGIN":
                    user = _unquote(parts[2]) if len(parts) > 2 else ""
                    password = _unquote(parts[3]) if len(parts) > 3 else ""
                    if self.users.get(user) == password:
                        authed = True
                        conn.sendall(f"{tag} OK [CAPABILITY IMAP4rev1] logged in\r\n".encode())
                    else:
                        conn.sendall(f"{tag} NO [AUTHENTICATIONFAILED] bad credentials\r\n".encode())
                elif verb in ("SELECT", "EXAMINE"):
                    if not authed:
                        conn.sendall(f"{tag} NO not authenticated\r\n".encode())
                        continue
                    count = len(self.messages)
                    conn.sendall(
                        f"* FLAGS (\\Seen \\Deleted)\r\n"
                        f"* {count} EXISTS\r\n"
                        f"* 0 RECENT\r\n"
                        f"* OK [UIDVALIDITY 1] uids valid\r\n"
                        f"* OK [UIDNEXT {count + 1}] next uid\r\n".encode()
                        + f"{tag} OK [READ-ONLY] {parts[2] if len(parts) > 2 else 'INBOX'} selected\r\n".encode()
                    )
                elif verb == "SEARCH":
                    criteria = " ".join(parts[2:])
                    hits = self._search(criteria)
                    conn.sendall(
                        ("* SEARCH" + (" " + " ".join(str(h) for h in hits) if hits else "") + "\r\n").encode()
                        + f"{tag} OK SEARCH completed\r\n".encode()
                    )
                elif verb == "FETCH":
                    seq = parts[2] if len(parts) > 2 else "1"
                    conn.sendall(f"* {seq} FETCH (FLAGS (\\Seen))\r\n".encode() + f"{tag} OK FETCH completed\r\n".encode())
                elif verb == "NOOP":
                    conn.sendall(f"{tag} OK NOOP completed\r\n".encode())
                elif verb == "LOGOUT":
                    conn.sendall(b"* BYE logging out\r\n" + f"{tag} OK LOGOUT completed\r\n".encode())
                    break
                else:
                    conn.sendall(f"{tag} BAD unsupported {verb}\r\n".encode())
        except (ConnectionError, OSError):
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _search(self, criteria: str) -> List[int]:
        match = re.search(r"HEADER\s+Message-ID\s+(.+)$", criteria, re.IGNORECASE)
        if match:
            wanted = match.group(1).strip().strip('"')
            return [
                i + 1
                for i, msg in enumerate(self.messages)
                if str(msg.get("message_id", "")).strip("<>") == wanted.strip("<>")
            ]
        return [i + 1 for i in range(len(self.messages))]


def _header(raw: str, name: str) -> str:
    match = re.search(rf"^{re.escape(name)}:\s*(.+)$", raw, re.MULTILINE | re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _addr(line: bytes) -> str:
    match = re.search(rb"<([^>]*)>", line)
    if match:
        return match.group(1).decode()
    match = re.search(rb":\s*([^\s]+@[^\s]+)", line)
    return match.group(1).decode() if match else ""


def _split_imap(text: str) -> List[str]:
    return re.findall(r'"[^"]*"|\S+', text)


def _unquote(token: str) -> str:
    return token[1:-1] if token.startswith('"') and token.endswith('"') else token
