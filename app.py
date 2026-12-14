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

_SAMPLE_QUICK_META: list[dict[str, str]] = [
    {
        "label": "Sample 1: Conflicting Break Clause & Deposit Trap",
        "badge": "CONFLICT SAMPLE",
        "tone": "red",
        "title": "Break Clause & Deposit Trap",
        "desc": "Lock-in rule collides with break clause and 100% deposit forfeiture.",
        "btn": "Verify Sample 1",
        "key": "quick_verify_1",
    },
    {
        "label": "Sample 2: Hidden Auto-Renewal & Uncapped Late Fee",
        "badge": "TRAP SAMPLE",
        "tone": "amber",
        "title": "Renewal & Uncapped Late Fee",
        "desc": "Silent renewal rent escalation paired with uncapped daily late fees.",
        "btn": "Verify Sample 2",
        "key": "quick_verify_2",
    },
    {
        "label": "Sample 3: Clean Fair Standard Lease",
        "badge": "CLEAN SAMPLE",
        "tone": "green",
        "title": "Clean Fair Standard Lease",
        "desc": "Consistent notice rules, refundable deposit, and bounded late-fee caps.",
        "btn": "Verify Sample 3",
        "key": "quick_verify_3",
    },
]

_THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {
    --bg-canvas: #F8F9FA;
    --bg-surface: #FFFFFF;
    --bg-sidebar: #F1F5F9;
    --bg-subtle: #F8FAFC;
    --border-hairline: #E5E7EB;
    --border-strong: #CBD5E1;
    --ink-primary: #0F172A;
    --ink-secondary: #475569;
    --ink-muted: #64748B;
    --brand-navy: #1E3A8A;
    --brand-navy-hover: #1E40AF;
    --brand-navy-soft: #EFF6FF;
    --brand-navy-border: #BFDBFE;
    --red-ink: #B91C1C;
    --red-bg: #FEF2F2;
    --red-border: #FECACA;
    --amber-ink: #B45309;
    --amber-bg: #FFFBEB;
    --amber-border: #FDE68A;
    --green-ink: #047857;
    --green-bg: #ECFDF5;
    --green-border: #A7F3D0;
    --radius-sm: 6px;
    --radius-md: 8px;
    --radius-lg: 10px;
}

html, body, [data-testid="stAppViewContainer"], .stApp {
    background-color: var(--bg-canvas);
    color: var(--ink-primary);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}

.stApp p,
.stApp li,
.stApp label,
.stApp h1,
.stApp h2,
.stApp h3,
.stApp h4,
.stApp input,
.stApp textarea,
.stApp button {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}

[data-testid="stIconMaterial"],
.material-symbols-rounded,
.material-symbols-outlined,
.material-icons {
    font-family: 'Material Symbols Rounded', 'Material Symbols Outlined', 'Material Icons' !important;
}

::selection {
    background-color: #DBEAFE;
    color: #0F172A;
}

header[data-testid="stHeader"] {
    background: rgba(248, 249, 250, 0.92);
    backdrop-filter: blur(6px);
    border-bottom: 1px solid var(--border-hairline);
}

.main .block-container {
    max-width: 1180px;
    padding-top: 0.75rem;
    padding-bottom: 2.25rem;
}

/* Sidebar Styling */
[data-testid="stSidebar"] {
    background-color: var(--bg-sidebar);
    border-right: 1px solid var(--border-hairline);
}

[data-testid="stSidebar"] .block-container {
    padding-top: 1.5rem;
    padding-bottom: 2rem;
}

.cp-sidebar-brand {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    margin-bottom: 0.2rem;
}

.cp-sidebar-brand-name {
    font-size: 1.15rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--ink-primary);
}

.cp-sidebar-sub {
    font-size: 0.8rem;
    color: var(--ink-secondary);
    line-height: 1.4;
    margin-bottom: 0.75rem;
}

.cp-sidebar-section {
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--ink-secondary);
    margin: 0.85rem 0 0.4rem 0;
}

/* Buttons */
[data-testid="stBaseButton-primary"],
.stButton > button[kind="primary"] {
    background-color: var(--brand-navy);
    color: #FFFFFF;
    border: 1px solid var(--brand-navy);
    border-radius: var(--radius-md);
    font-weight: 600;
    font-size: 0.9rem;
    padding: 0.5rem 1rem;
    cursor: pointer;
    transition: background-color 180ms ease, border-color 180ms ease, box-shadow 180ms ease;
}

[data-testid="stBaseButton-primary"]:hover,
.stButton > button[kind="primary"]:hover {
    background-color: var(--brand-navy-hover);
    border-color: var(--brand-navy-hover);
    color: #FFFFFF;
}

[data-testid="stBaseButton-secondary"],
.stButton > button[kind="secondary"],
[data-testid="stDownloadButton"] > button {
    background-color: var(--bg-surface);
    color: var(--ink-primary);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-md);
    font-weight: 600;
    font-size: 0.88rem;
    cursor: pointer;
    transition: background-color 180ms ease, border-color 180ms ease;
}

[data-testid="stBaseButton-secondary"]:hover,
.stButton > button[kind="secondary"]:hover,
[data-testid="stDownloadButton"] > button:hover {
    background-color: var(--bg-subtle);
    border-color: var(--brand-navy);
    color: var(--brand-navy);
}

.stButton > button:focus-visible,
[data-testid="stDownloadButton"] > button:focus-visible,
[data-baseweb="tab"]:focus-visible {
    outline: 2px solid var(--brand-navy);
    outline-offset: 2px;
}

/* Tabs */
[data-baseweb="tab-list"] {
    gap: 0.35rem;
    border-bottom: 1px solid var(--border-hairline);
    margin-bottom: 1.15rem;
    background: transparent;
}

[data-baseweb="tab"] {
    height: 2.65rem;
    padding: 0 1rem;
    border-radius: var(--radius-sm) var(--radius-sm) 0 0;
    color: var(--ink-secondary);
    font-weight: 500;
    font-size: 0.92rem;
    background: transparent;
    cursor: pointer;
    transition: color 160ms ease, background-color 160ms ease;
}

[data-baseweb="tab"]:hover {
    color: var(--ink-primary);
    background-color: rgba(15, 23, 42, 0.03);
}

[data-baseweb="tab"][aria-selected="true"] {
    color: var(--brand-navy);
    font-weight: 600;
    background-color: transparent;
}

[data-baseweb="tab-highlight"] {
    background-color: var(--brand-navy) !important;
    height: 2.5px !important;
}

/* Expander, Inputs, Textarea, Containers */
[data-testid="stExpander"] {
    background-color: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-md);
}

[data-testid="stTextArea"] textarea {
    background-color: var(--bg-surface);
    color: var(--ink-primary);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-md);
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace !important;
    font-size: 0.85rem;
    line-height: 1.55;
}

[data-testid="stTextArea"] textarea:disabled {
    background-color: var(--bg-subtle);
    color: var(--ink-primary);
    -webkit-text-fill-color: var(--ink-primary);
    opacity: 1;
}

[data-testid="stFileUploader"] section {
    background-color: var(--bg-surface);
    border: 1px dashed var(--border-strong);
    border-radius: var(--radius-md);
}

code, pre {
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace !important;
}

[data-testid="stCodeBlock"] pre,
[data-testid="stCodeBlock"] code {
    white-space: pre-wrap !important;
    word-break: break-word !important;
    overflow-x: hidden !important;
}

/* Persistent Top Header */
.cp-topbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    padding-bottom: 0.55rem;
    margin-bottom: 0.7rem;
    border-bottom: 1px solid var(--border-hairline);
}

.cp-topbar-left {
    display: flex;
    flex-direction: column;
    gap: 0.28rem;
}

.cp-wordmark-row {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    flex-wrap: wrap;
}

.cp-wordmark {
    font-size: 1.45rem;
    font-weight: 800;
    letter-spacing: -0.03em;
    color: var(--ink-primary);
    line-height: 1.1;
}

.cp-subtitle {
    font-size: 0.94rem;
    color: var(--ink-secondary);
    line-height: 1.45;
    max-width: 72ch;
}

/* Reusable Semantic Pills */
.cp-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.2rem 0.58rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    white-space: nowrap;
    line-height: 1.3;
}

.cp-pill-navy {
    background: var(--brand-navy-soft);
    color: var(--brand-navy);
    border: 1px solid var(--brand-navy-border);
}

.cp-pill-red {
    background: var(--red-bg);
    color: var(--red-ink);
    border: 1px solid var(--red-border);
}

.cp-pill-amber {
    background: var(--amber-bg);
    color: var(--amber-ink);
    border: 1px solid var(--amber-border);
}

.cp-pill-green {
    background: var(--green-bg);
    color: var(--green-ink);
    border: 1px solid var(--green-border);
}

.cp-pill-neutral {
    background: var(--bg-subtle);
    color: var(--ink-secondary);
    border: 1px solid var(--border-hairline);
}

.cp-mono {
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    font-variant-numeric: tabular-nums;
}

/* Onboarding Hero & Quickstart */
.cp-hero-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-lg);
    padding: 0.9rem 1.15rem;
    margin-bottom: 0.7rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}

.cp-hero-title {
    font-size: 1.12rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--ink-primary);
    margin-bottom: 0.3rem;
}

.cp-hero-copy {
    font-size: 0.89rem;
    line-height: 1.5;
    color: var(--ink-secondary);
    max-width: 75ch;
    margin: 0;
}

.cp-steps-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.75rem;
    margin-bottom: 0.7rem;
}

.cp-step-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-lg);
    padding: 0.78rem 0.95rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

.cp-step-num {
    display: inline-block;
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    font-size: 0.74rem;
    font-weight: 600;
    color: var(--brand-navy);
    background: var(--brand-navy-soft);
    border: 1px solid var(--brand-navy-border);
    border-radius: var(--radius-sm);
    padding: 0.1rem 0.4rem;
    margin-bottom: 0.32rem;
}

.cp-step-title {
    font-size: 0.92rem;
    font-weight: 700;
    color: var(--ink-primary);
    margin-bottom: 0.22rem;
}

.cp-step-desc {
    font-size: 0.82rem;
    line-height: 1.42;
    color: var(--ink-secondary);
    margin: 0;
}

.cp-section-heading {
    font-size: 0.76rem;
    font-weight: 700;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    color: var(--ink-secondary);
    margin: 0.2rem 0 0.45rem 0;
}

.cp-sample-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-lg);
    padding: 0.82rem 0.95rem;
    margin-bottom: 0.45rem;
    min-height: 8.3rem;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

.cp-sample-title {
    font-size: 0.96rem;
    font-weight: 700;
    color: var(--ink-primary);
    margin: 0.5rem 0 0.3rem 0;
    line-height: 1.3;
}

.cp-sample-desc {
    font-size: 0.84rem;
    color: var(--ink-secondary);
    line-height: 1.45;
    margin: 0;
}

/* Sidebar Telemetry Box */
.cp-telemetry-box {
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-md);
    padding: 0.5rem 0.75rem;
    background: var(--bg-surface);
}

.cp-telemetry-row {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 0.5rem;
    font-size: 0.82rem;
    padding: 0.36rem 0;
    border-bottom: 1px solid var(--border-hairline);
}

.cp-telemetry-row:last-child {
    border-bottom: none;
}

.cp-telemetry-label {
    color: var(--ink-secondary);
    flex-shrink: 0;
}

.cp-telemetry-val {
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    font-size: 0.8rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    color: var(--ink-primary);
    text-align: right;
    overflow-wrap: anywhere;
}

/* Post-Verification Executive Verdict & KPI Grid */
.cp-verdict-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-left-width: 4px;
    border-radius: var(--radius-lg);
    padding: 1.1rem 1.35rem;
    margin-bottom: 0.95rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}

.cp-verdict-red { border-left-color: var(--red-ink); }
.cp-verdict-amber { border-left-color: var(--amber-ink); }
.cp-verdict-green { border-left-color: var(--green-ink); }

.cp-verdict-top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin-bottom: 0.5rem;
}

.cp-verdict-badges {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    flex-wrap: wrap;
}

.cp-verdict-source {
    font-size: 0.8rem;
    color: var(--ink-muted);
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
}

.cp-verdict-title {
    font-size: 1.12rem;
    font-weight: 700;
    color: var(--ink-primary);
    margin-bottom: 0.25rem;
}

.cp-verdict-headline {
    font-size: 0.93rem;
    color: var(--ink-secondary);
    line-height: 1.5;
    max-width: 75ch;
}

.cp-kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.8rem;
    margin-bottom: 1.25rem;
}

.cp-kpi-tile {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-md);
    padding: 0.85rem 1rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

.cp-kpi-label {
    font-size: 0.76rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--ink-secondary);
    margin-bottom: 0.35rem;
}

.cp-kpi-value {
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    font-variant-numeric: tabular-nums;
    font-size: clamp(1.02rem, 1.35vw, 1.28rem);
    font-weight: 700;
    color: var(--ink-primary);
    line-height: 1.25;
    white-space: nowrap;
}

.cp-kpi-sub {
    font-size: 0.76rem;
    color: var(--ink-muted);
    margin-top: 0.25rem;
}

/* Tab 1 Audit Cards & Legal Quotes */
.cp-group-header {
    display: flex;
    align-items: center;
    gap: 0.55rem;
    margin: 1.15rem 0 0.65rem 0;
}

.cp-group-title {
    font-size: 1.05rem;
    font-weight: 700;
    color: var(--ink-primary);
    letter-spacing: -0.01em;
}

.cp-audit-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-left-width: 3.5px;
    border-radius: var(--radius-md);
    padding: 1rem 1.2rem;
    margin-bottom: 0.7rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

.cp-audit-red { border-left-color: var(--red-ink); }
.cp-audit-amber { border-left-color: var(--amber-ink); }
.cp-audit-navy { border-left-color: var(--brand-navy); }
.cp-audit-green { border-left-color: var(--green-ink); }

.cp-audit-head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin-bottom: 0.45rem;
}

.cp-audit-id {
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    font-size: 0.78rem;
    font-weight: 600;
    color: var(--ink-secondary);
}

.cp-audit-title {
    font-size: 1rem;
    font-weight: 700;
    color: var(--ink-primary);
    margin-bottom: 0.3rem;
}

.cp-audit-meta {
    font-size: 0.84rem;
    color: var(--ink-secondary);
    margin-bottom: 0.5rem;
    line-height: 1.45;
}

.cp-audit-body {
    font-size: 0.92rem;
    color: var(--ink-primary);
    line-height: 1.6;
    max-width: 72ch;
}

.cp-legal-quote {
    margin: 0.45rem 0 0.6rem 0;
    padding: 0.7rem 0.95rem;
    background: var(--bg-subtle);
    border: 1px solid var(--border-hairline);
    border-left: 2.5px solid var(--border-strong);
    border-radius: var(--radius-sm);
    max-width: 74ch;
}

.cp-clause-badge {
    display: inline-block;
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    font-size: 0.74rem;
    font-weight: 600;
    color: var(--brand-navy);
    background: var(--brand-navy-soft);
    border: 1px solid var(--brand-navy-border);
    border-radius: 4px;
    padding: 0.1rem 0.45rem;
    margin-bottom: 0.35rem;
    text-transform: uppercase;
}

.cp-quote-text {
    font-size: 0.89rem;
    color: var(--ink-secondary);
    font-style: italic;
    line-height: 1.55;
    margin: 0;
}

/* Tab 2 What-If Simulator */
.cp-sim-banner {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.6rem;
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-md);
    padding: 0.7rem 1rem;
    margin-bottom: 0.85rem;
}

.cp-sim-verdict {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-md);
    padding: 0.85rem 1.05rem;
    margin: 0.75rem 0;
}

.cp-loss-highlight {
    border: 1px solid var(--red-border);
    background: var(--red-bg);
    border-radius: var(--radius-md);
    padding: 0.9rem 1.15rem;
    margin-bottom: 0.8rem;
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: 0.5rem;
}

.cp-loss-highlight-safe {
    border-color: var(--green-border);
    background: var(--green-bg);
}

.cp-loss-amount {
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    font-variant-numeric: tabular-nums;
    font-size: 1.55rem;
    font-weight: 700;
    color: var(--red-ink);
}

.cp-loss-amount-safe {
    color: var(--green-ink);
}

.cp-fin-grid {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 0.7rem;
    margin-bottom: 1rem;
}

.cp-fin-tile {
    background: var(--bg-surface);
    border: 1px solid var(--border-hairline);
    border-radius: var(--radius-md);
    padding: 0.75rem 0.85rem;
}

.cp-fin-label {
    font-size: 0.74rem;
    font-weight: 600;
    color: var(--ink-secondary);
    text-transform: uppercase;
    letter-spacing: 0.03em;
    margin-bottom: 0.3rem;
}

.cp-fin-val {
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    font-variant-numeric: tabular-nums;
    font-size: clamp(0.86rem, 1.05vw, 1.02rem);
    font-weight: 700;
    color: var(--ink-primary);
    white-space: nowrap;
}

/* Tab 3 & 4 Section Cards */
.cp-layer-header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin: 0.4rem 0 0.75rem 0;
}

.cp-layer-title {
    font-size: 1.05rem;
    font-weight: 700;
    color: var(--ink-primary);
}

.cp-stat-pair {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.8rem;
    margin-bottom: 0.85rem;
}

