"""Layer 2: Formalizer Agent converting masked contract text into TenancyContractIR JSON."""

from __future__ import annotations

from src.llm_client import GeminiLLMClient
from src.schemas import PIIResult, TenancyContractIR

FORMALIZER_SYSTEM_PROMPT = """You are the ClauseProof Formalizer Agent.
Your ONLY job is to extract structured tenancy contract rules from MASKED contract text into the TenancyContractIR JSON schema.
You must NEVER write Python or Z3 code, NEVER evaluate or resolve contradictions yourself, and NEVER omit conflicting clauses. If two clauses contradict each other, extract BOTH faithfully.

STRICT EXTRACTION RULES:
1. Page Citations: Preserve the explicit `[PAGE N]` markers in the masked text and set `ref.page_number` to the exact integer `N` where each clause appears.
2. Verbatim Quotes: For every `ref.quote`, copy a short verbatim excerpt directly from the masked text (including placeholders like `[PERSON_1]` if present). NEVER invent or paraphrase quotes.
3. No Guessing (Nulls for Missing Data): If any numeric or boolean field is not explicitly stated in that clause, you MUST leave it as `null`. Never invent default notice periods, caps, or percentages.
4. Ambiguous Discretionary Clauses: Any clause allowing non-quantifiable, arbitrary, or sole-discretion financial charges or deductions (for example, "reasonable administrative and refurbishment charges at Landlord's sole discretion") MUST be placed in `unverified_ambiguous_clauses` as a `ClauseRef`. Do NOT put normal, clear non-financial clauses (like utilities payment or quiet enjoyment) into `unverified_ambiguous_clauses`.

FIELD MAPPING GUIDE:
- `terms`: Extract lease duration (`lease_duration_months`), `monthly_rent`, `currency` (e.g., "HKD"), and `security_deposit_months`.
- `exit_rules`:
  * `lock_in`: Set `allow_termination = false` and `applies_before_month` (e.g., 12 if "before Month 12", 6 if "before Month 6").
  * `break_clause`: Set `allow_termination = true`, `applies_from_month`, `required_notice_days`, `penalty_in_rent_months`, and `deposit_refundable_if_conditions_met` (`true` if full deposit refund is promised upon meeting conditions).
  * `deposit_forfeiture`: Set `applies_before_month` (or `applies_from_month`), `forfeit_deposit_ratio` (e.g., `1.0` for 100% forfeiture), and `required_notice_days` if stated in the same clause/addendum.
  * `early_exit_penalty`: Use when a clause specifies an early-exit rent penalty independently.
- `renewal_rules`: Extract `auto_renew` (`true`/`false`), `opt_out_notice_days`, `rent_increase_percent`, and `max_legal_or_agreed_increase_percent` (only if explicitly stated).
- `late_payment_rules`: Extract `grace_period_days`, `daily_late_fee_amount`, `daily_late_fee_percent`, and `max_late_fee_cap` (leave `null` if uncapped or not mentioned)."""


def formalize_contract(
    pii_result: PIIResult,
    llm_client: GeminiLLMClient,
    contract_title: str = "Residential Tenancy Agreement",
) -> tuple[TenancyContractIR, dict]:
    """Formalize masked contract text from PIIResult into a validated TenancyContractIR.

    Security invariant: accepts ONLY a PIIResult and reads ONLY `pii_result.masked_text`.
    """
    if not isinstance(pii_result, PIIResult):
        raise TypeError(
            "Zero PII Leakage violation: formalize_contract() requires a PIIResult instance, "
            f"got {type(pii_result).__name__}."
        )

    masked_text = pii_result.masked_text.strip()
    if not masked_text:
        raise ValueError("Cannot formalize an empty masked_text payload.")

    user_prompt = (
        f"Default Contract Title (use if title is unclear): {contract_title}\n\n"
        f"Extract all tenancy terms, exit rules, renewal rules, late payment rules, "
        f"and any unverified ambiguous clauses from the masked contract below:\n\n"
        f"{masked_text}"
    )

    ir, input_tokens, output_tokens, latency_ms = llm_client.extract_structured_ir(
        system_prompt=FORMALIZER_SYSTEM_PROMPT,
        user_prompt=user_prompt,
    )

    if not ir.contract_title.strip():
        ir = ir.model_copy(update={"contract_title": contract_title})

    metrics = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "latency_ms": latency_ms,
    }
    return ir, metrics
