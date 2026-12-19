# Independent Public Real-World Lease Evaluation (Phase 5C Single-Model Re-Eval)

- **Frozen Code Commit:** `4be8937` (`4be8937c909acb5ddae73d470f7827c8dda9cc6a`)
- **Model Requested / Used:** `gemini-3.5-flash-lite` (`models_used=['gemini-3.5-flash-lite']`, `failover_disabled=True`)
- **Ground Truth (Untouched):** [`eval/public_independent_ground_truth.json`](eval/public_independent_ground_truth.json) (SHA-256: `650b80c629ce6659...`)
- **Evaluated At (UTC):** `2026-12-19T12:34:00.226861+00:00`

## View A — Strict Raw Label Match (Against Untouched `a3ac967` Labels)

- **Completed Without Pipeline Error:** `17/17` (`0` errors)
- **Zero-False-Conflict Rate:** `17/17` (`0` false `CRITICAL_CONFLICT` alarms)
- **Raw Exact Status Match:** `0/17` (`0.0%`)
  *(Note: The original `a3ac967` ground-truth file only had labels `VERIFIED_CLEAN` / `FINANCIAL_TRAP_WARNING` before `INCOMPLETE_TEMPLATE` existed, so every blank template now honestly classified as `INCOMPLETE_TEMPLATE` counts as a non-match under View A.)*

## View B — Stratified Breakdown (Filled Leases vs. Unfilled Blank Templates)

| Stratum | Count | Key Metric | Result |
| :--- | :---: | :--- | :---: |
| **Filled Public Leases** (`PUB-01, PUB-17`) | 2 | Exact status match / False conflicts / Statutory false traps | `0/2` / `0` / `2` |
| **Unfilled Blank Templates** (`PUB-02, PUB-03, PUB-04, PUB-05, PUB-06, PUB-07, PUB-08, PUB-09, PUB-10, PUB-11, PUB-12, PUB-13, PUB-14, PUB-15, PUB-16`) | 15 | `INCOMPLETE_TEMPLATE` detected / False conflicts / Pipeline errors | `15/15` / `0` / `0` |
| **Commercial Trap Templates** | 3 | Surfaced non-zero trap or ambiguous clause findings | `1/3` |

## Per-Document Results

| ID | Document | Pages | Expected (Untouched) | Predicted | Raw Match | False Conflict | Stratum | Model & Counts |
| :--- | :--- | :---: | :--- | :--- | :---: | :---: | :--- | :--- |
| `PUB-01` | `rvd_sdu_filled_sample.pdf` (Hong Kong SAR) | 12 | `VERIFIED_CLEAN` | `FINANCIAL_TRAP_WARNING` | DIFF | no | FILLED | `gemini-3.5-flash-lite` · 0C/0T/1A |
| `PUB-02` | `rvd_sdu_blank_template.pdf` (Hong Kong SAR) | 12 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/1A |
| `PUB-03` | `hku_clic_diy_tenancy_en.pdf` (Hong Kong SAR) | 9 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/4A |
| `PUB-04` | `bc_gov_rtb1.pdf` (British Columbia, Canada) | 6 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/3A |
| `PUB-05` | `nz_tenancy_redirect.pdf` (New Zealand) | 26 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/1A |
| `PUB-06` | `qld_rta_18a_redirect.pdf` (Queensland, Australia) | 12 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/0A |
| `PUB-07` | `manitoba_form1_redirect.pdf` (Manitoba, Canada) | 4 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/1T/2A |
| `PUB-08` | `manitoba_form1_1_redirect.pdf` (Manitoba, Canada) | 9 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/1T/3A |
| `PUB-09` | `ucdavis_aggie_lease.pdf` (California, USA) | 14 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/1A |
| `PUB-10` | `leap_residential_lease.pdf` (Ohio, USA) | 5 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/2A |
| `PUB-11` | `puget_sound_redirect.pdf` (Washington, USA) | 4 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/3A |
| `PUB-12` | `bristol_uni_redirect.pdf` (United Kingdom (Bristol)) | 8 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/2A |
| `PUB-13` | `collegiate_ac_uk.pdf` (United Kingdom) | 11 | `FINANCIAL_TRAP_WARNING` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/3A |
| `PUB-14` | `rebny_nyc_lease.pdf` (New York, USA) | 6 | `VERIFIED_CLEAN` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/1A |
| `PUB-15` | `austerberry_uk_ast.pdf` (United Kingdom) | 20 | `FINANCIAL_TRAP_WARNING` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/0A |
| `PUB-16` | `toolkit_uk_ast.pdf` (United Kingdom) | 3 | `FINANCIAL_TRAP_WARNING` | `INCOMPLETE_TEMPLATE` | DIFF | no | TEMPLATE | `gemini-3.5-flash-lite` · 0C/0T/0A |
| `PUB-17` | `s3_uk_ast.pdf` (United Kingdom) | 22 | `VERIFIED_CLEAN` | `FINANCIAL_TRAP_WARNING` | DIFF | no | FILLED | `gemini-3.5-flash-lite` · 0C/0T/2A |
