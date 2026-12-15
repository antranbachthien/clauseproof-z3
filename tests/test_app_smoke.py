"""Automated Streamlit UI smoke tests for ClauseProof Phase 3 (0 live LLM calls)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import plotly.graph_objects as go
import pytest
from streamlit.testing.v1 import AppTest

from app import (
    SAMPLE_CONTRACTS,
    _resolve_runtime_secret,
    build_audit_report_json,
    build_what_if_chart,
)
from src.explainer import build_plain_summary
from src.pdf_parser import parse_file
from src.schemas import TenancyContractIR
from src.tools import draft_redline_email, run_pii_shield, run_z3_verification
from tests.test_phase2_pipeline import _sample_1_ir, _sample_2_ir, _sample_3_ir

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_PATH = str(PROJECT_ROOT / "app.py")


def _build_session_payload(
    sample_label: str,
    ir_builder: Callable[[], TenancyContractIR],
) -> dict:
    """Run local Layer 1 + Layer 3 + Layer 4 deterministically for UI smoke tests."""
    sample_path = SAMPLE_CONTRACTS[sample_label]
    pages = parse_file(sample_path)
    pii_result = run_pii_shield(pages)
    ir = ir_builder()
    report = run_z3_verification(
        ir=ir,
        llm_metrics={"input_tokens": 400, "output_tokens": 150, "latency_ms": 512.4},
    )
    plain_summary = build_plain_summary(ir=ir, report=report)
    redline_email = draft_redline_email(
        ir=ir,
        report=report,
        pii_result=pii_result,
        llm_client=None,
        rehydrate=False,
    )
    return {
        "source_name": sample_label,
        "pii_result": pii_result,
        "ir": ir,
        "report": report,
        "plain_summary": plain_summary,
        "redline_email": redline_email,
        "redline_email_version": 1,
        "model_name": "gemini-2.5-flash-test",
    }


def test_initial_app_load_and_sidebar_controls() -> None:
    """Verify app.py loads cleanly and renders sidebar controls and legal disclaimer."""
    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    assert not at.exception

    assert len(at.sidebar.radio) == 1
    assert list(at.sidebar.radio[0].options) == list(SAMPLE_CONTRACTS.keys())

    button_labels = [btn.label for btn in at.sidebar.button]
    assert "Verify Contract with Z3" in button_labels

    caption_text = " ".join(cap.value for cap in at.sidebar.caption)
    assert "not formal legal advice" in caption_text.lower()

    # Main canvas uses an unboxed editorial landing state (no duplicate Verify Sample buttons)
    main_buttons = [btn.label for btn in at.button]
    assert "Verify Sample 1" not in main_buttons

    main_markdown = " ".join(md.value for md in at.markdown)
    assert "Verify residential leases before you sign" in main_markdown
    assert "1. Local PII Shield" in main_markdown
    assert "Sample 1: Conflicting Break Clause" in main_markdown
    assert "Sample 3: Clean Fair Standard Lease" in main_markdown


@pytest.mark.parametrize(
    ("sample_label", "ir_builder", "expected_status", "real_person_name", "real_secret"),
    [
        (
            "Sample 1: Conflicting Break Clause & Deposit Trap",
            _sample_1_ir,
            "CRITICAL_CONFLICT",
            "David Wing-Kit Chan",
            "A123456(7)",
        ),
        (
            "Sample 2: Hidden Auto-Renewal & Uncapped Late Fee",
            _sample_2_ir,
            "FINANCIAL_TRAP_WARNING",
            "Kenneth Ho-Yin Leung",
            "B234567(8)",
        ),
        (
            "Sample 3: Clean Fair Standard Lease",
            _sample_3_ir,
            "VERIFIED_CLEAN",
            "Grace Mei-Ling Cheung",
            "E345678(9)",
        ),
    ],
)
def test_all_three_samples_render_four_tabs_and_interactive_controls(
    sample_label: str,
    ir_builder: Callable[[], TenancyContractIR],
    expected_status: str,
    real_person_name: str,
    real_secret: str,
) -> None:
    """Pre-populated session_state renders all 4 tabs, What-If sliders, and PII toggle safely."""
    payload = _build_session_payload(sample_label, ir_builder)
    at = AppTest.from_file(APP_PATH, default_timeout=20)
    for key, val in payload.items():
        at.session_state[key] = val
    at.run()

    assert not at.exception
    assert len(at.tabs) == 4

    verdict_markdown = " ".join(md.value for md in at.markdown)
    if expected_status == "CRITICAL_CONFLICT":
        assert "CRITICAL CONFLICT" in verdict_markdown
    elif expected_status == "FINANCIAL_TRAP_WARNING":
        assert "FINANCIAL TRAP WARNING" in verdict_markdown
    else:
        assert "VERIFIED CLEAN" in verdict_markdown

    # Verify Audit Trail masked payload view never leaks raw PII
    masked_audit_area = at.text_area(key="audit_masked_payload_view")
    assert real_person_name not in masked_audit_area.value
    assert real_secret not in masked_audit_area.value
    assert "[PERSON_1]" in masked_audit_area.value

    # Move all 3 What-If sliders (0 LLM calls, instant recalculation)
    at.slider(key="whatif_exit_month").set_value(4).run()
    assert not at.exception
    if expected_status == "CRITICAL_CONFLICT":
        # Lock-in/conflicting scenario must never render the green safe loss banner
        rendered_html = " ".join(
            md.value for md in at.markdown if "<style>" not in md.value
        )
        assert "cp-loss-highlight-safe" not in rendered_html
    at.slider(key="whatif_notice_days").set_value(45).run()
    assert not at.exception
    at.slider(key="whatif_late_days").set_value(12).run()
    assert not at.exception

    # Verify Tab 4 email starts masked, then rehydrates locally when toggled ON
    editor_masked = at.text_area(key="redline_editor_text").value
    assert "[PERSON_1]" in editor_masked
    assert real_person_name not in editor_masked

    at.toggle(key="rehydrate_pii_toggle").set_value(True).run()
    assert not at.exception
    editor_rehydrated = at.text_area(key="redline_editor_text").value
    assert real_person_name in editor_rehydrated
    assert "[PERSON_1]" not in editor_rehydrated

    # Toggle back OFF -> returns to masked placeholders
    at.toggle(key="rehydrate_pii_toggle").set_value(False).run()
    assert not at.exception
    editor_remasked = at.text_area(key="redline_editor_text").value
    assert "[PERSON_1]" in editor_remasked
    assert real_person_name not in editor_remasked


def test_what_if_chart_and_audit_report_json_safety() -> None:
    """Verify Plotly What-If figure structure and zero-PII JSON audit report export."""
    sample_label = "Sample 1: Conflicting Break Clause & Deposit Trap"
    payload = _build_session_payload(sample_label, _sample_1_ir)

    fig = build_what_if_chart(
        ir=payload["ir"],
        selected_exit_month=6,
        notice_days=30,
        late_days=5,
        currency="HKD",
    )
    assert isinstance(fig, go.Figure)
    assert len(fig.data) == 2
    assert list(fig.data[0].x) == list(range(1, 13))
    assert fig.data[0].name == "Total Financial Loss"
    assert fig.data[1].name == "Net Deposit Refund"

    audit_raw = build_audit_report_json(
        source_name=payload["source_name"],
        model_name=payload["model_name"],
        pii_result=payload["pii_result"],
        ir=payload["ir"],
        report=payload["report"],
        plain_summary=payload["plain_summary"],
    )
    parsed = json.loads(audit_raw)
    assert parsed["source_name"] == sample_label
    assert "pii_shield_summary" in parsed
    assert "contract_ir" in parsed
    assert "verification_report" in parsed
    assert "plain_summary" in parsed
    assert "David Wing-Kit Chan" not in audit_raw
    assert "A123456(7)" not in audit_raw
    assert "api_key" not in audit_raw.lower()


def test_missing_api_key_shows_clean_error_not_traceback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing GEMINI_API_KEY renders a clean st.error message instead of crashing."""
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setattr("src.llm_client.GEMINI_API_KEY", "")

    at = AppTest.from_file(APP_PATH, default_timeout=20).run()
    assert not at.exception

    at.button(key="verify_btn").click().run()
    assert not at.exception
    assert len(at.error) >= 1
    combined_errors = " ".join(err.value for err in at.error)
    assert "GEMINI_API_KEY" in combined_errors or "LLM formalization failed" in combined_errors


def test_runtime_secret_fallback_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify sidebar override > env > st.secrets > None fallback order without crashing."""
    import streamlit as st

    monkeypatch.setattr(st, "secrets", {"GEMINI_API_KEY": "secret-from-cloud"})
    monkeypatch.setenv("GEMINI_API_KEY", "secret-from-env")
    assert _resolve_runtime_secret("GEMINI_API_KEY", "secret-from-ui") == "secret-from-ui"
    assert _resolve_runtime_secret("GEMINI_API_KEY", "") == "secret-from-env"

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert _resolve_runtime_secret("GEMINI_API_KEY", "") == "secret-from-cloud"

    monkeypatch.setattr(st, "secrets", {})
    assert _resolve_runtime_secret("GEMINI_API_KEY", "") is None

    def _broken_secrets() -> dict:
        raise FileNotFoundError("No secrets.toml")

    monkeypatch.setattr(st, "secrets", property(lambda _self: _broken_secrets()))
    assert _resolve_runtime_secret("GEMINI_API_KEY", "") is None
