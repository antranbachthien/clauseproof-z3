# ClauseProof (`clauseproof_z3`)

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render%20Docker%20(React%20%2B%20FastAPI)-047857?logo=render&logoColor=white)](https://clauseproof-z3.onrender.com)
[![GitHub Repo](https://img.shields.io/badge/GitHub-clauseproof--z3-181717?logo=github)](https://github.com/antranbachthien/clauseproof-z3)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Z3 SMT Solver](https://img.shields.io/badge/Formal%20Verification-Z3%20v5.5.0-B91C1C)](https://github.com/Z3Prover/z3)

**Neuro-Symbolic Residential Tenancy Verifier — Local PII Masking, Formal Z3 UNSAT Proofs, and 0-Token What-If Simulation**

ClauseProof is a Neuro-Symbolic AI agent built for the **Hong Kong AI Agents Challenge (Open Track — Student Group)** built around one clear division of labor: **LLM reads, deterministic code calculates, Z3 produces traceable proofs.** Auditing multi-page English residential tenancy agreements, ClauseProof masks structured personal identifiers locally before any cloud call, extracts a strict citation-backed Intermediate Representation (`TenancyContractIR`), computes all piecewise arithmetic deterministically (`0` marginal tokens), proves multi-clause contradictions with machine-checked Z3 `UNSAT` cores (`core.minimize=True`), and powers an instant `<1 ms`, `0-token` What-If simulator and locally rehydrated redline email drafter.

---

## Live Demo

Try the deployed **React + FastAPI + Z3** Editorial LegalTech web application directly in your browser:

👉 **[Launch ClauseProof Live Demo (Render Docker — React + FastAPI)](https://clauseproof-z3.onrender.com)**  
*(Hosted on Render Free Tier — first load after 15 minutes of inactivity takes ~30–50 seconds to wake up. Health endpoint: [`/api/health`](https://clauseproof-z3.onrender.com/api/health). Legacy Streamlit prototype: [Streamlit Cloud](https://clauseproof-z3-dx9pkbno5z5tfpz5uqzwy4.streamlit.app/).)*  
*(**Gemini Free-Tier Quota Protection:** The 3 built-in Hong Kong samples run **independently of Gemini's daily API quota (`0` cloud calls)** using SHA-256-verified pre-extracted Gemini IR snapshots in [`data/samples/cached_ir/`](data/samples/cached_ir/), while **Layer 1 Local PII Shield**, **Layer 3 Z3 v5.5.0 proofs + What-If**, and **Layer 4 Redline Email** execute live on CPU on every run. Uploading any custom `.pdf`/`.txt` contract or clicking **`Re-run Z3 Audit`** executes live Gemini extraction via a 4-model failover chain, and judges can also set their own API key in **Settings (BYOK)**.)*

**4-Step User Journey:**
1. **Upload or Pick a Built-In Hong Kong Sample:** Drop an English `.pdf`/`.txt` tenancy agreement or click one of 3 built-in Hong Kong lease samples (`Sample 1: Conflicting Break Clause & Deposit Trap`, `Sample 2: Hidden Auto-Renewal & Uncapped Late Fee`, or `Sample 3: Clean Fair Standard Lease`).
2. **Mask Locally & Prove with Z3:** Layer 1 masks structured PII locally on-device; Layer 2 loads the SHA-256-verified bundled IR snapshot for built-in samples (`0` quota) or extracts a live typed `TenancyContractIR` via Gemini (`gemini-3.5-flash-lite` primary with 4-model failover `gemini-3.1-flash-lite` → `gemini-3.8-flash` → `gemini-4-hydrogen`) guarded by `check_ir_completeness()`; Layer 3 proves `UNSAT` conflicts and worst-case financial exposure in Z3.
3. **Explore Interactive 0-Token What-If Curves:** Switch to **Tab 2 (`What-If Simulator`)** and drag `Exit Month`, `Notice Given`, and `Rent Delay` sliders for instant `<1 ms` CPU recalculations and 12-month financial impact curves at **`0` marginal LLM tokens**.
4. **Audit Privacy & Export Locally Rehydrated Redline:** Inspect **Tab 3 (`Privacy & Audit`)** to see exact masked cloud tokens and structured IR JSON, then use **Tab 4 (`Redline Email`)** to toggle browser-only PII rehydration (`0` network calls) and export a polite, clause-cited landlord negotiation draft.

---

## Architecture: 4-Layer Neuro-Symbolic Air-Gap

```mermaid
flowchart LR
    A["PDF / TXT Contract"] --> B["Layer 1: Local PII Shield<br/>(On-Device PyMuPDF + 6-Class Regex Vault)"]
    B -->|"PIIResult.masked_text Only"| C["Layer 2: Gemini Formalizer<br/>(Structured Outputs + Completeness Guard)"]
    C -->|"Validated TenancyContractIR JSON"| D["Layer 3: Deterministic Z3 SMT Engine<br/>(UNSAT Core + Optimize + 0-Token What-If)"]
    D -->|"Proofs, Traps & Exact Math"| E["Layer 4: Explainer & Redline Drafter<br/>(Split-View Citations + Browser Rehydration)"]
```

- **Local PII Shield (`src/pii_shield.py`):** Indexes pages (`[PAGE N]`) via PyMuPDF and deterministically masks 6 structured categories (`PERSON`, `ID_NUMBER`, `PHONE`, `EMAIL`, `BANK_ACCOUNT`, `ADDRESS`) while allowlisting currency figures (`HKD`), percentages (`%`), durations, and clause citations. Caught **`100/100`** structured entities in the synthetic benchmark and **`2/2`** HKIDs on the official HKSAR RVD sample; honest real-PDF auditing also surfaced multi-line PDF table cells missed by regex (`3/8` caught on RVD 12p), motivating Phase-2 local NER (`Microsoft Presidio / spaCy`).
- **Typed Formalization, Blank-Template Detection & Completeness Guard (`src/formalizer.py`, `src/llm_client.py`):** Enforces a type-checked `PIIResult` boundary so raw text cannot reach Gemini. Built-in demo samples use SHA-256-verified bundled IR snapshots in `data/samples/cached_ir/` (`0` quota), while custom uploads and `Re-run Z3 Audit` run live across a 4-model Gemini failover chain (`gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-3.8-flash` → `gemini-4-hydrogen`) on transient `503`/`504`/`429` errors (or strictly single-model via `disable_failover=True` for reproducible benchmarks). A deterministic blank-template detector (`detect_unfilled_template()`) distinguishes unfilled `$___` / `HK$____` / `{Placeholder}` templates from filled leases before `check_ir_completeness()` (`IRCompletenessError`) fires, preventing false crashes on nearby ancillary fees (`$25`, `$50`, `$100`) while keeping strict rent/deposit completeness enforcement on filled leases.
- **Deterministic Z3 SMT Verification & Wired Minimal UNSAT Core (`src/z3_engine.py`):** Compiles extracted JSON directly into Microsoft Z3 (`z3-solver v5.5.0`) — **never asking the LLM to generate or execute Z3/Python code** — proving 5 formal `UNSAT` contradiction classes (`LOCK_IN_VS_BREAK_CLAUSE`, `DEPOSIT_REFUND_VS_FORFEITURE`, `NOTICE_PERIOD_CONFLICT`, `RENT_ESCALATION_CAP_VIOLATION`, `LATE_FEE_CAP_VIOLATION`). `verify_contract()` invokes `extract_minimal_unsat_core()` (`core.minimize=True`) directly in the main pipeline, isolating genuine 2- and 3-clause minimal unsatisfiable cores (e.g., symbolic `monthly_rent × daily_% × cap` interactions) into `VerificationReport.minimal_unsat_core_labels`, `ConflictFinding.z3_formal_proof`, and `[CORE]` SMT audit logs. Layer 3 also enforces statutory guards (excluding annual central-bank base-rate interest from daily `%` late-fee traps, statutory periodic rollovers from lock-in traps, and asymmetric breach remedies from notice conflicts) and returns a dedicated **`INCOMPLETE_TEMPLATE`** status when unfilled templates contain unchosen mutually exclusive options.
- **Citation-Backed UI & Browser Rehydration (`api.py`, `app.py`, `frontend/`, `src/explainer.py`):** Split-View React + TypeScript + Recharts workspace (plus legacy Streamlit prototype) supporting all 4 verdict statuses (`CRITICAL_CONFLICT`, `FINANCIAL_TRAP_WARNING`, `VERIFIED_CLEAN`, and neutral slate-amber `INCOMPLETE_TEMPLATE`), click-to-scroll clause highlighting, `PII Masked ↔ Original` local toggle, browser-memory-only PII rehydration, and dual HTTP 400 raw-PII blocking gates on optional cloud email polishing (`POST /api/redline/polish`).

---

## Empirical Validation (Dual-Model Benchmark & Real Public HK PDFs)

### 1. Controlled 10-Lease Author-Constructed Synthetic Suite (30 What-If Queries, `temperature=0.0`)

*(Note on scope: All `100.0% (10/10)` accuracy figures below apply **strictly to these 10 author-constructed controlled benchmark leases**, NOT to unedited real-world public PDF templates — see Section 3 for the independent 17-PDF evaluation.)*

We evaluate head-to-head against a Pure LLM baseline on an **author-constructed synthetic benchmark of 10 multi-page English tenancy contracts** (4 conflict, 3 trap, 3 clean; 30 What-If queries). Alongside **Run v1** (`gemini-4-hydrogen` pre-guard) and **Run v2** (`gemini-3.5-flash-lite` post-guard), we also executed a **fair same-model Post-Guard ablation (`Run v3`, `gemini-4-hydrogen` with `check_ir_completeness()`)** to eliminate model-vs-guard confounding:

| Metric | Pure LLM (`gemini-4`) | ClauseProof v1 (`gemini-4`, Pre-Guard) | ClauseProof v3 (`gemini-4`, Post-Guard) | Pure LLM v2 (`3.5-flash-lite`) | ClauseProof v2 (`3.5-flash-lite`, Guard) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Status Accuracy** | **100.0% (10/10)** | 90.0% (9/10) | **100.0% (10/10)** | **100.0% (10/10)** | **100.0% (10/10)** |
| **Conflict Precision / Recall / F1** | **100 / 100 / 100%** | 100 / 81.8 / 90.0% | **100 / 100 / 100%** | 100 / 100 / 100% | **100 / 100 / 100%** |
| **Clean-Lease False Positive Rate** | 0.0% (0/3) | 0.0% (0/3) | **0.0% (0/3)** | 0.0% (0/3) | 0.0% (0/3) |
| **Worst-Case Exposure Exact (±HKD 1)** | 60.0% (6/10) | 90.0% (9/10) | **100.0% (10/10)** | 10.0% (1/10) | **100.0% (10/10)** |
| **What-If Math Exact (30 Queries)** | 80.0% (24/30) | 93.3% (28/30) | **100.0% (30/30)** | 43.3% (13/30) | **100.0% (30/30)** |
| **What-If Legal Termination (30 Queries)** | **100.0% (30/30)** | 96.7% (29/30) | **100.0% (30/30)** | 96.7% (29/30) | **100.0% (30/30)** |
| **Marginal What-If Tokens (30 Queries)** | 15,108 tok | **0 tok** | **0 tok** | 13,491 tok | **0 tok** |
| **Upfront Avg Tokens / Break-Even** | 1,989.9 tok | 3,614.0 tok (~3.2 Q) | 4,344.2 tok (~3.9 Q) | 1,611.2 tok | 2,401.1 tok (~1.8 Q) |
| **API Cost per Audit (`flash-lite` USD/HKD)** | — | — | — | `$0.001` base (+linear) | **`HKD 0.022`** (`$0.0028`) |
| **Benchmark PII Sent to Cloud** | 100 / 100 | **0 / 100** | **0 / 100** | 100 / 100 | **0 / 100** |
| **Initial 1-Time Audit Latency (LLM + Z3)** | 14.94 s | **12.02 s** (11.76s + 0.27s) | 23.02 s (22.29s + 0.73s) | 18.76 s\* | 26.74 s\* (incl. 503 retries) |
| **Post-Extract What-If Latency (3 Queries)** | 9,759.0 ms | **0.157 ms** | **0.380 ms** | 13,734.4 ms | **0.969 ms** |

*\*Run v2 (`2026-12-15 UTC`) latency includes live `503` backoff retries. Raw JSON/Markdown logs: Run v1 [`benchmark_results.json`](eval/results/benchmark_results.json), Run v3 same-model Post-Guard [`benchmark_v3_gemini4_postguard.json`](eval/results/benchmark_v3_gemini4_postguard.json) & [`benchmark_v3_gemini4_postguard_summary.md`](eval/results/benchmark_v3_gemini4_postguard_summary.md). Paid-tier cost on `gemini-3.5-flash-lite` (`$0.30/1M` in, `$2.50/1M` out @ `7.80 HKD/USD`) = **`HKD 0.022/audit`** (`HKD 0.014` on `3.1-flash-lite`, **`HKD 0.00`** marginal What-If).*

#### Same-Model Ablation & Honest Error Analysis
- **Model-Size Decoupling:** Moving from `gemini-4-hydrogen` to lightweight failover model `gemini-3.5-flash-lite` caused Pure LLM worst-case exposure exactness to drop from `60.0%` to **`10.0% (1/10)`**, whereas delegating calculation to deterministic code preserved exactness (**`100.0%`** Post-Guard on both `gemini-4` v3 and `flash-lite` v2).
- **Same-Model Guard Proof (Confounding Removed):** ClauseProof's sole v1 miss (`C02_conflict_rent_cap_and_late_cap`) came from Layer 2 emitting a `47`-token empty IR (`0` rules). Re-running the **exact same `gemini-4-hydrogen` model** with `check_ir_completeness()` enabled (`Run v3`, frozen commit `300bda4`) recovered `C02` to `HKD 9,800` and lifted `gemini-4` scores to **`100.0% (10/10)`** Status, **`100%`** Conflict F1, **`100%`** Exposure Exact, and **`100% (30/30)`** What-If Math.

### 2. Targeted HK Public-Document Validation (RVD + Team-Filled / Rider-Injected CLIC)

Evaluated on 3 targeted Hong Kong public tenancy documents (`gemini-3.5-flash-lite`, `2026-12-15 UTC`; note that **OOD-2 uses a team-filled template** and **OOD-3 injects a synthetic Page-9 rider**, while the 10-lease benchmark above is author-built synthetic):

| Audit ID | Document Construction & Source | Verdict & Z3 Solve Time | Honest PII Audit (v1 Regex) |
| :--- | :--- | :--- | :--- |
| **OOD-1** | **HKSAR Housing Bureau / RVD** Official Part IVA Regulated Tenancy Sample (`rvd.gov.hk`, 12p, **unedited untouched**) | **`VERIFIED_CLEAN`** (`71.0 ms` Z3, `0` false positives; extracted `HKD 5,000/mo`, `24m`, `1m` dep) | **`3/8`** caught (`2/2` HKIDs & flat address); 5 names/phones split across multi-line PDF table rows missed → Phase-2 local Presidio NER |
| **OOD-2** | **HKU Faculty of Law CLIC** Official DIY Template (`clic.org.hk`, 9p, **filled by team with fair 24m terms**) | **`VERIFIED_CLEAN`** (`164.8 ms` Z3, `0` false positives; extracted `HKD 18,500/mo`, `24m`, `2m` dep) | **`5/5`** masked cleanly (names, HKIDs, address) |
| **OOD-3** | **HKU Faculty of Law CLIC** Template (9p) + **1 author-injected Conflicting Page-9 Rider** | **`CRITICAL_CONFLICT`** (`123.5 ms` Z3; `3/3` UNSAT proofs: Lock-In, Deposit, Notice; exact **`HKD 55,500.00`** exposure) | **`5/5`** masked cleanly |

### 3. Independent Unedited Public Real-World Lease Evaluation (`N = 17` PDFs, Pre-Fix vs. Phase 5C Single-Model Re-Eval)

To test real-world generalization without any author edits or injected clauses, we collected **17 unedited English residential tenancy PDFs** published by governments, universities, and real estate boards across Hong Kong (`3`: RVD filled, RVD blank, HKU CLIC blank), Canada (`3`: BC RTB-1, Manitoba Form 1 & 1.1), New Zealand (`1`), Australia (`1`: QLD Form 18a), the UK (`5`: Univ. of Bristol, Collegiate AC, Austerberry AST, Toolkit AST, GOV.UK Model AST), and the US (`4`: UC Davis, LEAP Legal Aid, Puget Sound, REBNY NYC).

> **Pre-Registration & Audit Transparency Note:** In git history, commit `a3ac967` (`2026-12-17`) co-committed both the original ground-truth file [`eval/public_independent_ground_truth.json`](eval/public_independent_ground_truth.json) (internal timestamp `2026-12-17T14:27:00Z`) and the baseline results [`eval/results/public_independent_eval.json`](eval/results/public_independent_eval.json) (`14:31:35Z`). For Phase 5C, **zero labels were modified** (`git diff eval/public_independent_ground_truth.json` is empty, SHA-256 `650b80c629ce6659...`), all code fixes were committed **first** (`4be8937`), and the re-evaluation ran strictly on a **single model** (`gemini-3.5-flash-lite`, `--disable-failover`, asserted programmatically via [`eval/run_public_eval.py`](eval/run_public_eval.py)).

| Metric (17 Unedited Public PDFs) | Pre-Fix Baseline (`300bda4`, Mixed Failover) | Phase 5C Single-Model (`4be8937`, `gemini-3.5-flash-lite`, `--disable-failover`) |
| :--- | :---: | :---: |
| **Pipeline Completion (No Crash)** | `11 / 17` (`6` errors) | **`17 / 17` (`0` errors)** |
| **Zero-False-Conflict Rate** | `15 / 17` (88.2%, `2` false conflicts) | **`17 / 17` (100.0%, `0` false conflicts)** |
| **View A — Strict Raw Match (vs. Untouched `a3ac967` Labels)** | `5 / 17` (29.4%) | `0 / 17` (0.0%)\* |
| **View B — Unfilled Blank Templates (`INCOMPLETE_TEMPLATE`)** | *status did not exist* | **`15 / 15` detected (`0` crashes, `0` false conflicts)** |
| **View B — Filled Statutory Leases (`PUB-01`, `PUB-17`)** | `0 / 2` exact (`2` traps on `PUB-17`, wrong `HKD`) | `0 / 2` exact (**`0` Z3 traps**, **`0` conflicts**, `PUB-17` currency fixed to `GBP`, residual `1A`/`2A` ambiguous flags\*\*) |
| **Commercial Trap Templates (`PUB-13`, `PUB-15`, `PUB-16`)** | `3 / 3` matched `FINANCIAL_TRAP_WARNING` | `1 / 3` surfaced non-zero ambiguous findings (`PUB-13`: `3A`; `PUB-15`/`PUB-16`: `0T/0A`)\*\* |

*\*View A transparency: The untouched `a3ac967` label file only contains `VERIFIED_CLEAN` and `FINANCIAL_TRAP_WARNING` (it predates the `INCOMPLETE_TEMPLATE` status). Because all 15 blank real-world forms are now honestly classified as `INCOMPLETE_TEMPLATE` instead of guessing on blank `$___` / `{Placeholder}` fields, strict raw string match against `a3ac967` reads `0/17` by construction.*  
*\*\*Honest residual analysis (frozen commit `4be8937`, no post-hoc test-set tuning): (1) On `PUB-01` (RVD filled HK sample), Z3 produced `0C/0T` and only `1A` (`Third Schedule (f)` literally prints `"*Not Applicable / The Tenant shall be entitled to terminate..."` without visual strikethrough text); (2) On `PUB-17` (UK Model AST), Layer 3 guards eliminated both prior Z3 traps (`£480` annual BoE base-rate interest & `£24,000` Housing Act 1988 s.5(2) statutory periodic rollover) and fixed currency to `GBP`, leaving `0C/0T/2A` on conditional Section F break clauses (`F1.1`, `F5.1`); (3) On blank Manitoba templates `PUB-07`/`PUB-08`, `find_worst_case_traps()` still noted `1T` (`$60.00`) for their self-capped statutory `$100` late fee because `monthly_rent == 0`; (4) Blank commercial specimens `PUB-15`/`PUB-16` were classified `INCOMPLETE_TEMPLATE` with `0T/0A` after annual base-rate interest was excluded from daily `%` late-fee traps.*

*Raw artifacts preserved for auditability: Pre-fix [`public_independent_eval.json`](eval/results/public_independent_eval.json) & [`public_independent_eval_summary.md`](eval/results/public_independent_eval_summary.md) | Phase 5C single-model [`public_independent_eval_v2_flash_lite.json`](eval/results/public_independent_eval_v2_flash_lite.json) & [`public_independent_eval_v2_flash_lite_summary.md`](eval/results/public_independent_eval_v2_flash_lite_summary.md).*

---

## Local Quickstart

### 1. Run the React + FastAPI Split-View App (Recommended — Matches Live Demo)

#### Windows (PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY, MODEL_NAME=gemini-3.5-flash-lite, FALLBACK_MODEL_NAME=gemini-3.1-flash-lite

# Build React frontend once
Set-Location frontend
npm install
npm run build
Set-Location ..

# Run all 60 automated backend tests
.venv\Scripts\python.exe -m pytest -v

# Start unified FastAPI + React SPA server on http://127.0.0.1:7860
.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 7860
```

#### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with GEMINI_API_KEY, MODEL_NAME, and FALLBACK_MODEL_NAME

(cd frontend && npm install && npm run build)
pytest -v
uvicorn api:app --host 127.0.0.1 --port 7860
```

### 2. Reproduce the Controlled 10-Contract Benchmark
```powershell
.venv\Scripts\python.exe eval\run_benchmark.py
```

### 3. Legacy Streamlit Prototype (Optional)
```powershell
.venv\Scripts\python.exe -m streamlit run app.py
```

---

## Docker & Render Deployment

This repository includes a multi-stage [`Dockerfile`](Dockerfile) (`node:22-slim` frontend build + lean `python:3.12-slim` runtime using [`requirements-docker.txt`](requirements-docker.txt) with `libgomp1` for Z3) and a one-click [`render.yaml`](render.yaml) Render Blueprint (`runtime: docker`, `plan: free`, `region: singapore`, `healthCheckPath: /api/health`):

```bash
docker build -t clauseproof-z3 .
docker run -p 7860:7860 -e GEMINI_API_KEY="your_key" clauseproof-z3
```

---

## Modular Domain-Pack Architecture & Roadmap

ClauseProof separates shared infrastructure from vertical-specific verification modules:
- **Reused Core Infrastructure:** PyMuPDF page indexing, local PII vault & redaction layer, fault-tolerant Gemini retry/failover client, Split-View citation UI, and browser-only PII rehydration.
- **Per-Vertical Domain Pack:** Domain Pydantic IR schema, tailored extraction prompt, deterministic Z3 rule compiler, and plain-language explainer/redline templates.

**Planned Semi-Final & Final Milestones (Jan–Mar 2027):**
1. **Local NER Privacy Upgrade:** Integrate on-device `Microsoft Presidio / spaCy` alongside regex to close multi-line PDF table gaps (such as RVD table rows) with zero cloud dependency.
2. **Bilingual Hong Kong Leases + Local OCR:** Support Traditional Chinese / English bilingual leases and scanned landlord PDFs locally.
3. **Next 2 Priority Domain Packs:** Commercial Leases and Employment Contracts.

---

## Originality & Resource Disclosure

Per the **Hong Kong AI Agents Challenge Participant Handbook** disclosure guidelines, we proactively document all models, APIs, code, datasets, and external tools used in ClauseProof:

- **Models & External APIs:**
  - **Google Gemini API (`google-genai` SDK):** `gemini-3.5-flash-lite` (live runtime primary) with automatic 4-model failover across `gemini-3.1-flash-lite`, `gemini-3.8-flash`, and `gemini-4-hydrogen` (`temperature=0.0`, native Structured Outputs); `gemini-4-hydrogen` (Run v1 pre-guard & Run v3 post-guard) and `gemini-3.5-flash-lite` (Run v2) in the controlled evaluation suite.
- **Pre-Existing Open-Source Code, Libraries & External Tools:**
  - **Core Verification & Backend:** `z3-solver v5.5.0` (Microsoft Research, MIT), `PyMuPDF` (`pymupdf`), `Pydantic v2`, `FastAPI`, `Uvicorn`, `python-dotenv`, `pytest`.
  - **Frontend & Infrastructure:** `React`, `TypeScript`, `Tailwind CSS`, `Recharts`, `Lucide React`, `Docker`, and `Render` Free Tier (web hosting).
- **Data Sources & Privacy Hygiene:**
  - **Author-Constructed Synthetic Samples & Benchmark (`data/samples/`, `eval/benchmark_dataset.py`):** 3 built-in Hong Kong tenancy samples (plus SHA-256-verified pre-extracted IR snapshots in `data/samples/cached_ir/` for quota-free sample testing) and 10 synthetic benchmark leases (`30` What-If queries). All names, HKIDs, phones, emails, bank accounts, and street addresses in synthetic leases are 100% fabricated.
  - **Public Out-of-Distribution & Independent Unedited PDFs:** 3 targeted HK documents (untouched RVD Part IVA sample, team-filled HKU CLIC template, CLIC + injected Page-9 rider) plus **17 unedited public government/university/commercial residential lease PDFs** evaluated without modification: pre-fix baseline ([`eval/results/public_independent_eval.json`](eval/results/public_independent_eval.json)) and Phase 5C strictly single-model re-evaluation on frozen commit `4be8937` ([`eval/results/public_independent_eval_v2_flash_lite.json`](eval/results/public_independent_eval_v2_flash_lite.json)).
- **New Competition Outputs, Author Attribution & AI-Assisted Development:**
  - **Newly Built for Competition:** All system architecture, neuro-symbolic air-gap guardrails (`PROJECT_SPEC.md`, `project_context_technical_spec.md`), the 4-layer verification engine (`src/`), FastAPI service (`api.py`), Split-View React workspace (`frontend/`), evaluation harnesses (`eval/`), **60 automated `pytest` tests** (`tests/`), and **3 frontend TypeScript service tests** (`frontend/src/services/clauseproofService.test.ts`) were designed and built from scratch for the **Hong Kong AI Agents Challenge (Round 1 — Open Track, Student Group)** by **Tran Bach Thien An** (**Team Vietdracode**, Solo Student Member, University of Economics and Law — VNU-HCM).
  - **AI-Assisted Workflow:** Implementation, code refactoring, and documentation were **AI-assisted** using **Google Antigravity** coding agents operating strictly under the author's architectural specifications, privacy boundaries, and test verification gates.

---

## Privacy Governance & Non-Legal-Advice Disclaimer

- **HK PDPO (Cap. 486, Schedule 1) Design Principles:** ClauseProof's local masking architecture is engineered around **DPP1** (data minimization before external API transfer) and **DPP4** (protecting sensitive HKID/bank identifiers locally) — especially critical for estate agencies, property portals, university housing offices, and SaaS platforms acting as data users. This reflects a technical privacy-by-design architecture rather than formal legal certification.
- **Non-Legal-Advice Notice:** ClauseProof provides deterministic mathematical and logical consistency verification only. Its outputs, Z3 proofs, What-If calculations, and draft negotiation emails **do not constitute formal Hong Kong legal advice** and do not replace consultation with a qualified Hong Kong solicitor.
