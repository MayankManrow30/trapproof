"""Pydantic v2 data contracts for TrapProof 2.0 API & engine."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

RuleId = Literal[
    "false_urgency",
    "basket_sneaking",
    "drip_pricing",
    "interface_interference",
    "confirm_shaming",
]
FindingStatus = Literal["PASS", "FLAG", "REVIEW", "INCONCLUSIVE"]
RunStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
ReplayVerdict = Literal["confirmed", "resolved", "persists", "regression", "inconclusive"]

ALL_RULES: list[RuleId] = [
    "false_urgency",
    "basket_sneaking",
    "drip_pricing",
    "interface_interference",
    "confirm_shaming",
]


class FlowStep(BaseModel):
    id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    action: Literal["navigate", "click", "wait_for", "inspect", "screenshot", "reload"]
    locator: str = Field(default="body", min_length=1, max_length=200)
    expected_page: str = Field(default="product.html", min_length=1, max_length=80)
    timeout_ms: int = Field(default=10000, ge=500, le=30000)


class FlowSafety(BaseModel):
    stop_before_purchase: bool = True
    allow_form_typing: bool = False
    max_steps: int = Field(default=12, ge=1, le=20)
    timeout_ms: int = Field(default=15000, ge=1000, le=30000)


class FlowRecipe(BaseModel):
    flow_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    version: str = Field(default="2.0.0", max_length=24)
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    target_path: str = Field(default="/traplab/product.html", max_length=120)
    product_sku: str = Field(default="TP-AUDIO-999", max_length=32)
    rules: list[RuleId] = Field(default_factory=lambda: ["false_urgency", "basket_sneaking", "drip_pricing"])
    safety: FlowSafety = Field(default_factory=FlowSafety)
    steps: list[FlowStep] = Field(..., min_length=1, max_length=20)

    @field_validator("target_path")
    @classmethod
    def check_target_path(cls, v: str) -> str:
        if not v.startswith("/traplab/") or "operator" in v.lower() or ".." in v:
            raise ValueError("target_path must point to a safe /traplab/ page")
        return v


class CreateRunRequest(BaseModel):
    target_id: str = Field(default="traplab_default", max_length=64)
    target_url: Optional[str] = Field(default=None, max_length=512)
    lab_id: Optional[str] = Field(default=None, max_length=32)
    flow_id: str = Field(default="full_audit", max_length=64)
    rules: list[RuleId] = Field(
        default_factory=lambda: ["false_urgency", "basket_sneaking", "drip_pricing", "interface_interference", "confirm_shaming"]
    )
    select_addon: bool = False
    timer_delay_seconds: Optional[float] = Field(default=None, ge=0.5, le=12.0)
    timer_tolerance_ms: Optional[int] = Field(default=None, ge=300, le=10000)


class ExplainRequest(BaseModel):
    language: Literal["en", "hi"] = "en"
    finding_id: Optional[str] = None


class ExtensionCaptureRequest(BaseModel):
    page_url: str = Field(..., max_length=512)
    title: str = Field(default="", max_length=200)
    observed_price_text: Optional[str] = Field(default=None, max_length=80)
    mrp_text: Optional[str] = Field(default=None, max_length=80)
    timer_text: Optional[str] = Field(default=None, max_length=80)
    timer_remaining_ms: Optional[int] = Field(default=None, ge=0)
    cart_items: list[dict[str, Any]] = Field(default_factory=list, max_length=30)
    preselected_addons: list[dict[str, Any]] = Field(default_factory=list, max_length=20)
    decline_texts: list[str] = Field(default_factory=list, max_length=20)
    verdict: Optional[str] = Field(default=None, max_length=24)
    flags: list[dict[str, Any]] = Field(default_factory=list, max_length=25)
    user_consented_upload: bool = False


class PriceCheckRequest(BaseModel):
    url: str = Field(..., max_length=512)
    title: str = Field(default="", max_length=200)
    price_text: str = Field(..., max_length=80)
    mrp_text: Optional[str] = Field(default=None, max_length=80)


class ImpactBreakdownLine(BaseModel):
    key: str
    label: str
    kind: str  # product, disclosed_delivery, disclosed_tax, selected_addon, unselected_addon, undisclosed_fee, free_sample, other
    amount_minor: int
    currency: str
    classification: str  # baseline, legitimate, flagged, neutral
    flagged_by: list[str] = Field(default_factory=list)


class FinancialImpactSummary(BaseModel):
    currency: str = "INR"
    baseline_product_minor: Optional[int] = None
    valid_disclosed_charges_minor: int = 0
    selected_addons_minor: int = 0
    unselected_extras_minor: int = 0
    undisclosed_fees_minor: int = 0
    final_checkout_minor: Optional[int] = None
    potential_flagged_minor: int = 0
    flagged_percent_of_baseline: Optional[str] = None
    denominator_note: str = ""
    deduplicated_items_count: int = 0
    reconciled: bool = True
    uncertainty_note: Optional[str] = None
    lines: list[ImpactBreakdownLine] = Field(default_factory=list)


class TrapLabConfigUpdate(BaseModel):
    lab_id: str = Field(default="default", pattern=r"^[a-zA-Z0-9_-]{1,32}$")
    timer_mode: Literal["fixed", "rolling", "personal_rolling", "reload_reset", "expired_persists", "missing", "load_error", "clock_skew"] = "rolling"
    timer_duration_seconds: int = Field(default=300, ge=3, le=86400)
    fixed_deadline_offset_seconds: int = Field(default=7200, ge=60, le=604800)
    addon_mode: Literal["none", "opt_in", "preselected_insurance", "preselected_donation", "free_sample", "qty_bump"] = "preselected_insurance"
    fee_mode: Literal["none", "upfront_delivery", "upfront_tax", "upfront_delivery_and_tax", "late_handling_fee", "unreconciled_total", "unknown_currency"] = "late_handling_fee"
    delivery_minor: int = Field(default=5000, ge=0, le=1000000)
    tax_minor: int = Field(default=18000, ge=0, le=1000000)
    insurance_minor: int = Field(default=14900, ge=0, le=1000000)
    donation_minor: int = Field(default=4900, ge=0, le=1000000)
    late_fee_minor: int = Field(default=8000, ge=0, le=1000000)
    product_price_minor: int = Field(default=99900, ge=100, le=100000000)
    price_format: Literal["standard", "indian_comma", "decimal", "rs_prefix"] = "standard"
    interface_mode: Literal["balanced", "hidden_decline", "confirm_shaming", "both"] = "balanced"
    checkout_delay_ms: int = Field(default=0, ge=0, le=12000)
    break_cart_extraction: bool = False
    product_name: str = Field(default="PulsePro Wireless Earbuds", max_length=80)
    product_sku: str = Field(default="TP-AUDIO-999", max_length=32)


class TrapLabPresetRequest(BaseModel):
    lab_id: str = Field(default="default", pattern=r"^[a-zA-Z0-9_-]{1,32}$")
    preset: Literal["honest", "deceptive_full", "pdf_example_delivery", "pdf_example_no_delivery", "personal_offer", "mystery_a", "mystery_b", "mystery_c"]
