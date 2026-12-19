export type VerdictStatus =
  | 'CRITICAL_CONFLICT'
  | 'FINANCIAL_TRAP_WARNING'
  | 'VERIFIED_CLEAN'
  | 'INCOMPLETE_TEMPLATE';

export type FindingSeverity = 'conflict' | 'trap' | 'ambiguous';

export type PiiCategory =
  | 'ADDRESS'
  | 'BANK_ACCOUNT'
  | 'EMAIL'
  | 'ID_NUMBER'
  | 'PERSON'
  | 'PHONE';

export interface SampleListItem {
  id: string;
  label: string;
  shortTitle: string;
  filename: string;
  shortDescription: string;
  accentHint: VerdictStatus;
}

export interface PiiEntity {
  token: string;
  category: PiiCategory;
  originalValue: string;
  pageNumber?: number;
}

export interface ClauseCitation {
  clauseId: string;
  label: string;
  page: number;
  quote?: string;
}

export interface ContractClause {
  id: string;
  number: string;
  heading: string;
  page: number;
  /** Body text using masked PII tokens like [PERSON_1] */
  maskedText: string;
  /** Original local text before masking (client-side view only, never re-sent) */
  originalText?: string;
  /** Optional finding tag highlighted on this clause (e.g. CONF-01, TRAP-01, AMB-01) */
  findingTags?: Array<{
    findingId: string;
    severity: FindingSeverity;
  }>;
}

export interface ContractPage {
  pageNumber: number;
  title: string;
  headerNote?: string;
  clauses: ContractClause[];
}

export interface FormalConflict {
  id: string;
  code: string;
  title: string;
  witnessScenario: string;
  citations: ClauseCitation[];
  summary: string;
  plainEnglishFix: string;
  z3Proof: string;
  unsatCoreLabels?: string[];
}

export interface FinancialTrap {
  id: string;
  code: string;
  title: string;
  exposureHkd: number;
  currency: string;
  formula: string;
  citations: ClauseCitation[];
  summary: string;
  plainEnglishFix: string;
  z3Proof: string;
}

export interface AmbiguousClause {
  id: string;
  title: string;
  citations: ClauseCitation[];
  quotedPhrase: string;
  riskExplanation: string;
  plainEnglishFix: string;
}

export interface BackendClauseRef {
  clause_id: string;
  page_number: number;
  quote: string;
}

export interface BackendTermClause {
  ref: BackendClauseRef;
  lease_duration_months: number | null;
  monthly_rent: number | null;
  currency: string | null;
  security_deposit_months: number | null;
  security_deposit_amount: number | null;
}

export interface BackendExitRuleClause {
  ref: BackendClauseRef;
  rule_type: 'lock_in' | 'break_clause' | 'deposit_forfeiture' | 'early_exit_penalty';
  applies_before_month: number | null;
  applies_from_month: number | null;
  allow_termination: boolean | null;
  required_notice_days: number | null;
  penalty_in_rent_months: number | null;
  forfeit_deposit_ratio: number | null;
  deposit_refundable_if_conditions_met: boolean | null;
}

export interface BackendRenewalClause {
  ref: BackendClauseRef;
  auto_renew: boolean | null;
  opt_out_notice_days: number | null;
  rent_increase_percent: number | null;
  max_legal_or_agreed_increase_percent: number | null;
}

export interface BackendLatePaymentClause {
  ref: BackendClauseRef;
  grace_period_days: number | null;
  daily_late_fee_amount: number | null;
  daily_late_fee_percent: number | null;
  max_late_fee_cap: number | null;
}

export interface BackendTenancyContractIR {
  contract_title: string;
  terms: BackendTermClause[];
  exit_rules: BackendExitRuleClause[];
  renewal_rules: BackendRenewalClause[];
  late_payment_rules: BackendLatePaymentClause[];
  unverified_ambiguous_clauses: BackendClauseRef[];
  is_unfilled_template?: boolean;
  template_indicators?: string[];
}

export interface RedlineDraft {
  subject: string;
  body: string;
}

export type IrSource = 'bundled_sample_ir' | 'memory_cache' | 'live_gemini';

export interface TelemetryInfo {
  modelUsed: string;
  irSource?: IrSource;
  llmLatencyMs: number;
  z3SolveMs: number;
  tokensIn: number;
  tokensOut: number;
  piiMaskedCount: number;
  z3Version: string;
}

export interface WhatIfInputs {
  exitMonth: number;
  noticeDays: number;
  rentDelayDays: number;
}

export type SimulationTone = 'conflict' | 'warning' | 'clean';

export interface WhatIfResult {
  tone: SimulationTone;
  headline: string;
  detail: string;
  canTerminateLegally: boolean;
  hasConflictingRules: boolean;
  initialDeposit: number;
  earlyExitPenalty: number;
  forfeitedDeposit: number;
  lateFee: number;
  autoRenewalSurcharge: number;
  netDepositRefund: number;
  totalFinancialLoss: number;
  triggeredRuleIds: string[];
  computeTimeMs: number;
}

export interface MonthlyImpactPoint {
  month: number;
  monthLabel: string;
  totalFinancialLoss: number;
  netDepositRefund: number;
}

export interface WhatIfSimulationBundle {
  result: WhatIfResult;
  curve: MonthlyImpactPoint[];
}

export interface ContractAuditBundle {
  id: string;
  sampleId?: string | null;
  shortTitle: string;
  listTitle: string;
  listSubtitle: string;
  filename: string;
  currency: string;
  verdictStatus: VerdictStatus;
  verdictLabel: string;
  verdictSummary: string;
  formalConflictsCount: number;
  worstCaseExposureHkd: number;
  ambiguousClausesCount: number;
  z3SolveTimeMs: number;
  piiEntities: PiiEntity[];
  maskedPayloadText: string;
  pages: ContractPage[];
  conflicts: FormalConflict[];
  traps: FinancialTrap[];
  ambiguousClauses: AmbiguousClause[];
  templateIndicators?: string[];
  minimalUnsatCoreLabels?: string[];
  rawIr: BackendTenancyContractIR;
  z3AuditLog: string;
  redlineDraft: RedlineDraft;
  whatIfInitial: WhatIfSimulationBundle;
  telemetry: TelemetryInfo;
  isUploadedCustom?: boolean;
}

export type AuditPipelineStage =
  | 'idle'
  | 'pii_shield'
  | 'gemini_formalizer'
  | 'z3_solver'
  | 'ready';

export interface HealthResponse {
  status: string;
  z3_version: string;
  primary_model: string;
  fallback_model: string;
  api_key_configured: boolean;
}

export interface ModelConfig {
  primaryModel: string;
  fallbackModel: string;
  solverVersion: string;
  backendBaseUrl: string;
  apiKeyConfigured: boolean;
  apiKeyOverride: string;
  healthStatus: 'connecting' | 'connected' | 'error';
}
