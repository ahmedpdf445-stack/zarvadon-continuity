"""DNS checks, implemented on raw sockets so the evidence is inspectable.

Why not shell out to dig: an audit tool that needs a binary you may not have
is an audit tool that silently reports "unknown".  This client speaks DNS over
UDP (and TCP on truncation) with the standard library only, so the same check
runs on a laptop, a CI runner and a locked-down server.

The interesting output is not "the domain resolves".  It is:

* do independent resolvers agree on the answer,
* how many independent DNS operators serve the name,
* is mail configured at all, and is there a policy (SPF/DMARC) that a
  replacement sender could inherit,
* where are the CAA records pointing.
"""

from __future__ import annotations

import ipaddress
import random
import socket
import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

QTYPES: Dict[str, int] = {
    "A": 1,
    "NS": 2,
    "CNAME": 5,
    "SOA": 6,
    "MX": 15,
    "TXT": 16,
    "AAAA": 28,
    "CAA": 257,
}
TYPE_NAMES = {v: k for k, v in QTYPES.items()}

DEFAULT_RESOLVERS: Tuple[str, ...] = ("1.1.1.1", "8.8.8.8")


class DNSError(RuntimeError):
    """A query could not be answered."""


@dataclass
class Record:
    name: str
    rtype: str
    ttl: int
    value: str

    def to_dict(self) -> Dict[str, object]:
        return {"name": self.name, "type": self.rtype, "ttl": self.ttl, "value": self.value}


@dataclass
class Response:
    rcode: int
    truncated: bool
    authoritative: bool = False
    answers: List[Record] = field(default_factory=list)
    authority: List[Record] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.rcode == 0

    def values(self, rtype: Optional[str] = None) -> List[str]:
        return [r.value for r in self.answers if rtype is None or r.rtype == rtype]


def _encode_name(name: str) -> bytes:
    out = b""
    for label in name.rstrip(".").split("."):
        if not label:
            continue
        try:
            raw = label.encode("ascii")
        except UnicodeEncodeError:
            raw = label.encode("idna")
        if len(raw) > 63:
            raise DNSError(f"label too long in {name!r}")
        out += bytes([len(raw)]) + raw
    return out + b"\x00"


def build_query(name: str, qtype: int, qid: Optional[int] = None) -> bytes:
    qid = random.randrange(0, 65536) if qid is None else qid
    header = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0)  # RD set
    return header + _encode_name(name) + struct.pack(">HH", qtype, 1)


def _read_name(data: bytes, offset: int) -> Tuple[str, int]:
    labels: List[str] = []
    jumps = 0
    end = offset
    while True:
        if offset >= len(data):
            raise DNSError("truncated name")
        length = data[offset]
        if length & 0xC0 == 0xC0:
            if offset + 1 >= len(data):
                raise DNSError("truncated pointer")
            pointer = ((length & 0x3F) << 8) | data[offset + 1]
            if jumps == 0:
                end = offset + 2
            jumps += 1
            if jumps > 32:
                raise DNSError("compression loop")
            offset = pointer
            continue
        if length == 0:
            offset += 1
            if jumps == 0:
                end = offset
            break
        labels.append(data[offset + 1 : offset + 1 + length].decode("ascii", "replace"))
        offset += 1 + length
    return ".".join(labels), end


def _parse_rdata(data: bytes, rtype: int, offset: int, rdlength: int) -> str:
    chunk = data[offset : offset + rdlength]
    if rtype == 1 and rdlength == 4:
        return str(ipaddress.IPv4Address(chunk))
    if rtype == 28 and rdlength == 16:
        return str(ipaddress.IPv6Address(chunk))
    if rtype in (2, 5, 12):
        name, _ = _read_name(data, offset)
        return name
    if rtype == 15:
        if rdlength < 3:
            return ""
        pref = struct.unpack(">H", chunk[:2])[0]
        name, _ = _read_name(data, offset + 2)
        return f"{pref} {name}"
    if rtype == 16:
        parts: List[str] = []
        i = 0
        while i < len(chunk):
            ln = chunk[i]
            parts.append(chunk[i + 1 : i + 1 + ln].decode("utf-8", "replace"))
            i += 1 + ln
        return "".join(parts)
    if rtype == 257:
        if len(chunk) < 2:
            return ""
        flags = chunk[0]
        taglen = chunk[1]
        tag = chunk[2 : 2 + taglen].decode("ascii", "replace")
        value = chunk[2 + taglen :].decode("utf-8", "replace")
        return f'{flags} {tag} "{value}"'
    return chunk.hex()


