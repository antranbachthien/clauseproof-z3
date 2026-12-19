import type {
  BackendClauseRef,
  BackendTenancyContractIR,
  ClauseCitation,
  ContractAuditBundle,
  ContractClause,
  ContractPage,
  FinancialTrap,
  FindingSeverity,
  FormalConflict,
  HealthResponse,
  ModelConfig,
  MonthlyImpactPoint,
  PiiCategory,
  PiiEntity,
  SampleListItem,
  SimulationTone,
  VerdictStatus,
  WhatIfResult,
  WhatIfSimulationBundle,
} from '../types/clauseproof';

export const DEFAULT_MODEL_CONFIG: ModelConfig = {
  primaryModel: 'gemini-3.5-flash-lite',
  fallbackModel: 'gemini-3.1-flash-lite',
  solverVersion: 'Z3 (connecting…)',
  backendBaseUrl: '/api',
  apiKeyConfigured: false,
  apiKeyOverride: '',
  healthStatus: 'connecting',
};

const CONFLICT_TITLES: Record<string, string> = {
  LOCK_IN_VS_BREAK_CLAUSE: 'Contradictory Lock-In vs. Break Clause',
  DEPOSIT_REFUND_VS_FORFEITURE: 'Contradictory Deposit Refund vs. Forfeiture',
  NOTICE_PERIOD_CONFLICT: 'Conflicting Termination / Renewal Notice Periods',
  RENT_ESCALATION_CAP_VIOLATION: 'Rent Escalation Exceeds Agreed Cap',
  LATE_FEE_CAP_VIOLATION: 'Late Payment Fee Violates Maximum Cap',
};

const CONFLICT_FIXES: Record<string, string> = {
  LOCK_IN_VS_BREAK_CLAUSE:
    'Clarify that the break clause explicitly supersedes the lock-in clause from the permitted break month onwards so early termination is unambiguously enforceable.',
  DEPOSIT_REFUND_VS_FORFEITURE:
    'Remove the blanket deposit forfeiture rule when the Tenant complies with the break clause notice and exit penalty, and confirm 100% deposit refund.',
  NOTICE_PERIOD_CONFLICT:
    'Harmonize all termination and renewal notice requirements across the main agreement and addenda to one consistent notice period (e.g., 30 days prior written notice).',
  RENT_ESCALATION_CAP_VIOLATION:
    'Reduce the renewal rent increase percentage so it stays strictly within the agreed or statutory maximum cap.',
  LATE_FEE_CAP_VIOLATION:
    'Cap cumulative daily late payment fees explicitly at or below the stated maximum cap.',
};

interface BackendPageText {
  page_number: number;
  text: string;
}

interface BackendPiiEntity {
  placeholder: string;
  entity_type: PiiCategory;
  original_value: string;
  page_number: number;
}

interface BackendConflictFinding {
  conflict_id: string;
  conflict_type: string;
  severity: string;
  witness_scenario: string;
  unsat_core_labels: string[];
  involved_clauses: BackendClauseRef[];
  z3_formal_proof: string;
}

interface BackendTrapFinding {
  trap_id: string;
  title: string;
  worst_case_month: number | null;
  worst_case_late_days: number | null;
  calculated_loss: number;
  currency: string;
  explanation_formula: string;
  involved_clauses: BackendClauseRef[];
}

interface BackendWhatIfScenario {
  exit_month: number;
  notice_days: number;
  late_days: number;
  can_terminate_legally: boolean;
  has_conflicting_rules: boolean;
  initial_deposit: number;
  early_exit_penalty: number;
  forfeited_deposit: number;
  late_fee: number;
  net_deposit_refund: number;
  total_financial_loss: number;
  triggered_clauses: BackendClauseRef[];
}

interface BackendCurvePoint {
  month: number;
  month_label: string;
  total_financial_loss: number;
  net_deposit_refund: number;
}

export interface BackendSimulateResponse {
  scenario: BackendWhatIfScenario;
  curve: BackendCurvePoint[];
  z3_solve_ms: number;
  llm_tokens_used: number;
}

