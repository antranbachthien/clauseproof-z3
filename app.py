"""ClauseProof Phase 3: Interactive 4-Tab Streamlit Web UI (UI & Session State Only)."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.config import (
    DEFAULT_CURRENCY,
    DEFAULT_LEASE_DURATION_MONTHS,
    MODEL_NAME,
    PROJECT_ROOT,
)
from src.explainer import build_plain_summary
from src.llm_client import GeminiLLMClient, LLMClientError
from src.pdf_parser import (
    ContractParseError,
    parse_file,
    parse_pdf_bytes,
    parse_text_content,
)
from src.pii_shield import rehydrate_text
from src.schemas import PIIResult, TenancyContractIR, VerificationReport, WhatIfResult
from src.tools import (
    draft_redline_email,
    extract_contract_ir,
    run_pii_shield,
    run_z3_verification,
    simulate_what_if,
)

SAMPLE_CONTRACTS: dict[str, Path] = {
    "Sample 1: Conflicting Break Clause & Deposit Trap": (
        PROJECT_ROOT / "data" / "samples" / "sample_1_conflict_break_deposit.pdf"
    ),
    "Sample 2: Hidden Auto-Renewal & Uncapped Late Fee": (
        PROJECT_ROOT / "data" / "samples" / "sample_2_traps_renewal_latefee.pdf"
    ),
    "Sample 3: Clean Fair Standard Lease": (
        PROJECT_ROOT / "data" / "samples" / "sample_3_clean_fair_contract.pdf"
    ),
}

_CARD_CSS = """
<style>
.cp-card {
    border-radius: 0.6rem;
    padding: 1rem 1.15rem;
    margin-bottom: 0.85rem;
    border-left: 5px solid #64748b;
    background: rgba(148, 163, 184, 0.08);
}
.cp-card-red {
    border-left-color: #dc2626;
    background: rgba(220, 38, 38, 0.08);
}
.cp-card-yellow {
    border-left-color: #d97706;
    background: rgba(217, 119, 6, 0.08);
}
.cp-card-blue {
    border-left-color: #2563eb;
    background: rgba(37, 99, 235, 0.08);
}
.cp-card-green {
    border-left-color: #16a34a;
    background: rgba(22, 163, 74, 0.08);
}
.cp-card-title {
    font-weight: 700;
    font-size: 1.02rem;
    margin-bottom: 0.35rem;
}
.cp-card-meta {
    font-size: 0.85rem;
    opacity: 0.85;
    margin-bottom: 0.45rem;
}
.cp-quote {
    border-left: 3px solid rgba(100, 116, 139, 0.45);
    padding: 0.35rem 0.75rem;
    margin: 0.35rem 0;
    font-size: 0.9rem;
    background: rgba(148, 163, 184, 0.06);
    border-radius: 0.25rem;
}
.cp-loss-highlight {
    border: 1px solid rgba(220, 38, 38, 0.35);
    background: rgba(220, 38, 38, 0.08);
    border-radius: 0.6rem;
    padding: 0.85rem 1rem;
    margin-bottom: 0.75rem;
}
.cp-telemetry-box {
    border: 1px solid rgba(148, 163, 184, 0.25);
    border-radius: 0.5rem;
    padding: 0.45rem 0.75rem;
    background: rgba(148, 163, 184, 0.05);
}
.cp-telemetry-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.86rem;
    padding: 0.32rem 0;
    border-bottom: 1px solid rgba(148, 163, 184, 0.16);
}
.cp-telemetry-row:last-child {
    border-bottom: none;
}
.cp-telemetry-label {
    opacity: 0.82;
}
.cp-telemetry-val {
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
}
</style>
"""


def _init_session_state() -> None:
    """Initialize required Streamlit session state keys once."""
    defaults: dict[str, Any] = {
        "source_name": None,
        "pii_result": None,
        "ir": None,
        "report": None,
        "plain_summary": None,
        "redline_email": "",
        "redline_email_version": 0,
        "model_name": MODEL_NAME,
        "used_fallback_model": False,
        "pipeline_error": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _get_display_lease_duration(ir: TenancyContractIR) -> int:
    """Return positive lease duration from IR terms, or configured default."""
    for term in ir.terms:
        if term.lease_duration_months is not None and term.lease_duration_months > 0:
            return int(term.lease_duration_months)
    return DEFAULT_LEASE_DURATION_MONTHS


def _get_display_currency(ir: TenancyContractIR) -> str:
    """Return currency from IR terms, or configured default."""
    for term in ir.terms:
        if term.currency and term.currency.strip():
            return term.currency.strip()
    return DEFAULT_CURRENCY


def _parse_input_source(
    uploaded_file: Any, selected_sample_label: str
) -> tuple[str, list[tuple[int, str]]]:
    """Parse either an uploaded .pdf/.txt file or a selected demo sample contract."""
    if uploaded_file is not None:
        filename = str(getattr(uploaded_file, "name", "uploaded_contract"))
        suffix = Path(filename).suffix.lower()
        raw_bytes = uploaded_file.getvalue()
        if suffix == ".pdf":
            return filename, parse_pdf_bytes(raw_bytes)
        if suffix == ".txt":
            try:
                raw_text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ContractParseError(
                    f"Unable to decode '{filename}' as UTF-8 text: {exc}"
                ) from exc
            return filename, parse_text_content(raw_text)
        raise ContractParseError(
            f"Unsupported file type '{suffix}'. Please upload a .pdf or .txt file."
        )

    sample_path = SAMPLE_CONTRACTS.get(selected_sample_label)
    if sample_path is None:
        raise ContractParseError(f"Unknown sample contract selection: {selected_sample_label}")
    return selected_sample_label, parse_file(sample_path)


def build_what_if_chart(
    ir: TenancyContractIR,
    selected_exit_month: int,
    notice_days: int,
    late_days: int,
    currency: str,
) -> go.Figure:
    """Build grouped Plotly bar chart of Total Loss vs. Net Refund across all exit months."""
    lease_duration = max(2, _get_display_lease_duration(ir))
    months = list(range(1, lease_duration + 1))
    losses: list[float] = []
    refunds: list[float] = []

    for month in months:
        res = simulate_what_if(
            ir=ir,
            exit_month=month,
            notice_days=notice_days,
            late_days=late_days,
        )
        losses.append(res.total_financial_loss)
        refunds.append(res.net_deposit_refund)

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Total Financial Loss",
            x=months,
            y=losses,
            marker_color="#dc2626",
            hovertemplate=f"Month %{{x}}<br>Total Loss: {currency} %{{y:,.2f}}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Net Deposit Refund",
            x=months,
            y=refunds,
            marker_color="#16a34a",
            hovertemplate=f"Month %{{x}}<br>Net Refund: {currency} %{{y:,.2f}}<extra></extra>",
        )
    )

    fig.add_vline(
        x=selected_exit_month,
        line_dash="dash",
        line_color="#2563eb",
        line_width=2,
        annotation_text=f"Selected: Month {selected_exit_month}",
        annotation_position="top",
    )

    fig.update_layout(
        title=(
            f"Exit Month Financial Impact "
            f"(Notice: {notice_days}d | Rent Delay: {late_days}d)"
        ),
        xaxis_title="Exit Month",
        yaxis_title=f"Amount ({currency})",
        barmode="group",
        xaxis={"dtick": 1},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "xanchor": "right", "x": 1.0},
        margin={"l": 20, "r": 20, "t": 65, "b": 25},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=390,
    )
    return fig


def build_audit_report_json(
    source_name: str,
    model_name: str,
    pii_result: PIIResult | None,
    ir: TenancyContractIR,
    report: VerificationReport,
    plain_summary: dict,
) -> str:
    """Serialize sanitized verification audit report JSON (never includes raw PII or API keys)."""
    pii_summary = (
        {
            "total_entities_masked": len(pii_result.entities_masked),
            "entity_counts": dict(pii_result.entity_counts),
        }
        if pii_result is not None
        else {"total_entities_masked": 0, "entity_counts": {}}
    )
    payload = {
        "source_name": source_name,
        "model_name": model_name,
        "pii_shield_summary": pii_summary,
        "contract_ir": ir.model_dump(),
        "verification_report": report.model_dump(),
        "plain_summary": plain_summary,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def _render_clause_quotes(citations: list[dict]) -> None:
    """Render verbatim ClauseRef citations cleanly with HTML escaping."""
    if not citations:
        return
    for cit in citations:
        clause_id = html.escape(str(cit.get("clause_id", "Unknown Clause")))
        page_num = html.escape(str(cit.get("page_number", "?")))
        quote = html.escape(str(cit.get("quote", "")))
        st.markdown(
            f'<div class="cp-quote"><strong>{clause_id} (Page {page_num}):</strong> '
            f'"{quote}"</div>',
            unsafe_allow_html=True,
        )


def _resolve_runtime_secret(key: str, override: str = "") -> str | None:
    """Resolve runtime config/secret by priority: sidebar override -> env -> st.secrets -> None."""
    cleaned_override = (override or "").strip()
    if cleaned_override:
        return cleaned_override

    env_val = (os.getenv(key) or "").strip()
    if env_val:
        return env_val

    try:
        if key in st.secrets:
            secret_val = str(st.secrets.get(key, "") or "").strip()
            if secret_val:
                return secret_val
    except Exception:
        pass

    return None


def _execute_verification_pipeline(
    uploaded_file: Any,
    selected_sample: str,
    api_key_override: str,
) -> None:
    """Run the 4-layer ClauseProof pipeline via src/tools.py and store results in session_state."""
    st.session_state["pipeline_error"] = None

    with st.status("Verifying contract with ClauseProof...", expanded=True) as status:
        try:
            status.write(
                "Layer 1: Local PII Shield — Extracting pages & masking personal data locally..."
            )
            source_name, pages = _parse_input_source(uploaded_file, selected_sample)
            pii_result = run_pii_shield(pages)

            status.write(
                "Layer 2: Gemini Formalizer — Extracting structured TenancyContractIR from masked payload..."
            )
            resolved_key = _resolve_runtime_secret("GEMINI_API_KEY", api_key_override)
            resolved_model = _resolve_runtime_secret("MODEL_NAME")
            resolved_fallback = _resolve_runtime_secret("FALLBACK_MODEL_NAME")
            llm_client = GeminiLLMClient(
                api_key=resolved_key,
                model_name=resolved_model,
                fallback_model_name=resolved_fallback,
            )
            ir, llm_metrics = extract_contract_ir(pii_result=pii_result, llm_client=llm_client)

            status.write(
                "Layer 3: Z3 Formal Verification — Checking UNSAT conflicts & worst-case traps..."
            )
            report = run_z3_verification(ir=ir, llm_metrics=llm_metrics)

            status.write(
                "Layer 4: Risk Explainer — Building risk summary & masked redline draft..."
            )
            plain_summary = build_plain_summary(ir=ir, report=report)
            redline_email = draft_redline_email(
                ir=ir,
                report=report,
                pii_result=pii_result,
                llm_client=None,
                rehydrate=False,
            )

            st.session_state["source_name"] = source_name
            st.session_state["pii_result"] = pii_result
            st.session_state["ir"] = ir
            st.session_state["report"] = report
            st.session_state["plain_summary"] = plain_summary
            st.session_state["redline_email"] = redline_email
            st.session_state["redline_email_version"] = (
                int(st.session_state.get("redline_email_version", 0)) + 1
            )
            st.session_state["model_name"] = llm_client.last_used_model
            st.session_state["used_fallback_model"] = (
                llm_client.last_used_model != llm_client.model_name
            )
            st.session_state["rehydrate_pii_toggle"] = False

            status.update(label="Verification complete!", state="complete", expanded=False)
        except ContractParseError as exc:
            status.update(label="Contract parsing failed", state="error", expanded=True)
            st.session_state["pipeline_error"] = f"Unable to parse contract file: {exc}"
        except LLMClientError as exc:
            status.update(label="Gemini API error", state="error", expanded=True)
            st.session_state["pipeline_error"] = f"LLM formalization failed: {exc}"
        except ValueError as exc:
            status.update(label="Verification input error", state="error", expanded=True)
            st.session_state["pipeline_error"] = f"Invalid contract payload: {exc}"
        except Exception as exc:
            status.update(label="Unexpected error", state="error", expanded=True)
            st.session_state["pipeline_error"] = (
                f"Verification could not be completed ({type(exc).__name__}): {exc}"
            )


def _render_sidebar() -> None:
    """Render sidebar controls, sample selector, CTA button, telemetry box, and disclaimer."""
    with st.sidebar:
        st.title("⚖️ ClauseProof")
        st.caption(
            "Neuro-Symbolic Residential Tenancy Verifier "
            "(Local PII Shield + Gemini + Z3 SMT Solver)"
        )
        st.divider()

        selected_sample = st.radio(
            "Quick-Load Demo Samples",
            options=list(SAMPLE_CONTRACTS.keys()),
            key="selected_sample",
        )

        uploaded_file = st.file_uploader(
            "Upload Your Own Contract (.pdf or .txt)",
            type=["pdf", "txt"],
            key="uploaded_contract",
        )
        if uploaded_file is not None:
            st.caption(f"Active upload: `{uploaded_file.name}` (overrides demo sample)")
        else:
            st.caption("Leave empty to verify the selected demo sample above.")

        with st.expander("API Key Override (Optional)", expanded=False):
            api_key_override = st.text_input(
                "Gemini API Key (optional override)",
                type="password",
                key="api_key_override",
                help="Leave blank to use GEMINI_API_KEY from .env.",
            )

        verify_clicked = st.button(
            "Verify Contract with Z3",
            type="primary",
            width="stretch",
            key="verify_btn",
        )
        if verify_clicked:
            _execute_verification_pipeline(
                uploaded_file=uploaded_file,
                selected_sample=selected_sample,
                api_key_override=api_key_override,
            )

        report: VerificationReport | None = st.session_state.get("report")
        pii_result: PIIResult | None = st.session_state.get("pii_result")
        if report is not None:
            st.divider()
            st.subheader("Run Telemetry")
            masked_count = len(pii_result.entities_masked) if pii_result is not None else 0
            model_display = html.escape(str(st.session_state.get("model_name", MODEL_NAME)))
            used_fallback = bool(st.session_state.get("used_fallback_model", False))
            fallback_badge = " (Fallback)" if used_fallback else ""
            tokens_display = f"{report.llm_input_tokens:,} / {report.llm_output_tokens:,}"
            llm_latency_display = f"{report.llm_latency_ms:,.0f} ms"
            z3_solve_display = f"{report.z3_solve_time_ms:.2f} ms"
            st.markdown(
                f"""
                <div class="cp-telemetry-box">
                    <div class="cp-telemetry-row">
                        <span class="cp-telemetry-label">Model</span>
                        <span class="cp-telemetry-val"><code>{model_display}</code>{fallback_badge}</span>
                    </div>
                    <div class="cp-telemetry-row">
                        <span class="cp-telemetry-label">PII Masked</span>
                        <span class="cp-telemetry-val">{masked_count} entities</span>
                    </div>
                    <div class="cp-telemetry-row">
                        <span class="cp-telemetry-label">Tokens (In / Out)</span>
                        <span class="cp-telemetry-val">{tokens_display}</span>
                    </div>
                    <div class="cp-telemetry-row">
                        <span class="cp-telemetry-label">LLM Latency</span>
                        <span class="cp-telemetry-val">{llm_latency_display}</span>
                    </div>
                    <div class="cp-telemetry-row">
                        <span class="cp-telemetry-label">Z3 Solve Time</span>
                        <span class="cp-telemetry-val">{z3_solve_display}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.divider()
        st.caption(
            "Disclaimer: ClauseProof provides deterministic mathematical and informational "
            "clause verification only — it is not formal legal advice. Consult a qualified "
            "legal professional before signing or disputing a tenancy agreement."
        )