def parse_response(data: bytes) -> Response:
    if len(data) < 12:
        raise DNSError("short response")
    _qid, flags, qdcount, ancount, nscount, _arcount = struct.unpack(">HHHHHH", data[:12])
    rcode = flags & 0x000F
    truncated = bool(flags & 0x0200)
    authoritative = bool(flags & 0x0400)
    offset = 12
    for _ in range(qdcount):
        _name, offset = _read_name(data, offset)
        offset += 4
    resp = Response(rcode=rcode, truncated=truncated, authoritative=authoritative)
    for count, target in ((ancount, resp.answers), (nscount, resp.authority)):
        for _ in range(count):
            name, offset = _read_name(data, offset)
            if offset + 10 > len(data):
                break
            rtype, _rclass, ttl, rdlength = struct.unpack(">HHIH", data[offset : offset + 10])
            offset += 10
            try:
                value = _parse_rdata(data, rtype, offset, rdlength)
            except DNSError:
                value = ""
            target.append(
                Record(name=name, rtype=TYPE_NAMES.get(rtype, str(rtype)), ttl=ttl, value=value)
            )
            offset += rdlength
    return resp


def _udp_query(payload: bytes, server: str, timeout: float) -> bytes:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.sendto(payload, (server, 53))
        data, _ = sock.recvfrom(4096)
        return data


def _tcp_query(payload: bytes, server: str, timeout: float) -> bytes:
    with socket.create_connection((server, 53), timeout=timeout) as sock:
        sock.sendall(struct.pack(">H", len(payload)) + payload)
        header = sock.recv(2)
        if len(header) < 2:
            raise DNSError("tcp: no length prefix")
        (length,) = struct.unpack(">H", header)
        chunks = b""
        while len(chunks) < length:
            part = sock.recv(length - len(chunks))
            if not part:
                break
            chunks += part
        return chunks


def query(
    name: str,
    rtype: str,
    server: str = DEFAULT_RESOLVERS[0],
    timeout: float = 3.0,
) -> Response:
    """Ask one resolver one question. Raises DNSError if it cannot answer."""
    if rtype not in QTYPES:
        raise DNSError(f"unsupported record type {rtype!r}")
    qid = random.randrange(0, 65536)
    payload = build_query(name, QTYPES[rtype], qid=qid)
    try:
        data = _udp_query(payload, server, timeout)
    except (socket.timeout, OSError) as exc:
        raise DNSError(f"{server}: {exc}") from exc
    resp = parse_response(data)
    if resp.truncated:
        try:
            data = _tcp_query(payload, server, timeout)
            resp = parse_response(data)
        except OSError:
            pass
    return resp


