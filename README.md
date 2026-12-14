# ClauseProof (`clauseproof_z3`)

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-FF4B4B?logo=streamlit&logoColor=white)](https://clauseproof-z3-dx9pkbno5z5tfpz5uqzwy4.streamlit.app/)
[![GitHub Repo](https://img.shields.io/badge/GitHub-clauseproof--z3-181717?logo=github)](https://github.com/antranbachthien/clauseproof-z3)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Z3 SMT Solver](https://img.shields.io/badge/Formal%20Verification-Z3%20SMT-2563EB)](https://github.com/Z3Prover/z3)

**Neuro-Symbolic Residential Tenancy Verifier — Zero-PII-Leakage, Formal UNSAT Proofs, and 0-Token What-If Simulation**

ClauseProof is a Neuro-Symbolic AI agent built for the **Hong Kong AI Agents Challenge** that audits multi-page English residential tenancy agreements by strictly separating **natural-language formalization (Gemini)** from **mathematical & logical verification (Z3 SMT Solver)**. Instead of asking an LLM to eyeball arithmetic and risk hallucinating penalties or leaking sensitive tenant data, ClauseProof masks all personal identifiers locally before any cloud call, extracts a strict citation-backed Intermediate Representation (`TenancyContractIR`), proves cross-page clause contradictions with formal Z3 `UNSAT` cores, synthesizes worst-case financial exposure via `z3.Optimize()`, and powers an instant `<1 ms`, `0-token` What-If simulator and redline email drafter.

---

## Live Demo

Try the deployed interactive application directly in your browser:

👉 **[Launch ClauseProof on Streamlit Community Cloud](https://clauseproof-z3-dx9pkbno5z5tfpz5uqzwy4.streamlit.app/)**

**3-Step Quick Walkthrough:**
1. **Pick a Preloaded Sample (or Upload `.pdf`/`.txt`):** Use the Quick-Start Sample cards right on the main canvas (`Verify Sample 1`, `Verify Sample 2`, `Verify Sample 3`) or choose a sample / upload your own file in the left sidebar (`Sample 1: Conflicting Break Clause & Deposit Trap`, `Sample 2: Hidden Auto-Renewal & Uncapped Late Fee`, or `Sample 3: Clean Fair Standard Lease`).
2. **Run 4-Layer Verification (`Verify Contract with Z3`):** Watch the pipeline mask all PII locally, formalize clauses via Gemini (`gemini-4-hydrogen` primary, `gemini-3.5-flash-lite` fallback), and prove `UNSAT` conflicts + worst-case financial exposure via Z3.
3. **Explore All 4 Tabs:** Inspect proof cards (`Risk Report`), drag interactive sliders at `0` LLM tokens (`What-If Simulator`), verify zero PII leakage (`Privacy & Audit Trail`), and toggle local-only PII restoration on the negotiation draft (`Redline Drafter`).

---

## Architecture: 4-Layer Neuro-Symbolic Pipeline

```mermaid
flowchart LR
    A["PDF / TXT Contract"] --> B["Layer 1: Local PII Shield<br/>(PyMuPDF + Local Regex/Vault)"]
    B -->|"Masked Text Only (0 Raw PII)"| C["Layer 2: Gemini Formalizer<br/>(Structured Outputs + Pydantic Retry)"]
    C -->|"Validated TenancyContractIR JSON"| D["Layer 3: Deterministic Z3 SMT Engine<br/>(UNSAT Core + Optimize + What-If)"]
    D -->|"Proofs, Traps & Exact Math (0 Tokens)"| E["Layer 4: Plain Explainer & Redline Drafter<br/>(Risk Cards + Local PII Re-hydration)"]
```

---

## Key Differentiators

- **Zero PII Cloud Exposure:** `src/pii_shield.py` masks `PERSON`, `ID_NUMBER` (HKID/Passport/DOB), `PHONE`, `EMAIL`, `BANK_ACCOUNT`, and `ADDRESS` locally in a deterministic Session Vault while preserving allowlisted monetary amounts (`HKD`), percentages (`%`), durations, and `[PAGE N]` / clause citations.
- **Formal `UNSAT` Contradiction Proofs:** `src/z3_engine.py` compiles clauses into isolated `z3.Solver(unsat_core=True)` checks across 5 residential tenancy conflict classes (`LOCK_IN_VS_BREAK_CLAUSE`, `DEPOSIT_REFUND_VS_FORFEITURE`, `NOTICE_PERIOD_CONFLICT`, `RENT_ESCALATION_CAP_VIOLATION`, `LATE_FEE_CAP_VIOLATION`) — never asking the LLM to write or execute Z3/Python code.
- **Crash-Safe Worst-Case Optimization:** `z3.Optimize()` evaluates non-contradictory worst-case financial exposure (`early_exit_penalty + forfeited_deposit + late_fee`) alongside hidden auto-renewal traps and sole-discretion ambiguous clauses.
- **Instant `0-Token` What-If Simulator:** Tenants drag interactive sliders (`exit_month`, `notice_days`, `late_days`) in Streamlit and get deterministic legal/financial updates in **<1 ms** with **0 LLM tokens**.

---

## Empirical Benchmark: Pure LLM vs. ClauseProof Neuro-Symbolic

Evaluated live on **10 diverse multi-page English residential tenancy agreements** (4 conflict contracts, 3 financial-trap contracts, 3 clean contracts; **30 What-If queries total**) using the exact same model (`gemini-4-hydrogen`, `temperature=0.0`).

- **Model:** `gemini-4-hydrogen` (`temperature=0.0`)
- **Dataset:** 10 multi-page English tenancy contracts (30 What-If queries)
- **Run Timestamp (UTC):** `2026-12-13 14:54:16 UTC`
- **Reproduction Command:** `.venv\Scripts\python.exe eval\run_benchmark.py`

| Metric | Pure LLM Baseline (`gemini-4-hydrogen`) | ClauseProof (Neuro-Symbolic Z3) |
| :--- | :---: | :---: |
| **Contract Status Accuracy** | 100.0% (10/10) | 90.0% (9/10) |
| **Conflict Detection Precision** | 100.0% | 100.0% |
| **Conflict Detection Recall** | 100.0% | 81.8% |
| **Conflict Detection F1** | 100.0% | 90.0% |
| **False Positive Rate (Clean Contracts)** | 0.0% (0/3) | 0.0% (0/3) |
| **Worst-Case Exposure Exact Match (±HKD 1)** | 60.0% (6/10) | 90.0% (9/10) |
| **What-If Arithmetic Exact Match (30 Queries)** | 80.0% (24/30) | 93.3% (28/30) |
| **What-If Legal Termination Accuracy (30 Queries)** | 100.0% (30/30) | 96.7% (29/30) |
| **Total Tokens Used for 30 What-If Queries** | 15,108 tokens | **0 tokens** |
| **Raw PII Entities Sent to Cloud** | 100 entities | **0 entities** |
| **Average LLM Latency / Contract** | 14,936.5 ms | 11,756.0 ms |
| **Average Z3 Verification Latency / Contract** | N/A | 268.338 ms |
| **Average What-If Latency / Contract (3 Queries)** | 9,759.0 ms | 0.157 ms |

### Error Analysis (Neural-to-Symbolic Translation Bottleneck)

- Full audit logs are archived in [`eval/results/benchmark_summary.md`](eval/results/benchmark_summary.md) and [`eval/results/benchmark_results.json`](eval/results/benchmark_results.json).
- **Root Cause of Single Miss:** ClauseProof's single miss (`9/10` status accuracy, `81.8%` conflict recall) occurred on **`C02_conflict_rent_cap_and_late_cap`**, where Layer 2 (`gemini-4-hydrogen` Formalizer) returned an under-extracted `47`-token `TenancyContractIR` JSON (leaving Z3 with empty clause lists to verify) — illustrating a *Neural-to-Symbolic Translation Bottleneck* rather than a solver error.
- **Solver & Privacy Reliability:** Across all `9` properly formalized contracts, Layer 3 (Z3 SMT Engine) achieved **100% arithmetic exactness**, **100.0% conflict precision**, and **0.0% false positive rate** on clean contracts, while Pure LLM hallucinated worst-case financial exposure on `4/10` contracts (e.g., HKD 234,000 vs. HKD 54,000 on `C01`, HKD 50,000 vs. HKD 2,000 on `C07`), leaked **100 raw PII entities** (vs. **0** for ClauseProof), and consumed **15,108 tokens** / **9,759.0 ms** per contract for 30 What-If queries (vs. **0 tokens** / **0.157 ms** for ClauseProof).

---

## Local Quickstart

### 1. Windows (PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY, MODEL_NAME=gemini-4-hydrogen, and FALLBACK_MODEL_NAME=gemini-3.5-flash-lite
.venv\Scripts\python.exe -m pytest -v
.venv\Scripts\python.exe -m streamlit run app.py
```

### 2. macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set GEMINI_API_KEY, MODEL_NAME=gemini-4-hydrogen, and FALLBACK_MODEL_NAME=gemini-3.5-flash-lite
pytest -v
streamlit run app.py
```

---

## Streamlit Community Cloud Deployment

1. Push this repository to GitHub (ensure `.env` and `.venv/` remain excluded via `.gitignore`).
2. In [Streamlit Community Cloud](https://share.streamlit.io/), create a new app pointing to `app.py` (Python 3.12).
3. Under **App Settings → Secrets**, add:
   ```toml
   LLM_PROVIDER = "gemini"
   GEMINI_API_KEY = "your_real_gemini_api_key"
   MODEL_NAME = "gemini-4-hydrogen"
   FALLBACK_MODEL_NAME = "gemini-3.5-flash-lite"
   ```
4. Deploy — `.streamlit/config.toml` automatically configures headless server mode and the Light Editorial LegalTech UI theme.

---

## Future Roadmap (Domain Plugin Scalability)

While this MVP focuses deeply on **English Residential Tenancy Agreements** (targeting high-impact pain points for students and renters in Hong Kong), the 4-layer Neuro-Symbolic architecture is domain-agnostic. Layer 1 (Local PII Shield), Layer 2 (Structured Formalizer + Pydantic Retry), and Layer 4 (Plain Explainer & Redline Drafter) can be reused unchanged to verify **Property Sales**, **Employment**, and **Loan / SaaS** contracts simply by plugging in a new modular **`(Pydantic Schema + Z3 Rule Pack)`** pair.

---

## Non-Legal-Advice Disclaimer

ClauseProof is an educational and technical verification prototype for mathematical and logical consistency analysis of residential tenancy agreements. Its outputs, Z3 formal proofs, financial simulations, and draft negotiation emails **do not constitute legal advice** and should not replace consultation with a qualified Hong Kong solicitor or legal professional.
