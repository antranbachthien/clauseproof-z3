"""Unit and integration tests for ClauseProof Phase 2 pipeline."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import List

import pytest

from src.config import resolve_default_fallback_model
from src.formalizer import check_ir_completeness, formalize_contract
from src.llm_client import GeminiLLMClient, IRCompletenessError, LLMClientError
from src.pdf_parser import (
    ContractParseError,
    format_pages_with_markers,
    parse_file,
    parse_pdf_bytes,
    parse_text_content,
)
from src.schemas import (
    ClauseRef,
    ExitRuleClause,
    LatePaymentClause,
    RenewalClause,
    TenancyContractIR,
    TermClause,
)
from src.tools import (
    analyze_contract_file,
    draft_redline_email,
    run_pii_shield,
    run_z3_verification,
    simulate_what_if,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"


class _FakeModels:
    """Fake google-genai models endpoint returning queued responses."""

    def __init__(self, responses: List[object]) -> None:
        self._responses = list(responses)
        self.calls: List[dict] = []

    def generate_content(self, model: str, contents: str, config: object) -> object:
        self.calls.append({"model": model, "contents": contents, "config": config})
        if not self._responses:
            raise RuntimeError("No more queued fake responses")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _FakeGenAIClient:
    """Minimal fake genai.Client compatible with GeminiLLMClient(client=...)."""

    def __init__(self, responses: List[object]) -> None:
        self.models = _FakeModels(responses)


def _make_response(
    text: str, prompt_tokens: int | None = 100, candidate_tokens: int | None = 50
) -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        usage_metadata=SimpleNamespace(
            prompt_token_count=prompt_tokens,
            candidates_token_count=candidate_tokens,
        ),
    )


def _sample_1_ir() -> TenancyContractIR:
    return TenancyContractIR(
        contract_title="Residential Tenancy Agreement (Sample 1)",
        terms=[
            TermClause(
                ref=ClauseRef(
                    clause_id="Clause 1.1",
                    page_number=1,
                    quote="fixed term of 12 months... monthly rent shall be HKD 18,000... security deposit equal to 2 months rent",
                ),
                lease_duration_months=12,
                monthly_rent=18000.0,
                currency="HKD",
                security_deposit_months=2.0,
            )
        ],
        exit_rules=[
            ExitRuleClause(
                ref=ClauseRef(
                    clause_id="Clause 4.1",
                    page_number=2,
                    quote="Early termination by the Tenant before Month 12 is strictly prohibited",
                ),
                rule_type="lock_in",
                applies_before_month=12,
                allow_termination=False,
            ),
            ExitRuleClause(
                ref=ClauseRef(
                    clause_id="Clause 4.2",
                    page_number=2,
                    quote="terminate this tenancy early starting from Month 6 onwards by serving 30 days prior written notice",
                ),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                required_notice_days=30,
                penalty_in_rent_months=1.0,
                deposit_refundable_if_conditions_met=True,
            ),
            ExitRuleClause(
                ref=ClauseRef(
                    clause_id="Addendum A",
                    page_number=3,
                    quote="terminates the tenancy before Month 12... forfeit 100% of the security deposit... at least 60 days prior written notice",
                ),
                rule_type="deposit_forfeiture",
                applies_before_month=12,
                required_notice_days=60,
                forfeit_deposit_ratio=1.0,
            ),
        ],
    )


def _sample_2_ir() -> TenancyContractIR:
    return TenancyContractIR(
        contract_title="Residential Tenancy Agreement (Sample 2)",
        terms=[
            TermClause(
                ref=ClauseRef(
                    clause_id="Clause 1.1",
                    page_number=1,
                    quote="fixed term of 12 months... monthly rent of HKD 20,000... security deposit of 2 months rent",
                ),
                lease_duration_months=12,
                monthly_rent=20000.0,
                currency="HKD",
                security_deposit_months=2.0,
            )
        ],
        exit_rules=[
            ExitRuleClause(
                ref=ClauseRef(
                    clause_id="Clause 4.1",
                    page_number=2,
                    quote="Early termination by the Tenant before Month 12 is not permitted.",
                ),
                rule_type="lock_in",
                applies_before_month=12,
                allow_termination=False,
            )
        ],
        renewal_rules=[
            RenewalClause(
                ref=ClauseRef(
                    clause_id="Clause 7.1",
                    page_number=2,
                    quote="90 days prior written opt-out notice... automatically renew for a further 12 months with an automatic 12% monthly rent increase",
                ),
                auto_renew=True,
                opt_out_notice_days=90,
                rent_increase_percent=12.0,
                max_legal_or_agreed_increase_percent=None,
            )
        ],
        late_payment_rules=[
            LatePaymentClause(
                ref=ClauseRef(
                    clause_id="Clause 8.2",
                    page_number=2,
                    quote="3 days grace period... uncapped daily late fee of HKD 400 per day",
                ),
                grace_period_days=3,
                daily_late_fee_amount=400.0,
                max_late_fee_cap=None,
            )
        ],
        unverified_ambiguous_clauses=[
            ClauseRef(
                clause_id="Clause 10.4",
                page_number=3,
                quote="Landlord may deduct reasonable administrative and refurbishment charges at Landlord's sole discretion",
            )
        ],
    )


def _sample_3_ir() -> TenancyContractIR:
    return TenancyContractIR(
        contract_title="Residential Tenancy Agreement (Sample 3)",
        terms=[
            TermClause(
                ref=ClauseRef(
                    clause_id="Clause 1.1",
                    page_number=1,
                    quote="fixed term of 12 months... monthly rent of HKD 16,000... security deposit of 2 months rent",
                ),
                lease_duration_months=12,
                monthly_rent=16000.0,
                currency="HKD",
                security_deposit_months=2.0,
            )
        ],
        exit_rules=[
            ExitRuleClause(
                ref=ClauseRef(
                    clause_id="Clause 4.1",
                    page_number=2,
                    quote="Early termination by the Tenant is prohibited during the initial five months (before Month 6)",
                ),
                rule_type="lock_in",
                applies_before_month=6,
                allow_termination=False,
            ),
            ExitRuleClause(
                ref=ClauseRef(
                    clause_id="Clause 4.2",
                    page_number=2,
                    quote="From Month 6 onwards, the Tenant may terminate this tenancy early by giving 30 days prior written notice and paying an early exit fee of 1 month rent",
                ),
                rule_type="break_clause",
                applies_from_month=6,
                allow_termination=True,
                required_notice_days=30,
                penalty_in_rent_months=1.0,
                deposit_refundable_if_conditions_met=True,
            ),
        ],
        renewal_rules=[
            RenewalClause(
                ref=ClauseRef(
                    clause_id="Clause 6.1",
                    page_number=2,
                    quote="no automatic renewal... proposed rent increase fixed at 5% and subject to an agreed maximum cap of 10%",
                ),
                auto_renew=False,
                opt_out_notice_days=30,
                rent_increase_percent=5.0,
                max_legal_or_agreed_increase_percent=10.0,
            )
        ],
        late_payment_rules=[
            LatePaymentClause(
                ref=ClauseRef(
                    clause_id="Clause 7.1",
                    page_number=3,
                    quote="5 days grace period... daily late fee of HKD 150 per day, strictly capped at a maximum of HKD 2,000",
                ),
                grace_period_days=5,
                daily_late_fee_amount=150.0,
                max_late_fee_cap=2000.0,
            )
        ],
    )


def test_pdf_parser_on_all_three_samples_and_errors() -> None:
    stems = [
        "sample_1_conflict_break_deposit",
        "sample_2_traps_renewal_latefee",
        "sample_3_clean_fair_contract",
    ]
    for stem in stems:
        pdf_pages = parse_file(SAMPLES_DIR / f"{stem}.pdf")
        txt_pages = parse_file(SAMPLES_DIR / f"{stem}.txt")
        assert [p[0] for p in pdf_pages] == [1, 2, 3]
        assert [p[0] for p in txt_pages] == [1, 2, 3]
        assert all(len(body) > 50 for _, body in pdf_pages)

        marked = format_pages_with_markers(pdf_pages)
        assert "[PAGE 1]" in marked
        assert "[PAGE 2]" in marked
        assert "[PAGE 3]" in marked

    assert parse_text_content("Single page agreement text.") == [
        (1, "Single page agreement text.")
    ]

    with pytest.raises(ContractParseError):
        parse_pdf_bytes(b"")
    with pytest.raises(ContractParseError):
        parse_pdf_bytes(b"not a valid pdf binary")
    with pytest.raises(ContractParseError):
        parse_file(SAMPLES_DIR / "does_not_exist.pdf")
    with pytest.raises(ContractParseError):
        parse_file(PROJECT_ROOT / "pytest.ini")


def test_pii_shield_on_all_three_sample_pdfs() -> None:
    sample_secrets = [
        (
            "sample_1_conflict_break_deposit.pdf",
            [
                "David Wing-Kit Chan",
                "Emily Siu-Ling Wong",
                "A123456(7)",
                "C654321(A)",
                "004-812-345678-001",
                "+852 9123 4567",
                "david.chan@hkproperty.example.com",
                "Flat 12B, 12/F, Harbour View Tower, 88 Connaught Rd W, HK",
            ],
            ["HKD 18,000", "HKD 36,000", "30 days", "60 days", "100%", "CLAUSE 4.2", "ADDENDUM A"],
        ),
        (
            "sample_2_traps_renewal_latefee.pdf",
            [
                "Kenneth Ho-Yin Leung",
                "Rachel Ka-Yan Lam",
                "B234567(8)",
                "D765432(1)",
                "012-875-203948-002",
                "+852 6234 5678",
                "kenneth.leung@kowloonhomes.example.com",
                "Flat 8A, 8/F, Festival Court, 22 Tat Chee Ave, Kowloon",
            ],
            ["HKD 20,000", "HKD 400", "90 days", "12%", "3 days", "CLAUSE 7.1", "CLAUSE 10.4"],
        ),
        (
            "sample_3_clean_fair_contract.pdf",
            [
                "Grace Mei-Ling Cheung",
                "Jason Tsz-Hin Kwok",
                "E345678(9)",
                "G876543(2)",
                "024-510-998877-003",
                "+852 5111 2233",
                "grace.cheung@islandflats.example.com",
                "Flat 5C, 5/F, Mid-Levels Garden, 15 Caine Rd, Central",
            ],
            ["HKD 16,000", "HKD 150", "HKD 2,000", "30 days", "5%", "10%", "CLAUSE 6.1"],
        ),
    ]

    expected_categories = {"PERSON", "ID_NUMBER", "PHONE", "EMAIL", "BANK_ACCOUNT", "ADDRESS"}
    for filename, secrets, allowlisted in sample_secrets:
        pages = parse_file(SAMPLES_DIR / filename)
        pii_result = run_pii_shield(pages)
        assert set(pii_result.entity_counts.keys()) == expected_categories
        for secret in secrets:
            assert secret not in pii_result.masked_text, f"Leaked {secret} in {filename}"
        for token in allowlisted:
            assert token in pii_result.masked_text, f"Lost allowlisted {token} in {filename}"
        assert "[PAGE 1]" in pii_result.masked_text
        assert "[PAGE 2]" in pii_result.masked_text
        assert "[PAGE 3]" in pii_result.masked_text


def test_formalizer_self_correction_retry_and_guards() -> None:
    bad_json = '{"contract_title": "Test", "exit_rules": [{"ref": {"clause_id": "Clause 4.1", "page_number": 2, "quote": "bad"}, "rule_type": "invalid_enum"}]}'
    valid_json = _sample_3_ir().model_dump_json()

    fake_sdk = _FakeGenAIClient(
        [
            _make_response(bad_json, prompt_tokens=110, candidate_tokens=35),
            _make_response(valid_json, prompt_tokens=160, candidate_tokens=65),
        ]
    )
    llm_client = GeminiLLMClient(client=fake_sdk)

    pages = parse_file(SAMPLES_DIR / "sample_3_clean_fair_contract.pdf")
    pii_result = run_pii_shield(pages)

    ir, metrics = formalize_contract(pii_result=pii_result, llm_client=llm_client)
    assert isinstance(ir, TenancyContractIR)
    assert len(fake_sdk.models.calls) == 2
    assert "VALIDATION ERROR ON PREVIOUS ATTEMPT" in fake_sdk.models.calls[1]["contents"]
    assert metrics["input_tokens"] == 270
    assert metrics["output_tokens"] == 100
    assert metrics["latency_ms"] >= 0.0

    # Zero PII Leakage guard: raw strings must be rejected
    with pytest.raises(TypeError, match="Zero PII Leakage"):
        formalize_contract(pii_result="raw contract string", llm_client=llm_client)  # type: ignore[arg-type]

    # Missing API key raises clean LLMClientError
    with pytest.raises(LLMClientError):
        GeminiLLMClient(api_key="", client=None)

    # Exhausting retries raises LLMClientError
    always_bad = GeminiLLMClient(
        client=_FakeGenAIClient(
            [
                _make_response("{broken", 10, 5),
                _make_response("{broken", 10, 5),
                _make_response("{broken", 10, 5),
            ]
        )
    )
    with pytest.raises(LLMClientError):
        formalize_contract(pii_result=pii_result, llm_client=always_bad)


def test_formalizer_rejects_missing_monthly_rent_and_recovers_on_retry() -> None:
    """Regression for the live 'HKD 0.00' bug: schema-valid IR with null/0 rent must be retried."""
    pages = parse_file(SAMPLES_DIR / "sample_1_conflict_break_deposit.pdf")
    pii_result = run_pii_shield(pages)
    assert "HKD 18,000" in pii_result.masked_text

    good_ir = _sample_1_ir()
    rent_none_ir = good_ir.model_copy(
        update={"terms": [good_ir.terms[0].model_copy(update={"monthly_rent": None})]}
    )
    rent_zero_ir = good_ir.model_copy(
        update={"terms": [good_ir.terms[0].model_copy(update={"monthly_rent": 0.0})]}
    )

    # The un-guarded failure mode: conflicts survive but every financial value collapses to 0.
    broken_report = run_z3_verification(rent_none_ir)
    assert len(broken_report.conflicts) == 3
    assert broken_report.worst_case_traps == []

    fake_sdk = _FakeGenAIClient(
        [
            _make_response(rent_none_ir.model_dump_json(), prompt_tokens=100, candidate_tokens=40),
            _make_response(rent_zero_ir.model_dump_json(), prompt_tokens=100, candidate_tokens=40),
            _make_response(good_ir.model_dump_json(), prompt_tokens=100, candidate_tokens=60),
        ]
    )
    llm_client = GeminiLLMClient(client=fake_sdk)
    ir, metrics = formalize_contract(pii_result=pii_result, llm_client=llm_client)

    assert len(fake_sdk.models.calls) == 3
    for retry_call in fake_sdk.models.calls[1:]:
        assert "schema-valid but INCOMPLETE" in retry_call["contents"]
        assert "monthly_rent" in retry_call["contents"]
    assert metrics["input_tokens"] == 300
    assert ir.terms[0].monthly_rent == 18000.0

    report = run_z3_verification(ir)
    assert report.status == "CRITICAL_CONFLICT"
    assert len(report.conflicts) == 3
    assert len(report.worst_case_traps) == 1
    assert report.worst_case_traps[0].calculated_loss == 54000.0

    sim = simulate_what_if(ir, exit_month=6, notice_days=30, late_days=0)
    assert sim.initial_deposit == 36000.0
    assert sim.early_exit_penalty == 18000.0
    assert sim.forfeited_deposit == 36000.0

    # Missing deposit (months AND amount) on a contract that states one is also rejected.
    with pytest.raises(IRCompletenessError, match="security_deposit"):
        check_ir_completeness(
            pii_result.masked_text,
            good_ir.model_copy(
                update={
                    "terms": [good_ir.terms[0].model_copy(update={"security_deposit_months": None})]
                }
            ),
        )

    # If the model never recovers, fail loudly instead of silently showing HKD 0.00.
    never_recovers = GeminiLLMClient(
        client=_FakeGenAIClient(
            [_make_response(rent_zero_ir.model_dump_json(), 10, 5) for _ in range(3)]
        )
    )
    with pytest.raises(LLMClientError, match="monthly_rent"):
        formalize_contract(pii_result=pii_result, llm_client=never_recovers)


def test_z3_base_terms_ignore_zero_placeholders_and_derive_deposit_from_amount() -> None:
    """A 0-rent placeholder entry must not shadow the real rent; amount-only deposits are derived."""
    good_ir = _sample_1_ir()
    base = good_ir.terms[0]
    split_ir = good_ir.model_copy(
        update={
            "terms": [
                base.model_copy(update={"monthly_rent": 0.0, "security_deposit_months": 0.0}),
                base.model_copy(
                    update={"security_deposit_months": None, "security_deposit_amount": 36000.0}
                ),
            ]
        }
    )
    report = run_z3_verification(split_ir)
    assert len(report.worst_case_traps) == 1
    assert report.worst_case_traps[0].calculated_loss == 54000.0
    sim = simulate_what_if(split_ir, exit_month=6, notice_days=30, late_days=0)
    assert sim.initial_deposit == 36000.0
    assert sim.forfeited_deposit == 36000.0


def test_end_to_end_pipeline_and_redline_email_with_mocked_llm() -> None:
    # Sample 1 -> CRITICAL_CONFLICT
    client_1 = GeminiLLMClient(
        client=_FakeGenAIClient(
            [_make_response(_sample_1_ir().model_dump_json(), prompt_tokens=420, candidate_tokens=180)]
        )
    )
    res_1 = analyze_contract_file(
        SAMPLES_DIR / "sample_1_conflict_break_deposit.pdf",
        llm_client=client_1,
    )
    report_1 = res_1["report"]
    assert report_1.status == "CRITICAL_CONFLICT"
    conflict_types_1 = {c.conflict_type for c in report_1.conflicts}
    assert {
        "LOCK_IN_VS_BREAK_CLAUSE",
        "DEPOSIT_REFUND_VS_FORFEITURE",
        "NOTICE_PERIOD_CONFLICT",
    }.issubset(conflict_types_1)
    assert report_1.llm_input_tokens == 420
    assert report_1.llm_output_tokens == 180
    assert res_1["summary"]["risk_level"] == "RED"

    # Verify masked vs locally rehydrated redline email
    masked_email = res_1["negotiation_email"]
    assert "[PERSON_1]" in masked_email
    assert "[ADDRESS_1]" in masked_email
    assert "David Wing-Kit Chan" not in masked_email
    assert "Emily Siu-Ling Wong" not in masked_email
    assert "Clause 4.2" in masked_email

    rehydrated_email = draft_redline_email(
        ir=res_1["ir"],
        report=report_1,
        pii_result=res_1["pii_result"],
        llm_client=None,
        rehydrate=True,
    )
    assert "David Wing-Kit Chan" in rehydrated_email
    assert "Emily Siu-Ling Wong" in rehydrated_email
    assert "Flat 12B, 12/F, Harbour View Tower, 88 Connaught Rd W, HK" in rehydrated_email
    assert "[PERSON_1]" not in rehydrated_email

    # Sample 2 -> FINANCIAL_TRAP_WARNING
    client_2 = GeminiLLMClient(
        client=_FakeGenAIClient(
            [_make_response(_sample_2_ir().model_dump_json(), prompt_tokens=390, candidate_tokens=160)]
        )
    )
    res_2 = analyze_contract_file(
        SAMPLES_DIR / "sample_2_traps_renewal_latefee.pdf",
        llm_client=client_2,
    )
    report_2 = res_2["report"]
    assert report_2.status == "FINANCIAL_TRAP_WARNING"
    assert len(report_2.conflicts) == 0
    assert len(report_2.worst_case_traps) >= 2
    assert len(report_2.ambiguous_clauses) == 1
    assert report_2.ambiguous_clauses[0].clause_id == "Clause 10.4"
    assert res_2["summary"]["risk_level"] == "YELLOW"

    # Sample 3 -> VERIFIED_CLEAN
    client_3 = GeminiLLMClient(
        client=_FakeGenAIClient(
            [_make_response(_sample_3_ir().model_dump_json(), prompt_tokens=350, candidate_tokens=140)]
        )
    )
    res_3 = analyze_contract_file(
        SAMPLES_DIR / "sample_3_clean_fair_contract.pdf",
        llm_client=client_3,
    )
    report_3 = res_3["report"]
    assert report_3.status == "VERIFIED_CLEAN"
    assert len(report_3.conflicts) == 0
    assert len(report_3.worst_case_traps) == 0
    assert len(report_3.ambiguous_clauses) == 0
    assert res_3["summary"]["risk_level"] == "GREEN"

    # What-If helper works cleanly with 0 LLM tokens
    sim = simulate_what_if(res_3["ir"], exit_month=6, notice_days=30, late_days=10)
    assert sim.can_terminate_legally is True
    assert sim.early_exit_penalty == 16000.0
    assert sim.late_fee == 750.0

    # Graceful fallback if LLM email polishing raises an error
    failing_llm = GeminiLLMClient(client=_FakeGenAIClient([RuntimeError("API down")]))
    fallback_email = draft_redline_email(
        ir=res_1["ir"],
        report=report_1,
        pii_result=res_1["pii_result"],
        llm_client=failing_llm,
        rehydrate=False,
    )
    assert "Subject: Proposed Clarifications" in fallback_email
    assert "[PERSON_1]" in fallback_email


def test_llm_client_transient_503_backoff_retry_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two consecutive 503 UNAVAILABLE errors recover transparently via exponential backoff."""
    sleep_calls: List[float] = []
    monkeypatch.setattr("src.llm_client.time.sleep", lambda sec: sleep_calls.append(sec))
    monkeypatch.setattr("src.llm_client.random.uniform", lambda _a, _b: 0.1)

    fake_sdk = _FakeGenAIClient(
        [
            RuntimeError("503 UNAVAILABLE: high demand"),
            RuntimeError("503 UNAVAILABLE: temporary overload"),
            _make_response(_sample_3_ir().model_dump_json(), prompt_tokens=120, candidate_tokens=60),
        ]
    )
    llm_client = GeminiLLMClient(
        model_name="gemini-3.5-flash-lite",
        max_transient_retries=3,
        retry_base_delay_sec=1.5,
        client=fake_sdk,
    )

    ir, in_tok, out_tok, _ = llm_client.extract_structured_ir("sys", "usr")
    assert isinstance(ir, TenancyContractIR)
    assert in_tok == 120
    assert out_tok == 60
    assert len(fake_sdk.models.calls) == 3
    assert [c["model"] for c in fake_sdk.models.calls] == [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
    ]
    assert llm_client.last_used_model == "gemini-3.5-flash-lite"
    assert sleep_calls == [1.6, 3.1]


