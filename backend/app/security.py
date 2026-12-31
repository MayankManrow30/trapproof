"""Security, allowlist, SSRF guard, redaction and safe path controls."""
from __future__ import annotations

import ipaddress
import re
import socket
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse, urlunparse

from .config import settings

SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
SAFE_LAB_RE = re.compile(r"^[a-zA-Z0-9_-]{1,32}$")
ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_LOCAL_PATHS_PREFIX = ("/traplab/",)
ALLOWED_FLOW_ACTIONS = {"navigate", "click", "wait_for", "inspect", "screenshot", "reload"}

# Patterns redacted from captured text/observations (privacy minimization)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
_CARD_RE = re.compile(r"(?<!\d)(?:\d{4}[\s-]?){3}\d{4}(?!\d)")


class SecurityError(ValueError):
    """Raised when a request violates target allowlist or safety rules."""


def validate_safe_id(value: str, label: str = "id") -> str:
    if not value or not SAFE_ID_RE.match(value):
        raise SecurityError(f"Invalid {label}")
    return value


def validate_lab_id(value: Optional[str]) -> Optional[str]:
    if value is None or value == "":
        return None
    if not SAFE_LAB_RE.match(value):
        raise SecurityError("Invalid lab identifier")
    return value


def is_ip_blocked(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_target_url(target_url: str, *, allow_local_traplab: bool = True) -> str:
    """Validate that a target URL is strictly allowlisted.

    P0 only permits the local TrapLab demo allowlist. Arbitrary external URLs and
    private/link-local/metadata IP addresses are rejected.
    """
    if not target_url or not isinstance(target_url, str):
        raise SecurityError("Target URL is required")
    if len(target_url) > 512:
        raise SecurityError("Target URL exceeds maximum length")

    parsed = urlparse(target_url.strip())
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise SecurityError(f"Disallowed URL scheme: {parsed.scheme or 'empty'}")
    if parsed.username or parsed.password:
        raise SecurityError("Credentials in URLs are not permitted")
    if not parsed.hostname:
        raise SecurityError("URL must include a hostname")

    host = parsed.hostname.lower()
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)

    is_local_traplab = (
        allow_local_traplab
        and host in {"127.0.0.1", "localhost"}
        and port == settings.port
        and parsed.scheme.lower() == "http"
        and parsed.path.startswith(ALLOWED_LOCAL_PATHS_PREFIX)
        and "operator" not in parsed.path.lower()
        and ".." not in parsed.path
    )

    if is_local_traplab:
        # Validate optional lab query param strictly
        qs = parse_qs(parsed.query)
        for key, vals in qs.items():
            if key not in {"lab", "sku", "addon", "step"}:
                raise SecurityError(f"Unexpected query parameter: {key}")
            for v in vals:
                if not SAFE_LAB_RE.match(v):
                    raise SecurityError(f"Invalid query value for {key}")
        # Rebuild clean normalized URL
        return urlunparse(("http", f"127.0.0.1:{settings.port}", parsed.path, "", parsed.query, ""))

    # Non-local URLs: strictly block private/loopback/metadata ranges and require allowlist
    try:
        resolved = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SecurityError("Target host could not be resolved") from exc

    for entry in resolved:
        ip_str = entry[4][0]
        if is_ip_blocked(ip_str):
            raise SecurityError("Target resolves to a blocked internal/private IP address")

    raise SecurityError(
        "Only the pre-authorized local TrapLab demo allowlist is enabled in local mode. "
        "External site auditing requires P2 domain ownership verification."
    )


def build_traplab_target(path: str = "/traplab/product.html", lab_id: Optional[str] = None, sku: Optional[str] = None) -> str:
    if not path.startswith("/traplab/") or "operator" in path.lower() or ".." in path:
        raise SecurityError("Invalid TrapLab path")
    params = []
    if lab_id:
        params.append(f"lab={validate_lab_id(lab_id)}")
    if sku:
        if not SAFE_LAB_RE.match(sku):
            raise SecurityError("Invalid SKU")
        params.append(f"sku={sku}")
    query = "&".join(params)
    url = f"http://127.0.0.1:{settings.port}{path}"
    if query:
        url = f"{url}?{query}"
    return validate_target_url(url)


def ensure_within_dir(base_dir: Path, candidate: Path) -> Path:
    resolved_base = base_dir.resolve()
    resolved_candidate = candidate.resolve()
    if resolved_base not in resolved_candidate.parents and resolved_candidate != resolved_base:
        raise SecurityError("Path escapes allowed directory")
    return resolved_candidate


def redact_text(value: Optional[str]) -> Optional[str]:
    if not value:
        return value
    text = _CARD_RE.sub("[REDACTED-CARD]", value)
    text = _EMAIL_RE.sub("[REDACTED-EMAIL]", text)
    text = _PHONE_RE.sub("[REDACTED-PHONE]", text)
    return text


def sanitize_log_value(value: str, max_len: int = 300) -> str:
    redacted = redact_text(value) or ""
    cleaned = redacted.replace("\r", " ").replace("\n", " ")
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned
