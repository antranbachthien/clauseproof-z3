"""Modular agent tools and full pipeline orchestrator for ClauseProof."""

from __future__ import annotations

from pathlib import Path

from src.explainer import build_plain_summary, draft_negotiation_email
from src.formalizer import formalize_contract
from src.llm_client import GeminiLLMClient
from src.pdf_parser import parse_file
from src.pii_shield import mask_pages
from src.schemas import PIIResult, TenancyContractIR, VerificationReport, WhatIfResult
from src.z3_engine import simulate_what_if as _z3_simulate_what_if
from src.z3_engine import verify_contract


def run_pii_shield(pages: list[tuple[int, str]]) -> PIIResult:
    """Mask the 6 PII categories across contract pages while preserving [PAGE N] markers.

    Args:
        pages: List of 1-indexed (page_number, page_text) tuples from pdf_parser.

    Returns:
        PIIResult containing original_text, masked_text, entities_masked, and entity_counts.
    """
    marked_pages: list[tuple[int, str]] = []
    for page_num, page_text in pages:
        cleaned = (page_text or "").strip()
        marker = f"[PAGE {page_num}]"
        if not cleaned.startswith(marker):
            cleaned = f"{marker}\n{cleaned}" if cleaned else marker
        marked_pages.append((page_num, cleaned))
    return mask_pages(marked_pages)


def extract_contract_ir(
    pii_result: PIIResult,
    llm_client: GeminiLLMClient | None = None,
) -> tuple[TenancyContractIR, dict]:
    """Extract a validated TenancyContractIR JSON object from masked contract text.

    Args:
        pii_result: Output of run_pii_shield() (only masked_text is sent to the LLM).
        llm_client: Optional preconfigured GeminiLLMClient (creates default if None).

    Returns:
        Tuple of (TenancyContractIR, {"input_tokens", "output_tokens", "latency_ms"}).
    """
    client = llm_client if llm_client is not None else GeminiLLMClient()
    return formalize_contract(pii_result=pii_result, llm_client=client)


def run_z3_verification(
    ir: TenancyContractIR,
    llm_metrics: dict | None = None,
) -> VerificationReport:
    """Run deterministic Z3 conflict detection and worst-case trap synthesis on a TenancyContractIR.

    Args:
        ir: Validated TenancyContractIR produced by extract_contract_ir().
        llm_metrics: Optional token and latency dictionary from extract_contract_ir().

    Returns:
        VerificationReport populated with conflicts, traps, ambiguous clauses, and telemetry.
    """
    report = verify_contract(ir)
    if llm_metrics:
        report = report.model_copy(
            update={
                "llm_input_tokens": int(llm_metrics.get("input_tokens", 0) or 0),
                "llm_output_tokens": int(llm_metrics.get("output_tokens", 0) or 0),
                "llm_latency_ms": float(llm_metrics.get("latency_ms", 0.0) or 0.0),
            }
        )
    return report


def simulate_what_if(
    ir: TenancyContractIR,
    exit_month: int,
    notice_days: int,
    late_days: int,
) -> WhatIfResult:
    """Run deterministic What-If financial simulation (0 LLM tokens, crash-safe).

    Args:
        ir: Validated TenancyContractIR.
        exit_month: Proposed month of contract termination (1-indexed).
        notice_days: Written notice days given prior to exit.
        late_days: Number of days rent is paid late.

    Returns:
        WhatIfResult detailing legality, conflicts, penalties, deposit refund, and total loss.
    """
    return _z3_simulate_what_if(
        ir=ir,
        exit_month=exit_month,
        notice_days=notice_days,
        late_days=late_days,
    )


def draft_redline_email(
    ir: TenancyContractIR,
    report: VerificationReport,
    pii_result: PIIResult | None = None,
    llm_client: GeminiLLMClient | None = None,
    rehydrate: bool = False,
) -> str:
    """Draft a polite landlord negotiation email with clause citations and optional local rehydration.

    Args:
        ir: Validated TenancyContractIR.
        report: VerificationReport from run_z3_verification().
        pii_result: Optional PIIResult used for placeholders and local rehydration.
        llm_client: Optional GeminiLLMClient to polish the masked draft (falls back gracefully).
        rehydrate: If True and pii_result is provided, restores original PII locally after drafting.

    Returns:
        Email text string (masked by default, or locally rehydrated when requested).
    """
    return draft_negotiation_email(
        ir=ir,
        report=report,
        pii_result=pii_result,
        llm_client=llm_client,
        rehydrate=rehydrate,
    )


def analyze_contract_file(
    file_path: str | Path,
    llm_client: GeminiLLMClient | None = None,
    draft_email_with_llm: bool = False,
    rehydrate_email: bool = False,
) -> dict:
    """Run Layer 1 -> Layer 2 -> Layer 3 -> Layer 4 end-to-end on a .pdf or .txt contract file.

    Args:
        file_path: Path to a .pdf or .txt residential tenancy contract.
        llm_client: Optional GeminiLLMClient instance (useful for testing or custom config).
        draft_email_with_llm: Whether to also polish the negotiation email via llm_client.
        rehydrate_email: Whether to locally rehydrate PII placeholders in the returned email.

    Returns:
        Dictionary containing pages, pii_result, ir, report, summary, and negotiation_email.
    """
    pages = parse_file(file_path)
    pii_result = run_pii_shield(pages)
    ir, llm_metrics = extract_contract_ir(pii_result=pii_result, llm_client=llm_client)
    report = run_z3_verification(ir=ir, llm_metrics=llm_metrics)
    summary = build_plain_summary(ir=ir, report=report)
    negotiation_email = draft_redline_email(
        ir=ir,
        report=report,
        pii_result=pii_result,
        llm_client=llm_client if draft_email_with_llm else None,
        rehydrate=rehydrate_email,
    )
    return {
        "file_path": str(Path(file_path)),
        "pages": pages,
        "pii_result": pii_result,
        "ir": ir,
        "report": report,
        "summary": summary,
        "negotiation_email": negotiation_email,
    }
