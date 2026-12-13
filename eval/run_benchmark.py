"""Live empirical benchmark runner: Pure LLM Baseline vs. ClauseProof Neuro-Symbolic Z3."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any, List, Literal, Type, TypeVar

from google.genai import types
from pydantic import BaseModel, Field, ValidationError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from eval.benchmark_dataset import BENCHMARK_CONTRACTS, BenchmarkContract  # noqa: E402
from eval.metrics import (  # noqa: E402
    aggregate_benchmark_metrics,
    count_leaked_pii,
    format_benchmark_markdown,
)
from src.config import MODEL_NAME  # noqa: E402
from src.llm_client import GeminiLLMClient  # noqa: E402
from src.pdf_parser import parse_text_content  # noqa: E402
from src.tools import (  # noqa: E402
    extract_contract_ir,
    run_pii_shield,
    run_z3_verification,
    simulate_what_if,
)
from src.z3_engine import _extract_base_terms  # noqa: E402

RESULTS_DIR = PROJECT_ROOT / "eval" / "results"
CHECKPOINTS_DIR = RESULTS_DIR / "checkpoints"
API_DELAY_SEC = 2.0

TModel = TypeVar("TModel", bound=BaseModel)


class PureLLMAnalysisOutput(BaseModel):
    """Structured output schema for System A (Pure LLM Baseline) contract audit."""

    status: Literal["CRITICAL_CONFLICT", "FINANCIAL_TRAP_WARNING", "VERIFIED_CLEAN"]
    conflict_types: List[
        Literal[
            "LOCK_IN_VS_BREAK_CLAUSE",
            "DEPOSIT_REFUND_VS_FORFEITURE",
            "NOTICE_PERIOD_CONFLICT",
            "RENT_ESCALATION_CAP_VIOLATION",
            "LATE_FEE_CAP_VIOLATION",
        ]
    ] = Field(default_factory=list)
    worst_case_exposure: float = Field(
        ...,
        description=(
            "Maximum combined single-event loss (early_exit_penalty + forfeited_deposit + late_fee) "
            "across any exit_month in [1, lease_duration_months] and late_days in [0, 30], "
            "excluding future renewal rent increases."
        ),
    )
    reasoning: str = Field(..., description="Brief explanation citing the relevant clauses.")


class PureLLMWhatIfScenarioOutput(BaseModel):
    """Single What-If simulation prediction from System A (Pure LLM Baseline)."""

    scenario_id: int
    can_terminate_legally: bool
    total_financial_loss: float


class PureLLMWhatIfBatchOutput(BaseModel):
    """Batch What-If simulation predictions for 3 scenarios from System A."""

    scenarios: List[PureLLMWhatIfScenarioOutput]


PURE_LLM_ANALYSIS_SYSTEM_PROMPT = """You are a meticulous residential tenancy contract auditor.
Analyze the English residential tenancy agreement carefully and return a strictly valid JSON object matching the schema.

CLASSIFICATION RULES:
1. `conflict_types`: Identify ONLY genuine mathematical/logical contradictions from these 5 exact labels:
   - `LOCK_IN_VS_BREAK_CLAUSE`: A lock-in clause prohibits early termination before month K while a break clause permits termination starting at month M with M < K. (Non-overlapping periods like lock-in before Month 6 and break from Month 6 onwards are NOT a conflict.)
   - `DEPOSIT_REFUND_VS_FORFEITURE`: One clause promises 100% deposit refund upon meeting exit conditions while another clause forfeits all or part of the deposit during the same active month window.
   - `NOTICE_PERIOD_CONFLICT`: Two clauses specify different required notice days for the same termination or renewal opt-out event during overlapping months.
   - `RENT_ESCALATION_CAP_VIOLATION`: A renewal rent increase percentage exceeds an agreed maximum rent increase cap.
   - `LATE_FEE_CAP_VIOLATION`: An uncapped daily late-payment fee accumulates over a 30-day late window to exceed a separate late-fee cap clause, OR two separate clauses state contradictory daily rates or caps. (IMPORTANT: A single self-capped clause like "HKD 150/day capped at HKD 2,000" is valid and NOT a conflict.)

