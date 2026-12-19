"""Check registry: one name per check, so a plan step can cite one."""

from __future__ import annotations

from typing import Any, Callable, Dict

from .dns import check_domain, check_nameserver_failover
from .export import check_export
from .kit import check_kit
from .mail import MailRoute, check_mail
from .tls import check_tls


def _dns(**kwargs: Any) -> Dict[str, object]:
    return check_domain(**kwargs)


def _dns_failover(**kwargs: Any) -> Dict[str, object]:
    return check_nameserver_failover(**kwargs)


def _mail(**kwargs: Any) -> Dict[str, object]:
    route = MailRoute.from_dict(kwargs.pop("route"))
    return check_mail(route, **kwargs)


def _kit(**kwargs: Any) -> Dict[str, object]:
    return check_kit(**kwargs)


CHECKS: Dict[str, Callable[..., Dict[str, object]]] = {
    "dns": _dns,
    "dns_failover": _dns_failover,
    "mail_delivery": _mail,
    "recovery_kit": _kit,
    "export_integrity": check_export,
    "tls": check_tls,
}


def run_check(name: str, **kwargs: Any) -> Dict[str, object]:
    try:
        fn = CHECKS[name]
    except KeyError as exc:
        raise KeyError(f"unknown check {name!r}; known: {', '.join(sorted(CHECKS))}") from exc
    return fn(**kwargs)
