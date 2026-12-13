"""Layer 1: Local PII Shield for deterministic masking and local re-hydration."""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from src.schemas import PIIEntity, PIIResult

# Strict Allowlist: financial amounts, percentages, time durations,
# clause/page citations, and contract dates (unless explicitly labeled DOB).
_CURRENCY_RE = re.compile(
    r"(?i:\b(?:HKD|USD|VND|RMB|CNY|EUR|GBP|SGD)\s*[\d,]+(?:\.\d+)?|"
    r"(?:HK\$|US\$|\$)\s*[\d,]+(?:\.\d+)?)"
)
_PERCENT_RE = re.compile(r"\b\d+(?:\.\d+)?\s*%")
_DURATION_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?i:days?|months?|years?|weeks?|hrs?|hours?)\b"
)
_CITATION_RE = re.compile(
    r"(?i:\b(?:Clause|Section|Article|Addendum|Schedule|Appendix|Page|Para|Paragraph)\s+"
    r"(?:\d+(?:\.\d+)*|[A-Z]\b))"
)
_MONTH_NAMES = (
    "January|February|March|April|May|June|July|August|September|October|November|December|"
    "Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)
_DATE_RE = re.compile(
    rf"(?i:\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MONTH_NAMES})\s+\d{{4}}\b|"
    rf"\b(?:{_MONTH_NAMES})\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}\b|"
    r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{4}\b)"
)
_PLACEHOLDER_RE = re.compile(
    r"\[(?:PERSON|ID_NUMBER|PHONE|EMAIL|BANK_ACCOUNT|ADDRESS)_\d+\]"
)

_STOPWORDS = {
    "clause",
    "section",
    "article",
    "addendum",
    "schedule",
    "appendix",
    "page",
    "agreement",
    "contract",
    "tenancy",
    "premises",
    "property",
    "address",
    "hkd",
    "usd",
    "vnd",
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
}

# Entity detection patterns (ordered from unambiguous to contextual)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")

_BANK_ACCOUNT_RE = re.compile(
    r"(?i:\b(?:Account\s*No\.?|Acct\.?\s*No\.?|Bank\s*Account(?:\s*No\.?)?|IBAN|SWIFT(?:\s*Code)?))"
    r"[ \t]*[:#]?[ \t]*([A-Z0-9][A-Z0-9\-]{3,32}(?:[ \t]+[A-Z0-9\-]{2,10})*)"
)

_ID_LABELED_RE = re.compile(
    r"(?i:\b(?:HKID(?:\s*No\.?)?|Passport(?:\s*No\.?)?|ID\s*No\.?|Identity\s*Card(?:\s*No\.?)?))"
    r"[ \t]*:?[ \t]*([A-Z0-9][A-Z0-9()\-]{4,20})"
)
_DOB_LABELED_RE = re.compile(
    r"(?i:\b(?:DOB|Date\s*of\s*Birth))[ \t]*:[ \t]*([^\n,;()]{4,25})"
)
_HKID_STANDALONE_RE = re.compile(r"\b[A-Z]{1,2}\d{6}\([0-9A]\)")

_PHONE_INTL_RE = re.compile(
    r"(?:\(\+\d{1,3}\)[ \t\-]?|\+\d{1,3}[ \t\-]?(?:\(\d{1,4}\)[ \t\-]?)?)(?:\d[ \t\-]?){6,13}\d"
)
_PHONE_LABELED_RE = re.compile(
    r"(?i:\b(?:Tel|Telephone|Phone|Mobile|Contact\s*No\.?))[ \t]*:?[ \t]*(\+?\d[\d \t\-()]{6,18}\d)"
)
_PHONE_LOCAL_HYPHEN_RE = re.compile(
    r"(?:\(\d{3,4}\)[ \t\-]?\d{3,4}[ \t\-]?\d{3,4}|\b\d{3}-\d{3}-\d{4}\b)"
)

_ADDRESS_LABELED_RE = re.compile(
    r"(?i:\b(?:Premises|Property\s*Address|Residential\s*Address|Registered\s*Address|Address))"
    r"[ \t]*:[ \t]*([^\n;]+)"
)
_ADDRESS_UNIT_RE = re.compile(
    r"\b(?:Flat|Room|Rm|Unit|Suite)\s+[A-Z0-9\-]+"
    r"(?:,[ \t]*(?:\d+/[Ff]|Floor\s*\d+|Block\s*[A-Z0-9]+|Tower\s*[A-Z0-9]+))*"
    r",[ \t]*[A-Z0-9][A-Za-z0-9\s.'\-]+"
    r"(?:Road|Rd|Street|St|Avenue|Ave|Drive|Dr|Lane|Ln|Court|Ct|Tower|Building|Bldg|Mansion|Estate|Plaza|Centre|Center|Garden|Gardens|Terrace|Way|Boulevard|Blvd)"
    r"[A-Za-z0-9\s,.'\-]*"
)

