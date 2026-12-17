# ClauseProof Empirical Benchmark Summary

- **Model:** `gemini-4-hydrogen` (`temperature=0.0`)
- **Dataset:** 10 multi-page English tenancy contracts (30 What-If queries)
- **Run Timestamp (UTC):** `2026-12-17 14:23:34 UTC`
- **Reproduction Command:** `.venv\Scripts\python.exe eval\run_benchmark.py`

## Head-to-Head Comparison (Pure LLM Baseline vs. ClauseProof Neuro-Symbolic)

| Metric | Pure LLM Baseline (`gemini-4-hydrogen`) | ClauseProof (Neuro-Symbolic Z3) |
| :--- | :---: | :---: |
| **Contract Status Accuracy** | 100.0% (10/10) | 100.0% (10/10) |
| **Conflict Detection Precision** | 100.0% | 100.0% |
| **Conflict Detection Recall** | 100.0% | 100.0% |
| **Conflict Detection F1** | 100.0% | 100.0% |
| **False Positive Rate (Clean Contracts)** | 0.0% (0/3) | 0.0% (0/3) |
| **Worst-Case Exposure Exact Match (±HKD 1)** | 60.0% (6/10) | 100.0% (10/10) |
| **What-If Arithmetic Exact Match (30 Queries)** | 80.0% (24/30) | 100.0% (30/30) |
| **What-If Legal Termination Accuracy (30 Queries)** | 100.0% (30/30) | 100.0% (30/30) |
| **Total Tokens Used for 30 What-If Queries** | 15,108 tokens | **0 tokens** |
| **Raw PII Entities Sent to Cloud** | 100 entities | **0 entities** |
| **Average LLM Latency / Contract** | 14,936.5 ms | 22,290.6 ms |
| **Average Z3 Verification Latency / Contract** | N/A | 730.609 ms |
| **Average What-If Latency / Contract (3 Queries)** | 9,759.0 ms | 0.380 ms |

## Per-Contract Audit Breakdown

| Contract ID | Expected Status | Pure LLM Status (Worst-Case) | ClauseProof Status (Worst-Case) | Pure LLM PII Sent | ClauseProof PII Sent |
| :--- | :--- | :--- | :--- | :---: | :---: |
| `C01_conflict_break_deposit_notice` | `CRITICAL_CONFLICT` (54,000) | `CRITICAL_CONFLICT` (234,000) | `CRITICAL_CONFLICT` (54,000) | 10 | 0 |
| `C02_conflict_rent_cap_and_late_cap` | `CRITICAL_CONFLICT` (9,800) | `CRITICAL_CONFLICT` (9,800) | `CRITICAL_CONFLICT` (9,800) | 10 | 0 |
| `C03_conflict_notice_and_lockin` | `CRITICAL_CONFLICT` (34,500) | `CRITICAL_CONFLICT` (34,500) | `CRITICAL_CONFLICT` (34,500) | 10 | 0 |
| `C04_conflict_quadruple_crosspage` | `CRITICAL_CONFLICT` (60,000) | `CRITICAL_CONFLICT` (60,000) | `CRITICAL_CONFLICT` (60,000) | 10 | 0 |
| `C05_trap_autorenewal_uncapped_discretionary` | `FINANCIAL_TRAP_WARNING` (10,800) | `FINANCIAL_TRAP_WARNING` (10,800) | `FINANCIAL_TRAP_WARNING` (10,800) | 10 | 0 |
| `C06_trap_heavy_penalty_forfeiture_pct_late` | `FINANCIAL_TRAP_WARNING` (64,200) | `FINANCIAL_TRAP_WARNING` (64,200) | `FINANCIAL_TRAP_WARNING` (64,200) | 10 | 0 |
| `C07_trap_discretionary_and_silent_autorenewal` | `FINANCIAL_TRAP_WARNING` (2,000) | `FINANCIAL_TRAP_WARNING` (50,000) | `FINANCIAL_TRAP_WARNING` (2,000) | 10 | 0 |
| `C08_clean_standard_hk_lease` | `VERIFIED_CLEAN` (18,000) | `VERIFIED_CLEAN` (16,000) | `VERIFIED_CLEAN` (18,000) | 10 | 0 |
| `C09_clean_24m_exact_boundary_lease` | `VERIFIED_CLEAN` (12,000) | `VERIFIED_CLEAN` (0) | `VERIFIED_CLEAN` (12,000) | 10 | 0 |
| `C10_clean_flexible_student_studio` | `VERIFIED_CLEAN` (1,000) | `VERIFIED_CLEAN` (1,000) | `VERIFIED_CLEAN` (1,000) | 10 | 0 |
