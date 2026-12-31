# © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited.
"""Unit and API tests for TrapProof 2.0 gamechanger features."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.gamechangers import (
    analyze_price_history,
    build_domain_leaderboard,
    canonical_url,
    compute_trust_grade,
    extract_domain,
    generate_complaint_draft,
    generate_github_issue,
    parse_price_minor,
)
from backend.app.main import app


def test_trust_grade_clean_vs_flagged() -> None:
    clean = compute_trust_grade({"finding_counts": {"PASS": 3}, "impact": {}})
    assert clean["grade"] == "A"
    assert clean["score"] == 100

    bad = compute_trust_grade({
        "finding_counts": {"FLAG": 3, "REVIEW": 1},
        "impact": {"potential_flagged_minor": 22900, "baseline_product_minor": 99900},
    })
    assert bad["grade"] in {"D", "F"}
    assert bad["score"] < clean["score"]


def test_complaint_draft_cites_ccpa_and_hashes() -> None:
    run = {
        "id": "run_test123",
        "target": "https://shop.example.in/checkout?ref=abc",
        "created_at": "2026-12-31T00:00:00Z",
        "findings": [
            {
                "category": "Basket Sneaking",
                "status": "FLAG",
                "actual": "Warranty pre-selected",
                "expected": "Unchecked opt-in",
                "suggested_fix": "Uncheck by default",
                "potential_impact_minor": 14900,
                "currency": "INR",
            }
        ],
        "impact": {"potential_flagged_minor": 14900, "currency": "INR"},
        "artifacts": [{"label": "Checkout", "sha256": "deadbeef1234"}],
    }
    draft = generate_complaint_draft(run)
    assert "CCPA" in draft["draft_text"]
    assert "consumerhelpline.gov.in" in draft["draft_text"]
    assert "deadbeef1234" in draft["draft_text"]
    assert "NOT legal advice" in draft["draft_text"]


def test_github_issue_export_has_html_patch() -> None:
    run = {
        "id": "run_gh1",
        "target": "https://demo.store/cart",
        "rule_version": "2.0.0",
        "findings": [
            {
                "rule_id": "confirm_shaming",
                "category": "Confirm Shaming",
                "status": "FLAG",
                "actual": "No, I hate savings",
                "suggested_fix": "Use neutral No, thanks",
            }
        ],
        "impact": {"potential_flagged_minor": 0, "currency": "INR"},
    }
    issue = generate_github_issue(run)
    assert "No, thanks" in issue["markdown"]
    assert "```html" in issue["markdown"]


def test_price_history_detects_inflated_mrp_and_drop() -> None:
    assert parse_price_minor("₹1,499.50") == 149950
    assert canonical_url("https://Shop.IN/item-1/?utm=xyz#top") == "https://shop.in/item-1"

    base = analyze_price_history("https://shop.in/item-1", 149900, 199900, [])
    assert base["status"] == "BASELINE"

    inflated = analyze_price_history(
        "https://shop.in/item-1",
        149900,
        299900,
        [{"price_minor": 149900, "mrp_minor": 199900}],
    )
    assert inflated["status"] == "FLAG"

    drop = analyze_price_history(
        "https://shop.in/item-1",
        119900,
        199900,
        [{"price_minor": 149900, "mrp_minor": 199900}],
    )
    assert drop["status"] == "PASS"


def test_leaderboard_strips_paths_and_queries() -> None:
    assert extract_domain("https://www.Example.IN/secret/path?email=a@b.com") == "example.in"
    board = build_domain_leaderboard([
        {"target": "https://www.shop.in/a?token=1", "finding_counts": {"FLAG": 2}, "impact": {}},
        {"target": "https://shop.in/b", "finding_counts": {"PASS": 1}, "impact": {}},
    ])
    assert len(board) == 1
    assert board[0]["domain"] == "shop.in"
    assert board[0]["scans_count"] == 2
    assert board[0]["flagged_count"] == 2


def test_gamechanger_api_endpoints_live() -> None:
    from backend.app.db import get_conn

    client = TestClient(app)
    lb = client.get("/api/leaderboard")
    assert lb.status_code == 200
    assert "domains" in lb.json()

    test_url = "https://pytest-store.local/headphones"
    try:
        p1 = client.post("/api/prices/check", json={
            "url": f"{test_url}?ref=1",
            "title": "Test Headphones",
            "price_text": "₹999",
            "mrp_text": "₹1,299",
        })
        assert p1.status_code == 200
        assert p1.json()["status"] in {"BASELINE", "PASS", "REVIEW", "FLAG"}

        hist = client.get(f"/api/prices/history?url={test_url}")
        assert hist.status_code == 200
        assert len(hist.json()["observations"]) >= 1

        # Security: reject non-http(s) URL schemes
        bad_price = client.post("/api/prices/check", json={"url": "ftp://evil.local/x", "price_text": "₹100"})
        assert bad_price.status_code == 400
        bad_ext = client.post("/api/extension/check", json={
            "page_url": "javascript:alert(1)",
            "user_consented_upload": True,
        })
        assert bad_ext.status_code == 400
    finally:
        with get_conn() as conn:
            conn.execute("DELETE FROM price_observations WHERE canonical_url = ?", (test_url,))


def test_ai_explanation_retry_and_ttl_cache(monkeypatch) -> None:
    import asyncio
    import httpx
    from backend.app import assistant

    assistant.clear_explanation_cache()
    calls = {"count": 0}

    class FakeResp:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                req = httpx.Request("POST", "https://example.test")
                raise httpx.HTTPStatusError("err", request=req, response=httpx.Response(self.status_code, request=req))

        def json(self) -> dict:
            return self._body

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            calls["count"] += 1
            if calls["count"] == 1:
                return FakeResp(503, {})
            return FakeResp(200, {
                "choices": [{"message": {"content": "```json\n{\"summary\": \"Clean retry summary.\"}\n```"}}]
            })

    monkeypatch.setattr(assistant.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(assistant, "settings", type("S", (), {
        "ai_provider": "gemini",
        "ai_api_key": "test-key",
        "ai_model": "gemini-3.5-flash-lite",
        "ai_base_url": "",
    })())

    run = {"id": "run_cache_1", "findings": [], "impact": {}}
    first = asyncio.run(assistant.generate_explanation(run))
    assert first["mode"] == "llm_grounded"
    assert first["summary"] == "Clean retry summary."
    assert calls["count"] == 2  # 503 retried once and succeeded

    second = asyncio.run(assistant.generate_explanation(run))
    assert second["mode"] == "llm_grounded"
    assert second["cached"] is True
    assert calls["count"] == 2  # served from TTL cache
    assistant.clear_explanation_cache()