export interface BackendVerifyResponse {
  document: {
    filename: string;
    sample_id: string | null;
    masked_text: string;
    original_text: string;
    masked_pages: BackendPageText[];
    original_pages: BackendPageText[];
    pii_map: BackendPiiEntity[];
    pii_summary: Record<string, number>;
  };
  ir: BackendTenancyContractIR;
  verification: {
    status: VerdictStatus;
    summary: {
      status: VerdictStatus;
      risk_level: string;
      contract_title: string;
      headline: string;
      counts: {
        conflicts: number;
        traps: number;
        ambiguous: number;
      };
    };
    conflicts: BackendConflictFinding[];
    worst_case_traps: BackendTrapFinding[];
    ambiguous_clauses: BackendClauseRef[];
    minimal_unsat_core_labels?: string[];
    template_indicators?: string[];
    worst_case_exposure: number;
    currency: string;
    z3_solve_time_ms: number;
    smt_audit_log: string;
  };
  what_if_initial: BackendSimulateResponse;
  redline_draft: {
    subject: string;
    body: string;
  };
  telemetry: {
    model_used: string;
    ir_source?: 'bundled_sample_ir' | 'memory_cache' | 'live_gemini';
    llm_latency_ms: number;
    z3_solve_ms: number;
    tokens_in: number;
    tokens_out: number;
    pii_masked_count: number;
    z3_version: string;
  };
}

function normalizeBaseUrl(baseUrl: string | undefined): string {
  const cleaned = (baseUrl || '/api').trim().replace(/\/+$/, '');
  return cleaned || '/api';
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown; message?: unknown };
    if (typeof body.detail === 'string' && body.detail.trim()) {
      return body.detail;
    }
    if (typeof body.message === 'string' && body.message.trim()) {
      return body.message;
    }
  } catch {
    // fallback to status text
  }
  return `Backend error (${response.status} ${response.statusText || 'Request failed'})`;
}

/**
 * Format currency amounts consistently for tabular numerals (defaults to HKD).
 */
export function formatHkd(amount: number, currency = 'HKD'): string {
  const safe = Number.isFinite(amount) ? amount : 0;
  return `${currency || 'HKD'} ${safe.toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

/**
 * Group PII entity counts by category in alphabetical order.
 */
export function getPiiCategorySummary(
  entities: PiiEntity[]
): Array<{ category: PiiCategory; count: number }> {
  const order: PiiCategory[] = [
    'ADDRESS',
    'BANK_ACCOUNT',
    'EMAIL',
    'ID_NUMBER',
    'PERSON',
    'PHONE',
  ];
  const counts = new Map<PiiCategory, number>();
  for (const cat of order) {
    counts.set(cat, 0);
  }
  for (const entity of entities) {
    counts.set(entity.category, (counts.get(entity.category) ?? 0) + 1);
  }
  return order
    .map((category) => ({ category, count: counts.get(category) ?? 0 }))
    .filter((entry) => entry.count > 0);
}

/**
 * Replace all PII tokens in a string with local original values (0 network calls).
 */
export function rehydrateText(
  maskedText: string,
  entities: PiiEntity[]
): string {
  let output = maskedText;
  for (const entity of entities) {
    output = output.split(entity.token).join(entity.originalValue);
  }
  return output;
}

/**
 * Return the exact masked cloud payload sent to Gemini Formalizer.
 */
export function buildMaskedCloudPayload(bundle: ContractAuditBundle): string {
  if (bundle.maskedPayloadText && bundle.maskedPayloadText.trim()) {
    return bundle.maskedPayloadText;
  }
  return bundle.pages
    .map((page) => {
      const header = `[PAGE ${page.pageNumber}]`;
      const body = page.clauses
        .map((c) => `${c.number} - ${c.heading}\n${c.maskedText}`)
        .join('\n\n');
      return `${header}\n${body}`;
    })
    .join('\n\n');
}

function normalizeForMatch(value: string): string {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9\s]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

const SMALL_TITLE_WORDS = new Set(['and', 'or', 'of', 'the', 'to', 'in', 'for', 'on', 'with']);

function toTitleCase(text: string): string {
  return text
    .toLowerCase()
    .split(/\s+/)
    .map((word, idx) => {
      if (idx > 0 && SMALL_TITLE_WORDS.has(word)) return word;
      return word.replace(/^([a-z])/, (m) => m.toUpperCase());
    })
    .join(' ');
}

const HEADING_CLAUSE_RE =
  /^(CLAUSE|SECTION|ARTICLE|ADDENDUM|SCHEDULE|APPENDIX)\s+([A-Z0-9]+(?:\.[A-Z0-9]+)*)\s*(?:[-–—:]\s*(.*))?$/i;
const HEADING_SPECIAL_RE =
  /^(PARTIES(?:\s+AND\s+PREMISES)?|PREAMBLE|RECITALS|SPECIAL\s+CONDITIONS|EXECUTION|SIGNATURES?)\s*(?:[-–—:]\s*(.*))?$/i;
const HEADING_WITNESS_RE = /^IN\s+WITNESS\s+WHEREOF\b/i;

function splitRawPageTextToClauses(
  pageNumber: number,
  rawText: string,
  fallbackTitle: string
): { title: string; headerNote?: string; clauses: Array<{ number: string; heading: string; text: string }> } {
  const lines = rawText
    .replace(/\r\n/g, '\n')
    .split('\n')
    .map((line) => line.trimEnd());

  let pageTitle = fallbackTitle;
  let headerNote: string | undefined;
  let startIdx = 0;

  // Detect optional document title + date header at top of page
  const nonEmptyFirst: number[] = [];
  for (let i = 0; i < lines.length && nonEmptyFirst.length < 3; i += 1) {
    if (lines[i].trim()) {
      nonEmptyFirst.push(i);
    }
  }

  if (nonEmptyFirst.length > 0) {
    const firstLine = lines[nonEmptyFirst[0]].trim();
    if (
      !HEADING_CLAUSE_RE.test(firstLine) &&
      !HEADING_SPECIAL_RE.test(firstLine) &&
      !HEADING_WITNESS_RE.test(firstLine) &&
      firstLine.length <= 95 &&
      firstLine === firstLine.toUpperCase() &&
      /[A-Z]{3,}/.test(firstLine)
    ) {
      pageTitle = firstLine;
      startIdx = nonEmptyFirst[0] + 1;
      if (nonEmptyFirst.length > 1) {
        const secondLine = lines[nonEmptyFirst[1]].trim();
        if (
          !HEADING_CLAUSE_RE.test(secondLine) &&
          !HEADING_SPECIAL_RE.test(secondLine) &&
          !HEADING_WITNESS_RE.test(secondLine) &&
          secondLine.length <= 90 &&
          /^(Date|Stamp|Counterpart|Page|Ref|Premises)/i.test(secondLine)
        ) {
          headerNote = secondLine;
          startIdx = nonEmptyFirst[1] + 1;
        }
      }
    }
  }

  const sections: Array<{ number: string; heading: string; bodyLines: string[] }> = [];
  let current: { number: string; heading: string; bodyLines: string[] } | null = null;
  let introLines: string[] = [];

  for (let i = startIdx; i < lines.length; i += 1) {
    const trimmed = lines[i].trim();
    if (!trimmed) {
      if (current) {
        current.bodyLines.push('');
      } else if (introLines.length > 0) {
        introLines.push('');
      }
      continue;
    }

    const clauseMatch = trimmed.match(HEADING_CLAUSE_RE);
    const specialMatch = !clauseMatch ? trimmed.match(HEADING_SPECIAL_RE) : null;
    const isWitness = !clauseMatch && !specialMatch && HEADING_WITNESS_RE.test(trimmed);

    if (clauseMatch) {
      if (current) sections.push(current);
      const kind = clauseMatch[1].toUpperCase();
      const num = clauseMatch[2].toUpperCase();
      const headingRaw = (clauseMatch[3] || '').trim();
      current = {
        number: `${kind} ${num}`,
        heading: headingRaw ? toTitleCase(headingRaw) : `${toTitleCase(kind)} ${num}`,
        bodyLines: [],
      };
    } else if (specialMatch) {
      if (current) sections.push(current);
      const label = specialMatch[1].trim().toUpperCase();
      const rest = (specialMatch[2] || '').trim();
      current = {
        number: label === 'PARTIES AND PREMISES' ? 'PARTIES' : label,
        heading: rest ? toTitleCase(rest) : toTitleCase(label),
        bodyLines: [],
      };
    } else if (isWitness) {
      if (current) sections.push(current);
      current = {
        number: 'EXECUTION',
        heading: 'Signatures & Execution',
        bodyLines: [trimmed],
      };
    } else if (current) {
      current.bodyLines.push(trimmed);
    } else {
      introLines.push(trimmed);
    }
  }

  if (current) {
    sections.push(current);
  }

  const normalizedClauses: Array<{ number: string; heading: string; text: string }> = [];

  if (introLines.join('\n').trim()) {
    normalizedClauses.push({
      number: `PAGE ${pageNumber}`,
      heading: 'General Terms',
      text: introLines.join('\n').replace(/\n{3,}/g, '\n\n').trim(),
    });
  }

  for (const sec of sections) {
    const body = sec.bodyLines
      .join('\n')
      .replace(/\n{3,}/g, '\n\n')
      .trim();
    if (body || sec.heading) {
      normalizedClauses.push({
        number: sec.number,
        heading: sec.heading,
        text: body || sec.heading,
      });
    }
  }

  // Fallback for unstructured plain-text uploads without explicit CLAUSE headers
  if (normalizedClauses.length === 0) {
    const blocks = rawText
      .replace(/\r\n/g, '\n')
      .split(/\n\s*\n+/)
      .map((b) => b.trim())
      .filter(Boolean);

    if (blocks.length === 0) {
      normalizedClauses.push({
        number: `SECTION ${pageNumber}.1`,
        heading: `Page ${pageNumber} Content`,
        text: rawText.trim(),
      });
    } else {
      blocks.forEach((block, idx) => {
        normalizedClauses.push({
          number: `SECTION ${pageNumber}.${idx + 1}`,
          heading: idx === 0 ? 'Document Provision' : `Provision ${idx + 1}`,
          text: block,
        });
      });
    }
  }

  return {
    title: pageTitle,
    headerNote,
    clauses: normalizedClauses,
  };
}

function buildStructuredPages(
  maskedPages: BackendPageText[],
  originalPages: BackendPageText[],
  piiEntities: PiiEntity[],
  contractTitle: string
): ContractPage[] {
  const originalByPage = new Map<number, string>();
  for (const op of originalPages) {
    originalByPage.set(op.page_number, op.text);
  }

  return maskedPages.map((mp) => {
    const fallbackTitle =
      mp.page_number === 1
        ? contractTitle.toUpperCase()
        : `CONTRACT PROVISIONS — PAGE ${mp.page_number}`;
    const parsedMasked = splitRawPageTextToClauses(mp.page_number, mp.text, fallbackTitle);
    const rawOriginal = originalByPage.get(mp.page_number);
    const parsedOriginal = rawOriginal
      ? splitRawPageTextToClauses(mp.page_number, rawOriginal, fallbackTitle)
      : null;

    const clauses: ContractClause[] = parsedMasked.clauses.map((mc, idx) => {
      const alignedOriginal =
        parsedOriginal && parsedOriginal.clauses.length === parsedMasked.clauses.length
          ? parsedOriginal.clauses[idx].text
          : rehydrateText(mc.text, piiEntities);

      return {
        id: `p${mp.page_number}-c${idx + 1}`,
        number: mc.number,
        heading: mc.heading,
        page: mp.page_number,
        maskedText: mc.text,
        originalText: alignedOriginal,
      };
    });

    return {
      pageNumber: mp.page_number,
      title: parsedMasked.title,
      headerNote: parsedMasked.headerNote ?? `PAGE ${mp.page_number} OF ${maskedPages.length}`,
      clauses,
    };
  });
}

function findMatchingClause(
  pages: ContractPage[],
  ref: BackendClauseRef
): ContractClause | null {
  const allClauses = pages.flatMap((p) => p.clauses);
  if (allClauses.length === 0) return null;

  const samePageClauses = pages.find((p) => p.pageNumber === ref.page_number)?.clauses ?? [];
  const candidates = samePageClauses.length > 0 ? samePageClauses : allClauses;

  const normRefId = normalizeForMatch(ref.clause_id);
  const normQuote = normalizeForMatch(ref.quote);
  const quoteWords = normQuote.split(' ').filter((w) => w.length >= 4);

  let bestClause: ContractClause = candidates[0];
  let bestScore = -1;

  for (const clause of candidates) {
    let score = 0;
    const normNum = normalizeForMatch(clause.number);
    const normHeading = normalizeForMatch(`${clause.number} ${clause.heading}`);
    const normBody = normalizeForMatch(
      `${clause.number} ${clause.heading} ${clause.maskedText}`
    );

    if (normRefId && normNum === normRefId) {
      score += 120;
    } else if (normRefId && (normHeading.includes(normRefId) || normRefId.includes(normNum))) {
      score += 90;
    }

    if (normQuote && normQuote.length >= 12 && normBody.includes(normQuote)) {
      score += 100;
    } else if (quoteWords.length > 0) {
      let hits = 0;
      for (const word of quoteWords) {
        if (normBody.includes(word)) hits += 1;
      }
      score += Math.round((hits / quoteWords.length) * 75);
    }

    if (score > bestScore) {
      bestScore = score;
      bestClause = clause;
    }
  }

  return bestClause;
}

function attachTag(
  clause: ContractClause,
  findingId: string,
  severity: FindingSeverity
): void {
  if (!clause.findingTags) {
    clause.findingTags = [];
  }
  if (!clause.findingTags.some((t) => t.findingId === findingId)) {
    clause.findingTags.push({ findingId, severity });
  }
}

function formatZ3ConflictProof(conflict: BackendConflictFinding): string {
  const core = conflict.unsat_core_labels.join(', ');
  const clauses = conflict.involved_clauses
    .map((c) => `${c.clause_id} (p.${c.page_number})`)
    .join(' vs ');
  return [
    `; ${conflict.conflict_id} — ${conflict.conflict_type}`,
    `; Clauses: ${clauses}`,
    `; Witness: ${conflict.witness_scenario}`,
    `; Formal Assertion:`,
    conflict.z3_formal_proof,
    `; Unsat Core: (${core})`,
  ].join('\n');
}

function formatZ3TrapProof(trap: BackendTrapFinding): string {
  const clauses = trap.involved_clauses
    .map((c) => `${c.clause_id} (p.${c.page_number})`)
    .join(', ');
  return [
    `; ${trap.trap_id} — ${trap.title}`,
    `; Clauses: ${clauses || 'Contract Financial Terms'}`,
    `; Z3 Optimize Formula:`,
    trap.explanation_formula,
    `; Optimal Worst-Case Exposure = ${trap.currency} ${trap.calculated_loss.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
  ].join('\n');
}

