import test from 'node:test';
import assert from 'node:assert/strict';
import {
  adaptSimulateResponse,
  adaptVerifyResponse,
  buildMaskedCloudPayload,
  formatHkd,
  getPiiCategorySummary,
  rehydrateText,
  type BackendVerifyResponse,
} from './clauseproofService';

const SAMPLE_VERIFY_PAYLOAD: BackendVerifyResponse = {
  document: {
    filename: 'sample_1_conflict_break_deposit.pdf',
    sample_id: 'sample_1_conflict_break_deposit',
    masked_text:
      '[PAGE 1]\nRESIDENTIAL TENANCY AGREEMENT\nLandlord: [PERSON_1]\n\n[PAGE 2]\nCLAUSE 4.1 - STRICT LOCK-IN PERIOD\nEarly termination before Month 12 is strictly prohibited.\n\nCLAUSE 4.2 - TENANT BREAK CLAUSE\nTenant may terminate starting from Month 6 with 30 days notice and 1 month penalty.',
    original_text:
      '[PAGE 1]\nRESIDENTIAL TENANCY AGREEMENT\nLandlord: David Wing-Kit Chan\n\n[PAGE 2]\nCLAUSE 4.1 - STRICT LOCK-IN PERIOD\nEarly termination before Month 12 is strictly prohibited.\n\nCLAUSE 4.2 - TENANT BREAK CLAUSE\nTenant may terminate starting from Month 6 with 30 days notice and 1 month penalty.',
    masked_pages: [
      {
        page_number: 1,
        text: 'RESIDENTIAL TENANCY AGREEMENT\nLandlord: [PERSON_1]',
      },
      {
        page_number: 2,
        text: 'CLAUSE 4.1 - STRICT LOCK-IN PERIOD\nEarly termination before Month 12 is strictly prohibited.\n\nCLAUSE 4.2 - TENANT BREAK CLAUSE\nTenant may terminate starting from Month 6 with 30 days notice and 1 month penalty.',
      },
    ],
    original_pages: [
      {
        page_number: 1,
        text: 'RESIDENTIAL TENANCY AGREEMENT\nLandlord: David Wing-Kit Chan',
      },
      {
        page_number: 2,
        text: 'CLAUSE 4.1 - STRICT LOCK-IN PERIOD\nEarly termination before Month 12 is strictly prohibited.\n\nCLAUSE 4.2 - TENANT BREAK CLAUSE\nTenant may terminate starting from Month 6 with 30 days notice and 1 month penalty.',
      },
    ],
    pii_map: [
      {
        placeholder: '[PERSON_1]',
        entity_type: 'PERSON',
        original_value: 'David Wing-Kit Chan',
        page_number: 1,
      },
    ],
    pii_summary: { PERSON: 1 },
  },
  ir: {
    contract_title: 'Residential Tenancy Agreement',
    terms: [
      {
        ref: { clause_id: 'Clause 1.1', page_number: 1, quote: 'HKD 18,000' },
        lease_duration_months: 12,
        monthly_rent: 18000,
        currency: 'HKD',
        security_deposit_months: 2,
        security_deposit_amount: 36000,
      },
    ],
    exit_rules: [],
    renewal_rules: [],
    late_payment_rules: [],
    unverified_ambiguous_clauses: [],
  },
  verification: {
    status: 'CRITICAL_CONFLICT',
    summary: {
      status: 'CRITICAL_CONFLICT',
      risk_level: 'RED',
      contract_title: 'Residential Tenancy Agreement',
      headline: 'Critical mathematical conflicts detected (1 UNSAT contradiction(s)).',
      counts: { conflicts: 1, traps: 1, ambiguous: 0 },
    },
    conflicts: [
      {
        conflict_id: 'CONF-01',
        conflict_type: 'LOCK_IN_VS_BREAK_CLAUSE',
        severity: 'CRITICAL',
        witness_scenario: 'Attempting early exit at Month 6',
        unsat_core_labels: ['Clause 4.1 [lock_in_0]', 'Clause 4.2 [break_0]'],
        involved_clauses: [
          {
            clause_id: 'Clause 4.1',
            page_number: 2,
            quote: 'Early termination before Month 12 is strictly prohibited',
          },
          {
            clause_id: 'Clause 4.2',
            page_number: 2,
            quote: 'Tenant may terminate starting from Month 6',
          },
        ],
        z3_formal_proof: 'witness(exit_month == 6) -> UNSAT',
      },
    ],
    worst_case_traps: [
      {
        trap_id: 'TRAP-01',
        title: 'Worst-Case Early Exit & Late Payment Exposure',
        worst_case_month: 6,
        worst_case_late_days: 0,
        calculated_loss: 54000,
        currency: 'HKD',
        explanation_formula: 'Penalty (HKD 18,000.00) + Forfeited Deposit (HKD 36,000.00) = HKD 54,000.00',
        involved_clauses: [
          {
            clause_id: 'Clause 4.2',
            page_number: 2,
            quote: 'Tenant may terminate starting from Month 6',
          },
        ],
      },
    ],
    ambiguous_clauses: [],
    worst_case_exposure: 54000,
    currency: 'HKD',
    z3_solve_time_ms: 9.25,
    smt_audit_log: '[DONE] status=CRITICAL_CONFLICT',
  },
  what_if_initial: {
    scenario: {
      exit_month: 6,
      notice_days: 30,
      late_days: 0,
      can_terminate_legally: false,
      has_conflicting_rules: true,
      initial_deposit: 36000,
      early_exit_penalty: 18000,
      forfeited_deposit: 36000,
      late_fee: 0,
      net_deposit_refund: 0,
      total_financial_loss: 54000,
      triggered_clauses: [
        { clause_id: 'Clause 4.1', page_number: 2, quote: 'Early termination' },
      ],
    },
    curve: Array.from({ length: 12 }, (_, idx) => ({
      month: idx + 1,
      month_label: `M${idx + 1}`,
      total_financial_loss: idx + 1 < 12 ? 54000 : 0,
      net_deposit_refund: idx + 1 < 12 ? 0 : 36000,
    })),
    z3_solve_ms: 0.42,
    llm_tokens_used: 0,
  },
  redline_draft: {
    subject: 'Proposed Clarifications',
    body: 'Dear [PERSON_1],\n\nPlease align Clause 4.1 and Clause 4.2.',
  },
  telemetry: {
    model_used: 'gemini-3.5-flash-lite',
    llm_latency_ms: 920.5,
    z3_solve_ms: 9.25,
    tokens_in: 850,
    tokens_out: 310,
    pii_masked_count: 1,
    z3_version: '5.5.0',
  },
};

