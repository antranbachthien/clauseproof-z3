"""Layer 2: Formalizer Agent converting masked contract text into TenancyContractIR JSON."""

from __future__ import annotations

import re

from src.llm_client import GeminiLLMClient, IRCompletenessError
from src.schemas import PIIResult, TenancyContractIR

# Horizontal-space-only currency amount (never crosses newlines such as "$\n2").
_CURRENCY_AMOUNT_PATTERN = (
    r"(?:\bHKD|\bHK\$|\bUSD|\bUS\$|\bGBP|\bNZ\$|\bAUD|\bCAD|\bRMB|\bCNY|\$|£)"
    r"[ \t]{0,3}\d[\d,]*(?:\.\d+)?"
)
_CURRENCY_SYMBOL_PATTERN = r"(?:\bHKD|\bHK\$|\bUSD|\bUS\$|\bGBP|\bNZ\$|\bAUD|\bCAD|\bRMB|\bCNY|\$|£)"

_ANCILLARY_FEE_CONTEXT_RE = re.compile(
    r"\b(?:late\s+(?:fee|charge|payment)|nsf|dishonou?red|bounced|returned\s+che(?:que|ck)|"
    r"key\s+(?:replacement|fee)|admin(?:istrative)?\s+fee|processing\s+fee|service\s+charge|"
    r"penalty|fine|insurance|maximum\s+of|not\s+exceed|cap(?:ped)?\s+at|utility\s+costs?|"
    r"allowance\s+towards|per\s+day|daily|first\s+day|each\s+day|reimburs\w*)\b",
    re.IGNORECASE,
)

_RENT_FILLED_RE = re.compile(
    rf"(?:\b(?:monthly\s+)?rent(?:al)?\b[^\n.]{{0,120}}{_CURRENCY_AMOUNT_PATTERN}"
    rf"|{_CURRENCY_AMOUNT_PATTERN}[^\n.]{{0,60}}\b(?:per\s+month|monthly|per\s+week|/\s*month)\b)",
    re.IGNORECASE,
)
_TABULAR_PART4_RENT_RE = re.compile(
    rf"\bPart\s+4\b[\s\S]{{0,120}}?{_CURRENCY_AMOUNT_PATTERN}",
    re.IGNORECASE,
)

# "security/rental deposit" followed by an explicit currency amount or month count.
_DEPOSIT_FILLED_RE = re.compile(
    rf"\b(?:security|rental)\s+deposit\b[^.]{{0,120}}"
    rf"(?:{_CURRENCY_AMOUNT_PATTERN}|\b\d+(?:\.\d+)?[ \t]*(?:\(\w+\)[ \t]*)?months?\b)",
    re.IGNORECASE,
)
_STATUTORY_DEPOSIT_CAP_RE = re.compile(
    r"(?:maximum\s*=|must\s+(?:each\s+)?not\s+exceed|not\s+exceed|"
    r"if[,\s]+and\s+only\s+if\b|exceeds\s+one\s*\(1\)\s*month)",
    re.IGNORECASE,
)

