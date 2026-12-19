from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse


class ScopeError(ValueError):
    pass


@dataclass(frozen=True)
class ValidatedTarget:
    url: str
    host: str
    port: int
    scheme: str


def validate_url(raw_url: str) -> ValidatedTarget:
    value = raw_url.strip()
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"}:
        raise ScopeError("يجب أن يبدأ الرابط بـ http:// أو https://")
    if not parsed.hostname or parsed.username or parsed.password:
        raise ScopeError("الرابط غير صالح أو يحتوي بيانات اعتماد")

    host = parsed.hostname.lower().rstrip(".")

    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise ScopeError("منفذ الهدف غير صالح") from exc
    if not 1 <= port <= 65535:
        raise ScopeError("منفذ الهدف خارج النطاق")

    normalized = parsed._replace(fragment="").geturl()
    return ValidatedTarget(normalized, host, port, parsed.scheme)


def validate_proxy(raw_url: str | None) -> str | None:
    if not raw_url or not raw_url.strip():
        return None
    return validate_url(raw_url).url
