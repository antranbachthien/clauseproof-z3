"""Layer 4: Deterministic plain-English risk explainer and redline negotiation email drafter."""

from __future__ import annotations

from typing import Dict, List

from src.llm_client import GeminiLLMClient, LLMClientError
from src.pii_shield import rehydrate_text
from src.schemas import (
    ClauseRef,
    ConflictFinding,
    PIIResult,
    TenancyContractIR,
    TrapFinding,
    VerificationReport,
)

_CONFLICT_TITLES: Dict[str, str] = {
    "LOCK_IN_VS_BREAK_CLAUSE": "Contradictory Lock-In vs. Break Clause",
    "DEPOSIT_REFUND_VS_FORFEITURE": "Contradictory Deposit Refund vs. 100% Forfeiture",
    "NOTICE_PERIOD_CONFLICT": "Conflicting Notice Period Requirements",
    "RENT_ESCALATION_CAP_VIOLATION": "Rent Escalation Exceeds Agreed Cap",
    "LATE_FEE_CAP_VIOLATION": "Late Payment Fee Violates Maximum Cap",
}

_CONFLICT_RECOMMENDATIONS: Dict[str, str] = {
    "LOCK_IN_VS_BREAK_CLAUSE": (
        "Clarify that the break clause explicitly supersedes the lock-in clause from the "
        "permitted break month onwards, so early termination is unambiguously allowed."
    ),
    "DEPOSIT_REFUND_VS_FORFEITURE": (
        "Remove the blanket deposit forfeiture rule when the Tenant complies with the break "
        "clause notice and penalty, and confirm the security deposit will be refunded in full."
    ),
    "NOTICE_PERIOD_CONFLICT": (
        "Harmonize all termination/renewal notice requirements across the main agreement and "
        "addenda to a single consistent number of days (e.g., 30 days' prior written notice)."
    ),
    "RENT_ESCALATION_CAP_VIOLATION": (
        "Reduce the renewal rent increase percentage so it stays strictly within the agreed "
        "or statutory maximum cap."
    ),
    "LATE_FEE_CAP_VIOLATION": (
        "Cap cumulative daily late payment fees explicitly at or below the stated maximum cap."
    ),
}


def _format_citations(refs: List[ClauseRef]) -> List[dict]:
    """Serialize ClauseRef objects into UI-friendly citation dictionaries."""
    return [
        {
            "clause_id": ref.clause_id,
            "page_number": ref.page_number,
            "quote": ref.quote,
        }
        for ref in refs
    ]


def _citation_string(refs: List[ClauseRef]) -> str:
    """Format a compact inline citation string from a list of ClauseRefs."""
    return ", ".join(f"{r.clause_id} (Page {r.page_number})" for r in refs)


