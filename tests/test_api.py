"""Unit and integration tests for FastAPI backend (api.py) using TestClient."""

from __future__ import annotations

import z3
from fastapi.testclient import TestClient

import api
from src.llm_client import LLMClientError
from src.schemas import (
    ClauseRef,
    ExitRuleClause,
    TenancyContractIR,
    TermClause,
)


def _sample_1_ir() -> TenancyContractIR:
    return TenancyContractIR(
        contract_title="RESIDENTIAL TENANCY AGREEMENT (SAMPLE 1 - CONFLICTING CLAUSES)",
        terms=[
            TermClause(
                ref=ClauseRef(
                    clause_id="Clause 1.1",
                    page_number=1,
                    quote="fixed term of 12 months... monthly rent shall be HKD 18,000... security deposit equal to 2 months rent (HKD 36,000)",
                ),
                lease_duration_months=12,
                monthly_rent=18000.0,
                currency="HKD",
                security_deposit_months=2.0,
                security_deposit_amount=36000.0,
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
                    quote="terminate this tenancy early starting from Month 6 onwards by serving 30 days prior written notice... penalty equal to 1 month rent (HKD 18,000)... refund 100% of the security deposit",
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
                    quote="terminates the tenancy before Month 12... forfeit 100% of the security deposit (HKD 36,000) AND must provide at least 60 days prior written notice",
                ),
                rule_type="deposit_forfeiture",
                applies_before_month=12,
                required_notice_days=60,
                forfeit_deposit_ratio=1.0,
            ),
        ],
    )


class _StubLLMClient:
    """Deterministic fake Gemini client verifying zero PII leakage."""

    def __init__(self, ir: TenancyContractIR, forbidden_pii: list[str] | None = None) -> None:
        self._ir = ir
        self._forbidden_pii = forbidden_pii or []
        self.model_name = "gemini-test-primary"
        self.last_used_model = "gemini-test-primary"
        self.calls = 0

    def extract_structured_ir(
        self,
        system_prompt: str,
        user_prompt: str,
        max_retries: int = 2,
        semantic_validator=None,
    ):
        self.calls += 1
        for secret in self._forbidden_pii:
            assert secret not in user_prompt, f"PII leaked into LLM prompt: {secret}"
        if semantic_validator is not None:
            semantic_validator(self._ir)
        return self._ir, 812, 341, 142.5

    def generate_text(self, system_prompt: str, user_prompt: str, temperature=None):
        self.calls += 1
        return (
            "Subject: Polite Redline Request ([ADDRESS_1])\n\n"
            "Dear [PERSON_1],\n\nPlease align Clause 4.1, Clause 4.2, and Addendum A.\n\n"
            "Best regards,\n[PERSON_2]",
            210,
            95,
            88.4,
        )


def test_health_endpoint_returns_live_z3_and_never_leaks_key(monkeypatch):
    sentinel_key = "AIzaSySUPER_SECRET_SENTINEL_KEY_999"
    monkeypatch.setenv("GEMINI_API_KEY", sentinel_key)
    monkeypatch.setenv("MODEL_NAME", "gemini-4-hydrogen")
    monkeypatch.setenv("FALLBACK_MODEL_NAME", "gemini-3.5-flash-lite")

    client = TestClient(api.app)
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["z3_version"] == z3.get_version_string()
    assert data["primary_model"] == "gemini-4-hydrogen"
    assert data["fallback_model"] == "gemini-3.5-flash-lite"
    assert data["api_key_configured"] is True
    assert sentinel_key not in res.text


def test_samples_endpoint_lists_three_builtin_samples():
    client = TestClient(api.app)
    res = client.get("/api/samples")
    assert res.status_code == 200
    samples = res.json()["samples"]
    assert len(samples) == 3
    ids = [s["id"] for s in samples]
    assert "sample_1_conflict_break_deposit" in ids
    assert "sample_2_traps_renewal_latefee" in ids
    assert "sample_3_clean_fair_contract" in ids
    for item in samples:
        assert item["label"]
        assert item["filename"].endswith(".pdf")
        assert item["short_description"]