def _render_risk_report_tab(
    ir: TenancyContractIR,
    report: VerificationReport,
    plain_summary: dict,
) -> None:
    """Render Tab 1: Plain-language risk cards grouped by severity."""
    cards: list[dict] = list(plain_summary.get("cards", []))
    conflict_cards = [c for c in cards if c.get("category") == "CONFLICT"]
    trap_cards = [c for c in cards if c.get("category") == "FINANCIAL_TRAP"]
    ambiguous_cards = [c for c in cards if c.get("category") == "AMBIGUOUS_CLAUSE"]
    clean_cards = [c for c in cards if c.get("category") == "VERIFIED_CLEAN"]

    if conflict_cards:
        st.subheader(f"Critical Logical Conflicts ({len(conflict_cards)})")
        for card in conflict_cards:
            title = html.escape(str(card.get("title", "")))
            card_id = html.escape(str(card.get("id", "")))
            conflict_type = html.escape(str(card.get("conflict_type", "")))
            witness = html.escape(str(card.get("witness_scenario", "")))
            explanation = html.escape(str(card.get("plain_explanation", "")))

            st.markdown(
                f"""
                <div class="cp-card cp-card-red">
                    <div class="cp-card-title">🔴 [{card_id}] {title}</div>
                    <div class="cp-card-meta"><strong>Conflict Type:</strong> <code>{conflict_type}</code> | <strong>Witness Scenario:</strong> {witness}</div>
                    <div>{explanation}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            _render_clause_quotes(card.get("citations", []))
            with st.expander(f"Z3 Formal Proof & UNSAT Core — {card.get('id', '')}"):
                core_labels = card.get("unsat_core_labels", [])
                st.write("**UNSAT Core Clause Labels:**", ", ".join(f"`{lbl}`" for lbl in core_labels))
                st.code(str(card.get("z3_formal_proof", "")), language="text")

    if trap_cards:
        st.subheader(f"Worst-Case Financial Traps ({len(trap_cards)})")
        for card in trap_cards:
            card_id = html.escape(str(card.get("id", "")))
            title = html.escape(str(card.get("title", "")))
            currency = html.escape(str(card.get("currency", DEFAULT_CURRENCY)))
            loss = float(card.get("calculated_loss", 0.0))
            w_month = card.get("worst_case_month")
            w_days = card.get("worst_case_late_days")
            explanation = html.escape(str(card.get("plain_explanation", "")))

            meta_parts = [f"<strong>Calculated Loss:</strong> {currency} {loss:,.2f}"]
            if w_month is not None:
                meta_parts.append(f"<strong>Worst-Case Month:</strong> {html.escape(str(w_month))}")
            if w_days is not None:
                meta_parts.append(f"<strong>Late Days:</strong> {html.escape(str(w_days))}")

            st.markdown(
                f"""
                <div class="cp-card cp-card-yellow">
                    <div class="cp-card-title">🟡 [{card_id}] {title}</div>
                    <div class="cp-card-meta">{' | '.join(meta_parts)}</div>
                    <div>{explanation}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if card.get("explanation_formula"):
                st.code(str(card["explanation_formula"]), language="text")
            _render_clause_quotes(card.get("citations", []))

    if ambiguous_cards:
        st.subheader(f"Unverified / Ambiguous Clauses ({len(ambiguous_cards)})")
        for card in ambiguous_cards:
            card_id = html.escape(str(card.get("id", "")))
            title = html.escape(str(card.get("title", "")))
            explanation = html.escape(str(card.get("plain_explanation", "")))
            st.markdown(
                f"""
                <div class="cp-card cp-card-blue">
                    <div class="cp-card-title">🔵 [{card_id}] {title}</div>
                    <div class="cp-card-meta"><strong>Status:</strong> Non-quantifiable discretionary wording flagged for manual review</div>
                    <div>{explanation}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            _render_clause_quotes(card.get("citations", []))

    if report.status == "VERIFIED_CLEAN" or (not conflict_cards and not trap_cards and not ambiguous_cards):
        st.subheader("Clean Contract Verification")
        for card in clean_cards or [
            {
                "id": "CLEAN-01",
                "title": "All Checked Tenancy Rules Are Consistent and Bounded",
                "plain_explanation": (
                    f"Z3 SMT verification on '{ir.contract_title}' proved 0 logical conflicts, "
                    "0 worst-case financial traps, and 0 ambiguous clauses."
                ),
            }
        ]:
            card_id = html.escape(str(card.get("id", "CLEAN-01")))
            title = html.escape(str(card.get("title", "")))
            explanation = html.escape(str(card.get("plain_explanation", "")))
            st.markdown(
                f"""
                <div class="cp-card cp-card-green">
                    <div class="cp-card-title">🟢 [{card_id}] {title}</div>
                    <div>{explanation}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _render_what_if_tab(ir: TenancyContractIR, currency: str) -> None:
    """Render Tab 2: Interactive 0-token Z3 What-If simulator & Plotly chart."""
    st.info("Deterministic Z3 Simulation — 0 LLM tokens, instant recalculation")

    lease_duration = _get_display_lease_duration(ir)
    max_month = max(2, lease_duration)
    default_exit = 6 if 6 <= max_month else max(1, max_month // 2)

    if "whatif_exit_month" in st.session_state and int(st.session_state["whatif_exit_month"]) > max_month:
        st.session_state["whatif_exit_month"] = max_month

    s_col1, s_col2, s_col3 = st.columns(3)
    with s_col1:
        exit_month = st.slider(
            "Exit Month",
            min_value=1,
            max_value=max_month,
            value=default_exit,
            key="whatif_exit_month",
        )
    with s_col2:
        notice_days = st.slider(
            "Notice Given (Days)",
            min_value=0,
            max_value=90,
            value=30,
            key="whatif_notice_days",
        )
    with s_col3:
        late_days = st.slider(
            "Rent Payment Delay (Days)",
            min_value=0,
            max_value=30,
            value=0,
            key="whatif_late_days",
        )

    sim: WhatIfResult = simulate_what_if(
        ir=ir,
        exit_month=exit_month,
        notice_days=notice_days,
        late_days=late_days,
    )

    b_col1, b_col2 = st.columns([1, 2])
    with b_col1:
        if sim.can_terminate_legally:
            st.success(f"Legal Termination Allowed at Month {exit_month} ({notice_days}d notice)")
        else:
            st.error(f"Termination Prohibited / Insufficient Notice at Month {exit_month}")
    with b_col2:
        if sim.has_conflicting_rules:
            st.warning(
                "Conflicting contract rules trigger simultaneously in this scenario — "
                "worst-case tenant liability is shown."
            )

    st.markdown(
        f"""
        <div class="cp-loss-highlight">
            <div style="font-size:0.9rem;opacity:0.85;">Total Financial Loss (Month {sim.exit_month}, {sim.notice_days}d Notice, {sim.late_days}d Late)</div>
            <div style="font-size:1.75rem;font-weight:800;color:#dc2626;">{html.escape(currency)} {sim.total_financial_loss:,.2f}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Initial Deposit", f"{currency} {sim.initial_deposit:,.2f}")
    k2.metric("Early Exit Penalty", f"{currency} {sim.early_exit_penalty:,.2f}")
    k3.metric("Forfeited Deposit", f"{currency} {sim.forfeited_deposit:,.2f}")
    k4.metric("Late Fee", f"{currency} {sim.late_fee:,.2f}")
    k5.metric("Net Deposit Refund", f"{currency} {sim.net_deposit_refund:,.2f}")

    fig = build_what_if_chart(
        ir=ir,
        selected_exit_month=exit_month,
        notice_days=notice_days,
        late_days=late_days,
        currency=currency,
    )
    st.plotly_chart(fig, width="stretch")

    st.subheader(f"Triggered Clauses in This Scenario ({len(sim.triggered_clauses)})")
    if sim.triggered_clauses:
        _render_clause_quotes(
            [
                {
                    "clause_id": ref.clause_id,
                    "page_number": ref.page_number,
                    "quote": ref.quote,
                }
                for ref in sim.triggered_clauses
            ]
        )
    else:
        st.caption("No early-exit penalty, forfeiture, or late-fee clauses were triggered in this scenario.")


def _render_audit_trail_tab(
    pii_result: PIIResult | None,
    ir: TenancyContractIR,
    report: VerificationReport,
) -> None:
    """Render Tab 3: Local PII Shield Proof, IR JSON, and Z3 SMT Audit Log."""
    st.subheader("Layer 1 — Local PII Shield Proof (Zero Raw PII Sent to Cloud)")
    if pii_result is not None:
        m1, m2 = st.columns(2)
        m1.metric("Total PII Entities Masked", len(pii_result.entities_masked))
        m2.metric("Entity Categories Protected", len(pii_result.entity_counts))

        if pii_result.entity_counts:
            counts_df = pd.DataFrame(
                [
                    {"Entity Category": cat, "Count": count}
                    for cat, count in sorted(pii_result.entity_counts.items())
                ]
            )
            st.dataframe(counts_df, width="stretch", hide_index=True)
        else:
            st.info("No PII entities matching the 6 protected categories were detected.")

        st.text_area(
            "Exact Masked Payload Sent to Gemini (Scrollable Proof)",
            value=pii_result.masked_text,
            height=260,
            disabled=True,
            key="audit_masked_payload_view",
        )
    else:
        st.info("Masked payload telemetry is unavailable for this session.")

    st.divider()
    st.subheader("Layer 2 — Structured Intermediate Representation (TenancyContractIR)")
    st.json(ir.model_dump())

    st.divider()
    st.subheader("Layer 3 — Z3 SMT Formal Audit Log")
    st.metric("Z3 Verification Solve Time", f"{report.z3_solve_time_ms:.2f} ms")

    if report.conflicts:
        for conflict in report.conflicts:
            st.markdown(
                f"**{conflict.conflict_id}** — `{conflict.conflict_type}` "
                f"(Severity: `{conflict.severity}`)"
            )
            st.write(
                "**UNSAT Core Labels:**",
                ", ".join(f"`{lbl}`" for lbl in conflict.unsat_core_labels),
            )
            st.code(conflict.z3_formal_proof, language="text")
    else:
        st.success("Z3 Solver proved 0 UNSAT contradictions across all 5 checked conflict classes.")

    if report.worst_case_traps:
        st.markdown("**Z3 Optimize / Renewal Worst-Case Synthesis:**")
        for trap in report.worst_case_traps:
            st.code(f"[{trap.trap_id}] {trap.title}: {trap.explanation_formula}", language="text")


def _render_redline_tab(
    source_name: str,
    model_name: str,
    pii_result: PIIResult | None,
    ir: TenancyContractIR,
    report: VerificationReport,
    plain_summary: dict,
) -> None:
    """Render Tab 4: Redline Negotiation Drafter with local-only PII rehydration."""
    c_btn, c_chk = st.columns([1, 2])
    with c_chk:
        use_llm_polish = st.checkbox(
            "Polish draft with Gemini LLM (masked text only)",
            value=False,
            key="redline_use_llm_polish",
        )
    with c_btn:
        generate_clicked = st.button(
            "Generate Negotiation Email",
            key="generate_email_btn",
            width="stretch",
        )

    if generate_clicked:
        email_client: GeminiLLMClient | None = None
        if use_llm_polish:
            try:
                override = str(st.session_state.get("api_key_override", "") or "").strip()
                email_client = GeminiLLMClient(
                    api_key=_resolve_runtime_secret("GEMINI_API_KEY", override),
                    model_name=_resolve_runtime_secret("MODEL_NAME"),
                    fallback_model_name=_resolve_runtime_secret("FALLBACK_MODEL_NAME"),
                )
            except (LLMClientError, Exception):
                st.warning(
                    "Gemini polishing unavailable (missing/invalid API key or API error); "
                    "using deterministic negotiation template instead."
                )
                email_client = None

        drafted = draft_redline_email(
            ir=ir,
            report=report,
            pii_result=pii_result,
            llm_client=email_client,
            rehydrate=False,
        )
        st.session_state["redline_email"] = drafted
        st.session_state["redline_email_version"] = (
            int(st.session_state.get("redline_email_version", 0)) + 1
        )

    rehydrate_on = st.toggle(
        "Rehydrate Real PII Locally (On-Device Only)",
        value=False,
        key="rehydrate_pii_toggle",
    )
    st.caption(
        "Local-only toggle: restores real names and addresses inside your browser/device memory "
        "via `rehydrate_text()` with 0 external network calls."
    )

    base_email = st.session_state.get("redline_email") or draft_redline_email(
        ir=ir,
        report=report,
        pii_result=pii_result,
        llm_client=None,
        rehydrate=False,
    )
    if rehydrate_on and pii_result is not None:
        displayed_email = rehydrate_text(base_email, pii_result.entities_masked)
    else:
        displayed_email = base_email

    editor_sig = (int(st.session_state.get("redline_email_version", 0)), bool(rehydrate_on), base_email)
    if st.session_state.get("_redline_editor_sig") != editor_sig:
        st.session_state["redline_editor_text"] = displayed_email
        st.session_state["_redline_editor_sig"] = editor_sig

    edited_email = st.text_area(
        "Negotiation Email Draft (Editable)",
        key="redline_editor_text",
        height=360,
    )

    audit_json = build_audit_report_json(
        source_name=source_name,
        model_name=model_name,
        pii_result=pii_result,
        ir=ir,
        report=report,
        plain_summary=plain_summary,
    )

    dl1, dl2 = st.columns(2)
    with dl1:
        st.download_button(
            "Download Negotiation Email (.txt)",
            data=edited_email,
            file_name="clauseproof_redline_email.txt",
            mime="text/plain",
            width="stretch",
        )
    with dl2:
        st.download_button(
            "Download Full Verification Audit Report (.json)",
            data=audit_json,
            file_name="clauseproof_audit_report.json",
            mime="application/json",
            width="stretch",
        )


def main() -> None:
    """Entry point for the ClauseProof Streamlit web application."""
    st.set_page_config(
        page_title="ClauseProof — Neuro-Symbolic Contract Verifier",
        page_icon="⚖️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(_CARD_CSS, unsafe_allow_html=True)
    _init_session_state()
    _render_sidebar()

    if st.session_state.get("pipeline_error"):
        st.error(st.session_state["pipeline_error"])

    ir: TenancyContractIR | None = st.session_state.get("ir")
    report: VerificationReport | None = st.session_state.get("report")
    pii_result: PIIResult | None = st.session_state.get("pii_result")

    if ir is None or report is None:
        st.header("ClauseProof — Neuro-Symbolic Residential Tenancy Verifier")
        st.markdown(
            "Select one of the **3 Demo Samples** or upload your own `.pdf` / `.txt` residential "
            "tenancy agreement in the sidebar, then click **Verify Contract with Z3**."
        )
        c1, c2, c3, c4 = st.columns(4)
        c1.info("**1. Local PII Shield**\n\nMasks names, HKID/IDs, phones, emails, bank accounts & addresses locally.")
        c2.info("**2. Gemini Formalizer**\n\nExtracts structured `TenancyContractIR` JSON from masked text only.")
        c3.info("**3. Z3 SMT Solver**\n\nFormally proves UNSAT contradictions & worst-case financial traps.")
        c4.info("**4. What-If & Redline**\n\nInstant 0-token financial simulator & polite negotiation email drafter.")
        return

    plain_summary = st.session_state.get("plain_summary") or build_plain_summary(ir, report)
    st.session_state["plain_summary"] = plain_summary

    source_name = str(st.session_state.get("source_name") or ir.contract_title)
    model_name = str(st.session_state.get("model_name") or MODEL_NAME)
    currency = (
        report.worst_case_traps[0].currency
        if report.worst_case_traps
        else _get_display_currency(ir)
    )
    worst_exposure = max((t.calculated_loss for t in report.worst_case_traps), default=0.0)

    headline = str(plain_summary.get("headline", ""))
    if report.status == "CRITICAL_CONFLICT":
        st.error(f"CRITICAL CONFLICT — {headline}")
    elif report.status == "FINANCIAL_TRAP_WARNING":
        st.warning(f"FINANCIAL TRAP WARNING — {headline}")
    else:
        st.success(f"VERIFIED CLEAN — {headline}")

    st.caption(f"Source: `{source_name}` | Contract Title: **{ir.contract_title}**")

    kpi1, kpi2, kpi3, kpi4 = st.columns(4)
    kpi1.metric("Conflicts Found", len(report.conflicts))
    kpi2.metric("Worst-Case Exposure", f"{currency} {worst_exposure:,.2f}")
    kpi3.metric("Ambiguous Clauses", len(report.ambiguous_clauses))
    kpi4.metric("Z3 Solve Time", f"{report.z3_solve_time_ms:.2f} ms")

    tab_risk, tab_whatif, tab_audit, tab_redline = st.tabs(
        [
            "1. Risk Report",
            "2. What-If Financial Simulator",
            "3. Privacy & Formal Audit Trail",
            "4. Redline Negotiation Drafter",
        ]
    )

    with tab_risk:
        _render_risk_report_tab(ir=ir, report=report, plain_summary=plain_summary)

    with tab_whatif:
        _render_what_if_tab(ir=ir, currency=currency)

    with tab_audit:
        _render_audit_trail_tab(pii_result=pii_result, ir=ir, report=report)

    with tab_redline:
        _render_redline_tab(
            source_name=source_name,
            model_name=model_name,
            pii_result=pii_result,
            ir=ir,
            report=report,
            plain_summary=plain_summary,
        )


if __name__ == "__main__":
    main()