test('adaptVerifyResponse maps backend findings and attaches bidirectional clause tags', () => {
  const bundle = adaptVerifyResponse(SAMPLE_VERIFY_PAYLOAD);
  assert.equal(bundle.verdictStatus, 'CRITICAL_CONFLICT');
  assert.equal(bundle.worstCaseExposureHkd, 54000);
  assert.equal(bundle.conflicts.length, 1);
  assert.equal(bundle.pages.length, 2);

  const page2Clauses = bundle.pages[1].clauses;
  const c41 = page2Clauses.find((c) => c.number === 'CLAUSE 4.1');
  const c42 = page2Clauses.find((c) => c.number === 'CLAUSE 4.2');
  assert.ok(c41 && c41.findingTags?.some((t) => t.findingId === 'CONF-01'));
  assert.ok(c42 && c42.findingTags?.some((t) => t.findingId === 'CONF-01'));
  assert.ok(c42 && c42.findingTags?.some((t) => t.findingId === 'TRAP-01'));

  assert.equal(bundle.conflicts[0].citations[0].clauseId, c41.id);
  assert.equal(bundle.conflicts[0].citations[1].clauseId, c42.id);
});

test('local PII utilities rehydrate cleanly and never leak raw values in cloud payload', () => {
  const bundle = adaptVerifyResponse(SAMPLE_VERIFY_PAYLOAD);
  const summary = getPiiCategorySummary(bundle.piiEntities);
  assert.deepEqual(summary, [{ category: 'PERSON', count: 1 }]);

  const cloudPayload = buildMaskedCloudPayload(bundle);
  assert.ok(cloudPayload.includes('[PERSON_1]'));
  assert.ok(!cloudPayload.includes('David Wing-Kit Chan'));

  const localEmail = rehydrateText(bundle.redlineDraft.body, bundle.piiEntities);
  assert.ok(localEmail.includes('David Wing-Kit Chan'));
  assert.ok(!localEmail.includes('[PERSON_1]'));
  assert.equal(formatHkd(54000), 'HKD 54,000.00');
});

test('adaptSimulateResponse maps Z3 scenario and 12-month curve accurately', () => {
  const sim = adaptSimulateResponse(SAMPLE_VERIFY_PAYLOAD.what_if_initial, 'HKD');
  assert.equal(sim.result.tone, 'conflict');
  assert.equal(sim.result.totalFinancialLoss, 54000);
  assert.equal(sim.result.netDepositRefund, 0);
  assert.equal(sim.curve.length, 12);
});