export function adaptSimulateResponse(
  raw: BackendSimulateResponse,
  currency = 'HKD'
): WhatIfSimulationBundle {
  const s = raw.scenario;
  let tone: SimulationTone = 'clean';
  let headline: string;
  let detail: string;

  if (s.has_conflicting_rules) {
    tone = 'conflict';
    headline = `Contradictory clauses triggered at Month ${s.exit_month} (${s.notice_days}d notice)`;
    detail = `Active clauses conflict mathematically under Z3 at Month ${s.exit_month}. Exposure reaches ${formatHkd(s.total_financial_loss, currency)} (Penalty ${formatHkd(s.early_exit_penalty, currency)}, Forfeited Deposit ${formatHkd(s.forfeited_deposit, currency)}, Late Fee ${formatHkd(s.late_fee, currency)}).`;
  } else if (!s.can_terminate_legally || s.total_financial_loss > 0) {
    tone = 'warning';
    headline = !s.can_terminate_legally
      ? `Termination restricted at Month ${s.exit_month} (${s.notice_days}d notice)`
      : `Financial charges apply at Month ${s.exit_month} (${formatHkd(s.total_financial_loss, currency)})`;
    detail = !s.can_terminate_legally
      ? `Current lock-in or notice requirements do not permit penalty-free termination at Month ${s.exit_month} with ${s.notice_days} days' notice. Net deposit refund: ${formatHkd(s.net_deposit_refund, currency)}.`
      : `Termination is permitted, with ${formatHkd(s.total_financial_loss, currency)} in fees/penalties and ${formatHkd(s.net_deposit_refund, currency)} net deposit refund.`;
  } else {
    tone = 'clean';
    headline = `Lawful exit at Month ${s.exit_month} — 100% deposit refundable`;
    detail = `All lock-in, break-clause, and notice constraints are satisfied with ${s.notice_days} days' notice and ${s.late_days} days rent delay. Full ${formatHkd(s.net_deposit_refund, currency)} deposit remains refundable.`;
  }

  const triggeredRuleIds = Array.from(
    new Set(s.triggered_clauses.map((c) => `${c.clause_id} (p.${c.page_number})`))
  );

  const result: WhatIfResult = {
    tone,
    headline,
    detail,
    canTerminateLegally: s.can_terminate_legally,
    hasConflictingRules: s.has_conflicting_rules,
    initialDeposit: s.initial_deposit,
    earlyExitPenalty: s.early_exit_penalty,
    forfeitedDeposit: s.forfeited_deposit,
    lateFee: s.late_fee,
    autoRenewalSurcharge: 0,
    netDepositRefund: s.net_deposit_refund,
    totalFinancialLoss: s.total_financial_loss,
    triggeredRuleIds,
    computeTimeMs: raw.z3_solve_ms,
  };

  const curve: MonthlyImpactPoint[] = raw.curve.map((pt) => ({
    month: pt.month,
    monthLabel: pt.month_label,
    totalFinancialLoss: pt.total_financial_loss,
    netDepositRefund: pt.net_deposit_refund,
  }));

  return { result, curve };
}

