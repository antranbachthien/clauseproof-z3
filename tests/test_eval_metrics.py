"""Unit tests for eval/metrics.py and structural/PII validation of eval/benchmark_dataset.py."""

from __future__ import annotations

from eval.benchmark_dataset import BENCHMARK_CONTRACTS
from eval.metrics import (
    aggregate_benchmark_metrics,
    compute_clean_fpr,
    compute_conflict_prf1,
    compute_status_accuracy,
    compute_what_if_metrics,
    compute_worst_case_exact_match,
    count_leaked_pii,
    format_benchmark_markdown,
    is_numeric_match,
)
from src.pdf_parser import parse_text_content
from src.tools import run_pii_shield


def test_numeric_match_tolerance() -> None:
    assert is_numeric_match(18000.0, 18000.0) is True
    assert is_numeric_match(18000.9, 18000.0, tol=1.0) is True
    assert is_numeric_match(18001.1, 18000.0, tol=1.0) is False
    assert is_numeric_match(None, 0.0) is False


def test_count_leaked_pii() -> None:
    pii = ["David Chan", "A123456(7)", "+852 9123 4567"]
    assert count_leaked_pii("Landlord: David Chan, HKID A123456(7)", pii) == 2
    assert count_leaked_pii("Landlord: [PERSON_1], HKID [ID_NUMBER_1]", pii) == 0


def test_status_accuracy_and_clean_fpr() -> None:
    status_stats = compute_status_accuracy(
        ["CRITICAL_CONFLICT", "VERIFIED_CLEAN", "FINANCIAL_TRAP_WARNING"],
        ["CRITICAL_CONFLICT", "FINANCIAL_TRAP_WARNING", "FINANCIAL_TRAP_WARNING"],
    )
    assert status_stats["correct"] == 2
    assert status_stats["total"] == 3
    assert status_stats["accuracy"] == 0.6667

    fpr_stats = compute_clean_fpr([[], ["LOCK_IN_VS_BREAK_CLAUSE"], []])
    assert fpr_stats["false_positives"] == 1
    assert fpr_stats["total_clean"] == 3
    assert fpr_stats["fpr"] == 0.3333


def test_conflict_prf1_and_worst_case_and_what_if() -> None:
    prf1 = compute_conflict_prf1(
        [
            ({"LOCK_IN_VS_BREAK_CLAUSE", "NOTICE_PERIOD_CONFLICT"}, {"LOCK_IN_VS_BREAK_CLAUSE"}),
            (set(), {"RENT_ESCALATION_CAP_VIOLATION"}),
            (set(), set()),
        ]
    )
    assert prf1["tp"] == 1
    assert prf1["fp"] == 1
    assert prf1["fn"] == 1
    assert prf1["precision"] == 0.5
    assert prf1["recall"] == 0.5
    assert prf1["f1"] == 0.5

    wc = compute_worst_case_exact_match([(54000.5, 54000.0), (10000.0, 12000.0), (None, 0.0)])
    assert wc["exact"] == 1
    assert wc["total"] == 3
    assert wc["rate"] == 0.3333

    wi = compute_what_if_metrics(
        [
            (False, False, 54000.0, 54000.0),
            (True, False, 3500.0, 3500.5),
            (True, True, 500.0, 1000.0),
        ]
    )
    assert wi["legal_exact"] == 2
    assert wi["arithmetic_exact"] == 2
    assert wi["total"] == 3