@media (max-width: 980px) {
    .cp-steps-grid,
    .cp-kpi-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .cp-fin-grid {
        grid-template-columns: repeat(3, minmax(0, 1fr));
    }
}

@media (max-width: 640px) {
    .cp-steps-grid,
    .cp-kpi-grid,
    .cp-fin-grid,
    .cp-stat-pair {
        grid-template-columns: 1fr;
    }
}

@media (prefers-reduced-motion: reduce) {
    * {
        transition-duration: 0.01ms !important;
        animation-duration: 0.01ms !important;
    }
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
        "_run_pending_sample": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _queue_quick_sample(sample_label: str) -> None:
    """Sync sidebar sample radio and queue verification from main canvas quick-start buttons."""
    st.session_state["selected_sample"] = sample_label
    st.session_state["_run_pending_sample"] = sample_label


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
            marker_color="#B91C1C",
            marker_line_width=0,
            hovertemplate=f"Month %{{x}}<br>Total Loss: {currency} %{{y:,.2f}}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Net Deposit Refund",
            x=months,
            y=refunds,
            marker_color="#047857",
            marker_line_width=0,
            hovertemplate=f"Month %{{x}}<br>Net Refund: {currency} %{{y:,.2f}}<extra></extra>",
        )
    )

    max_y = max(max(losses, default=0.0), max(refunds, default=0.0), 1.0)
    y_upper = max_y * 1.22

    fig.add_vline(
        x=selected_exit_month,
        line_dash="dash",
        line_color="#1E3A8A",
        line_width=2,
    )
    fig.add_annotation(
        x=selected_exit_month,
        y=0.98,
        yref="paper",
        yanchor="top",
        xanchor="right" if selected_exit_month >= lease_duration - 1 else "center",
        showarrow=False,
        text=f"Selected: M{selected_exit_month}",
        font={"color": "#1E3A8A", "size": 11, "family": "JetBrains Mono, monospace"},
        bgcolor="#EFF6FF",
        bordercolor="#BFDBFE",
        borderwidth=1,
        borderpad=4,
    )

    fig.update_layout(
        title={
            "text": (
                f"Exit Month Financial Impact "
                f"(Notice: {notice_days}d · Rent Delay: {late_days}d)"
            ),
            "font": {"size": 15, "color": "#0F172A", "family": "Inter, sans-serif"},
            "x": 0.0,
            "xanchor": "left",
        },
        font={"family": "Inter, sans-serif", "color": "#334155", "size": 12},
        xaxis={
            "title": {"text": "Exit Month", "font": {"color": "#475569", "size": 12}},
            "range": [0.4, lease_duration + 0.6],
            "tickmode": "linear",
            "tick0": 1,
            "dtick": 1,
            "showgrid": False,
            "linecolor": "#CBD5E1",
            "tickfont": {"color": "#475569"},
            "automargin": True,
        },
        yaxis={
            "title": {"text": f"Amount ({currency})", "font": {"color": "#475569", "size": 12}},
            "range": [0, y_upper],
            "gridcolor": "#E2E8F0",
            "gridwidth": 1,
            "zerolinecolor": "#CBD5E1",
            "tickprefix": f"{currency} ",
            "separatethousands": True,
            "tickfont": {"color": "#475569"},
            "automargin": True,
        },
        barmode="group",
        bargap=0.22,
        bargroupgap=0.08,
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.03,
            "xanchor": "right",
            "x": 1.0,
            "font": {"color": "#334155", "size": 12},
        },
        hoverlabel={
            "bgcolor": "#FFFFFF",
            "bordercolor": "#CBD5E1",
            "font": {"color": "#0F172A", "family": "Inter, sans-serif", "size": 12},
        },
        margin={"l": 16, "r": 16, "t": 72, "b": 28},
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        height=400,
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
    """Render verbatim ClauseRef citations cleanly as legal excerpts with HTML escaping."""
    if not citations:
        return
    for cit in citations:
        clause_id = html.escape(str(cit.get("clause_id", "Unknown Clause")))
        page_num = html.escape(str(cit.get("page_number", "?")))
        quote = html.escape(str(cit.get("quote", "")))
        st.markdown(
            f"""
            <blockquote class="cp-legal-quote">
                <div class="cp-clause-badge">{clause_id} &middot; Page {page_num}</div>
                <p class="cp-quote-text">"{quote}"</p>
            </blockquote>
            """,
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


def _render_sidebar_telemetry(slot: Any) -> None:
    """Render Run Telemetry into a reserved sidebar placeholder once verification finishes."""
    report: VerificationReport | None = st.session_state.get("report")
    pii_result: PIIResult | None = st.session_state.get("pii_result")
    if report is None:
        slot.empty()
        return

    masked_count = len(pii_result.entities_masked) if pii_result is not None else 0
    model_display = html.escape(str(st.session_state.get("model_name", MODEL_NAME)))
    used_fallback = bool(st.session_state.get("used_fallback_model", False))
    fallback_badge = " (Fallback)" if used_fallback else ""
    tokens_display = f"{report.llm_input_tokens:,} / {report.llm_output_tokens:,}"
    llm_latency_display = f"{report.llm_latency_ms:,.0f} ms"
    z3_solve_display = f"{report.z3_solve_time_ms:.2f} ms"
    with slot.container():
        st.markdown('<div class="cp-sidebar-section">4. Run Telemetry</div>', unsafe_allow_html=True)
        st.markdown(
            f"""
            <div class="cp-telemetry-box">
                <div class="cp-telemetry-row">
                    <span class="cp-telemetry-label">Model</span>
                    <span class="cp-telemetry-val">{model_display}{fallback_badge}</span>
                </div>
                <div class="cp-telemetry-row">
                    <span class="cp-telemetry-label">PII Masked</span>
                    <span class="cp-telemetry-val">{masked_count} entities</span>
                </div>
                <div class="cp-telemetry-row">
                    <span class="cp-telemetry-label">Tokens (In/Out)</span>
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


def _render_sidebar() -> tuple[Any, str, str, bool, Any]:
    """Render clean 5-part sidebar control panel and return input controls + telemetry slot."""
    with st.sidebar:
        st.markdown(
            """
            <div class="cp-sidebar-brand">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <path d="M12 3L4 7v5c0 5 3.4 9.3 8 10.5 4.6-1.2 8-5.5 8-10.5V7l-8-4z"
                          stroke="#1E3A8A" stroke-width="1.8" stroke-linejoin="round"/>
                    <path d="M9 12.2l2 2 4-4.2" stroke="#1E3A8A" stroke-width="1.8"
                          stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
                <span class="cp-sidebar-brand-name">ClauseProof</span>
            </div>
            <div class="cp-sidebar-sub">
                Neuro-Symbolic Lease Verifier<br/>Local PII Shield &middot; Gemini &middot; Z3 SMT
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="cp-sidebar-section">1. Contract Input</div>', unsafe_allow_html=True)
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
            st.caption("Leave empty to audit the selected demo sample above.")

        st.markdown('<div class="cp-sidebar-section">2. Primary Action</div>', unsafe_allow_html=True)
        verify_clicked = st.button(
            "Verify Contract with Z3",
            type="primary",
            width="stretch",
            key="verify_btn",
        )

        st.markdown('<div class="cp-sidebar-section">3. API Key Override</div>', unsafe_allow_html=True)
        with st.expander("API Key Override (Optional)", expanded=False):
            api_key_override = st.text_input(
                "Gemini API Key (optional override)",
                type="password",
                key="api_key_override",
                help="Leave blank to use GEMINI_API_KEY from .env.",
            )

        telemetry_slot = st.empty()

        st.markdown('<div class="cp-sidebar-section">Legal Notice</div>', unsafe_allow_html=True)
        st.caption(
            "Disclaimer: ClauseProof provides deterministic mathematical and informational "
            "clause verification only — it is not formal legal advice. Consult a qualified "
            "legal professional before signing or disputing a tenancy agreement."
        )

    return uploaded_file, selected_sample, api_key_override, verify_clicked, telemetry_slot


def _render_top_header() -> None:
    """Render compact persistent wordmark and 1-line mission header."""
    st.markdown(
        """
        <div class="cp-topbar">
            <div class="cp-topbar-left">
                <div class="cp-wordmark-row">
                    <span class="cp-wordmark">ClauseProof</span>
                    <span class="cp-pill cp-pill-navy">Neuro-Symbolic Lease Audit</span>
                    <span class="cp-pill cp-pill-neutral">Local-First Privacy</span>
                </div>
                <div class="cp-subtitle">
                    Audit residential leases for mathematical contradictions &amp; financial traps
                    — with zero personal data sent to the cloud.
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_onboarding_hero() -> None:
    """Render calm, scannable Quickstart Guide and 1-click sample triggers when unverified."""
    st.markdown(
        """
        <div class="cp-hero-card">
            <div class="cp-hero-title">Verify your residential tenancy agreement before you sign</div>
            <p class="cp-hero-copy">
                ClauseProof strips personal identifiers locally on your device, translates lease terms
                into structured rules with Gemini, and runs the Z3 formal theorem prover to mathematically
                prove clause conflicts and worst-case financial losses. Once verified, you can simulate
                early-exit scenarios instantaneously with zero LLM tokens and export a citation-backed
                redline email.
            </p>
        </div>

        <div class="cp-steps-grid">
            <div class="cp-step-card">
                <span class="cp-step-num">01</span>
                <div class="cp-step-title">Choose a Contract</div>
                <p class="cp-step-desc">
                    Pick one of the 3 Hong Kong tenancy samples below or upload your own
                    <span class="cp-mono">.pdf</span> / <span class="cp-mono">.txt</span> file in the sidebar.
                </p>
            </div>
            <div class="cp-step-card">
                <span class="cp-step-num">02</span>
                <div class="cp-step-title">Run 4-Layer Verification</div>
                <p class="cp-step-desc">
                    Local PII Shield strips personal details; Gemini extracts structured clauses;
                    Z3 proves contradictions mathematically.
                </p>
            </div>
            <div class="cp-step-card">
                <span class="cp-step-num">03</span>
                <div class="cp-step-title">Inspect, Simulate &amp; Negotiate</div>
                <p class="cp-step-desc">
                    Review exact page citations, drag What-If sliders (0 LLM tokens),
                    and export a ready-to-send redline email.
                </p>
            </div>
        </div>

        <div class="cp-section-heading">Quick-Start Hong Kong Tenancy Samples</div>
        """,
        unsafe_allow_html=True,
    )

    cols = st.columns(3)
    for col, meta in zip(cols, _SAMPLE_QUICK_META):
        tone_class = f"cp-pill-{meta['tone']}"
        with col:
            st.markdown(
                f"""
                <div class="cp-sample-card">
                    <div>
                        <span class="cp-pill {tone_class}">{html.escape(meta['badge'])}</span>
                        <div class="cp-sample-title">{html.escape(meta['title'])}</div>
                    </div>
                    <p class="cp-sample-desc">{html.escape(meta['desc'])}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.button(
                meta["btn"],
                key=meta["key"],
                type="secondary",
                width="stretch",
                on_click=_queue_quick_sample,
                args=(meta["label"],),
            )


def _render_verdict_header(
    ir: TenancyContractIR,
    report: VerificationReport,
    plain_summary: dict,
    source_name: str,
    currency: str,
    worst_exposure: float,
) -> None:
    """Render structured Executive Verdict Card and 4 crisp KPI tiles."""
    if report.status == "CRITICAL_CONFLICT":
        verdict_cls = "cp-verdict-red"
        pill_cls = "cp-pill-red"
        status_label = "CRITICAL CONFLICT"
    elif report.status == "FINANCIAL_TRAP_WARNING":
        verdict_cls = "cp-verdict-amber"
        pill_cls = "cp-pill-amber"
        status_label = "FINANCIAL TRAP WARNING"
    else:
        verdict_cls = "cp-verdict-green"
        pill_cls = "cp-pill-green"
        status_label = "VERIFIED CLEAN"

    headline = html.escape(str(plain_summary.get("headline", "")))
    contract_title = html.escape(ir.contract_title)
    source_esc = html.escape(source_name)

    st.markdown(
        f"""
        <div class="cp-verdict-card {verdict_cls}">
            <div class="cp-verdict-top">
                <div class="cp-verdict-badges">
                    <span class="cp-pill {pill_cls}">{status_label}</span>
                    <span class="cp-pill cp-pill-navy">Z3 SMT Verified</span>
                </div>
                <span class="cp-verdict-source">{source_esc}</span>
            </div>
            <div class="cp-verdict-title">{contract_title}</div>
            <div class="cp-verdict-headline">{headline}</div>
        </div>

        <div class="cp-kpi-grid">
            <div class="cp-kpi-tile">
                <div class="cp-kpi-label">Formal Conflicts</div>
                <div class="cp-kpi-value">{len(report.conflicts)}</div>
                <div class="cp-kpi-sub">UNSAT contradictions</div>
            </div>
            <div class="cp-kpi-tile">
                <div class="cp-kpi-label">Worst-Case Exposure</div>
                <div class="cp-kpi-value">{html.escape(currency)} {worst_exposure:,.2f}</div>
                <div class="cp-kpi-sub">Z3 Optimize upper bound</div>
            </div>
            <div class="cp-kpi-tile">
                <div class="cp-kpi-label">Ambiguous Clauses</div>
                <div class="cp-kpi-value">{len(report.ambiguous_clauses)}</div>
                <div class="cp-kpi-sub">Discretionary review</div>
            </div>
            <div class="cp-kpi-tile">
                <div class="cp-kpi-label">Z3 Solve Time</div>
                <div class="cp-kpi-value">{report.z3_solve_time_ms:.2f} ms</div>
                <div class="cp-kpi-sub">Deterministic &middot; 0 tokens</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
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
        st.markdown(
            f"""
            <div class="cp-group-header">
                <span class="cp-group-title">Critical Logical Conflicts</span>
                <span class="cp-pill cp-pill-red">{len(conflict_cards)} UNSAT</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        for card in conflict_cards:
            title = html.escape(str(card.get("title", "")))
            card_id = html.escape(str(card.get("id", "")))
            conflict_type = html.escape(str(card.get("conflict_type", "")))
            witness = html.escape(str(card.get("witness_scenario", "")))
            explanation = html.escape(str(card.get("plain_explanation", "")))

            st.markdown(
                f"""
                <div class="cp-audit-card cp-audit-red">
                    <div class="cp-audit-head">
                        <div style="display:flex;align-items:center;gap:0.45rem;flex-wrap:wrap;">
                            <span class="cp-pill cp-pill-red">CRITICAL CONFLICT</span>
                            <span class="cp-pill cp-pill-neutral">UNSAT PROOF</span>
                        </div>
                        <span class="cp-audit-id">{card_id}</span>
                    </div>
                    <div class="cp-audit-title">{title}</div>
                    <div class="cp-audit-meta">
                        <strong>Rule Class:</strong> <span class="cp-mono">{conflict_type}</span>
                        &nbsp;&middot;&nbsp;
                        <strong>Witness Scenario:</strong> {witness}
                    </div>
                    <div class="cp-audit-body">{explanation}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            _render_clause_quotes(card.get("citations", []))
            with st.expander(f"Z3 Formal Proof & UNSAT Core — {card.get('id', '')}"):
                core_labels = card.get("unsat_core_labels", [])
                st.write(
                    "**UNSAT Core Clause Labels:**",
                    ", ".join(f"`{lbl}`" for lbl in core_labels),
                )
                st.code(str(card.get("z3_formal_proof", "")), language="text", wrap_lines=True)

    if trap_cards:
        st.markdown(
            f"""
            <div class="cp-group-header">
                <span class="cp-group-title">Worst-Case Financial Traps</span>
                <span class="cp-pill cp-pill-amber">{len(trap_cards)} BOUNDED</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        for card in trap_cards:
            card_id = html.escape(str(card.get("id", "")))
            title = html.escape(str(card.get("title", "")))
            currency = html.escape(str(card.get("currency", DEFAULT_CURRENCY)))
            loss = float(card.get("calculated_loss", 0.0))
            w_month = card.get("worst_case_month")
            w_days = card.get("worst_case_late_days")
            explanation = html.escape(str(card.get("plain_explanation", "")))

            meta_parts = [
                f"<strong>Calculated Exposure:</strong> <span class='cp-mono'>{currency} {loss:,.2f}</span>"
            ]
            if w_month is not None:
                meta_parts.append(
                    f"<strong>Worst-Case Month:</strong> <span class='cp-mono'>{html.escape(str(w_month))}</span>"
                )
            if w_days is not None:
                meta_parts.append(
                    f"<strong>Late Days:</strong> <span class='cp-mono'>{html.escape(str(w_days))}</span>"
                )

            st.markdown(
                f"""
                <div class="cp-audit-card cp-audit-amber">
                    <div class="cp-audit-head">
                        <span class="cp-pill cp-pill-amber">FINANCIAL TRAP</span>
                        <span class="cp-audit-id">{card_id}</span>
                    </div>
                    <div class="cp-audit-title">{title}</div>
                    <div class="cp-audit-meta">{' &middot; '.join(meta_parts)}</div>
                    <div class="cp-audit-body">{explanation}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if card.get("explanation_formula"):
                st.code(str(card["explanation_formula"]), language="text", wrap_lines=True)
            _render_clause_quotes(card.get("citations", []))

    if ambiguous_cards:
        st.markdown(
            f"""
            <div class="cp-group-header">
                <span class="cp-group-title">Unverified &amp; Ambiguous Clauses</span>
                <span class="cp-pill cp-pill-navy">{len(ambiguous_cards)} REVIEW</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
        for card in ambiguous_cards:
            card_id = html.escape(str(card.get("id", "")))
            title = html.escape(str(card.get("title", "")))
            explanation = html.escape(str(card.get("plain_explanation", "")))
            st.markdown(
                f"""
                <div class="cp-audit-card cp-audit-navy">
                    <div class="cp-audit-head">
                        <span class="cp-pill cp-pill-navy">AMBIGUOUS CLAUSE</span>
                        <span class="cp-audit-id">{card_id}</span>
                    </div>
                    <div class="cp-audit-title">{title}</div>
                    <div class="cp-audit-meta">
                        <strong>Status:</strong> Non-quantifiable discretionary wording flagged for manual review
                    </div>
                    <div class="cp-audit-body">{explanation}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            _render_clause_quotes(card.get("citations", []))

    if report.status == "VERIFIED_CLEAN" or (
        not conflict_cards and not trap_cards and not ambiguous_cards
    ):
        st.markdown(
            """
            <div class="cp-group-header">
                <span class="cp-group-title">Clean Contract Verification</span>
                <span class="cp-pill cp-pill-green">CONSISTENT</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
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
                <div class="cp-audit-card cp-audit-green">
                    <div class="cp-audit-head">
                        <span class="cp-pill cp-pill-green">VERIFIED CLEAN</span>
                        <span class="cp-audit-id">{card_id}</span>
                    </div>
                    <div class="cp-audit-title">{title}</div>
                    <div class="cp-audit-body">{explanation}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _render_what_if_tab(ir: TenancyContractIR, currency: str) -> None:
    """Render Tab 2: Interactive 0-token Z3 What-If simulator & Plotly chart."""
    st.markdown(
        """
        <div class="cp-sim-banner">
            <div style="font-size:0.9rem;color:#334155;">
                <strong>Interactive Scenario Sandbox</strong> — Drag any parameter below for instant
                mathematical recalculation.
            </div>
            <div style="display:flex;gap:0.4rem;flex-wrap:wrap;">
                <span class="cp-pill cp-pill-navy">0 LLM TOKENS</span>
                <span class="cp-pill cp-pill-green">DETERMINISTIC Z3</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    lease_duration = _get_display_lease_duration(ir)
    max_month = max(2, lease_duration)
    default_exit = 6 if 6 <= max_month else max(1, max_month // 2)

    if "whatif_exit_month" in st.session_state and int(st.session_state["whatif_exit_month"]) > max_month:
        st.session_state["whatif_exit_month"] = max_month

    with st.container(border=True):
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

    if sim.can_terminate_legally:
        term_pill = '<span class="cp-pill cp-pill-green">LEGAL TERMINATION ALLOWED</span>'
        term_text = f"Termination is legally permitted at Month {exit_month} with {notice_days}d written notice."
    else:
        term_pill = '<span class="cp-pill cp-pill-red">TERMINATION PROHIBITED</span>'
        term_text = f"Lock-in or insufficient notice blocks legal exit at Month {exit_month} ({notice_days}d notice)."

    conflict_badge = ""
    if sim.has_conflicting_rules:
        conflict_badge = (
            '<span class="cp-pill cp-pill-amber">CONFLICTING RULES TRIGGERED</span>'
            '<span style="font-size:0.84rem;color:#B45309;">'
            "Worst-case tenant liability shown due to overlapping clauses.</span>"
        )

    st.markdown(
        f"""
        <div class="cp-sim-verdict">
            <div style="display:flex;align-items:center;gap:0.6rem;flex-wrap:wrap;">
                {term_pill}
                <span style="font-size:0.88rem;color:#0F172A;">{html.escape(term_text)}</span>
            </div>
            <div style="display:flex;align-items:center;gap:0.45rem;flex-wrap:wrap;">
                {conflict_badge}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    is_zero_loss = sim.total_financial_loss <= 0.0
    loss_box_cls = "cp-loss-highlight cp-loss-highlight-safe" if is_zero_loss else "cp-loss-highlight"
    loss_amt_cls = "cp-loss-amount cp-loss-amount-safe" if is_zero_loss else "cp-loss-amount"
    cur_esc = html.escape(currency)

    st.markdown(
        f"""
        <div class="{loss_box_cls}">
            <div style="font-size:0.9rem;color:#334155;">
                <strong>Total Financial Loss</strong>
                <span class="cp-mono" style="margin-left:0.4rem;color:#475569;">
                    (Month {sim.exit_month} &middot; {sim.notice_days}d Notice &middot; {sim.late_days}d Late)
                </span>
            </div>
            <div class="{loss_amt_cls}">{cur_esc} {sim.total_financial_loss:,.2f}</div>
        </div>

        <div class="cp-fin-grid">
            <div class="cp-fin-tile">
                <div class="cp-fin-label">Initial Deposit</div>
                <div class="cp-fin-val">{cur_esc} {sim.initial_deposit:,.2f}</div>
            </div>
            <div class="cp-fin-tile">
                <div class="cp-fin-label">Early Exit Penalty</div>
                <div class="cp-fin-val">{cur_esc} {sim.early_exit_penalty:,.2f}</div>
            </div>
            <div class="cp-fin-tile">
                <div class="cp-fin-label">Forfeited Deposit</div>
                <div class="cp-fin-val">{cur_esc} {sim.forfeited_deposit:,.2f}</div>
            </div>
            <div class="cp-fin-tile">
                <div class="cp-fin-label">Late Fee</div>
                <div class="cp-fin-val">{cur_esc} {sim.late_fee:,.2f}</div>
            </div>
            <div class="cp-fin-tile">
                <div class="cp-fin-label">Net Deposit Refund</div>
                <div class="cp-fin-val" style="color:#047857;">{cur_esc} {sim.net_deposit_refund:,.2f}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    fig = build_what_if_chart(
        ir=ir,
        selected_exit_month=exit_month,
        notice_days=notice_days,
        late_days=late_days,
        currency=currency,
    )
    with st.container(border=True):
        st.plotly_chart(fig, width="stretch")

    st.markdown(
        f"""
        <div class="cp-group-header">
            <span class="cp-group-title">Triggered Clauses in This Scenario</span>
            <span class="cp-pill cp-pill-neutral">{len(sim.triggered_clauses)} CLAUSES</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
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
        st.caption(
            "No early-exit penalty, forfeiture, or late-fee clauses were triggered in this scenario."
        )


def _render_audit_trail_tab(
    pii_result: PIIResult | None,
    ir: TenancyContractIR,
    report: VerificationReport,
) -> None:
    """Render Tab 3: Local PII Shield Proof, IR JSON, and Z3 SMT Audit Log."""
    st.markdown(
        """
        <div class="cp-layer-header">
            <span class="cp-layer-title">Layer 1 — Local PII Shield Proof</span>
            <div style="display:flex;gap:0.4rem;flex-wrap:wrap;">
                <span class="cp-pill cp-pill-green">LOCAL ONLY</span>
                <span class="cp-pill cp-pill-navy">ZERO RAW PII TO CLOUD</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if pii_result is not None:
        st.markdown(
            f"""
            <div class="cp-stat-pair">
                <div class="cp-kpi-tile">
                    <div class="cp-kpi-label">Total PII Entities Masked</div>
                    <div class="cp-kpi-value">{len(pii_result.entities_masked)}</div>
                    <div class="cp-kpi-sub">Replaced with deterministic placeholders</div>
                </div>
                <div class="cp-kpi-tile">
                    <div class="cp-kpi-label">Entity Categories Protected</div>
                    <div class="cp-kpi-value">{len(pii_result.entity_counts)}</div>
                    <div class="cp-kpi-sub">Names, IDs, Phones, Emails, Bank, Addresses</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if pii_result.entity_counts:
            counts_df = pd.DataFrame(
                [
                    {"Entity Category": cat, "Masked Count": count}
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
    st.markdown(
        """
        <div class="cp-layer-header">
            <span class="cp-layer-title">Layer 2 — Structured Intermediate Representation (TenancyContractIR)</span>
            <span class="cp-pill cp-pill-neutral">PYDANTIC V2 SCHEMA</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.container(border=True):
        st.json(ir.model_dump(), expanded=1)

    st.divider()
    st.markdown(
        f"""
        <div class="cp-layer-header">
            <span class="cp-layer-title">Layer 3 — Z3 SMT Formal Audit Log</span>
            <span class="cp-pill cp-pill-navy">SOLVE TIME: {report.z3_solve_time_ms:.2f} MS</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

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
            st.code(conflict.z3_formal_proof, language="text", wrap_lines=True)
    else:
        st.success("Z3 Solver proved 0 UNSAT contradictions across all 5 checked conflict classes.")

    if report.worst_case_traps:
        st.markdown("**Z3 Optimize / Renewal Worst-Case Synthesis:**")
        for trap in report.worst_case_traps:
            st.code(
                f"[{trap.trap_id}] {trap.title}: {trap.explanation_formula}",
                language="text",
                wrap_lines=True,
            )


def _render_redline_tab(
    source_name: str,
    model_name: str,
    pii_result: PIIResult | None,
    ir: TenancyContractIR,
    report: VerificationReport,
    plain_summary: dict,
) -> None:
    """Render Tab 4: Redline Negotiation Drafter with local-only PII rehydration."""
    with st.container(border=True):
        t_btn, t_polish, t_rehydrate = st.columns(
            [1.2, 1.35, 1.45], vertical_alignment="center"
        )
        with t_btn:
            generate_clicked = st.button(
                "Generate Negotiation Email",
                key="generate_email_btn",
                type="primary",
                width="stretch",
            )
        with t_polish:
            use_llm_polish = st.checkbox(
                "Polish with Gemini (masked only)",
                value=False,
                key="redline_use_llm_polish",
            )
        with t_rehydrate:
            rehydrate_on = st.toggle(
                "Rehydrate Real PII Locally",
                value=False,
                key="rehydrate_pii_toggle",
            )
            st.markdown(
                '<span class="cp-pill cp-pill-green">ON-DEVICE ONLY &middot; 0 NETWORK CALLS</span>',
                unsafe_allow_html=True,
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
            type="primary",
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
        page_icon="§",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(_THEME_CSS, unsafe_allow_html=True)
    _init_session_state()

    uploaded_file, selected_sample, api_key_override, verify_clicked, telemetry_slot = _render_sidebar()
    _render_top_header()

    pending_sample = st.session_state.pop("_run_pending_sample", None)
    if pending_sample:
        _execute_verification_pipeline(
            uploaded_file=None,
            selected_sample=str(pending_sample),
            api_key_override=api_key_override,
        )
    elif verify_clicked:
        _execute_verification_pipeline(
            uploaded_file=uploaded_file,
            selected_sample=selected_sample,
            api_key_override=api_key_override,
        )

    _render_sidebar_telemetry(telemetry_slot)

    if st.session_state.get("pipeline_error"):
        st.error(st.session_state["pipeline_error"])

    ir: TenancyContractIR | None = st.session_state.get("ir")
    report: VerificationReport | None = st.session_state.get("report")
    pii_result: PIIResult | None = st.session_state.get("pii_result")

    if ir is None or report is None:
        _render_onboarding_hero()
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

    _render_verdict_header(
        ir=ir,
        report=report,
        plain_summary=plain_summary,
        source_name=source_name,
        currency=currency,
        worst_exposure=worst_exposure,
    )

    tab_risk, tab_whatif, tab_audit, tab_redline = st.tabs(
        [
            "Risk Report",
            "What-If Simulator",
            "Privacy & Audit Trail",
            "Redline Drafter",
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
