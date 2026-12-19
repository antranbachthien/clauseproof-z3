"""Pydantic v2 Input/Output schemas for ClauseProof."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class ClauseRef(BaseModel):
    """Exact citation pointing to a clause in the contract."""

    model_config = ConfigDict(populate_by_name=True)

    clause_id: str = Field(..., description="Clause identifier, e.g. 'Clause 4.2' or 'Addendum B'")
    page_number: int = Field(..., description="Page number in the PDF document")
    quote: str = Field(..., description="Short verbatim quote from the masked contract text")


class TermClause(BaseModel):
    """Core tenancy financial and duration terms."""

    model_config = ConfigDict(populate_by_name=True)

    ref: ClauseRef
    lease_duration_months: Optional[int] = None
    monthly_rent: Optional[float] = None
    currency: Optional[str] = "HKD"
    security_deposit_months: Optional[float] = None
    security_deposit_amount: Optional[float] = Field(
        default=None,
        description="Security deposit as an absolute currency amount if stated (e.g. 36000 for 'HKD 36,000')",
    )


class ExitRuleClause(BaseModel):
    """Rules governing early termination, lock-in periods, penalties, and deposit refunds."""

    model_config = ConfigDict(populate_by_name=True)

    ref: ClauseRef
    rule_type: Literal["lock_in", "break_clause", "deposit_forfeiture", "early_exit_penalty"]
    applies_before_month: Optional[int] = None
    applies_from_month: Optional[int] = None
    allow_termination: Optional[bool] = None
    required_notice_days: Optional[int] = None
    penalty_in_rent_months: Optional[float] = None
    forfeit_deposit_ratio: Optional[float] = None
    deposit_refundable_if_conditions_met: Optional[bool] = None


class RenewalClause(BaseModel):
    """Rules governing lease renewal, opt-out notice, and rent escalation caps."""

    model_config = ConfigDict(populate_by_name=True)

    ref: ClauseRef
    auto_renew: Optional[bool] = None
    opt_out_notice_days: Optional[int] = None
    rent_increase_percent: Optional[float] = None
    max_legal_or_agreed_increase_percent: Optional[float] = None


class LatePaymentClause(BaseModel):
    """Rules governing late payment grace periods, daily fees, and fee caps."""

    model_config = ConfigDict(populate_by_name=True)

    ref: ClauseRef
    grace_period_days: Optional[int] = None
    daily_late_fee_amount: Optional[float] = None
    daily_late_fee_percent: Optional[float] = None
    max_late_fee_cap: Optional[float] = None


class TenancyContractIR(BaseModel):
    """Intermediate Representation extracted from masked tenancy contract text."""

    model_config = ConfigDict(populate_by_name=True)

    contract_title: str
    terms: List[TermClause] = Field(default_factory=list)
    exit_rules: List[ExitRuleClause] = Field(default_factory=list)
    renewal_rules: List[RenewalClause] = Field(default_factory=list)
    late_payment_rules: List[LatePaymentClause] = Field(default_factory=list)
    unverified_ambiguous_clauses: List[ClauseRef] = Field(
        default_factory=list,
        description="Ambiguous clauses that cannot be numerically quantified",
    )
    is_unfilled_template: bool = Field(
        default=False,
        description="True when the contract is an unfilled blank lease template missing core financial figures.",
    )
    template_indicators: List[str] = Field(
        default_factory=list,
        description="Deterministic unfilled-template signals detected in masked text.",
    )


class PIIEntity(BaseModel):
    """A single masked PII entity stored in the local session vault."""

    model_config = ConfigDict(populate_by_name=True)

    placeholder: str
    entity_type: Literal["PERSON", "ID_NUMBER", "PHONE", "EMAIL", "BANK_ACCOUNT", "ADDRESS"]
    original_value: str
    page_number: int


class PIIResult(BaseModel):
    """Result of local PII masking containing original and masked payloads."""

    model_config = ConfigDict(populate_by_name=True)

    original_text: str
    masked_text: str
    entities_masked: List[PIIEntity] = Field(default_factory=list)
    entity_counts: Dict[str, int] = Field(default_factory=dict)


class ConflictFinding(BaseModel):
    """A formally proven UNSAT conflict between contract clauses."""

    model_config = ConfigDict(populate_by_name=True)

    conflict_id: str
    conflict_type: Literal[
        "LOCK_IN_VS_BREAK_CLAUSE",
        "DEPOSIT_REFUND_VS_FORFEITURE",
        "NOTICE_PERIOD_CONFLICT",
        "RENT_ESCALATION_CAP_VIOLATION",
        "LATE_FEE_CAP_VIOLATION",
    ]
    severity: Literal["CRITICAL", "WARNING"]
    witness_scenario: str
    unsat_core_labels: List[str]
    involved_clauses: List[ClauseRef]
    z3_formal_proof: str


class TrapFinding(BaseModel):
    """A worst-case financial trap synthesized by Z3 Optimize or renewal analysis."""

    model_config = ConfigDict(populate_by_name=True)

    trap_id: str
    title: str
    worst_case_month: Optional[int] = None
    worst_case_late_days: Optional[int] = None
    calculated_loss: float
    currency: str = "HKD"
    explanation_formula: str
    involved_clauses: List[ClauseRef]


class WhatIfResult(BaseModel):
    """Deterministic simulation result for a specific exit/notice/late-payment scenario."""

    model_config = ConfigDict(populate_by_name=True)

    exit_month: int
    notice_days: int
    late_days: int
    can_terminate_legally: bool
    has_conflicting_rules: bool
    initial_deposit: float
    early_exit_penalty: float
    forfeited_deposit: float
    late_fee: float
    net_deposit_refund: float
    total_financial_loss: float
    triggered_clauses: List[ClauseRef]


class VerificationReport(BaseModel):
    """Complete Z3 verification report and execution telemetry."""

    model_config = ConfigDict(populate_by_name=True)

    status: Literal[
        "CRITICAL_CONFLICT",
        "FINANCIAL_TRAP_WARNING",
        "VERIFIED_CLEAN",
        "INCOMPLETE_TEMPLATE",
    ]
    conflicts: List[ConflictFinding] = Field(default_factory=list)
    worst_case_traps: List[TrapFinding] = Field(default_factory=list)
    ambiguous_clauses: List[ClauseRef] = Field(default_factory=list)
    minimal_unsat_core_labels: List[str] = Field(default_factory=list)
    minimal_unsat_core_clauses: List[ClauseRef] = Field(default_factory=list)
    template_indicators: List[str] = Field(default_factory=list)
    z3_solve_time_ms: float
    llm_input_tokens: int = 0
    llm_output_tokens: int = 0
    llm_latency_ms: float = 0.0
