"""Security, SSRF, allowlist, path traversal, and privacy redaction tests."""
from __future__ import annotations

import pytest

from backend.app.security import SecurityError, is_ip_blocked, redact_text, validate_safe_id, validate_target_url


def test_allows_local_traplab_only():
    url = validate_target_url("http://127.0.0.1:8000/traplab/product.html?lab=default")
    assert url.startswith("http://127.0.0.1:8000/traplab/product.html")


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "javascript:alert(1)",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/admin",
        "http://127.0.0.1:8000/traplab/operator.html",
        "http://127.0.0.1:8000/traplab/../etc/passwd",
        "https://user:pass@example.com/",
        "https://example.com/checkout",
    ],
)
def test_blocks_unsafe_or_unlisted_targets(bad_url: str):
    with pytest.raises(SecurityError):
        validate_target_url(bad_url)


def test_private_ip_detection():
    assert is_ip_blocked("127.0.0.1") is True
    assert is_ip_blocked("10.0.0.5") is True
    assert is_ip_blocked("192.168.1.1") is True
    assert is_ip_blocked("169.254.169.254") is True
    assert is_ip_blocked("8.8.8.8") is False


def test_safe_id_blocks_path_traversal():
    assert validate_safe_id("run_abc123-def") == "run_abc123-def"
    with pytest.raises(SecurityError):
        validate_safe_id("../secret")
    with pytest.raises(SecurityError):
        validate_safe_id("a/b")


def test_text_redaction():
    raw = "Contact test@example.com or 9876543210 card 4111 1111 1111 1234"
    clean = redact_text(raw)
    assert "test@example.com" not in clean
    assert "9876543210" not in clean
    assert "4111 1111 1111 1234" not in clean
    assert "[REDACTED-EMAIL]" in clean
    assert "[REDACTED-PHONE]" in clean
    assert "[REDACTED-CARD]" in clean