def test_verify_valid_sample_returns_real_pipeline_payload_and_zero_pii_leak(monkeypatch):
    stub = _StubLLMClient(
        ir=_sample_1_ir(),
        forbidden_pii=[
            "David Wing-Kit Chan",
            "Emily Siu-Ling Wong",
            "A123456(7)",
            "C654321(A)",
            "david.chan@hkproperty.example.com",
            "004-812-345678-001",
        ],
    )
    monkeypatch.setattr(api, "_build_llm_client", lambda **kwargs: stub)

    client = TestClient(api.app)
    res = client.post("/api/verify", data={"sample_id": "sample_1_conflict_break_deposit"})
    assert res.status_code == 200
    payload = res.json()

    # Document pages: masked vs original
    doc = payload["document"]
    assert doc["filename"] == "sample_1_conflict_break_deposit.pdf"
    assert len(doc["masked_pages"]) == 3
    assert len(doc["original_pages"]) == 3
    assert "David Wing-Kit Chan" not in doc["masked_pages"][0]["text"]
    assert "[PERSON_1]" in doc["masked_pages"][0]["text"]
    assert "David Wing-Kit Chan" in doc["original_pages"][0]["text"]
    assert len(doc["pii_map"]) >= 8
    assert sum(doc["pii_summary"].values()) == len(doc["pii_map"])

    # Verification results
    ver = payload["verification"]
    assert ver["status"] == "CRITICAL_CONFLICT"
    assert len(ver["conflicts"]) == 3
    assert ver["worst_case_exposure"] == 54000.0
    assert ver["z3_solve_time_ms"] >= 0
    assert "UNSAT" in ver["smt_audit_log"]

    # Initial deterministic What-If + 12-month curve
    wi = payload["what_if_initial"]
    assert wi["llm_tokens_used"] == 0
    assert wi["scenario"]["total_financial_loss"] == 54000.0
    assert wi["scenario"]["net_deposit_refund"] == 0.0
    assert len(wi["curve"]) == 12
    assert wi["curve"][5]["month"] == 6
    assert wi["curve"][5]["total_financial_loss"] == 54000.0

    # Masked redline draft
    draft = payload["redline_draft"]
    assert "David Wing-Kit Chan" not in draft["body"]
    assert "[PERSON_1]" in draft["body"]

    # Telemetry
    tel = payload["telemetry"]
    assert tel["model_used"] == "gemini-test-primary"
    assert tel["tokens_in"] == 812
    assert tel["tokens_out"] == 341
    assert tel["z3_version"] == z3.get_version_string()
    assert stub.calls == 1