def test_aggregate_and_format_markdown() -> None:
    sample_rows = [
        {
            "contract_id": "C01",
            "title": "Test 1",
            "ground_truth": {
                "category": "conflict",
                "expected_status": "CRITICAL_CONFLICT",
                "expected_conflict_types": ["LOCK_IN_VS_BREAK_CLAUSE"],
                "expected_worst_case_exposure": 54000.0,
                "what_if_queries": [
                    {
                        "scenario_id": 1,
                        "expected_can_terminate_legally": False,
                        "expected_total_financial_loss": 54000.0,
                    }
                ],
            },
            "pure_llm": {
                "status": "CRITICAL_CONFLICT",
                "conflict_types": ["LOCK_IN_VS_BREAK_CLAUSE"],
                "worst_case_exposure": 36000.0,
                "raw_pii_leaked": 10,
                "analysis_input_tokens": 500,
                "analysis_output_tokens": 120,
                "what_if_input_tokens": 450,
                "what_if_output_tokens": 90,
                "llm_latency_ms": 1200.0,
                "z3_latency_ms": 0.0,
                "what_if_latency_ms": 800.0,
                "what_if_results": [
                    {"scenario_id": 1, "can_terminate_legally": False, "total_financial_loss": 36000.0}
                ],
            },
            "clauseproof": {
                "status": "CRITICAL_CONFLICT",
                "conflict_types": ["LOCK_IN_VS_BREAK_CLAUSE"],
                "worst_case_exposure": 54000.0,
                "raw_pii_leaked": 0,
                "analysis_input_tokens": 480,
                "analysis_output_tokens": 200,
                "what_if_input_tokens": 0,
                "what_if_output_tokens": 0,
                "llm_latency_ms": 1100.0,
                "z3_latency_ms": 6.5,
                "what_if_latency_ms": 0.25,
                "what_if_results": [
                    {"scenario_id": 1, "can_terminate_legally": False, "total_financial_loss": 54000.0}
                ],
            },
        }
    ]
    full = {
        "metadata": {
            "model_name": "gemini-4-hydrogen",
            "temperature": 0.0,
            "num_contracts": 1,
            "num_what_if_queries": 1,
            "timestamp_utc": "2026-12-13 00:00:00 UTC",
        },
        "aggregates": {
            "pure_llm": aggregate_benchmark_metrics(sample_rows, "pure_llm"),
            "clauseproof": aggregate_benchmark_metrics(sample_rows, "clauseproof"),
        },
        "contracts": sample_rows,
    }
    assert full["aggregates"]["clauseproof"]["what_if_total_tokens"] == 0
    assert full["aggregates"]["pure_llm"]["what_if_total_tokens"] == 540
    assert full["aggregates"]["clauseproof"]["raw_pii_entities_sent_to_cloud"] == 0
    assert full["aggregates"]["pure_llm"]["raw_pii_entities_sent_to_cloud"] == 10

    md = format_benchmark_markdown(full)
    assert "ClauseProof Empirical Benchmark Summary" in md
    assert "540 tokens" in md
    assert "**0 tokens**" in md


def test_benchmark_dataset_structure_and_zero_pii_leakage() -> None:
    assert len(BENCHMARK_CONTRACTS) == 10
    categories = [c.category for c in BENCHMARK_CONTRACTS]
    assert categories.count("conflict") == 4
    assert categories.count("trap") == 3
    assert categories.count("clean") == 3

    ids = {c.contract_id for c in BENCHMARK_CONTRACTS}
    assert len(ids) == 10

    total_queries = sum(len(c.what_if_queries) for c in BENCHMARK_CONTRACTS)
    assert total_queries == 30

    for contract in BENCHMARK_CONTRACTS:
        assert len(contract.what_if_queries) == 3
        assert [q.scenario_id for q in contract.what_if_queries] == [1, 2, 3]
        assert len(contract.pii_ground_truth) == 10

        pages = parse_text_content(contract.raw_text)
        assert len(pages) >= 3, f"{contract.contract_id} expected >= 3 pages"

        # Verify all 10 PII values exist in raw text and 0 leak after Layer 1 PII Shield
        assert count_leaked_pii(contract.raw_text, contract.pii_ground_truth) == 10, (
            f"{contract.contract_id} missing planted PII in raw_text"
        )
        pii_result = run_pii_shield(pages)
        leaked = [p for p in contract.pii_ground_truth if p in pii_result.masked_text]
        assert leaked == [], f"{contract.contract_id} leaked PII after masking: {leaked}"
        assert "HKD " in pii_result.masked_text