def _registrable(host: str) -> str:
    """Crude eTLD+1, enough to tell two DNS operators apart."""
    labels = [label for label in host.rstrip(".").split(".") if label]
    if len(labels) <= 2:
        return ".".join(labels)
    two_level = {"co", "com", "net", "org", "ac", "gov", "edu", "or", "ne"}
    if labels[-2] in two_level and len(labels) >= 3:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def check_domain(
    domain: str,
    resolvers: Sequence[str] = DEFAULT_RESOLVERS,
    timeout: float = 3.0,
) -> Dict[str, object]:
    """Collect the facts a domain exit plan depends on."""
    domain = domain.strip().rstrip(".").lower()
    result: Dict[str, object] = {
        "check": "dns",
        "domain": domain,
        "resolvers": list(resolvers),
        "errors": [],
        "per_resolver": {},
        "pass": False,
        "reasons": [],
    }
    errors: List[str] = result["errors"]  # type: ignore[assignment]
    per_resolver: Dict[str, object] = result["per_resolver"]  # type: ignore[assignment]
    reasons: List[str] = result["reasons"]  # type: ignore[assignment]

    a_sets: Dict[str, List[str]] = {}
    for server in resolvers:
        try:
            resp = query(domain, "A", server, timeout)
            values = sorted(resp.values("A"))
            a_sets[server] = values
            per_resolver[server] = {"rcode": resp.rcode, "a": values, "ttl": [r.ttl for r in resp.answers]}
        except DNSError as exc:
            a_sets[server] = []
            per_resolver[server] = {"error": str(exc)}
            errors.append(f"{server}: {exc}")

    answering = {server: values for server, values in a_sets.items() if values}
    result["resolves"] = bool(answering)
    result["resolver_agreement"] = len({tuple(v) for v in answering.values()}) <= 1 if answering else False
    if not result["resolves"]:
        reasons.append("the name did not resolve through any queried resolver")

    primary = resolvers[0]
    try:
        ns_resp = query(domain, "NS", primary, timeout)
        ns_hosts = sorted(ns_resp.values("NS"))
    except DNSError as exc:
        ns_hosts = []
        errors.append(f"NS: {exc}")
    operators = sorted({_registrable(h) for h in ns_hosts})
    result["ns"] = ns_hosts
    result["ns_operators"] = operators
    result["ns_operator_count"] = len(operators)

    ns_ips: List[str] = []
    for host in ns_hosts:
        try:
            ns_ips.extend(query(host, "A", primary, timeout).values("A"))
        except DNSError:
            continue
    result["ns_ip_networks"] = sorted({str(ipaddress.ip_network(f"{ip}/16", strict=False)) for ip in ns_ips})

    try:
        mx_resp = query(domain, "MX", primary, timeout)
        mx = sorted(mx_resp.values("MX"))
    except DNSError as exc:
        mx = []
        errors.append(f"MX: {exc}")
    result["mx"] = mx
    mx_hosts = []
    for entry in mx:
        parts = entry.split()
        host = parts[-1] if parts else ""
        if host and host != ".":
            mx_hosts.append(_registrable(host))
    result["null_mx"] = bool(mx) and not mx_hosts
    result["mx_providers"] = sorted(set(mx_hosts))

    txt: List[str] = []
    for name in (domain, f"_dmarc.{domain}"):
        try:
            txt.extend(query(name, "TXT", primary, timeout).values("TXT"))
        except DNSError:
            continue
    result["spf"] = next((t for t in txt if t.lower().startswith("v=spf1")), "")
    result["dmarc"] = next((t for t in txt if t.lower().startswith("v=dmarc1")), "")

    try:
        caa = query(domain, "CAA", primary, timeout).values("CAA")
    except DNSError:
        caa = []
    result["caa"] = caa

    # The two facts an exit plan actually needs.
    if result["ns_operator_count"] >= 2:
        reasons.append(
            f"{result['ns_operator_count']} independent DNS operators serve the name "
            f"({', '.join(operators)})"
        )
    else:
        reasons.append(
            "a single DNS operator serves the name; losing that account takes the "
            "name's resolution with it"
        )
    result["dns_diversity"] = result["ns_operator_count"] >= 2
    result["pass"] = bool(result["resolves"] and result["dns_diversity"])
    return result


def check_nameserver_failover(
    domain: str,
    candidate_ns: Sequence[str],
    resolvers: Sequence[str] = DEFAULT_RESOLVERS,
    timeout: float = 3.0,
) -> Dict[str, object]:
    """Do the candidate nameservers actually answer for this zone?

    This is the test behind "a domain that resolves through a second
    registrar".  A nameserver listed in WHOIS proves nothing; a nameserver
    that returns the zone's SOA when asked directly proves it holds the zone.
    """
    results: List[Dict[str, object]] = []
    for server in candidate_ns:
        entry: Dict[str, object] = {"ns": server, "authoritative": False, "soa": ""}
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(timeout)
                payload = build_query(domain, QTYPES["SOA"])
                sock.sendto(payload, (server, 53))
                data, _ = sock.recvfrom(4096)
            resp = parse_response(data)
            soa = [r.value for r in resp.answers if r.rtype == "SOA"]
            entry["rcode"] = resp.rcode
            entry["soa"] = soa[0] if soa else ""
            # A recursive resolver will happily return the SOA too; only the
            # AA bit says the server actually holds the zone.
            entry["authoritative"] = resp.rcode == 0 and resp.authoritative and bool(soa)
        except (OSError, DNSError) as exc:
            entry["error"] = str(exc)
        results.append(entry)
    answering = [r for r in results if r["authoritative"]]
    return {
        "check": "dns_failover",
        "domain": domain,
        "nameservers": results,
        "answering_count": len(answering),
        "pass": len(answering) >= 1,
        "reasons": [
            f"{len(answering)} of {len(candidate_ns)} candidate nameserver(s) served the zone"
        ],
    }