# Generalizable structural signals indicating an unfilled blank lease template.
_TEMPLATE_SIGNAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "blank_currency_slot",
        re.compile(
            rf"{_CURRENCY_SYMBOL_PATTERN}[ \t]*(?:_{{2,}}|\[[\s_\.]*\]|\{{[^}}]{{2,35}}\}}|X{{3,}})",
            re.IGNORECASE,
        ),
    ),
    (
        "blank_rent_or_deposit_box",
        re.compile(
            rf"\b(?:monthly\s+)?(?:rent(?:al)?|deposit)\b[^\n.]{{0,50}}"
            rf"{_CURRENCY_SYMBOL_PATTERN}[ \t]*(?:\r?\n|per\s+month|for\s+each|on\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "blank_placeholder_bracket",
        re.compile(
            r"\[(?:insert|specify|number\s+of|the\s+amount\s+of|day/month/year)[^\]]*\]",
            re.IGNORECASE,
        ),
    ),
    (
        "mail_merge_placeholder",
        re.compile(
            r"\{(?:Accommodation\s+Fee|Tenancy\s+Start\s+Date|Tenancy\s+End\s+Date|"
            r"Monthly\s+Rent|Security\s+Deposit|NameFirst|NameLast)\}",
            re.IGNORECASE,
        ),
    ),
    ("xxx_placeholder", re.compile(r"\bX{5,}\b")),
    (
        "underscore_field_blanks",
        re.compile(
            r"(?:\b(?:rent|deposit|term|dollars?|months?|commenc\w*)\b[^\n]{0,60}_{4,}"
            r"|_{4,}[^\n]{0,40}\b(?:dollars?|months?|per\s+month|years?)\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "mutually_exclusive_option",
        re.compile(
            r"(?:delete\s+whichever\s+is\s+not\s+applicable|"
            r"\*?\s*(?:please\s+)?delete\s+as\s+appropriate|strike\s+out\s+whichever)",
            re.IGNORECASE,
        ),
    ),
    (
        "fillable_form_notice",
        re.compile(
            r"(?:Reset\s+form|Print\s+form|To\s+be\s+completed\s+by\s+the\s+landlord|"
            r"This\s+agreement\s+must\s+be\s+completed\s+in\s+full|"
            r"This\s+form\s+is\s+provided\s+as\s+a\s+sample\s+to\s+landlords\s+preparing\s+leases)",
            re.IGNORECASE,
        ),
    ),
    (
        "blank_party_table",
        re.compile(
            r"The\s+Tenant[\s\r\n]+Name[\s\r\n]+Address[\s\r\n]+Phone\s+Number",
            re.IGNORECASE,
        ),
    ),
]

FORMALIZER_SYSTEM_PROMPT = """You are the ClauseProof Formalizer Agent.
Your ONLY job is to extract structured tenancy contract rules from MASKED contract text into the TenancyContractIR JSON schema.
You must NEVER write Python or Z3 code, NEVER evaluate or resolve contradictions yourself, and NEVER omit conflicting clauses. If two clauses contradict each other, extract BOTH faithfully.

STRICT EXTRACTION RULES:
1. Page Citations: Preserve the explicit `[PAGE N]` markers in the masked text and set `ref.page_number` to the exact integer `N` where each clause appears.
2. Verbatim Quotes: For every `ref.quote`, copy a short verbatim excerpt directly from the masked text (including placeholders like `[PERSON_1]` if present). NEVER invent or paraphrase quotes.
3. No Guessing (Nulls for Missing Data): If any numeric or boolean field is not explicitly stated in that clause, you MUST leave it as `null`. Never invent default notice periods, caps, or percentages.
4. Ambiguous Discretionary Clauses: Place ONLY clauses allowing unbounded, arbitrary, or sole-discretion financial charges or deductions (for example, "reasonable administrative and refurbishment charges at Landlord's sole discretion") or unresolved mutually exclusive template options into `unverified_ambiguous_clauses` as a `ClauseRef`. NEVER include standard non-financial behavioral covenants (quiet enjoyment, anti-nuisance/annoyance, pet permission, pre-signing addenda) or standard statutory itemized repair/cleaning deductions (such as "reasonable cost of repairing damage beyond fair wear and tear").
5. Mutually Exclusive Template Options & Unfilled Blanks: Clauses framed as mutually exclusive fill-in alternatives (e.g., "delete whichever is not applicable", "*Delete as appropriate", "Option A / Option B", "*(a) ... / (b) ...") or break/lock-in clauses with blank date/month slots (e.g., "_____ [specify month/date]") MUST NOT be extracted as simultaneously binding `exit_rules`. Place unresolved mutually exclusive option pairs into `unverified_ambiguous_clauses`.
6. Voluntary Break Options vs. For-Cause Breach Remedies: Do NOT put Landlord or Tenant for-cause breach termination notice periods (e.g., terminating because the other party failed to fulfill a covenant) into `exit_rules` (`break_clause`); `exit_rules` are strictly for voluntary early exit, lock-in, and deposit forfeiture/refund terms.
7. Daily Late Fees vs. Annual Statutory Interest: `daily_late_fee_percent` is strictly for PER-DAY percentages (e.g., "1% per day" -> `1.0`). NEVER enter an annual interest rate (e.g., "3% per annum" or "3% above the Bank of England's base rate", even if calculated day-to-day) into `daily_late_fee_percent`; leave `daily_late_fee_percent` as `null` for statutory annual base-rate interest.
8. Statutory Periodic / Month-to-Month Rollover vs. Fixed-Term Auto-Renewal: Only set `auto_renew = true` for binding fixed-term automatic renewals (e.g., automatically renewing for another fixed 12-month term unless opted out, or automatic rent escalation). Do NOT set `auto_renew = true` for statutory periodic / month-to-month holdover continuations (e.g., Housing Act 1988 s.5(2) statutory periodic tenancy) or tenant-optional statutory renewal entitlements (e.g., HK Cap. 7 Part IVA).

FIELD MAPPING GUIDE:
- `terms`: Extract lease duration (`lease_duration_months`), `monthly_rent` (a plain number, e.g. 18000 for "HKD 18,000"), `currency` (e.g., "HKD", "GBP", "USD"), `security_deposit_months` (e.g. 2 for "2 months rent"), and `security_deposit_amount` (e.g. 36000 for "HKD 36,000"). Put all of these on ONE `terms` entry when they come from the same clause. Never output 0 for a figure that is written in the contract.
- `exit_rules`:
  * `lock_in`: Set `allow_termination = false` and `applies_before_month` (e.g., 12 if "before Month 12", 6 if "before Month 6").
  * `break_clause`: Set `allow_termination = true`, `applies_from_month`, `required_notice_days`, `penalty_in_rent_months`, and `deposit_refundable_if_conditions_met` (`true` if full deposit refund is promised upon meeting conditions).
  * `deposit_forfeiture`: Set `applies_before_month` (or `applies_from_month`), `forfeit_deposit_ratio` (e.g., `1.0` for 100% forfeiture), and `required_notice_days` if stated in the same clause/addendum.
  * CRITICAL: Whenever ANY `exit_rules` clause or addendum (including `deposit_forfeiture` or `lock_in`) also states a notice period (e.g., 'at least 60 days prior written notice'), you MUST also populate `required_notice_days` (e.g., 60) on that same `exit_rules` entry.
  * `early_exit_penalty`: Use when a clause specifies an early-exit rent penalty independently.
- `renewal_rules`: Extract `auto_renew` (`true`/`false`), `opt_out_notice_days`, `rent_increase_percent`, and `max_legal_or_agreed_increase_percent` (only if explicitly stated).
- `late_payment_rules`: Extract `grace_period_days`, `daily_late_fee_amount`, `daily_late_fee_percent`, and `max_late_fee_cap` (leave `null` if uncapped or not mentioned)."""


def _positive(value: float | int | None) -> bool:
    return value is not None and float(value) > 0


def has_concrete_filled_rent(masked_text: str) -> bool:
    """Return True if masked_text states a concrete rent figure (excluding ancillary fees)."""
    for match in _RENT_FILLED_RE.finditer(masked_text):
        ctx_start = max(0, match.start() - 90)
        ctx_end = min(len(masked_text), match.end() + 60)
        context = masked_text[ctx_start:ctx_end]
        if not _ANCILLARY_FEE_CONTEXT_RE.search(context):
            return True

    tab_match = _TABULAR_PART4_RENT_RE.search(masked_text)
    if tab_match and not _ANCILLARY_FEE_CONTEXT_RE.search(tab_match.group(0)):
        return True
    return False


def has_concrete_filled_deposit(masked_text: str) -> bool:
    """Return True if masked_text states a concrete deposit quantity (excluding statutory ceilings)."""
    for match in _DEPOSIT_FILLED_RE.finditer(masked_text):
        ctx_start = max(0, match.start() - 70)
        ctx_end = min(len(masked_text), match.end() + 40)
        context = masked_text[ctx_start:ctx_end]
        if not _STATUTORY_DEPOSIT_CAP_RE.search(context):
            return True
    return False


def detect_unfilled_template(masked_text: str) -> tuple[bool, list[str]]:
    """Deterministically detect unfilled blank lease templates prior to completeness checking.

    Returns `(is_unfilled_template, matched_indicator_names)`.
    """
    indicators = [name for name, pattern in _TEMPLATE_SIGNAL_PATTERNS if pattern.search(masked_text)]
    filled_rent = has_concrete_filled_rent(masked_text)
    is_blank = (not filled_rent) and bool(indicators)
    return is_blank, indicators


def check_ir_completeness(masked_text: str, ir: TenancyContractIR) -> None:
    """Raise IRCompletenessError when the IR silently drops rent/deposit figures stated in text.

    Guards the Neural-to-Symbolic bottleneck on filled leases while allowing unfilled blank
    templates (missing concrete rent slots such as `$___` / `HK$____`) to pass cleanly without
    crashing on nearby flat ancillary fees (`$25`, `$50`, `$100`).
    """
    is_blank, _ = detect_unfilled_template(masked_text)
    if is_blank and not any(_positive(t.monthly_rent) for t in ir.terms):
        return

    problems: list[str] = []

    if has_concrete_filled_rent(masked_text) and not any(_positive(t.monthly_rent) for t in ir.terms):
        problems.append(
            "The contract states a rent amount in currency, but no `terms` entry has a "
            "positive `monthly_rent`. Extract `monthly_rent` (e.g. 18000 for 'HKD 18,000') "
            "and `currency` verbatim."
        )

    if has_concrete_filled_deposit(masked_text) and not any(
        _positive(t.security_deposit_months) or _positive(t.security_deposit_amount)
        for t in ir.terms
    ):
        problems.append(
            "The contract states a security deposit quantity, but both "
            "`security_deposit_months` and `security_deposit_amount` are null/0. Extract "
            "them verbatim (e.g. 2 months and/or 36000)."
        )

    if problems:
        raise IRCompletenessError(" ".join(problems))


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

    is_blank, indicators = detect_unfilled_template(masked_text)

    user_prompt = (
        f"Default Contract Title (use if title is unclear): {contract_title}\n\n"
        f"Extract all tenancy terms, exit rules, renewal rules, late payment rules, "
        f"and any unverified ambiguous clauses from the masked contract below:\n\n"
        f"{masked_text}"
    )

    ir, input_tokens, output_tokens, latency_ms = llm_client.extract_structured_ir(
        system_prompt=FORMALIZER_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        semantic_validator=lambda candidate: check_ir_completeness(masked_text, candidate),
    )

    updates: dict = {}
    if not ir.contract_title.strip():
        updates["contract_title"] = contract_title

    has_positive_rent = any(_positive(t.monthly_rent) for t in ir.terms)
    if has_positive_rent:
        updates["is_unfilled_template"] = False
        updates["template_indicators"] = []
    elif is_blank or indicators:
        updates["is_unfilled_template"] = True
        updates["template_indicators"] = indicators

    if updates:
        ir = ir.model_copy(update=updates)

    metrics = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "latency_ms": latency_ms,
    }
    return ir, metrics