def build_plain_summary(ir: TenancyContractIR, report: VerificationReport) -> dict:
    """Convert Z3 verification findings into deterministic RED/YELLOW/GREEN risk cards (0 tokens)."""
    cards: List[dict] = []

    for conflict in report.conflicts:
        title = _CONFLICT_TITLES.get(conflict.conflict_type, conflict.conflict_type)
        recommendation = _CONFLICT_RECOMMENDATIONS.get(
            conflict.conflict_type,
            "Resolve the conflicting clauses before signing.",
        )
        cards.append(
            {
                "id": conflict.conflict_id,
                "level": "RED",
                "category": "CONFLICT",
                "conflict_type": conflict.conflict_type,
                "title": title,
                "plain_explanation": (
                    f"{conflict.witness_scenario}. Two clauses impose mutually incompatible "
                    f"rules under Z3 formal verification. {recommendation}"
                ),
                "witness_scenario": conflict.witness_scenario,
                "unsat_core_labels": list(conflict.unsat_core_labels),
                "z3_formal_proof": conflict.z3_formal_proof,
                "citations": _format_citations(conflict.involved_clauses),
            }
        )

    for trap in report.worst_case_traps:
        cards.append(
            {
                "id": trap.trap_id,
                "level": "YELLOW",
                "category": "FINANCIAL_TRAP",
                "title": trap.title,
                "plain_explanation": (
                    f"Worst-case financial exposure reaches {trap.currency} {trap.calculated_loss:,.2f}. "
                    f"Formula: {trap.explanation_formula}."
                ),
                "calculated_loss": trap.calculated_loss,
                "currency": trap.currency,
                "worst_case_month": trap.worst_case_month,
                "worst_case_late_days": trap.worst_case_late_days,
                "explanation_formula": trap.explanation_formula,
                "citations": _format_citations(trap.involved_clauses),
            }
        )

    for idx, amb_ref in enumerate(report.ambiguous_clauses, start=1):
        cards.append(
            {
                "id": f"AMB-{idx:02d}",
                "level": "YELLOW",
                "category": "AMBIGUOUS_CLAUSE",
                "title": f"Ambiguous Discretionary Clause ({amb_ref.clause_id})",
                "plain_explanation": (
                    f"{amb_ref.clause_id} on Page {amb_ref.page_number} contains vague or "
                    f"sole-discretion fee wording that cannot be bounded mathematically. "
                    f"Request objective criteria and itemized receipts before signing."
                ),
                "citations": _format_citations([amb_ref]),
            }
        )

    if report.status == "CRITICAL_CONFLICT":
        risk_level = "RED"
        headline = (
            f"Critical mathematical conflicts detected ({len(report.conflicts)} UNSAT "
            f"contradiction(s), {len(report.worst_case_traps)} financial trap(s))."
        )
    elif report.status == "INCOMPLETE_TEMPLATE":
        risk_level = "INFO"
        indicators = list(report.template_indicators or ir.template_indicators)
        indicators_label = ", ".join(indicators) if indicators else "unfilled template fields"
        headline = (
            "Unfilled lease template detected: core financial terms or mutually exclusive "
            "options must be completed before formal Z3 conflict verification."
        )
        cards.append(
            {
                "id": "TMPL-01",
                "level": "INFO",
                "category": "INCOMPLETE_TEMPLATE",
                "title": "Unfilled Lease Template — Complete Blank Fields Before Signing",
                "plain_explanation": (
                    f"Detected unfilled template indicator(s): {indicators_label}. "
                    "Fill in monthly rent, deposit, lease dates, and delete inapplicable optional "
                    "clauses before running formal Z3 contradiction proofs."
                ),
                "template_indicators": indicators,
                "citations": [],
            }
        )
    elif report.status == "FINANCIAL_TRAP_WARNING":
        risk_level = "YELLOW"
        headline = (
            f"No hard UNSAT contradictions, but {len(report.worst_case_traps)} financial "
            f"trap(s) and {len(report.ambiguous_clauses)} ambiguous clause(s) require review."
        )
    else:
        risk_level = "GREEN"
        headline = "Contract verified clean: 0 formal conflicts, 0 financial traps, and 0 ambiguous clauses."
        cards.append(
            {
                "id": "CLEAN-01",
                "level": "GREEN",
                "category": "VERIFIED_CLEAN",
                "title": "All Checked Tenancy Rules Are Consistent and Bounded",
                "plain_explanation": (
                    "Z3 SMT verification confirmed no contradictory lock-in, deposit, notice, "
                    "rent-escalation, or late-fee clauses, and no unbounded financial traps."
                ),
                "citations": [],
            }
        )

    return {
        "status": report.status,
        "risk_level": risk_level,
        "contract_title": ir.contract_title,
        "headline": headline,
        "counts": {
            "conflicts": len(report.conflicts),
            "traps": len(report.worst_case_traps),
            "ambiguous": len(report.ambiguous_clauses),
        },
        "cards": cards,
        "telemetry": {
            "z3_solve_time_ms": report.z3_solve_time_ms,
            "llm_input_tokens": report.llm_input_tokens,
            "llm_output_tokens": report.llm_output_tokens,
            "llm_latency_ms": report.llm_latency_ms,
        },
    }


def _find_placeholder(pii_result: PIIResult | None, entity_type: str, default: str) -> str:
    """Return the first masked placeholder matching entity_type, or default."""
    if pii_result is None:
        return default
    for ent in pii_result.entities_masked:
        if ent.entity_type == entity_type:
            return ent.placeholder
    return default