_PERSON_ROLE_RE = re.compile(
    r"(?i:\b(?:Landlord|Tenant|Lessor|Lessee|Guarantor|Co-Tenant|Sub-Tenant))"
    r"[ \t]*:[ \t]*(?:(?:Mr|Ms|Mrs|Miss|Dr)\.?\s+)?"
    r"([A-Z][a-zA-Z'\-]+(?:[ \t]+[A-Z][a-zA-Z'\-]+){1,3})"
)
_PERSON_HONORIFIC_RE = re.compile(
    r"\b(?:Mr|Ms|Mrs|Miss|Dr)\.?[ \t]+"
    r"([A-Z][a-zA-Z'\-]+(?:[ \t]+[A-Z][a-zA-Z'\-]+){1,3})\b"
)


def _contains_allowlisted_token(value: str, check_dates: bool = True) -> bool:
    """Return True if value contains any protected allowlist pattern or existing placeholder."""
    if _PLACEHOLDER_RE.search(value):
        return True
    if _CURRENCY_RE.search(value):
        return True
    if _PERCENT_RE.search(value):
        return True
    if _DURATION_RE.search(value):
        return True
    if _CITATION_RE.search(value):
        return True
    if check_dates and _DATE_RE.search(value):
        return True
    return False


class _PIIVault:
    """Deterministic placeholder vault shared across one masking run or multi-page document."""

    def __init__(self) -> None:
        self._lookup: Dict[Tuple[str, str], str] = {}
        self._type_counters: Dict[str, int] = {}
        self.entities: List[PIIEntity] = []
        self.entity_counts: Dict[str, int] = {}

    def register(self, entity_type: str, raw_value: str, page_number: int) -> str:
        cleaned = raw_value.strip()
        key = (entity_type, cleaned)
        if key in self._lookup:
            return self._lookup[key]

        next_idx = self._type_counters.get(entity_type, 0) + 1
        self._type_counters[entity_type] = next_idx
        placeholder = f"[{entity_type}_{next_idx}]"

        self._lookup[key] = placeholder
        self.entity_counts[entity_type] = self.entity_counts.get(entity_type, 0) + 1
        self.entities.append(
            PIIEntity(
                placeholder=placeholder,
                entity_type=entity_type,  # type: ignore[arg-type]
                original_value=cleaned,
                page_number=page_number,
            )
        )
        return placeholder


def _replace_group(
    text: str,
    pattern: re.Pattern[str],
    entity_type: str,
    vault: _PIIVault,
    page_number: int,
    group_idx: int = 0,
    validator=None,
    check_dates: bool = True,
) -> str:
    """Replace only the specified capture group while preserving prefixes/labels."""

    def _repl(match: re.Match[str]) -> str:
        val = match.group(group_idx)
        stripped = val.strip()
        if not stripped or _contains_allowlisted_token(stripped, check_dates=check_dates):
            return match.group(0)
        if validator is not None and not validator(stripped, match.group(0)):
            return match.group(0)

        placeholder = vault.register(entity_type, stripped, page_number)
        if group_idx == 0:
            return placeholder

        start_rel = match.start(group_idx) - match.start(0)
        end_rel = match.end(group_idx) - match.start(0)
        leading_ws = len(val) - len(val.lstrip())
        trailing_ws = len(val) - len(val.rstrip())
        full = match.group(0)
        return (
            full[: start_rel + leading_ws]
            + placeholder
            + full[end_rel - trailing_ws :]
        )

    return pattern.sub(_repl, text)


def _valid_bank_account(val: str, full_match: str) -> bool:
    digits = sum(ch.isdigit() for ch in val)
    if digits >= 4:
        return True
    # Allow 8 or 11 character alphanumeric SWIFT codes when explicitly SWIFT-labeled
    if "swift" in full_match.lower() and re.fullmatch(r"[A-Z]{6}[A-Z0-9]{2}(?:[A-Z0-9]{3})?", val):
        return True
    return False


def _valid_phone(val: str, _full_match: str) -> bool:
    digits = sum(ch.isdigit() for ch in val)
    return 7 <= digits <= 15


def _valid_person(val: str, _full_match: str) -> bool:
    tokens = {tok.strip(".,").lower() for tok in val.split()}
    return not bool(tokens & _STOPWORDS)


