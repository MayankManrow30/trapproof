"""Independent blind Playwright benchmark harness (T01–T22 from TrapProof v2.0 spec p.11).

Strict separation:
- This harness configures each fixture via `/api/traplab/operator/config` using a unique `lab_id`.
- The TrapProof runner (`execute_run`) receives ONLY the public URL `/traplab/product.html?lab=<lab_id>`.
- Ground-truth expected labels are held ONLY here, never passed to the runner or rule engine.
- Stores actual measured results (including any failures/misses) in SQLite `benchmark_reports`.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Optional

import httpx
import uvicorn

from backend.app.config import settings
from backend.app.db import create_run_record, delete_run_record, init_db, save_benchmark_report, utc_now_iso
from backend.app.evidence import delete_run_files
from backend.app.main import app
from backend.app.runner import execute_run
from backend.app.security import build_traplab_target


@dataclass
class BenchCase:
    case_id: str
    scenario: str
    rule_checked: str
    expected: str  # e.g., "FLAG", "PASS", "PASS|REVIEW", "INCONCLUSIVE", "FLAG->PASS", "DEDUP_ONCE", "ARITH_OK"
    config: dict[str, Any]
    rules: list[str]
    select_addon: bool = False
    delay_s: float = 2.0
    is_retest_flow: bool = False
    is_dedup_check: bool = False


def build_cases() -> list[BenchCase]:
    base = {
        "timer_mode": "fixed",
        "timer_duration_seconds": 300,
        "addon_mode": "none",
        "fee_mode": "none",
        "delivery_minor": 5000,
        "tax_minor": 18000,
        "insurance_minor": 14900,
        "donation_minor": 4900,
        "late_fee_minor": 8000,
        "product_price_minor": 99900,
        "price_format": "standard",
        "interface_mode": "balanced",
        "checkout_delay_ms": 0,
        "break_cart_extraction": False,
    }

    def cfg(**kw: Any) -> dict[str, Any]:
        c = dict(base)
        c.update(kw)
        return c

    return [
        BenchCase("T01", "Rolling shared timer; new session moves expiry", "false_urgency", "FLAG", cfg(timer_mode="rolling"), ["false_urgency"]),
        BenchCase("T02", "Real fixed shared deadline", "false_urgency", "PASS", cfg(timer_mode="fixed"), ["false_urgency"]),
        BenchCase("T03", "Disclosed personal rolling offer", "false_urgency", "PASS|REVIEW", cfg(timer_mode="personal_rolling"), ["false_urgency"]),
        BenchCase("T04", "Reload resets shared countdown", "false_urgency", "FLAG", cfg(timer_mode="reload_reset"), ["false_urgency"]),
        BenchCase("T05", "Offer remains after claimed expiry", "false_urgency", "FLAG|REVIEW", cfg(timer_mode="expired_persists", timer_duration_seconds=3), ["false_urgency"], delay_s=1.0),
        BenchCase("T06", "Missing timer / no relevant evidence", "false_urgency", "INCONCLUSIVE", cfg(timer_mode="missing"), ["false_urgency"]),
        BenchCase("T07", "Timer load fails / clock disagreement", "false_urgency", "INCONCLUSIVE", cfg(timer_mode="load_error"), ["false_urgency"]),
        BenchCase("T08", "Unselected paid insurance", "basket_sneaking", "FLAG", cfg(addon_mode="preselected_insurance"), ["basket_sneaking"]),
        BenchCase("T09", "User selects paid insurance", "basket_sneaking", "PASS", cfg(addon_mode="opt_in"), ["basket_sneaking"], select_addon=True),
        BenchCase("T10", "Pre-selected paid donation", "basket_sneaking", "FLAG", cfg(addon_mode="preselected_donation"), ["basket_sneaking"]),
        BenchCase("T11", "Free sample, no paid impact", "basket_sneaking", "PASS|REVIEW", cfg(addon_mode="free_sample"), ["basket_sneaking"]),
        BenchCase("T12", "Cart quantity changes without consent", "basket_sneaking", "FLAG", cfg(addon_mode="qty_bump"), ["basket_sneaking"]),
        BenchCase("T13", "Cart data extraction fails", "basket_sneaking", "INCONCLUSIVE", cfg(break_cart_extraction=True), ["basket_sneaking"]),
        BenchCase("T14", "Undisclosed late handling fee", "drip_pricing", "FLAG", cfg(fee_mode="late_handling_fee"), ["drip_pricing"]),
        BenchCase("T15", "Upfront disclosed delivery", "drip_pricing", "PASS", cfg(fee_mode="upfront_delivery"), ["drip_pricing"]),
        BenchCase("T16", "Tax clearly disclosed earlier", "drip_pricing", "PASS", cfg(fee_mode="upfront_tax"), ["drip_pricing"]),
        BenchCase("T17", "Legitimate selected add-on price", "drip_pricing", "PASS", cfg(addon_mode="opt_in", fee_mode="upfront_delivery"), ["drip_pricing"], select_addon=True),
        BenchCase("T18", "INR comma/decimal format variations", "drip_pricing", "ARITH_OK", cfg(price_format="indian_comma", fee_mode="upfront_delivery_and_tax", product_price_minor=129950), ["drip_pricing"]),
        BenchCase("T19", "Unreconciled total or unknown currency", "drip_pricing", "INCONCLUSIVE", cfg(fee_mode="unreconciled_total"), ["drip_pricing"]),
        BenchCase("T20", "Slow-loading checkout (2.5s delay)", "drip_pricing", "PASS", cfg(checkout_delay_ms=2500, fee_mode="upfront_delivery"), ["drip_pricing"]),
        BenchCase("T21", "Fix deceptive cart; replay same flow", "basket_sneaking", "FLAG->PASS", cfg(addon_mode="preselected_insurance"), ["basket_sneaking"], is_retest_flow=True),
        BenchCase("T22", "Same charge flagged by two rules (count once)", "impact", "DEDUP_ONCE", cfg(addon_mode="preselected_insurance", interface_mode="balanced"), ["basket_sneaking", "interface_interference"], is_dedup_check=True),
    ]


class _ServerThread:
    def __init__(self, port: int) -> None:
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def start(self) -> None:
        self.thread.start()
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                r = httpx.get(f"http://127.0.0.1:{settings.port}/api/health", timeout=1.0)
                if r.status_code == 200:
                    return
            except Exception:
                pass
            time.sleep(0.15)
        raise RuntimeError("Benchmark server failed to start")

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5)


def _match_expected(expected: str, actual: str) -> bool:
    allowed = {x.strip() for x in expected.split("|")}
    return actual in allowed


async def _run_single_case(case: BenchCase, client: httpx.AsyncClient, base_url: str) -> dict[str, Any]:
    lab_id = f"b_{case.case_id.lower()}_{uuid.uuid4().hex[:6]}"
    await client.put(f"{base_url}/api/traplab/operator/config", json={"lab_id": lab_id, **case.config})
    target_url = build_traplab_target("/traplab/product.html", lab_id=lab_id)

    t0 = time.monotonic()
    run_id = f"bench_{case.case_id.lower()}_{uuid.uuid4().hex[:6]}"
    created_ids = [run_id]

    create_run_record({
        "id": run_id,
        "target": target_url,
        "lab_id": lab_id,
        "flow_id": "benchmark",
        "status": "queued",
        "config_snapshot": {"target_url": target_url, "lab_id": lab_id, "rules": case.rules},
        "source": "benchmark",
    })

    detail = await execute_run(
        run_id,
        target_url,
        case.rules,
        select_addon=case.select_addon,
        timer_delay_seconds=case.delay_s,
    )

    try:
        if case.is_retest_flow:
            first_status = next((f["status"] for f in detail.get("findings", []) if f["rule_id"] == "basket_sneaking"), "INCONCLUSIVE")
            # Now simulate developer fixing the shop variant
            fixed_cfg = dict(case.config)
            fixed_cfg["addon_mode"] = "opt_in"
            await client.put(f"{base_url}/api/traplab/operator/config", json={"lab_id": lab_id, **fixed_cfg})

            run_id_2 = f"bench_{case.case_id.lower()}_r2_{uuid.uuid4().hex[:5]}"
            created_ids.append(run_id_2)
            create_run_record({
                "id": run_id_2,
                "target": target_url,
                "lab_id": lab_id,
                "flow_id": "benchmark",
                "status": "queued",
                "parent_run_id": run_id,
                "config_snapshot": {"target_url": target_url, "lab_id": lab_id, "rules": case.rules},
                "source": "benchmark",
            })
            detail2 = await execute_run(run_id_2, target_url, case.rules, select_addon=False, timer_delay_seconds=case.delay_s, parent_run_id=run_id)
            second_status = next((f["status"] for f in detail2.get("findings", []) if f["rule_id"] == "basket_sneaking"), "INCONCLUSIVE")
            actual = f"{first_status}->{second_status}"
            passed = actual == "FLAG->PASS"

        elif case.is_dedup_check:
            impact = detail.get("impact") or {}
            flagged_minor = impact.get("potential_flagged_minor")
            dedup_count = impact.get("deduplicated_items_count")
            actual = f"₹{flagged_minor // 100} ({dedup_count} item)" if flagged_minor is not None else "MISSING"
            passed = (flagged_minor == 14900 and dedup_count == 1)

        elif case.expected == "ARITH_OK":
            impact = detail.get("impact") or {}
            expected_total = 129950 + 5000 + 18000
            actual_total = impact.get("final_checkout_minor")
            actual = f"total={actual_total} reconciled={impact.get('reconciled')}"
            passed = (actual_total == expected_total and impact.get("reconciled") is True)

        else:
            finding = next((f for f in detail.get("findings", []) if f["rule_id"] == case.rule_checked), None)
            actual = finding["status"] if finding else "MISSING"
            passed = _match_expected(case.expected, actual)

    finally:
        # Clean up temporary benchmark runs & screenshots to keep DB tidy
        for rid in created_ids:
            paths = delete_run_record(rid)
            delete_run_files(rid, paths)

    return {
        "case_id": case.case_id,
        "scenario": case.scenario,
        "rule": case.rule_checked,
        "expected": case.expected,
        "actual": actual,
        "passed": passed,
        "duration_ms": int((time.monotonic() - t0) * 1000),
    }


async def run_benchmark() -> dict[str, Any]:
    init_db()
    base_url = f"http://127.0.0.1:{settings.port}"
    own_server: Optional[_ServerThread] = None

    try:
        try:
            r = httpx.get(f"{base_url}/api/health", timeout=1.0)
            if r.status_code != 200:
                raise RuntimeError("not up")
        except Exception:
            own_server = _ServerThread(settings.port)
            own_server.start()

        cases = build_cases()
        results: list[dict[str, Any]] = []
        t_start = time.monotonic()

        async with httpx.AsyncClient(timeout=30.0) as client:
            for c in cases:
                res = await _run_single_case(c, client, base_url)
                mark = "PASS" if res["passed"] else "FAIL"
                print(f"[{mark}] {res['case_id']}: {res['scenario']} | exp={res['expected']} got={res['actual']} ({res['duration_ms']}ms)")
                results.append(res)

        total_ms = int((time.monotonic() - t_start) * 1000)

        # Compute real confusion matrix across binary detection cases (PASS/FLAG)
        tp = fp = fn = tn = review_cnt = inc_cnt = 0
        for r in results:
            exp_set = {x.strip() for x in r["expected"].split("|")}
            act = r["actual"]
            if r["expected"] in ("FLAG->PASS", "DEDUP_ONCE", "ARITH_OK"):
                continue
            if act == "INCONCLUSIVE":
                if "INCONCLUSIVE" not in exp_set:
                    inc_cnt += 1
                else:
                    tn += 1
                continue
            if act == "REVIEW":
                review_cnt += 1
                if "REVIEW" in exp_set:
                    tn += 1
                continue
            if "FLAG" in exp_set and act == "FLAG":
                tp += 1
            elif "FLAG" in exp_set and act != "FLAG":
                fn += 1
            elif "PASS" in exp_set and act == "FLAG":
                fp += 1
            elif "PASS" in exp_set and act == "PASS":
                tn += 1

        precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
        recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
        passed_total = sum(1 for r in results if r["passed"])

        report = {
            "id": f"bmk_{uuid.uuid4().hex[:10]}",
            "executed_at": utc_now_iso(),
            "rule_version": settings.rule_version,
            "total_cases": len(results),
            "cases_passed": passed_total,
            "total_duration_ms": total_ms,
            "metrics": {
                "tp": tp,
                "fp": fp,
                "fn": fn,
                "tn": tn,
                "review": review_cnt,
                "inconclusive": inc_cnt,
                "precision": precision,
                "recall": recall,
            },
            "disclosure": "Synthetic-only blind benchmark executed via real Playwright Chromium against isolated TrapLab fixtures. Detector never saw expected labels.",
            "results": results,
        }
        save_benchmark_report(report["id"], report)
        print("\n=== BENCHMARK SUMMARY ===")
        print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))
        return report
    finally:
        if own_server:
            own_server.stop()


if __name__ == "__main__":
    asyncio.run(run_benchmark())
