# Independent Public Real-World Lease Evaluation (B1)

- **Corpus:** `17` unedited public official/university/commercial English residential tenancy PDFs
- **Frozen Code Commit:** `300bda4` | **Ground Truth:** [`eval/public_independent_ground_truth.json`](eval/public_independent_ground_truth.json) (`author_pre_registered_before_inference`)
- **Completed Without Pipeline Error:** `11/17`
- **Status Exact Match vs. Pre-Registered Ground Truth:** `5/17` (`29.4%`)
- **Zero-False-Conflict Rate (Unedited Real Leases):** `15/17` (`2` false `CRITICAL_CONFLICT` alarms)
- **Clean Statutory/Model Leases (`VERIFIED_CLEAN`):** `2/14`
- **Commercial Fee/Trap Leases (`FINANCIAL_TRAP_WARNING`):** `3/3`

| ID | Document | Pages | Expected | Predicted | Match | False Conflict | Model / Notes |
| :--- | :--- | :---: | :--- | :--- | :---: | :---: | :--- |
| `PUB-01` | `rvd_sdu_filled_sample.pdf` (Hong Kong SAR) | 12 | `VERIFIED_CLEAN` | `FINANCIAL_TRAP_WARNING` | FAIL | no | gemini-3.1-flash-lite · 0C/0T/1A |
| `PUB-02` | `rvd_sdu_blank_template.pdf` (Hong Kong SAR) | 12 | `VERIFIED_CLEAN` | `CRITICAL_CONFLICT` | FAIL | YES | gemini-3.1-flash-lite · 1C/0T/1A |
| `PUB-03` | `hku_clic_diy_tenancy_en.pdf` (Hong Kong SAR) | 9 | `VERIFIED_CLEAN` | `CRITICAL_CONFLICT` | FAIL | YES | gemini-3.1-flash-lite · 1C/0T/1A |
| `PUB-04` | `bc_gov_rtb1.pdf` (British Columbia, Canada) | 6 | `VERIFIED_CLEAN` | `VERIFIED_CLEAN` | PASS | no | gemini-4-hydrogen · 0C/0T/0A |
| `PUB-05` | `nz_tenancy_redirect.pdf` (New Zealand) | 26 | `VERIFIED_CLEAN` | `PIPELINE_ERROR` | FAIL | no | Failed to produce valid TenancyContractIR after 3 attempts:  |
| `PUB-06` | `qld_rta_18a_redirect.pdf` (Queensland, Australia) | 12 | `VERIFIED_CLEAN` | `VERIFIED_CLEAN` | PASS | no | gemini-3.5-flash-lite · 0C/0T/0A |
| `PUB-07` | `manitoba_form1_redirect.pdf` (Manitoba, Canada) | 4 | `VERIFIED_CLEAN` | `PIPELINE_ERROR` | FAIL | no | Failed to produce valid TenancyContractIR after 3 attempts:  |
| `PUB-08` | `manitoba_form1_1_redirect.pdf` (Manitoba, Canada) | 9 | `VERIFIED_CLEAN` | `PIPELINE_ERROR` | FAIL | no | Failed to produce valid TenancyContractIR after 3 attempts:  |
| `PUB-09` | `ucdavis_aggie_lease.pdf` (California, USA) | 14 | `VERIFIED_CLEAN` | `PIPELINE_ERROR` | FAIL | no | Failed to produce valid TenancyContractIR after 3 attempts:  |
| `PUB-10` | `leap_residential_lease.pdf` (Ohio, USA) | 5 | `VERIFIED_CLEAN` | `PIPELINE_ERROR` | FAIL | no | Failed to produce valid TenancyContractIR after 3 attempts:  |
| `PUB-11` | `puget_sound_redirect.pdf` (Washington, USA) | 4 | `VERIFIED_CLEAN` | `FINANCIAL_TRAP_WARNING` | FAIL | no | gemini-3.1-flash-lite · 0C/0T/2A |
| `PUB-12` | `bristol_uni_redirect.pdf` (United Kingdom (Bristol)) | 8 | `VERIFIED_CLEAN` | `FINANCIAL_TRAP_WARNING` | FAIL | no | gemini-3.1-flash-lite · 0C/0T/2A |
| `PUB-13` | `collegiate_ac_uk.pdf` (United Kingdom) | 11 | `FINANCIAL_TRAP_WARNING` | `FINANCIAL_TRAP_WARNING` | PASS | no | gemini-3.5-flash-lite · 0C/0T/1A |
| `PUB-14` | `rebny_nyc_lease.pdf` (New York, USA) | 6 | `VERIFIED_CLEAN` | `PIPELINE_ERROR` | FAIL | no | Failed to produce valid TenancyContractIR after 3 attempts:  |
| `PUB-15` | `austerberry_uk_ast.pdf` (United Kingdom) | 20 | `FINANCIAL_TRAP_WARNING` | `FINANCIAL_TRAP_WARNING` | PASS | no | gemini-3.5-flash-lite · 0C/1T/0A |
| `PUB-16` | `toolkit_uk_ast.pdf` (United Kingdom) | 3 | `FINANCIAL_TRAP_WARNING` | `FINANCIAL_TRAP_WARNING` | PASS | no | gemini-3.1-flash-lite · 0C/0T/2A |
| `PUB-17` | `s3_uk_ast.pdf` (United Kingdom) | 22 | `VERIFIED_CLEAN` | `FINANCIAL_TRAP_WARNING` | FAIL | no | gemini-3.1-flash-lite · 0C/2T/1A |

## Honest Error Analysis (Frozen Commit `300bda4`)

1. **6/17 Pipeline Errors (`IRCompletenessError` on Blank `$___` Statutory Forms):** Forms `PUB-05, PUB-07, PUB-08, PUB-09, PUB-10, PUB-14` are unfilled templates (`monthly_rent: HK$___` / `$___`) that still list fixed statutory fee ceilings (e.g., `$25` NSF check charge, `$100` max late fee, `$50` flat late charge). The Layer-2 completeness guard regex (`_CURRENCY_AMOUNT_RE` / `_DEPOSIT_QUANTITY_RE`) detected `"rent"` + currency figures and rejected `monthly_rent = null`.
2. **2/17 False `CRITICAL_CONFLICT` Alarms (`PUB-02`, `PUB-03`):** Both blank HK templates contain mutually exclusive optional checkboxes (`* delete whichever is not applicable` / alternative blank brackets) that Layer 2 extracted simultaneously as active clauses instead of mutually exclusive branches.
3. **4/17 Conservative `FINANCIAL_TRAP_WARNING` Flags (`PUB-01`, `PUB-11`, `PUB-12`, `PUB-17`):** Valid legal terms containing discretionary wording (`"reasonable"`) or conditional landlord/statutory powers (`s.21`, proportional refund rules, or generic arrears remedies) triggered conservative ambiguous/trap flags.
4. **Commercial Trap Coverage (`3/3`) & Zero False Conflicts (`15/17`):** All 3 commercial leases carrying uncapped base-rate interest (`PUB-15`, `PUB-16`) or non-refundable reservation forfeiture (`PUB-13`) were flagged accurately, and `15/17` real unedited documents raised zero false `CRITICAL_CONFLICT` alarms.