def _mask_with_vault(text: str, page_number: int, vault: _PIIVault) -> str:
    """Apply all 6 PII maskers in strict order using a shared vault."""
    masked = text

    # 1. EMAIL
    masked = _replace_group(masked, _EMAIL_RE, "EMAIL", vault, page_number, group_idx=0)

    # 2. BANK_ACCOUNT
    masked = _replace_group(
        masked,
        _BANK_ACCOUNT_RE,
        "BANK_ACCOUNT",
        vault,
        page_number,
        group_idx=1,
        validator=_valid_bank_account,
    )

    # 3. ID_NUMBER (labeled ID/HKID/Passport, labeled DOB, standalone HKID)
    masked = _replace_group(
        masked, _ID_LABELED_RE, "ID_NUMBER", vault, page_number, group_idx=1
    )
    masked = _replace_group(
        masked,
        _DOB_LABELED_RE,
        "ID_NUMBER",
        vault,
        page_number,
        group_idx=1,
        check_dates=False,
    )
    masked = _replace_group(
        masked, _HKID_STANDALONE_RE, "ID_NUMBER", vault, page_number, group_idx=0
    )

    # 4. PHONE
    masked = _replace_group(
        masked,
        _PHONE_INTL_RE,
        "PHONE",
        vault,
        page_number,
        group_idx=0,
        validator=_valid_phone,
    )
    masked = _replace_group(
        masked,
        _PHONE_LABELED_RE,
        "PHONE",
        vault,
        page_number,
        group_idx=1,
        validator=_valid_phone,
    )
    masked = _replace_group(
        masked,
        _PHONE_LOCAL_HYPHEN_RE,
        "PHONE",
        vault,
        page_number,
        group_idx=0,
        validator=_valid_phone,
    )

    # 5. ADDRESS (stop before parenthetical financial notes if present on same line)
    def _mask_labeled_address(match: re.Match[str]) -> str:
        raw_addr = match.group(1)
        # Trim trailing financial parentheticals like "(Monthly Rent: HKD 18,500)"
        split_match = re.split(r"\s*\((?=(?:Monthly|Rent|HKD|HK\$|USD|\$))", raw_addr, maxsplit=1)
        addr_part = split_match[0].rstrip(" ,.")
        remainder = raw_addr[len(addr_part) :]
        if not addr_part or _contains_allowlisted_token(addr_part):
            return match.group(0)
        placeholder = vault.register("ADDRESS", addr_part, page_number)
        start_rel = match.start(1) - match.start(0)
        full = match.group(0)
        return full[:start_rel] + placeholder + remainder

    masked = _ADDRESS_LABELED_RE.sub(_mask_labeled_address, masked)
    masked = _replace_group(masked, _ADDRESS_UNIT_RE, "ADDRESS", vault, page_number, group_idx=0)

    # 6. PERSON
    masked = _replace_group(
        masked,
        _PERSON_ROLE_RE,
        "PERSON",
        vault,
        page_number,
        group_idx=1,
        validator=_valid_person,
    )
    masked = _replace_group(
        masked,
        _PERSON_HONORIFIC_RE,
        "PERSON",
        vault,
        page_number,
        group_idx=1,
        validator=_valid_person,
    )

    return masked


def mask_text(text: str, page_number: int = 1) -> PIIResult:
    """Mask the 6 allowed PII categories in a single text block while preserving allowlisted data."""
    vault = _PIIVault()
    masked = _mask_with_vault(text, page_number, vault)
    return PIIResult(
        original_text=text,
        masked_text=masked,
        entities_masked=vault.entities,
        entity_counts=vault.entity_counts,
    )


def mask_pages(pages: List[Tuple[int, str]]) -> PIIResult:
    """Mask PII across multiple (page_number, text) pages with shared deterministic placeholders."""
    vault = _PIIVault()
    orig_parts: List[str] = []
    masked_parts: List[str] = []

    for page_num, page_text in pages:
        orig_parts.append(page_text)
        masked_parts.append(_mask_with_vault(page_text, page_num, vault))

    return PIIResult(
        original_text="\n\n".join(orig_parts),
        masked_text="\n\n".join(masked_parts),
        entities_masked=vault.entities,
        entity_counts=vault.entity_counts,
    )


def rehydrate_text(masked_text: str, entities: List[PIIEntity]) -> str:
    """Restore original PII values into masked text locally."""
    restored = masked_text
    for entity in entities:
        restored = restored.replace(entity.placeholder, entity.original_value)
    return restored
