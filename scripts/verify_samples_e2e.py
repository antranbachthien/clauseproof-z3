"""Live end-to-end verification script running all 3 sample PDFs through Gemini + Z3."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.llm_client import GeminiLLMClient, LLMClientError  # noqa: E402
from src.tools import analyze_contract_file  # noqa: E402

SAMPLE_PDFS = [
    PROJECT_ROOT / "data" / "samples" / "sample_1_conflict_break_deposit.pdf",
    PROJECT_ROOT / "data" / "samples" / "sample_2_traps_renewal_latefee.pdf",
    PROJECT_ROOT / "data" / "samples" / "sample_3_clean_fair_contract.pdf",
]


def main() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()

    if not api_key or api_key == "your_api_key_here":
        print(
            "[ClauseProof E2E] Notice: GEMINI_API_KEY is not configured in .env. "
            "Skipping live Gemini API verification cleanly (0 errors)."
        )
        print(
            "To run live E2E extraction, copy .env.example to .env, set GEMINI_API_KEY, "
            "and re-run: .venv\\Scripts\\python.exe scripts\\verify_samples_e2e.py"
        )
        return 0

    try:
        llm_client = GeminiLLMClient()
    except LLMClientError as exc:
        print(f"[ClauseProof E2E] Client initialization error: {exc}")
        return 1

    print(f"[ClauseProof E2E] Using model: {llm_client.model_name}")
    for pdf_path in SAMPLE_PDFS:
        print("\n" + "=" * 72)
        print(f"FILE: {pdf_path.name}")
        result = analyze_contract_file(pdf_path, llm_client=llm_client)
        pii_result = result["pii_result"]
        ir = result["ir"]
        report = result["report"]

        print(f"PII Masked Counts: {pii_result.entity_counts}")
        print(f"Extracted TenancyContractIR JSON:\n{ir.model_dump_json(indent=2)}")
        print(f"VerificationReport Status: {report.status}")
        print(
            f"Metrics: z3_solve_time_ms={report.z3_solve_time_ms}, "
            f"llm_input_tokens={report.llm_input_tokens}, "
            f"llm_output_tokens={report.llm_output_tokens}, "
            f"llm_latency_ms={report.llm_latency_ms}"
        )
        if report.conflicts:
            print("Conflicts:")
            for c in report.conflicts:
                print(f"  - [{c.conflict_id}] {c.conflict_type}: {c.witness_scenario}")
        if report.worst_case_traps:
            print("Worst-Case Traps:")
            for t in report.worst_case_traps:
                print(f"  - [{t.trap_id}] {t.title}: {t.currency} {t.calculated_loss:,.2f} ({t.explanation_formula})")
        if report.ambiguous_clauses:
            print("Ambiguous Clauses:")
            for a in report.ambiguous_clauses:
                print(f"  - {a.clause_id} (Page {a.page_number}): {a.quote}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