def test_verify_valid_txt_upload_and_invalid_uploads_return_400(monkeypatch):
    stub = _StubLLMClient(ir=_sample_1_ir())
    monkeypatch.setattr(api, "_build_llm_client", lambda **kwargs: stub)
    client = TestClient(api.app)

    # Valid .txt upload
    sample_txt = (
        "--- PAGE 1 ---\n"
        "Landlord: Mr. David Wing-Kit Chan\n"
        "Email: david.chan@hkproperty.example.com\n"
        "Monthly rent is HKD 18,000 with 2 months security deposit (HKD 36,000).\n"
    )
    ok_res = client.post(
        "/api/verify",
        files={"file": ("custom_lease.txt", sample_txt.encode("utf-8"), "text/plain")},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["document"]["filename"] == "custom_lease.txt"

    # Missing both sample_id and file -> 400
    assert client.post("/api/verify").status_code == 400

    # Unknown sample_id -> 400
    assert client.post("/api/verify", data={"sample_id": "nonexistent_sample"}).status_code == 400

    # Unsupported file type (.docx) -> 400
    bad_ext = client.post(
        "/api/verify",
        files={"file": ("lease.docx", b"fake docx bytes", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400
    assert "Unsupported file type" in bad_ext.json()["detail"]

    # Empty .txt -> 400
    empty_res = client.post(
        "/api/verify",
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_res.status_code == 400

    # Corrupt .pdf -> 400
    bad_pdf = client.post(
        "/api/verify",
        files={"file": ("broken.pdf", b"not-a-valid-pdf-stream", "application/pdf")},
    )
    assert bad_pdf.status_code == 400


def test_simulate_uses_zero_llm_calls_and_returns_12_month_curve(monkeypatch):
    def _forbid_llm(**kwargs):
        raise AssertionError("LLM must NEVER be invoked by POST /api/simulate")

    monkeypatch.setattr(api, "_build_llm_client", _forbid_llm)

    client = TestClient(api.app)
    ir_dict = _sample_1_ir().model_dump()

    # Month 6, 30d notice, 0d late -> HKD 54,000 loss
    res6 = client.post(
        "/api/simulate",
        json={"ir": ir_dict, "exit_month": 6, "notice_days": 30, "late_days": 0},
    )
    assert res6.status_code == 200
    data6 = res6.json()
    assert data6["llm_tokens_used"] == 0
    assert data6["scenario"]["total_financial_loss"] == 54000.0
    assert data6["scenario"]["net_deposit_refund"] == 0.0
    assert data6["scenario"]["has_conflicting_rules"] is True
    assert len(data6["curve"]) == 12

    # Month 12, 60d notice, 0d late -> HKD 0 loss, full deposit refund
    res12 = client.post(
        "/api/simulate",
        json={"ir": ir_dict, "exit_month": 12, "notice_days": 60, "late_days": 0},
    )
    assert res12.status_code == 200
    data12 = res12.json()
    assert data12["llm_tokens_used"] == 0
    assert data12["scenario"]["total_financial_loss"] == 0.0
    assert data12["scenario"]["net_deposit_refund"] == 36000.0
    assert data12["scenario"]["can_terminate_legally"] is True


def test_redline_polish_blocks_raw_pii_and_polishes_masked_draft(monkeypatch):
    stub = _StubLLMClient(ir=_sample_1_ir())
    monkeypatch.setattr(api, "_build_llm_client", lambda **kwargs: stub)
    client = TestClient(api.app)

    # Blocked when raw PII email appears
    blocked1 = client.post(
        "/api/redline/polish",
        json={
            "subject": "Clarification",
            "body": "Dear Landlord, reply to david.chan@hkproperty.example.com please.",
        },
    )
    assert blocked1.status_code == 400
    assert stub.calls == 0

    # Blocked when known local original value appears
    blocked2 = client.post(
        "/api/redline/polish",
        json={
            "subject": "Clarification",
            "body": "Dear David Wing-Kit Chan, please revise Clause 4.1.",
            "pii_values_to_block": ["David Wing-Kit Chan"],
        },
    )
    assert blocked2.status_code == 400
    assert stub.calls == 0

    # Allowed when strictly masked
    ok = client.post(
        "/api/redline/polish",
        json={
            "subject": "Clarifications for [ADDRESS_1]",
            "body": "Dear [PERSON_1], please harmonize Clause 4.1 and Clause 4.2.",
            "pii_values_to_block": ["David Wing-Kit Chan"],
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert "[PERSON_1]" in body["body"]
    assert stub.calls == 1


def test_error_responses_never_leak_gemini_api_key(monkeypatch):
    sentinel_key = "AIzaSyLEAK_TEST_KEY_123456789"
    monkeypatch.setenv("GEMINI_API_KEY", sentinel_key)

    def _boom(**kwargs):
        raise LLMClientError(f"Upstream call failed with key={sentinel_key}")

    monkeypatch.setattr(api, "_build_llm_client", _boom)
    client = TestClient(api.app)
    res = client.post("/api/verify", data={"sample_id": "sample_1_conflict_break_deposit"})
    assert res.status_code == 502
    assert sentinel_key not in res.text
    assert "[REDACTED]" in res.json()["detail"]


def test_builtin_samples_use_bundled_ir_without_api_key_and_bypass_calls_live(monkeypatch):
    # Even with zero GEMINI_API_KEY configured, all 3 built-in samples run live PII + Z3 via bundled IR
    monkeypatch.setenv("GEMINI_API_KEY", "")
    client = TestClient(api.app)

    expected = [
        ("sample_1_conflict_break_deposit", "CRITICAL_CONFLICT", 3, 54000.0),
        ("sample_2_traps_renewal_latefee", "FINANCIAL_TRAP_WARNING", 0, 28800.0),
        ("sample_3_clean_fair_contract", "VERIFIED_CLEAN", 0, 0.0),
    ]
    for sample_id, status, conflict_cnt, exposure in expected:
        res = client.post("/api/verify", data={"sample_id": sample_id})
        assert res.status_code == 200, f"{sample_id} failed: {res.text}"
        body = res.json()
        assert body["telemetry"]["ir_source"] == "bundled_sample_ir"
        assert body["telemetry"]["llm_latency_ms"] == 0.0
        assert body["verification"]["status"] == status
        assert len(body["verification"]["conflicts"]) == conflict_cnt
        assert body["verification"]["worst_case_exposure"] == exposure
        assert body["verification"]["z3_solve_time_ms"] >= 0

    # Explicit bypass_cache=true ("Re-run Z3 Audit") bypasses bundled IR and calls live LLM
    stub = _StubLLMClient(ir=_sample_1_ir())
    monkeypatch.setattr(api, "_build_llm_client", lambda **kwargs: stub)
    rerun = client.post(
        "/api/verify",
        data={"sample_id": "sample_1_conflict_break_deposit", "bypass_cache": "true"},
    )
    assert rerun.status_code == 200
    assert rerun.json()["telemetry"]["ir_source"] == "live_gemini"
    assert stub.calls == 1


def test_verify_returns_incomplete_template_and_core_audit_logs(monkeypatch):
    # Blank template upload -> INCOMPLETE_TEMPLATE with [TMPL] audit entry
    blank_ir = TenancyContractIR(
        contract_title="Blank Template Agreement",
        terms=[],
    )
    stub_blank = _StubLLMClient(ir=blank_ir)
    monkeypatch.setattr(api, "_build_llm_client", lambda **kwargs: stub_blank)
    client = TestClient(api.app)

    blank_txt = (
        "--- PAGE 1 ---\n"
        "Monthly rent shall be HK$________ per month.\n"
        "Returned check fee $25. (* delete whichever is not applicable)\n"
    )
    res_blank = client.post(
        "/api/verify",
        files={"file": ("blank_form.txt", blank_txt.encode("utf-8"), "text/plain")},
    )
    assert res_blank.status_code == 200
    ver_blank = res_blank.json()["verification"]
    assert ver_blank["status"] == "INCOMPLETE_TEMPLATE"
    assert ver_blank["conflicts"] == []
    assert "blank_currency_slot" in ver_blank["template_indicators"]
    assert "[TMPL]" in ver_blank["smt_audit_log"]

    # Sample 1 -> surfaces minimal_unsat_core_labels and [CORE] audit entry
    stub_s1 = _StubLLMClient(ir=_sample_1_ir())
    monkeypatch.setattr(api, "_build_llm_client", lambda **kwargs: stub_s1)
    res_s1 = client.post(
        "/api/verify",
        data={"sample_id": "sample_1_conflict_break_deposit", "bypass_cache": "true"},
    )
    assert res_s1.status_code == 200
    ver_s1 = res_s1.json()["verification"]
    assert ver_s1["status"] == "CRITICAL_CONFLICT"
    assert len(ver_s1["minimal_unsat_core_labels"]) >= 2
    assert "[CORE]" in ver_s1["smt_audit_log"]