export function adaptVerifyResponse(
  raw: BackendVerifyResponse,
  sampleMeta?: SampleListItem
): ContractAuditBundle {
  const currency = raw.verification.currency || 'HKD';

  const piiEntities: PiiEntity[] = raw.document.pii_map.map((ent) => ({
    token: ent.placeholder,
    category: ent.entity_type,
    originalValue: ent.original_value,
    pageNumber: ent.page_number,
  }));

  const pages = buildStructuredPages(
    raw.document.masked_pages,
    raw.document.original_pages,
    piiEntities,
    raw.ir.contract_title || raw.document.filename
  );

  const conflicts: FormalConflict[] = raw.verification.conflicts.map((c) => {
    const citations: ClauseCitation[] = c.involved_clauses.map((ref) => {
      const matched = findMatchingClause(pages, ref);
      if (matched) {
        attachTag(matched, c.conflict_id, 'conflict');
      }
      return {
        clauseId: matched ? matched.id : `p${ref.page_number}-c1`,
        label: `${ref.clause_id.toUpperCase()} · p.${ref.page_number}`,
        page: ref.page_number,
        quote: ref.quote,
      };
    });

    const title = CONFLICT_TITLES[c.conflict_type] || c.conflict_type;
    const fix =
      CONFLICT_FIXES[c.conflict_type] ||
      'Harmonize the conflicting contract clauses before signing.';

    return {
      id: c.conflict_id,
      code: c.conflict_type,
      title,
      witnessScenario: c.witness_scenario,
      citations,
      summary: `${c.witness_scenario}. Z3 proved the cited clauses are mutually unsatisfiable (UNSAT).`,
      plainEnglishFix: fix,
      z3Proof: formatZ3ConflictProof(c),
      unsatCoreLabels: c.unsat_core_labels,
    };
  });

  const traps: FinancialTrap[] = raw.verification.worst_case_traps.map((t) => {
    const citations: ClauseCitation[] = t.involved_clauses.map((ref) => {
      const matched = findMatchingClause(pages, ref);
      if (matched) {
        attachTag(matched, t.trap_id, 'trap');
      }
      return {
        clauseId: matched ? matched.id : `p${ref.page_number}-c1`,
        label: `${ref.clause_id.toUpperCase()} · p.${ref.page_number}`,
        page: ref.page_number,
        quote: ref.quote,
      };
    });

    const fix = /Auto-Renewal/i.test(t.title)
      ? 'Replace automatic renewal with affirmative mutual written consent and cap any renewal rent adjustment.'
      : /Late/i.test(t.title)
        ? 'Add an explicit maximum cap on cumulative late payment fees (e.g., 5% of one month rent).'
        : 'Clarify the maximum early termination liability so penalties and deposit deductions cannot stack.';

    return {
      id: t.trap_id,
      code: /Auto-Renewal/i.test(t.title)
        ? 'AUTO_RENEWAL_ESCALATION_TRAP'
        : 'WORST_CASE_EXPOSURE_TRAP',
      title: t.title,
      exposureHkd: t.calculated_loss,
      currency: t.currency || currency,
      formula: t.explanation_formula,
      citations,
      summary: `Z3 Optimize synthesized worst-case exposure of ${formatHkd(t.calculated_loss, t.currency || currency)} from the cited financial clauses.`,
      plainEnglishFix: fix,
      z3Proof: formatZ3TrapProof(t),
    };
  });

  const ambiguousClauses = raw.verification.ambiguous_clauses.map((amb, idx) => {
    const ambId = `AMB-${String(idx + 1).padStart(2, '0')}`;
    const matched = findMatchingClause(pages, amb);
    if (matched) {
      attachTag(matched, ambId, 'ambiguous');
    }
    return {
      id: ambId,
      title: `Ambiguous Discretionary Clause (${amb.clause_id})`,
      citations: [
        {
          clauseId: matched ? matched.id : `p${amb.page_number}-c1`,
          label: `${amb.clause_id.toUpperCase()} · p.${amb.page_number}`,
          page: amb.page_number,
          quote: amb.quote,
        },
      ],
      quotedPhrase: `"${amb.quote}"`,
      riskExplanation: `${amb.clause_id} on Page ${amb.page_number} contains subjective or sole-discretion fee wording that cannot be bounded mathematically in Z3.`,
      plainEnglishFix:
        'Limit deposit deductions strictly to verified unpaid rent or documented damage beyond fair wear and tear, backed by itemized third-party receipts.',
    };
  });

  const verdictStatus = raw.verification.status;
  const verdictLabel =
    verdictStatus === 'CRITICAL_CONFLICT'
      ? 'CRITICAL CONFLICT'
      : verdictStatus === 'INCOMPLETE_TEMPLATE'
        ? 'INCOMPLETE TEMPLATE'
        : verdictStatus === 'FINANCIAL_TRAP_WARNING'
          ? 'FINANCIAL TRAP WARNING'
          : 'VERIFIED CLEAN';

  const shortTitle =
    sampleMeta?.shortTitle ||
    raw.ir.contract_title ||
    raw.document.filename;

  return {
    id: raw.document.sample_id || `uploaded_${Date.now()}`,
    sampleId: raw.document.sample_id,
    shortTitle,
    listTitle: sampleMeta?.label || shortTitle,
    listSubtitle: sampleMeta?.shortDescription || raw.document.filename,
    filename: raw.document.filename,
    currency,
    verdictStatus,
    verdictLabel,
    verdictSummary: raw.verification.summary.headline,
    formalConflictsCount: conflicts.length,
    worstCaseExposureHkd: raw.verification.worst_case_exposure,
    ambiguousClausesCount: ambiguousClauses.length,
    z3SolveTimeMs: raw.verification.z3_solve_time_ms,
    piiEntities,
    maskedPayloadText: raw.document.masked_text,
    pages,
    conflicts,
    traps,
    ambiguousClauses,
    templateIndicators: raw.verification.template_indicators || raw.ir.template_indicators || [],
    minimalUnsatCoreLabels: raw.verification.minimal_unsat_core_labels || [],
    rawIr: raw.ir,
    z3AuditLog: raw.verification.smt_audit_log,
    redlineDraft: raw.redline_draft,
    whatIfInitial: adaptSimulateResponse(raw.what_if_initial, currency),
    telemetry: {
      modelUsed: raw.telemetry.model_used,
      irSource: raw.telemetry.ir_source || 'live_gemini',
      llmLatencyMs: raw.telemetry.llm_latency_ms,
      z3SolveMs: raw.telemetry.z3_solve_ms,
      tokensIn: raw.telemetry.tokens_in,
      tokensOut: raw.telemetry.tokens_out,
      piiMaskedCount: raw.telemetry.pii_masked_count,
      z3Version: raw.telemetry.z3_version,
    },
    isUploadedCustom: !raw.document.sample_id,
  };
}