def test_llm_client_persistent_503_falls_back_to_secondary_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exhausting transient retries on primary automatically falls back to fallback_model_name."""
    sleep_calls: List[float] = []
    monkeypatch.setattr("src.llm_client.time.sleep", lambda sec: sleep_calls.append(sec))
    monkeypatch.setattr("src.llm_client.random.uniform", lambda _a, _b: 0.0)
    monkeypatch.delenv("FALLBACK_MODEL_NAME", raising=False)

    assert resolve_default_fallback_model("gemini-3.5-flash-lite") == "gemini-4-hydrogen"
    assert resolve_default_fallback_model("gemini-4-hydrogen") == "gemini-3.5-flash-lite"

    fake_sdk = _FakeGenAIClient(
        [
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("503 UNAVAILABLE"),
            _make_response(_sample_3_ir().model_dump_json(), prompt_tokens=200, candidate_tokens=80),
        ]
    )
    llm_client = GeminiLLMClient(
        model_name="gemini-3.5-flash-lite",
        max_transient_retries=2,
        retry_base_delay_sec=1.5,
        client=fake_sdk,
    )

    ir, in_tok, out_tok, _ = llm_client.extract_structured_ir("sys", "usr")
    assert isinstance(ir, TenancyContractIR)
    assert in_tok == 200
    assert out_tok == 80
    assert [c["model"] for c in fake_sdk.models.calls] == [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-4-hydrogen",
    ]
    assert llm_client.last_used_model == "gemini-4-hydrogen"
    assert len(sleep_calls) == 2

    # Also verify generate_text() falls back cleanly on persistent 429 RESOURCE_EXHAUSTED
    fake_text_sdk = _FakeGenAIClient(
        [
            RuntimeError("429 RESOURCE_EXHAUSTED"),
            RuntimeError("429 RESOURCE_EXHAUSTED"),
            _make_response("Polished email text", prompt_tokens=50, candidate_tokens=25),
        ]
    )
    text_client = GeminiLLMClient(
        model_name="gemini-4-hydrogen",
        max_transient_retries=1,
        retry_base_delay_sec=1.5,
        client=fake_text_sdk,
    )
    text_out, _, _, _ = text_client.generate_text("sys", "usr")
    assert text_out == "Polished email text"
    assert [c["model"] for c in fake_text_sdk.models.calls] == [
        "gemini-4-hydrogen",
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
    ]
    assert text_client.last_used_model == "gemini-3.5-flash-lite"


def test_llm_client_400_invalid_argument_fails_fast_without_retry_or_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Permanent 400 INVALID_ARGUMENT fails immediately with 0 retries and 0 fallback calls."""
    sleep_calls: List[float] = []
    monkeypatch.setattr("src.llm_client.time.sleep", lambda sec: sleep_calls.append(sec))

    fake_sdk = _FakeGenAIClient(
        [
            RuntimeError("400 INVALID_ARGUMENT: malformed schema or request"),
            _make_response(_sample_3_ir().model_dump_json()),
        ]
    )
    llm_client = GeminiLLMClient(
        model_name="gemini-3.5-flash-lite",
        fallback_model_name="gemini-4-hydrogen",
        max_transient_retries=3,
        client=fake_sdk,
    )

    with pytest.raises(LLMClientError, match="400 INVALID_ARGUMENT"):
        llm_client.extract_structured_ir("sys", "usr")

    assert len(fake_sdk.models.calls) == 1
    assert sleep_calls == []

    fake_text_sdk = _FakeGenAIClient(
        [
            RuntimeError("400 INVALID_ARGUMENT: bad prompt"),
            _make_response("Should not reach"),
        ]
    )
    text_client = GeminiLLMClient(
        model_name="gemini-3.5-flash-lite",
        fallback_model_name="gemini-4-hydrogen",
        max_transient_retries=3,
        client=fake_text_sdk,
    )
    with pytest.raises(LLMClientError, match="400 INVALID_ARGUMENT"):
        text_client.generate_text("sys", "usr")

    assert len(fake_text_sdk.models.calls) == 1
    assert sleep_calls == []