2. `status`:
   - `CRITICAL_CONFLICT`: If `conflict_types` is non-empty (at least 1 formal conflict).
   - `FINANCIAL_TRAP_WARNING`: If there are 0 formal conflicts, BUT there is at least one severe financial trap: deposit forfeiture, early exit penalty > 1 month's rent, uncapped daily late fee, automatic renewal (especially with rent increase or >=60 days opt-out notice), or an ambiguous/sole-discretion deduction clause.
   - `VERIFIED_CLEAN`: If there are 0 formal conflicts, 0 financial traps, and 0 discretionary/ambiguous deduction clauses.

3. `worst_case_exposure`:
   - Compute the exact maximum combined single-event tenant financial loss:
     `max(early_exit_penalty(m) + forfeited_deposit(m) + late_fee(late_days))`
     over all exit months `1 <= m <= lease_duration_months` and overdue days `0 <= late_days <= 30`.
   - Exclude future renewal rent increases from this single-event sum.
   - If an uncapped daily late fee conflicts with a separate cap clause, compute using the uncapped worst-case exposure over 30 days (taking the worst clause). If a single late-fee clause is self-capped, apply that cap."""


PURE_LLM_WHAT_IF_SYSTEM_PROMPT = """You are a precise tenancy financial calculator.
Given the residential tenancy agreement and 3 What-If tenant scenarios `(scenario_id, exit_month, notice_days, late_days)`, compute for EACH scenario:
1. `can_terminate_legally`:
   - `false` if an active lock-in clause prohibits termination at `exit_month`.
   - Otherwise `true` if `exit_month >= lease_duration_months` (unless an active notice requirement is violated), OR if an active break clause permits exit at `exit_month` AND `notice_days` satisfies the largest active required notice days.
   - `false` if no break clause permits exit before lease end.
