"""FastAPI integration tests (no browser required)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.main import app


def test_health_and_security_headers():
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert "script-src 'self'" in resp.headers["Content-Security-Policy"]


def test_rejects_arbitrary_external_url():
    with TestClient(app) as client:
        resp = client.post(
            "/api/runs",
            json={"flow_id": "full_audit", "target_url": "https://example.com/product"},
        )
        assert resp.status_code == 403
        assert resp.json()["code"] == "FORBIDDEN_TARGET"


def test_custom_flow_crud_and_validation():
    with TestClient(app) as client:
        bad = client.post(
            "/api/flows",
            json={
                "flow_id": "bad_flow",
                "name": "Bad",
                "target_path": "/traplab/operator.html",
                "steps": [{"id": "s1", "action": "exec_js", "locator": "body"}],
            },
        )
        assert bad.status_code == 422

        good = client.post(
            "/api/flows",
            json={
                "flow_id": "test_safe_flow",
                "name": "Safe Test Flow",
                "target_path": "/traplab/product.html",
                "steps": [{"id": "s1", "action": "navigate", "locator": "body", "expected_page": "product.html"}],
            },
        )
        assert good.status_code == 200
        assert client.delete("/api/flows/test_safe_flow").status_code == 200


def test_extension_requires_explicit_consent():
    with TestClient(app) as client:
        denied = client.post(
            "/api/extension/check",
            json={"page_url": "http://127.0.0.1:8000/traplab/product.html", "user_consented_upload": False},
        )
        assert denied.status_code == 400

        ok = client.post(
            "/api/extension/check",
            json={
                "page_url": "http://127.0.0.1:8000/traplab/product.html",
                "observed_price_text": "₹999",
                "decline_texts": ["No, I don't care about my safety"],
                "user_consented_upload": True,
            },
        )
        assert ok.status_code == 200
        assert ok.json()["confirm_shaming"]["status"] == "REVIEW"


def test_artifact_path_traversal_rejected():
    with TestClient(app) as client:
        resp = client.get("/api/artifacts/../../etc/passwd")
        assert resp.status_code in (403, 404)


def test_traplab_public_dom_has_no_ground_truth_labels():
    with TestClient(app) as client:
        client.post("/api/traplab/operator/preset", json={"lab_id": "blindcheck", "preset": "deceptive_full"})
        pub = client.get("/api/traplab/shop/product?lab_id=blindcheck")
        assert pub.status_code == 200
        raw = pub.text.lower()
        for forbidden in ("is_deceptive", "trap_type", "ground_truth", "expected_status", "deceptive_full", "basket_sneaking", "drip_pricing"):
            assert forbidden not in raw


def test_pdf_report_escapes_untrusted_xml_markup():
    from backend.app.report import build_pdf_report

    run_dict = {
        "id": "run_xml_test",
        "target": "http://127.0.0.1:8000/traplab/product.html",
        "flow_id": "full_audit",
        "status": "completed",
        "rule_version": "2.0.0",
        "duration_ms": 1200,
        "impact": {
            "currency": "INR",
            "lines": [{"label": "Item <script>&<b>bad</b>", "classification": "baseline", "amount_minor": 99900, "flagged_by": []}],
            "final_checkout_minor": 99900,
            "potential_flagged_minor": 0,
            "deduplicated_items_count": 0,
            "denominator_note": "Price < 1000 & > 0",
        },
        "findings": [{
            "category": "Test <Category> & More",
            "status": "REVIEW",
            "rule_version": "2.0.0",
            "confidence_label": "Medium",
            "expected": "Neutral <button> & label",
            "actual": "<font color=red>Injected & broken</font>",
            "confidence_reason": "a < b && c > d",
            "suggested_fix": "Escape <xml> & html",
            "locator": "[data-role='offer-controls']",
        }],
        "artifacts": [],
    }
    pdf = build_pdf_report(run_dict)
    assert pdf.startswith(b"%PDF")

