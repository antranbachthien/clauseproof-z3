# AGENT_RULES.md — Engineering Rules & Guardrails for ClauseProof

> **Source of Truth:** Always read `PROJECT_SPEC.md` before writing or modifying any code. If a prompt conflicts with `PROJECT_SPEC.md`, ask for clarification instead of guessing.

---

## 1. Project Identity & Core Philosophy
- **Project:** ClauseProof (Neuro-Symbolic Residential Tenancy Verifier) for the Hong Kong AI Agents Challenge (Open Track – Student Group).
- **Core Principle:** Strictly separate **language understanding (LLM)** from **logical/mathematical verification (Z3 SMT Solver)**.
- **Zero-Hallucination Math:** All conflict detection, worst-case financial trap synthesis, and What-If calculations MUST be 100% deterministic in Python + `z3-solver` (0 LLM tokens).

---

## 2. Non-Negotiable Architectural Guardrails (HARD RULES)

### Rule 1: NEVER Let the LLM Write or Execute Z3/Python Code
- **NEVER** prompt the LLM to generate Python or Z3 code.
- **NEVER** use `eval()`, `exec()`, or dynamic code execution anywhere in the codebase.
- The LLM (`src/formalizer.py`) MUST ONLY output a validated `TenancyContractIR` JSON object.
- All Z3 constraints MUST be deterministically compiled from `TenancyContractIR` inside `src/z3_engine.py`.

### Rule 2: Zero PII Leakage (Privacy Firewall)
- `src/formalizer.py` and `src/llm_client.py` MUST ONLY accept `masked_text` produced by `src/pii_shield.py`.
- **NEVER** pass raw PDF text or unmasked strings to any external LLM API.
- `src/pii_shield.py` MUST preserve both `original_text` and `masked_text` in `PIIResult` for the UI's *Cloud Payload Inspector*.
- **Strict Preservation Allowlist:** `pii_shield.py` MUST ONLY mask the 6 defined entity types (`PERSON`, `ID_NUMBER`, `PHONE`, `EMAIL`, `BANK_ACCOUNT`, `ADDRESS`). It MUST NEVER mask:
  - Monetary amounts (`HKD`, `HK$`, `USD`, `$`, `VND`).
  - Percentages (`%`) and time durations (`day(s)`, `month(s)`, `year(s)`).
  - Clause/section identifiers (`Clause 4.2`, `Section 9`, `Addendum A`, `Page 3`).
  - Lease effective/termination dates (only mask `DOB` / Date of Birth if present).

### Rule 3: Z3 Runtime Safety & Anti-Crash Separation
- **Mode A (`z3.Solver` with `unsat_core=True`):** Use isolated `Solver()` instances with `assert_and_track()` for each of the 5 conflict checks (`LOCK_IN_VS_BREAK_CLAUSE`, `DEPOSIT_REFUND_VS_FORFEITURE`, `NOTICE_PERIOD_CONFLICT`, `RENT_ESCALATION_CAP_VIOLATION`, `LATE_FEE_CAP_VIOLATION`).
  - ALWAYS scope the solver to the overlapping witness scenario (e.g., fix `exit_month == m_start` when `m_start < m_lock`) to avoid false `SAT` results from `Implies()`.
- **Mode B (`z3.Optimize` & `What-If`):** **NEVER** add mutually contradictory equalities (e.g., `refund_ratio == 1.0` and `refund_ratio == 0.0`) into `z3.Optimize()`. Doing so returns `unsat` and crashes `opt.model()`.
  - Instead, model `total_loss` using deterministic worst-case expressions (`If(...)` / `max` of active penalties, forfeitures, and late fees) so `opt.check()` ALWAYS evaluates to `sat`.
- **Safe `RatNumRef` Casting:** NEVER call `float(val)` directly on a Z3 `Real` model value. ALWAYS use a `z3_real_to_float(val)` helper (`numerator_as_long() / denominator_as_long()`).

### Rule 4: Citation-First & No Guessing
- Every extracted rule in `TenancyContractIR` MUST include a `ClauseRef` (`clause_id`, `page_number`, `quote`).
- Missing fields in the contract MUST remain `None`. NEVER invent default numbers (e.g., do not assume 30 days notice or 2 months deposit if not stated).
- Ambiguous, non-quantifiable clauses MUST be routed to `unverified_ambiguous_clauses`.

### Rule 5: Graceful Degradation (Demo-Proof UI)
- NEVER allow raw Python tracebacks to appear in the Streamlit UI (`app.py`).
- Wrap PDF parsing, LLM calls, and Z3 execution in clean `try/except` blocks with user-friendly status messages.
- In `src/llm_client.py`, enforce Pydantic validation with a **Self-Correction Retry Loop (max 2 retries)** that feeds the `ValidationError` message back to the LLM.
- Track and return `llm_input_tokens`, `llm_output_tokens`, `llm_latency_ms`, and `z3_solve_time_ms` on every run.