/**
 * Live GET /api/health
 */
export async function fetchHealth(baseUrl = '/api'): Promise<HealthResponse> {
  const res = await fetch(`${normalizeBaseUrl(baseUrl)}/health`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
  });
  if (!res.ok) {
    throw new Error(await parseErrorDetail(res));
  }
  return (await res.json()) as HealthResponse;
}

/**
 * Live GET /api/samples
 */
export async function fetchSamples(baseUrl = '/api'): Promise<SampleListItem[]> {
  const res = await fetch(`${normalizeBaseUrl(baseUrl)}/samples`, {
    method: 'GET',
    headers: { Accept: 'application/json' },
  });
  if (!res.ok) {
    throw new Error(await parseErrorDetail(res));
  }
  const data = (await res.json()) as {
    samples: Array<{
      id: string;
      label: string;
      short_title?: string;
      filename: string;
      short_description: string;
      accent_hint?: VerdictStatus;
    }>;
  };

  return data.samples.map((s) => ({
    id: s.id,
    label: s.label,
    shortTitle: s.short_title || s.label,
    filename: s.filename,
    shortDescription: s.short_description,
    accentHint: s.accent_hint || 'VERIFIED_CLEAN',
  }));
}

const TRANSIENT_HTTP_STATUSES = new Set([502, 503, 504]);