def _build_deterministic_negotiation_email(
    ir: TenancyContractIR,
    report: VerificationReport,
    pii_result: PIIResult | None = None,
) -> str:
    """Build a polite, concrete masked negotiation email without any LLM calls."""
    landlord_label = _find_placeholder(pii_result, "PERSON", "Landlord")
    tenant_label = "Prospective Tenant"
    if pii_result is not None:
        persons = [e.placeholder for e in pii_result.entities_masked if e.entity_type == "PERSON"]
        if len(persons) >= 2:
            tenant_label = persons[1]
    premises_label = _find_placeholder(pii_result, "ADDRESS", "the Premises")

    subject = f"Subject: Proposed Clarifications to {ir.contract_title} ({premises_label})"

    if report.status == "VERIFIED_CLEAN":
        return "\n".join(
            [
                subject,
                "",
                f"Dear {landlord_label},",
                "",
                f"Thank you for sharing the draft {ir.contract_title} for {premises_label}. "
                f"I have reviewed the key terms (including break, deposit, renewal, and late-payment "
                f"provisions) and everything appears clear and consistent.",
                "",
                "I am ready to proceed with signing at your convenience.",
                "",
                "Best regards,",
                tenant_label,
            ]
        )

    if report.status == "INCOMPLETE_TEMPLATE":
        indicators = list(report.template_indicators or ir.template_indicators)
        indicators_note = (
            f" (detected template signals: {', '.join(indicators)})" if indicators else ""
        )
        return "\n".join(
            [
                subject,
                "",
                f"Dear {landlord_label},",
                "",
                f"Thank you for sharing the template {ir.contract_title} for {premises_label}. "
                f"Before we proceed with formal verification and signing, could you please share "
                f"a completed version with all core financial terms filled in{indicators_note}?",
                "",
                "Specifically, please confirm:",
                "1. Monthly rent amount, payment currency, and payment schedule.",
                "2. Exact security deposit amount or months of rent, and refund conditions.",
                "3. Exact lease start/end dates and any lock-in or break-clause start month.",
                "4. Which mutually exclusive options apply (striking out inapplicable alternatives).",
                "",
                "Once those details are completed, I will review the final terms promptly.",
                "",
                "Best regards,",
                tenant_label,
            ]
        )

    lines: List[str] = [
        subject,
        "",
        f"Dear {landlord_label},",
        "",
        f"Thank you very much for preparing the draft {ir.contract_title} for {premises_label}. "
        f"Before signing, I would like to kindly request a few targeted clarifications so that "
        f"all clauses remain consistent and unambiguous for both parties:",
        "",
    ]

    item_num = 1
    for conflict in report.conflicts:
        refs_str = _citation_string(conflict.involved_clauses)
        rec = _CONFLICT_RECOMMENDATIONS.get(
            conflict.conflict_type,
            "Align these provisions so they do not contradict each other.",
        )
        lines.append(
            f"{item_num}. {refs_str} — {_CONFLICT_TITLES.get(conflict.conflict_type, conflict.conflict_type)}:"
        )
        lines.append(f"   - Issue: {conflict.witness_scenario}.")
        lines.append(f"   - Suggested wording: {rec}")
        lines.append("")
        item_num += 1

    for trap in report.worst_case_traps:
        refs_str = _citation_string(trap.involved_clauses) or "Relevant financial clause"
        lines.append(f"{item_num}. {refs_str} — {trap.title}:")
        lines.append(
            f"   - Concern: Potential exposure up to {trap.currency} {trap.calculated_loss:,.2f} "
            f"({trap.explanation_formula})."
        )
        if "Late" in trap.title:
            lines.append(
                "   - Suggested wording: \"Daily late payment fees shall be capped at a reasonable "
                "maximum total (e.g., 5% of monthly rent or HKD 2,000) per overdue month.\""
            )
        elif "Auto-Renewal" in trap.title:
            lines.append(
                "   - Suggested wording: \"Renewal shall require mutual written confirmation at least "
                "30 days prior to expiry, with any rent adjustment mutually agreed and capped.\""
            )
        else:
            lines.append(
                "   - Suggested wording: \"Clarify the exact maximum liability so penalties and deposit "
                "deductions cannot stack beyond one mutually agreed remedy.\""
            )
        lines.append("")
        item_num += 1

    for amb_ref in report.ambiguous_clauses:
        lines.append(
            f"{item_num}. {amb_ref.clause_id} (Page {amb_ref.page_number}) — Ambiguous Discretionary Deductions:"
        )
        lines.append(f"   - Current text: \"{amb_ref.quote}\"")
        lines.append(
            "   - Suggested wording: \"Any deposit deductions shall be strictly limited to "
            "verified unpaid rent or documented damage beyond fair wear and tear, supported by "
            "itemized invoices/receipts.\""
        )
        lines.append("")
        item_num += 1

    lines.extend(
        [
            "Please let me know if these proposed revisions are acceptable. Once updated, I will be "
            "happy to sign promptly.",
            "",
            "Best regards,",
            tenant_label,
        ]
    )
    return "\n".join(lines)


def draft_negotiation_email(
    ir: TenancyContractIR,
    report: VerificationReport,
    pii_result: PIIResult | None = None,
    llm_client: GeminiLLMClient | None = None,
    rehydrate: bool = False,
) -> str:
    """Draft a polite redline email using masked placeholders only; optionally rehydrate locally."""
    deterministic_email = _build_deterministic_negotiation_email(ir, report, pii_result)

    email_text = deterministic_email
    if llm_client is not None:
        system_prompt = (
            "You are a polite tenant contract assistant. Polish the provided masked negotiation "
            "email so it is concise, respectful, and keeps EVERY clause citation, monetary amount, "
            "and masked placeholder (such as [PERSON_1], [ADDRESS_1]) intact without inventing new "
            "clauses or legal claims."
        )
        user_prompt = (
            "Polish this masked negotiation email while preserving all placeholders and numbers:\n\n"
            f"{deterministic_email}"
        )
        try:
            polished, _, _, _ = llm_client.generate_text(system_prompt, user_prompt)
            if polished.strip():
                email_text = polished.strip()
        except (LLMClientError, Exception):
            email_text = deterministic_email

    if rehydrate and pii_result is not None:
        return rehydrate_text(email_text, pii_result.entities_masked)
    return email_text