---

## 3. Tech Stack & Coding Standards
- **Python Version:** Python 3.12 (Windows compatible, CPU-only).
- **Approved Libraries:** `streamlit`, `pydantic>=2.0`, `z3-solver`, `pymupdf` (`fitz`), `google-genai`, `pandas`, `plotly`, `pytest`, `python-dotenv`. Do NOT add heavy dependencies (e.g., LangChain, PyTorch, spaCy large models) unless explicitly requested.
- **LLM Client:** Default to `google-genai` SDK with `gemini-2.5-flash` configured via `.env` (`GEMINI_API_KEY`, `MODEL_NAME`). Use native Structured Outputs (`response_mime_type="application/json"`, `response_schema=TenancyContractIR`).
- **Typing & Style:**
  - Use strict Python type hints and Pydantic v2 models (`model_validate_json`, `model_dump`).
  - Keep functions small, modular, and pure where possible.
  - Use `pathlib.Path` for all file paths (cross-platform Windows/Linux safety).

---

## 4. Module Boundaries & File Ownership
Strictly respect the repository layout defined in `PROJECT_SPEC.md`:
- `src/config.py`: Environment variables and global constants only.
- `src/schemas.py`: Single source of truth for ALL Pydantic Input/Output models. Do not duplicate schemas in other files.
- `src/pdf_parser.py`: Page-by-page text extraction using `fitz` (PyMuPDF), preserving page numbers.
- `src/pii_shield.py`: Layer 1 local regex/rule masking, Session Vault, and local re-hydration.
- `src/llm_client.py`: Thin wrapper around `google-genai` with Structured Outputs, retry loop, and token/latency metering.
- `src/formalizer.py`: Layer 2 system prompt and extraction logic calling `llm_client.py`.
- `src/z3_engine.py`: Layer 3 deterministic Z3 compiler (Mode A `Solver`, Mode B `Optimize`, and `simulate_what_if`).
- `src/explainer.py`: Layer 4 plain-English risk formatter and polite redline/negotiation email drafter.
- `src/tools.py`: Exports the 5 core pipeline functions (`run_pii_shield`, `extract_contract_ir`, `run_z3_verification`, `simulate_what_if`, `draft_redline_email`) with clean docstrings and type hints for modular Agent/MCP readiness.
- `app.py`: Streamlit UI ONLY (4 Tabs + Sidebar). No Z3 math or regex logic inside `app.py`.

---

## 5. Strict Phased Execution Workflow
**NEVER implement multiple phases at once.** Only build the phase explicitly requested by the user:

1. **Phase 1 (Deterministic Core):** `src/config.py`, `src/schemas.py`, `src/pii_shield.py`, `src/z3_engine.py`, `tests/test_pii_shield.py`, `tests/test_z3_engine.py`.
   - *Exit Gate:* `pytest` passes 100% with real Z3 `unsat_core` assertions and PII allowlist verification. No LLM API calls required.
2. **Phase 2 (Agentic Pipeline):** `src/pdf_parser.py`, `src/llm_client.py`, `src/formalizer.py`, `src/explainer.py`, `src/tools.py`.
   - *Exit Gate:* End-to-end CLI test passes on all 3 sample contracts in `data/samples/`.
3. **Phase 3 (Streamlit UI):** `app.py` (Sidebar + 4 Tabs: Cloud Payload Inspector, Formal Verification Report, Interactive What-If Simulator, Redline Assistant).
   - *Exit Gate:* App runs cleanly via `streamlit run app.py`; What-If sliders update in `<50ms` with 0 LLM calls.
4. **Phase 4 (Evaluation Benchmark):** `data/benchmark_set/` + `eval/run_benchmark.py`.
   - *Exit Gate:* Produces reproducible CSV/JSON comparing Pure LLM Baseline vs. ClauseProof (Recall/F1, Hallucination Rate, Token Usage, Latency).

---

## 6. Testing & Verification Rules
- Every unit test in `tests/test_z3_engine.py` MUST test both **positive cases** (actual `unsat_core` returned with exact `clause_id` labels) and **negative cases** (clean contract returns `VERIFIED_CLEAN` with 0 conflicts).
- `tests/test_z3_engine.py` MUST include a regression test verifying that `z3.Optimize()` and `simulate_what_if()` do **NOT** crash when given a contract containing conflicting clauses.
- `tests/test_pii_shield.py` MUST verify that PII entities are masked AND financial/temporal numbers (`HKD 15,000`, `30 days`, `Clause 4.2`) remain untouched.
- Never fake or weaken a test to make `pytest` pass. Fix the underlying logic.