function waitWithSignal(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    const timer = window.setTimeout(() => {
      cleanup();
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(timer);
      cleanup();
      reject(new DOMException('Aborted', 'AbortError'));
    };
    const cleanup = () => {
      signal?.removeEventListener('abort', onAbort);
    };
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

/**
 * Live POST /api/verify for either a built-in sample_id or an uploaded .pdf/.txt File.
 * Automatically performs 1 silent client retry on transient 502/503/504 or network errors.
 */
export async function verifyContract(options: {
  sampleId?: string;
  sampleMeta?: SampleListItem;
  file?: File;
  baseUrl?: string;
  apiKeyOverride?: string;
  primaryModel?: string;
  fallbackModel?: string;
  bypassCache?: boolean;
  signal?: AbortSignal;
}): Promise<ContractAuditBundle> {
  const buildFormData = () => {
    const formData = new FormData();
    if (options.file) {
      formData.append('file', options.file, options.file.name);
    } else if (options.sampleId) {
      formData.append('sample_id', options.sampleId);
    } else {
      throw new Error('Either sampleId or file must be provided to verifyContract.');
    }

    if (options.primaryModel?.trim()) {
      formData.append('primary_model', options.primaryModel.trim());
    }
    if (options.fallbackModel?.trim()) {
      formData.append('fallback_model', options.fallbackModel.trim());
    }
    if (options.bypassCache) {
      formData.append('bypass_cache', 'true');
    }
    return formData;
  };

  const headers: Record<string, string> = {
    Accept: 'application/json',
  };
  if (options.apiKeyOverride?.trim()) {
    headers['X-Gemini-Api-Key'] = options.apiKeyOverride.trim();
  }

  const endpoint = `${normalizeBaseUrl(options.baseUrl)}/verify`;
  let lastError: Error | null = null;

  for (let attempt = 0; attempt < 2; attempt += 1) {
    try {
      const res = await fetch(endpoint, {
        method: 'POST',
        headers,
        body: buildFormData(),
        signal: options.signal,
      });

      if (res.ok) {
        const raw = (await res.json()) as BackendVerifyResponse;
        return adaptVerifyResponse(raw, options.sampleMeta);
      }

      const detail = await parseErrorDetail(res);
      lastError = new Error(detail);
      if (!TRANSIENT_HTTP_STATUSES.has(res.status) || attempt === 1) {
        throw lastError;
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        throw err;
      }
      lastError = err instanceof Error ? err : new Error(String(err));
      if (attempt === 1) {
        throw lastError;
      }
    }

    await waitWithSignal(1200, options.signal);
  }

  throw lastError ?? new Error('Verification request failed.');
}

/**
 * Live POST /api/simulate (deterministic Z3 What-If, 0 LLM tokens).
 */
export async function simulateContractWhatIf(options: {
  ir: BackendTenancyContractIR;
  exitMonth: number;
  noticeDays: number;
  lateDays: number;
  currency?: string;
  baseUrl?: string;
  signal?: AbortSignal;
}): Promise<WhatIfSimulationBundle> {
  const res = await fetch(`${normalizeBaseUrl(options.baseUrl)}/simulate`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify({
      ir: options.ir,
      exit_month: options.exitMonth,
      notice_days: options.noticeDays,
      late_days: options.lateDays,
    }),
    signal: options.signal,
  });

  if (!res.ok) {
    throw new Error(await parseErrorDetail(res));
  }

  const raw = (await res.json()) as BackendSimulateResponse;
  return adaptSimulateResponse(raw, options.currency || 'HKD');
}

/**
 * Optional masked-only Gemini polishing via POST /api/redline/polish.
 */
export async function polishRedlineEmail(options: {
  subject: string;
  body: string;
  piiValuesToBlock: string[];
  baseUrl?: string;
  apiKeyOverride?: string;
  primaryModel?: string;
  fallbackModel?: string;
}): Promise<{
  subject: string;
  body: string;
  modelUsed: string;
  tokensIn: number;
  tokensOut: number;
  latencyMs: number;
}> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  };
  if (options.apiKeyOverride?.trim()) {
    headers['X-Gemini-Api-Key'] = options.apiKeyOverride.trim();
  }

  const res = await fetch(`${normalizeBaseUrl(options.baseUrl)}/redline/polish`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      subject: options.subject,
      body: options.body,
      pii_values_to_block: options.piiValuesToBlock,
      primary_model: options.primaryModel || undefined,
      fallback_model: options.fallbackModel || undefined,
    }),
  });

  if (!res.ok) {
    throw new Error(await parseErrorDetail(res));
  }

  const raw = (await res.json()) as {
    subject: string;
    body: string;
    model_used: string;
    tokens_in: number;
    tokens_out: number;
    latency_ms: number;
  };
  return {
    subject: raw.subject,
    body: raw.body,
    modelUsed: raw.model_used,
    tokensIn: raw.tokens_in,
    tokensOut: raw.tokens_out,
    latencyMs: raw.latency_ms,
  };
}