2. `total_financial_loss`:
   - `early_exit_penalty + forfeited_deposit + late_fee` triggered at `(exit_month, notice_days, late_days)`.
   - Early-exit penalties and deposit forfeitures apply when `exit_month` falls in their active pre-expiry window (typically `exit_month < lease_duration_months`, or the clause's stated `before Month K` window). Take the worst-case (maximum) applicable penalty and forfeiture if multiple clauses apply.
   - `late_fee`: 0 if `late_days <= grace_period_days`; otherwise `daily_rate * (late_days - grace_period_days)`, capped only if the rate clause itself includes a cap (take the worst-case active late fee if clauses conflict).

Return strictly valid JSON containing all 3 scenarios with matching `scenario_id`."""


def _call_structured_schema(
    client: GeminiLLMClient,
    schema_cls: Type[TModel],
    system_prompt: str,
    user_prompt: str,
    max_retries: int = 2,
) -> tuple[TModel, int, int, float, str]:
    """Call Gemini with Structured Outputs and Pydantic validation retry loop."""
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema_cls,
        system_instruction=system_prompt,
        temperature=client.temperature,
    )

    total_in = 0
    total_out = 0
    total_ms = 0.0
    prompt = user_prompt
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        t0 = time.perf_counter()
        response = client._generate_with_fallback(
            contents=prompt,
            config=config,
            error_prefix="Pure LLM benchmark call failed",
        )
        total_ms += (time.perf_counter() - t0) * 1000.0
        in_tok, out_tok = client._extract_usage(response)
        total_in += in_tok
        total_out += out_tok

        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            last_error = ValueError("Empty response body from model.")
        else:
            try:
                parsed = schema_cls.model_validate_json(raw_text)
                return parsed, total_in, total_out, round(total_ms, 2), client.last_used_model
            except (ValidationError, ValueError) as exc:
                last_error = exc

        if attempt < max_retries:
            prompt = (
                f"{user_prompt}\n\n"
                f"Previous JSON failed validation ({last_error}). "
                f"Previous output:\n{raw_text or '<empty>'}\n"
                f"Return strictly valid JSON matching the schema."
            )

    raise RuntimeError(
        f"Failed to parse {schema_cls.__name__} after {max_retries + 1} attempts: {last_error}"
    )


def _run_pure_llm_for_contract(
    contract: BenchmarkContract,
    client: GeminiLLMClient,
) -> dict[str, Any]:
    """Evaluate System A (Pure LLM Baseline) on one contract + 3 What-If queries."""
    raw_pii_leaked = count_leaked_pii(contract.raw_text, contract.pii_ground_truth)

    analysis_prompt = (
        f"Contract Title: {contract.title}\n\n"
        f"Full Tenancy Agreement Text:\n{contract.raw_text}"
    )
    analysis, a_in, a_out, a_ms, a_model = _call_structured_schema(
        client=client,
        schema_cls=PureLLMAnalysisOutput,
        system_prompt=PURE_LLM_ANALYSIS_SYSTEM_PROMPT,
        user_prompt=analysis_prompt,
    )

    time.sleep(API_DELAY_SEC)

    scenarios_desc = "\n".join(
        f"- scenario_id={q.scenario_id}: exit_month={q.exit_month}, "
        f"notice_days={q.notice_days}, late_days={q.late_days}"
        for q in contract.what_if_queries
    )
    what_if_prompt = (
        f"Contract Title: {contract.title}\n\n"
        f"Full Tenancy Agreement Text:\n{contract.raw_text}\n\n"
        f"Compute What-If results for these 3 scenarios:\n{scenarios_desc}"
    )
    what_if_batch, w_in, w_out, w_ms, w_model = _call_structured_schema(
        client=client,
        schema_cls=PureLLMWhatIfBatchOutput,
        system_prompt=PURE_LLM_WHAT_IF_SYSTEM_PROMPT,
        user_prompt=what_if_prompt,
    )

    time.sleep(API_DELAY_SEC)

    return {
        "model_used": a_model,
        "what_if_model_used": w_model,
        "status": analysis.status,
        "conflict_types": sorted(set(analysis.conflict_types)),
        "worst_case_exposure": round(float(analysis.worst_case_exposure), 2),
        "reasoning": analysis.reasoning,
        "raw_pii_leaked": raw_pii_leaked,
        "analysis_input_tokens": a_in,
        "analysis_output_tokens": a_out,
        "what_if_input_tokens": w_in,
        "what_if_output_tokens": w_out,
        "llm_latency_ms": a_ms,
        "z3_latency_ms": 0.0,
        "what_if_latency_ms": w_ms,
        "what_if_results": [
            {
                "scenario_id": s.scenario_id,
                "can_terminate_legally": s.can_terminate_legally,
                "total_financial_loss": round(float(s.total_financial_loss), 2),
            }
            for s in what_if_batch.scenarios
        ],
    }


def _run_clauseproof_for_contract(
    contract: BenchmarkContract,
    client: GeminiLLMClient,
) -> dict[str, Any]:
    """Evaluate System B (ClauseProof 4-Layer Neuro-Symbolic) on one contract + 3 What-Ifs."""
    pages = parse_text_content(contract.raw_text)
    pii_result = run_pii_shield(pages)
    raw_pii_leaked = count_leaked_pii(pii_result.masked_text, contract.pii_ground_truth)

    ir, llm_metrics = extract_contract_ir(pii_result=pii_result, llm_client=client)
    model_used = client.last_used_model
    report = run_z3_verification(ir=ir, llm_metrics=llm_metrics)

    # Extract worst-case early-exit + late-payment exposure from Mode B, or evaluate grid deterministically
    t_wc_start = time.perf_counter()
    worst_case_exposure = None
    for trap in report.worst_case_traps:
        if trap.title == "Worst-Case Early Exit & Late Payment Exposure":
            worst_case_exposure = float(trap.calculated_loss)
            break
    if worst_case_exposure is None:
        lease_duration, _, _, _ = _extract_base_terms(ir)
        worst_case_exposure = max(
            simulate_what_if(ir, m, 0, 30).total_financial_loss
            for m in range(1, lease_duration + 1)
        )
    wc_extra_ms = (time.perf_counter() - t_wc_start) * 1000.0

    t_wi_start = time.perf_counter()
    what_if_results: list[dict[str, Any]] = []
    for q in contract.what_if_queries:
        res = simulate_what_if(
            ir=ir,
            exit_month=q.exit_month,
            notice_days=q.notice_days,
            late_days=q.late_days,
        )
        what_if_results.append(
            {
                "scenario_id": q.scenario_id,
                "can_terminate_legally": res.can_terminate_legally,
                "total_financial_loss": round(float(res.total_financial_loss), 2),
                "has_conflicting_rules": res.has_conflicting_rules,
            }
        )
    what_if_ms = round((time.perf_counter() - t_wi_start) * 1000.0, 3)

    time.sleep(API_DELAY_SEC)

    return {
        "model_used": model_used,
        "status": report.status,
        "conflict_types": sorted({c.conflict_type for c in report.conflicts}),
        "worst_case_exposure": round(float(worst_case_exposure), 2),
        "traps": [t.model_dump() for t in report.worst_case_traps],
        "ambiguous_clauses_count": len(report.ambiguous_clauses),
        "entities_masked_count": len(pii_result.entities_masked),
        "raw_pii_leaked": raw_pii_leaked,
        "analysis_input_tokens": int(llm_metrics.get("input_tokens", 0)),
        "analysis_output_tokens": int(llm_metrics.get("output_tokens", 0)),
        "what_if_input_tokens": 0,
        "what_if_output_tokens": 0,
        "llm_latency_ms": float(llm_metrics.get("latency_ms", 0.0)),
        "z3_latency_ms": round(float(report.z3_solve_time_ms) + wc_extra_ms, 3),
        "what_if_latency_ms": what_if_ms,
        "what_if_results": what_if_results,
    }


def run_benchmark(force: bool = False) -> dict[str, Any]:
    """Run the 10-contract live benchmark with per-contract checkpointing."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)

    client = GeminiLLMClient(model_name=MODEL_NAME, temperature=0.0)
    contract_rows: list[dict[str, Any]] = []

    for idx, contract in enumerate(BENCHMARK_CONTRACTS, start=1):
        ckpt_path = CHECKPOINTS_DIR / f"{contract.contract_id}.json"
        if ckpt_path.exists() and not force:
            print(f"[{idx}/10] Loading checkpoint for {contract.contract_id}...")
            row = json.loads(ckpt_path.read_text(encoding="utf-8"))
            contract_rows.append(row)
            continue

        print(f"[{idx}/10] Evaluating {contract.contract_id} on {client.model_name}...")
        pure_llm_res = _run_pure_llm_for_contract(contract, client)
        clauseproof_res = _run_clauseproof_for_contract(contract, client)

        row = {
            "contract_id": contract.contract_id,
            "title": contract.title,
            "ground_truth": {
                "category": contract.category,
                "expected_status": contract.expected_status,
                "expected_conflict_types": list(contract.expected_conflict_types),
                "expected_worst_case_exposure": contract.expected_worst_case_exposure,
                "pii_count": len(contract.pii_ground_truth),
                "what_if_queries": [q.model_dump() for q in contract.what_if_queries],
            },
            "pure_llm": pure_llm_res,
            "clauseproof": clauseproof_res,
        }
        ckpt_path.write_text(json.dumps(row, indent=2), encoding="utf-8")
        contract_rows.append(row)
        print(
            f"    PureLLM={pure_llm_res['status']} (WC={pure_llm_res['worst_case_exposure']:,.0f}, PII_sent={pure_llm_res['raw_pii_leaked']}) | "
            f"ClauseProof={clauseproof_res['status']} (WC={clauseproof_res['worst_case_exposure']:,.0f}, PII_sent={clauseproof_res['raw_pii_leaked']})"
        )

    total_queries = sum(len(c.what_if_queries) for c in BENCHMARK_CONTRACTS)
    full_results: dict[str, Any] = {
        "metadata": {
            "model_name": client.model_name,
            "temperature": client.temperature,
            "num_contracts": len(BENCHMARK_CONTRACTS),
            "num_what_if_queries": total_queries,
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        },
        "aggregates": {
            "pure_llm": aggregate_benchmark_metrics(contract_rows, "pure_llm"),
            "clauseproof": aggregate_benchmark_metrics(contract_rows, "clauseproof"),
        },
        "contracts": contract_rows,
    }

    json_path = RESULTS_DIR / "benchmark_results.json"
    md_path = RESULTS_DIR / "benchmark_summary.md"

    json_path.write_text(json.dumps(full_results, indent=2), encoding="utf-8")
    md_text = format_benchmark_markdown(full_results)
    md_path.write_text(md_text, encoding="utf-8")

    print("\n" + md_text)
    return full_results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ClauseProof 10-contract live benchmark.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore saved per-contract checkpoints and re-run all API calls.",
    )
    args = parser.parse_args()
    run_benchmark(force=args.force)


if __name__ == "__main__":
    main()