def test_llm_client_read_timeout_fails_over_immediately_without_sleep(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A ReadTimeout-style exception on the primary model must immediately fail over to fallback."""

    class ReadTimeout(Exception):
        pass

    sleep_calls: List[float] = []
    monkeypatch.setattr("src.llm_client.time.sleep", lambda sec: sleep_calls.append(sec))
    monkeypatch.delenv("FALLBACK_MODEL_NAME", raising=False)

    fake_sdk = _FakeGenAIClient(
        [
            ReadTimeout("timed out waiting for upstream response"),
            _make_response(_sample_3_ir().model_dump_json(), prompt_tokens=150, candidate_tokens=70),
        ]
    )
    llm_client = GeminiLLMClient(
        model_name="gemini-4-hydrogen",
        max_transient_retries=2,
        client=fake_sdk,
    )
    assert llm_client.http_timeout_ms == 16000

    ir, in_tok, out_tok, _ = llm_client.extract_structured_ir("sys", "usr")
    assert isinstance(ir, TenancyContractIR)
    assert in_tok == 150
    assert out_tok == 70
    assert [c["model"] for c in fake_sdk.models.calls] == [
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
    ]
    assert llm_client.last_used_model == "gemini-3.5-flash-lite"
    assert sleep_calls == []


def test_llm_client_multi_model_chain_recovers_on_third_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When primary (503) and fallback1 (504) fail transiently, chain recovers on extra_fallback."""
    sleep_calls: List[float] = []
    monkeypatch.setattr("src.llm_client.time.sleep", lambda sec: sleep_calls.append(sec))
    monkeypatch.setattr("src.llm_client.random.uniform", lambda _a, _b: 0.0)

    fake_sdk = _FakeGenAIClient(
        [
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("504 DEADLINE_EXCEEDED"),
            _make_response(_sample_3_ir().model_dump_json(), prompt_tokens=180, candidate_tokens=75),
        ]
    )
    llm_client = GeminiLLMClient(
        model_name="gemini-3.5-flash-lite",
        fallback_model_name="gemini-3.8-flash",
        extra_fallback_models=["gemini-3.8-flash", "gemini-3.1-flash-lite", "gemini-4-hydrogen"],
        max_transient_retries=1,
        retry_base_delay_sec=1.0,
        client=fake_sdk,
    )

    ir, in_tok, out_tok, _ = llm_client.extract_structured_ir("sys", "usr")
    assert isinstance(ir, TenancyContractIR)
    assert in_tok == 180
    assert out_tok == 75
    assert [c["model"] for c in fake_sdk.models.calls] == [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-3.1-flash-lite",
    ]
    assert llm_client.last_used_model == "gemini-3.1-flash-lite"
    assert sleep_calls == [1.0]


def test_llm_client_fast_flash_lite_prioritized_ahead_of_slow_hydrogen_when_chain_supplied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When fallback is gemini-4-hydrogen and chain has gemini-3.1-flash-lite, fast lite runs first."""
    monkeypatch.setattr("src.llm_client.time.sleep", lambda _sec: None)

    fake_sdk = _FakeGenAIClient(
        [
            RuntimeError("503 UNAVAILABLE"),
            _make_response(_sample_3_ir().model_dump_json(), prompt_tokens=140, candidate_tokens=60),
        ]
    )
    llm_client = GeminiLLMClient(
        model_name="gemini-3.5-flash-lite",
        fallback_model_name="gemini-4-hydrogen",
        extra_fallback_models=[
            "gemini-3.1-flash-lite",
            "gemini-3.5-flash-lite",
            "gemini-3.8-flash",
            "gemini-4-hydrogen",
        ],
        max_transient_retries=0,
        client=fake_sdk,
    )
    assert llm_client.model_chain == [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
    ]

    ir, _, _, _ = llm_client.extract_structured_ir("sys", "usr")
    assert isinstance(ir, TenancyContractIR)
    assert llm_client.last_used_model == "gemini-3.1-flash-lite"


def test_blank_template_with_flat_fees_passes_completeness_and_returns_incomplete_template() -> None:
    """Blank $___ template listing $25 NSF / $100 late fee must not crash check_ir_completeness."""
    blank_text = (
        "[PAGE 1]\n"
        "RESIDENTIAL TENANCY AGREEMENT (TEMPLATE)\n"
        "Monthly rent shall be $_______________ per month.\n"
        "Security deposit of $_______________ payable upon signing.\n"
        "A returned check (NSF) fee of $25 will apply. Late fee of $10 per day capped at $100.00 maximum.\n"
        "Early termination (* delete whichever is not applicable):\n"
        "(a) Tenant may break lease with 1 month notice after _____ [specify month].\n"
    )
    pages = parse_text_content(blank_text)
    pii_result = run_pii_shield(pages)

    blank_ir = TenancyContractIR(
        contract_title="Blank Residential Lease Template",
        terms=[
            TermClause(
                ref=ClauseRef(clause_id="Term", page_number=1, quote="Monthly rent shall be $_______________ per month."),
                monthly_rent=None,
                currency="USD",
            )
        ],
        exit_rules=[
            ExitRuleClause(
                ref=ClauseRef(
                    clause_id="Break",
                    page_number=1,
                    quote="Tenant may break lease with 1 month notice after _____ [specify month].",
                ),
                rule_type="break_clause",
                allow_termination=True,
                required_notice_days=30,
            ),
            ExitRuleClause(
                ref=ClauseRef(
                    clause_id="LockIn",
                    page_number=1,
                    quote="No termination before Month 12 (* delete whichever is not applicable).",
                ),
                rule_type="lock_in",
                applies_before_month=12,
                allow_termination=False,
            ),
        ],
    )

    # Must NOT raise IRCompletenessError
    check_ir_completeness(pii_result.masked_text, blank_ir)

    fake_sdk = _FakeGenAIClient([_make_response(blank_ir.model_dump_json(), 120, 60)])
    llm_client = GeminiLLMClient(client=fake_sdk)
    ir, _ = formalize_contract(pii_result=pii_result, llm_client=llm_client)
    assert ir.is_unfilled_template is True
    assert "blank_currency_slot" in ir.template_indicators
    assert "mutually_exclusive_option" in ir.template_indicators

    report = run_z3_verification(ir)
    assert report.status == "INCOMPLETE_TEMPLATE"
    assert report.conflicts == []


def test_filled_lease_missing_rent_c02_regression_still_raises_completeness_error() -> None:
    """Filled lease with explicit concrete rent text (C02 regression) must still reject null rent."""
    filled_text = (
        "[PAGE 1]\n"
        "Monthly Rent: HKD 15,000 payable on the 1st of each month.\n"
        "Security Deposit: 2 months rent (HKD 30,000).\n"
    )
    empty_ir = TenancyContractIR(contract_title="Filled Lease Missing Rent", terms=[])
    with pytest.raises(IRCompletenessError, match="monthly_rent"):
        check_ir_completeness(filled_text, empty_ir)


def test_llm_client_disable_failover_never_switches_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When disable_failover=True, persistent 503 never falls back to another model."""
    monkeypatch.setattr("src.llm_client.time.sleep", lambda _sec: None)
    monkeypatch.setenv("FALLBACK_MODEL_NAME", "gemini-4-hydrogen")

    fake_sdk = _FakeGenAIClient(
        [
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("503 UNAVAILABLE"),
            _make_response(_sample_3_ir().model_dump_json(), prompt_tokens=100, candidate_tokens=50),
        ]
    )
    llm_client = GeminiLLMClient(
        model_name="gemini-3.5-flash-lite",
        extra_fallback_models=["gemini-3.1-flash-lite", "gemini-4-hydrogen"],
        disable_failover=True,
        max_transient_retries=1,
        client=fake_sdk,
    )
    assert llm_client.model_chain == ["gemini-3.5-flash-lite"]
    assert llm_client.fallback_model_name is None

    with pytest.raises(LLMClientError):
        llm_client.extract_structured_ir("sys", "usr")
    assert [c["model"] for c in fake_sdk.models.calls] == [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
    ]
