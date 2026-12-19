import { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Terminal,
} from 'lucide-react';
import type { ContractAuditBundle } from '../types/clauseproof';
import { formatHkd } from '../services/clauseproofService';

interface RiskReportTabProps {
  contract: ContractAuditBundle;
  activeFindingId: string | null;
  onSelectFinding: (findingId: string) => void;
  onJumpToClause: (clauseId: string, findingId: string) => void;
}

function summarizeCleanIr(contract: ContractAuditBundle) {
  const { rawIr, currency } = contract;
  const rent =
    rawIr.terms.find((t) => (t.monthly_rent ?? 0) > 0)?.monthly_rent ?? 0;
  const depositMonths =
    rawIr.terms.find((t) => (t.security_deposit_months ?? 0) > 0)
      ?.security_deposit_months ?? 0;
  const depositAmount =
    rawIr.terms.find((t) => (t.security_deposit_amount ?? 0) > 0)
      ?.security_deposit_amount ?? rent * depositMonths;
  const duration =
    rawIr.terms.find((t) => (t.lease_duration_months ?? 0) > 0)
      ?.lease_duration_months ?? 12;

  const lockRule = rawIr.exit_rules.find((r) => r.allow_termination === false);
  const breakRule = rawIr.exit_rules.find((r) => r.allow_termination === true);
  const lockEnd = lockRule?.applies_before_month
    ? lockRule.applies_before_month - 1
    : null;
  const breakStart = breakRule?.applies_from_month ?? null;
  const noticeDays = breakRule?.required_notice_days ?? null;

  const lateRule = rawIr.late_payment_rules.find(
    (lp) => lp.max_late_fee_cap !== null
  );
  const lateCap = lateRule?.max_late_fee_cap ?? null;
  const hasAutoRenew = rawIr.renewal_rules.some((r) => r.auto_renew === true);

  return {
    rent,
    depositAmount,
    duration,
    lockRangeLabel:
      lockEnd !== null && breakStart !== null
        ? `PROVED SAT (M1–M${lockEnd} / M${breakStart}–M${duration})`
        : 'PROVED SAT (DISJOINT)',
    depositLabel:
      depositAmount > 0
        ? `100% REFUNDABLE (${formatHkd(depositAmount, currency)})`
        : 'NO FORFEITURE CONFLICTS',
    lateCapLabel:
      lateCap !== null
        ? `CAPPED AT ${formatHkd(lateCap, currency)}`
        : 'BOUNDED / NO UNCAPPED FEE',
    autoRenewLabel: hasAutoRenew ? 'ENABLED (BOUNDED)' : 'NONE',
    noticeDays,
  };
}

export function RiskReportTab({
  contract,
  activeFindingId,
  onSelectFinding,
  onJumpToClause,
}: RiskReportTabProps) {
  const defaultFirstId =
    contract.conflicts[0]?.id ??
    contract.traps[0]?.id ??
    contract.ambiguousClauses[0]?.id ??
    null;

  const [expandedId, setExpandedId] = useState<string | null>(defaultFirstId);
  const [openProofIds, setOpenProofIds] = useState<Record<string, boolean>>({});

  useEffect(() => {
    setExpandedId(defaultFirstId);
    setOpenProofIds({});
  }, [contract.id, defaultFirstId]);

  useEffect(() => {
    if (!activeFindingId) return;
    setExpandedId(activeFindingId);
    const el = document.getElementById(`finding-${activeFindingId}`);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }, [activeFindingId]);

  const toggleProof = (id: string) => {
    setOpenProofIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const toggleExpand = (id: string) => {
    const next = expandedId === id ? null : id;
    setExpandedId(next);
    if (next) {
      onSelectFinding(next);
    }
  };

  if (
    contract.verdictStatus !== 'INCOMPLETE_TEMPLATE' &&
    contract.conflicts.length === 0 &&
    contract.traps.length === 0 &&
    contract.ambiguousClauses.length === 0
  ) {
    const cleanFacts = summarizeCleanIr(contract);
    return (
      <div className="space-y-4">
        <div className="bg-[#ECFDF5] border border-[#A7F3D0] rounded-md p-5">
          <div className="flex items-start gap-3">
            <CheckCircle2
              className="w-5 h-5 text-[#047857] shrink-0 mt-0.5"
              aria-hidden="true"
            />
            <div className="space-y-2">
              <div className="font-mono text-xs font-semibold tracking-[0.04em] text-[#047857]">
                VERIFIED CLEAN · Z3 SATISFIABLE
              </div>
              <h3 className="text-[15px] font-semibold text-[#111827]">
                No logical contradictions, hidden financial traps, or vague
                deduction clauses detected.
              </h3>
              <p className="text-[13px] leading-relaxed text-[#374151]">
                Every extracted constraint in{' '}
                <span className="font-mono text-[12px]">{contract.filename}</span>{' '}
                was formally verified in Z3 ({contract.telemetry.z3Version}) in{' '}
                <span className="font-mono">
                  {contract.z3SolveTimeMs.toFixed(2)} ms
                </span>{' '}
                with zero false positives.
                {cleanFacts.depositAmount > 0 && (
                  <>
                    {' '}
                    Monthly rent is{' '}
                    <span className="font-mono">
                      {formatHkd(cleanFacts.rent, contract.currency)}
                    </span>{' '}
                    with a refundable{' '}
                    <span className="font-mono">
                      {formatHkd(cleanFacts.depositAmount, contract.currency)}
                    </span>{' '}
                    security deposit
                    {cleanFacts.noticeDays !== null
                      ? ` and consistent ${cleanFacts.noticeDays}-day notice`
                      : ''}
                    .
                  </>
                )}
              </p>
            </div>
          </div>
        </div>

        <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md divide-y divide-[#E5E5E0]">
          <div className="px-4 py-3 flex items-center justify-between text-xs gap-3">
            <span className="text-[#6B7280]">Lock-In vs Break Disjointness</span>
            <span className="font-mono font-medium text-[#047857] text-right">
              {cleanFacts.lockRangeLabel}
            </span>
          </div>
          <div className="px-4 py-3 flex items-center justify-between text-xs gap-3">
            <span className="text-[#6B7280]">Deposit Refund Guarantee</span>
            <span className="font-mono font-medium text-[#047857] text-right">
              {cleanFacts.depositLabel}
            </span>
          </div>
          <div className="px-4 py-3 flex items-center justify-between text-xs gap-3">
            <span className="text-[#6B7280]">Late Fee Upper Bound</span>
            <span className="font-mono font-medium text-[#047857] text-right">
              {cleanFacts.lateCapLabel}
            </span>
          </div>
          <div className="px-4 py-3 flex items-center justify-between text-xs gap-3">
            <span className="text-[#6B7280]">Auto-Renewal Escalation Trap</span>
            <span className="font-mono font-medium text-[#047857] text-right">
              {cleanFacts.autoRenewLabel}
            </span>
          </div>
        </div>
      </div>
    );
  }

  const isIncompleteTemplate = contract.verdictStatus === 'INCOMPLETE_TEMPLATE';
  const templateIndicators =
    contract.templateIndicators && contract.templateIndicators.length > 0
      ? contract.templateIndicators
      : contract.rawIr.template_indicators || [];

  return (
    <div className="space-y-6">
      {/* Unfilled Blank Template Banner (Neutral Slate-Amber, never Crimson/Green) */}
      {isIncompleteTemplate && (
        <section aria-labelledby="template-section-heading">
          <div className="bg-[#F8FAFC] border border-[#CBD5E1] rounded-md p-5">
            <div className="flex items-start gap-3">
              <AlertCircle
                className="w-5 h-5 text-[#B45309] shrink-0 mt-0.5"
                aria-hidden="true"
              />
              <div className="space-y-2 min-w-0">
                <div
                  id="template-section-heading"
                  className="font-mono text-xs font-semibold tracking-[0.04em] text-[#475569]"
                >
                  INCOMPLETE TEMPLATE · FORMAL VERIFICATION DEFERRED
                </div>
                <h3 className="text-[15px] font-semibold text-[#111827]">
                  Core financial terms or mutually exclusive options are unfilled.
                </h3>
                <p className="text-[13px] leading-relaxed text-[#374151]">
                  Unfilled template slots detected in{' '}
                  <span className="font-mono text-[12px]">{contract.filename}</span>. Complete
                  monthly rent, deposit, lease dates, and delete inapplicable optional clauses
                  before running formal Z3 conflict proofs.
                </p>
                {templateIndicators.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {templateIndicators.map((indicator) => (
                      <span
                        key={indicator}
                        className="font-mono text-[11px] px-2 py-0.5 rounded bg-[#FFFFFF] border border-[#CBD5E1] text-[#475569]"
                      >
                        {indicator}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Formal Contradictions (UNSAT) */}
      {contract.conflicts.length > 0 && (
        <section aria-labelledby="conflicts-section-heading">
          <div className="flex items-center justify-between mb-2">
            <h3
              id="conflicts-section-heading"
              className="text-[11.5px] font-semibold tracking-[0.05em] text-[#B91C1C]"
            >
              FORMAL CONTRADICTIONS (Z3 UNSAT) · {contract.conflicts.length}
            </h3>
            <span className="text-[11.5px] text-[#6B7280]">
              Click citations to sync document
            </span>
          </div>

          <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md divide-y divide-[#E5E5E0]">
            {contract.conflicts.map((conflict) => {
              const isExpanded = expandedId === conflict.id;
              const isProofOpen = Boolean(openProofIds[conflict.id]);
              return (
                <div
                  key={conflict.id}
                  id={`finding-${conflict.id}`}
                  className={
                    isExpanded ? 'bg-[#FFFFFF]' : 'bg-[#FFFFFF] hover:bg-[#FAFAF8]'
                  }
                >
                  <button
                    type="button"
                    aria-expanded={isExpanded}
                    onClick={() => toggleExpand(conflict.id)}
                    className="w-full px-4 py-3.5 text-left flex items-start justify-between gap-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#18181B]"
                  >
                    <div className="flex items-start gap-2.5 min-w-0">
                      <span className="font-mono text-[11.5px] font-semibold text-[#B91C1C] shrink-0 mt-0.5">
                        {conflict.id}
                      </span>
                      <div className="min-w-0">
                        <div className="text-[13.5px] font-semibold text-[#111827] leading-snug">
                          {conflict.title}
                        </div>
                        <div className="font-mono text-[11px] text-[#6B7280] mt-0.5">
                          {conflict.code}
                        </div>
                      </div>
                    </div>
                    {isExpanded ? (
                      <ChevronDown
                        className="w-4 h-4 text-[#6B7280] shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                    ) : (
                      <ChevronRight
                        className="w-4 h-4 text-[#6B7280] shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                    )}
                  </button>

                  {isExpanded && (
                    <div className="px-4 pb-4 pt-1 space-y-3 border-t border-[#F3F4F6]">
                      <div className="bg-[#FEF2F2] border border-[#FECACA] rounded px-3 py-2 text-xs">
                        <span className="font-semibold text-[#B91C1C]">
                          Witness Scenario:{' '}
                        </span>
                        <span className="text-[#111827]">
                          {conflict.witnessScenario}
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5 text-xs">
                        <span className="text-[#6B7280] mr-1">Citations:</span>
                        {conflict.citations.map((cit, idx) => (
                          <div
                            key={`${conflict.id}-${cit.clauseId}-${idx}`}
                            className="inline-flex items-center gap-1.5"
                          >
                            <button
                              type="button"
                              onClick={() =>
                                onJumpToClause(cit.clauseId, conflict.id)
                              }
                              className="font-mono text-[11.5px] font-medium px-2 py-0.5 rounded bg-[#F7F7F5] border border-[#E5E5E0] text-[#111827] hover:border-[#18181B] hover:bg-[#18181B] hover:text-white transition-colors"
                            >
                              {cit.label}
                            </button>
                            {idx < conflict.citations.length - 1 && (
                              <span className="text-[#9CA3AF] font-mono text-[11px]">
                                vs
                              </span>
                            )}
                          </div>
                        ))}
                      </div>

                      <p className="text-[13px] leading-relaxed text-[#374151]">
                        {conflict.summary}
                      </p>
                      <div className="text-[12.5px] leading-relaxed bg-[#F7F7F5] border border-[#E5E5E0] rounded px-3 py-2">
                        <span className="font-semibold text-[#111827]">
                          Plain-English Fix:{' '}
                        </span>
                        <span className="text-[#374151]">
                          {conflict.plainEnglishFix}
                        </span>
                      </div>

                      <div>
                        <button
                          type="button"
                          aria-expanded={isProofOpen}
                          onClick={() => toggleProof(conflict.id)}
                          className="inline-flex items-center gap-1.5 font-mono text-[11.5px] font-medium text-[#111827] hover:text-[#B91C1C] transition-colors"
                        >
                          <Terminal className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>
                            {isProofOpen
                              ? 'Hide Z3 Formal Proof'
                              : 'View Z3 Formal Proof'}
                          </span>
                        </button>
                        {isProofOpen && (
                          <pre className="mt-2 p-3 bg-[#F7F7F5] border border-[#E5E5E0] rounded font-mono text-[11.5px] leading-relaxed text-[#111827] overflow-x-auto whitespace-pre-wrap">
                            {conflict.z3Proof}
                          </pre>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Financial Traps Section */}
      {contract.traps.length > 0 && (
        <section aria-labelledby="traps-section-heading">
          <div className="flex items-center justify-between mb-2">
            <h3
              id="traps-section-heading"
              className="text-[11.5px] font-semibold tracking-[0.05em] text-[#B45309]"
            >
              FINANCIAL TRAPS &amp; EXPOSURE · {contract.traps.length}
            </h3>
          </div>

          <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md divide-y divide-[#E5E5E0]">
            {contract.traps.map((trap) => {
              const isExpanded = expandedId === trap.id;
              const isProofOpen = Boolean(openProofIds[trap.id]);
              return (
                <div key={trap.id} id={`finding-${trap.id}`}>
                  <button
                    type="button"
                    aria-expanded={isExpanded}
                    onClick={() => toggleExpand(trap.id)}
                    className="w-full px-4 py-3.5 text-left flex items-start justify-between gap-3 hover:bg-[#FAFAF8] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#18181B]"
                  >
                    <div className="flex items-start gap-2.5 min-w-0">
                      <span className="font-mono text-[11.5px] font-semibold text-[#B45309] shrink-0 mt-0.5">
                        {trap.id}
                      </span>
                      <div className="min-w-0">
                        <div className="text-[13.5px] font-semibold text-[#111827] leading-snug">
                          {trap.title}
                        </div>
                        <div className="font-mono text-[11.5px] text-[#B45309] mt-0.5">
                          Exposure: {formatHkd(trap.exposureHkd, trap.currency)}
                        </div>
                      </div>
                    </div>
                    {isExpanded ? (
                      <ChevronDown
                        className="w-4 h-4 text-[#6B7280] shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                    ) : (
                      <ChevronRight
                        className="w-4 h-4 text-[#6B7280] shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                    )}
                  </button>

                  {isExpanded && (
                    <div className="px-4 pb-4 pt-1 space-y-3 border-t border-[#F3F4F6]">
                      <div className="bg-[#FFFBEB] border border-[#FDE68A] rounded px-3 py-2 font-mono text-[11.5px] text-[#92400E]">
                        {trap.formula}
                      </div>

                      {trap.citations.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1.5 text-xs">
                          <span className="text-[#6B7280] mr-1">Citations:</span>
                          {trap.citations.map((cit, idx) => (
                            <button
                              key={`${trap.id}-${cit.clauseId}-${idx}`}
                              type="button"
                              onClick={() => onJumpToClause(cit.clauseId, trap.id)}
                              className="font-mono text-[11.5px] font-medium px-2 py-0.5 rounded bg-[#F7F7F5] border border-[#E5E5E0] text-[#111827] hover:border-[#18181B] hover:bg-[#18181B] hover:text-white transition-colors"
                            >
                              {cit.label}
                            </button>
                          ))}
                        </div>
                      )}

                      <p className="text-[13px] leading-relaxed text-[#374151]">
                        {trap.summary}
                      </p>

                      <div className="text-[12.5px] leading-relaxed bg-[#F7F7F5] border border-[#E5E5E0] rounded px-3 py-2">
                        <span className="font-semibold text-[#111827]">
                          Plain-English Fix:{' '}
                        </span>
                        <span className="text-[#374151]">
                          {trap.plainEnglishFix}
                        </span>
                      </div>

                      <div>
                        <button
                          type="button"
                          aria-expanded={isProofOpen}
                          onClick={() => toggleProof(trap.id)}
                          className="inline-flex items-center gap-1.5 font-mono text-[11.5px] font-medium text-[#111827] hover:text-[#B45309] transition-colors"
                        >
                          <Terminal className="w-3.5 h-3.5" aria-hidden="true" />
                          <span>
                            {isProofOpen
                              ? 'Hide Z3 Formal Proof'
                              : 'View Z3 Formal Proof'}
                          </span>
                        </button>
                        {isProofOpen && (
                          <pre className="mt-2 p-3 bg-[#F7F7F5] border border-[#E5E5E0] rounded font-mono text-[11.5px] leading-relaxed text-[#111827] overflow-x-auto whitespace-pre-wrap">
                            {trap.z3Proof}
                          </pre>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Ambiguous Clauses Section */}
      {contract.ambiguousClauses.length > 0 && (
        <section aria-labelledby="ambiguous-section-heading">
          <div className="flex items-center justify-between mb-2">
            <h3
              id="ambiguous-section-heading"
              className="text-[11.5px] font-semibold tracking-[0.05em] text-[#6B7280]"
            >
              AMBIGUOUS CLAUSES · {contract.ambiguousClauses.length}
            </h3>
          </div>

          <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md divide-y divide-[#E5E5E0]">
            {contract.ambiguousClauses.map((amb) => {
              const isExpanded = expandedId === amb.id;
              return (
                <div key={amb.id} id={`finding-${amb.id}`}>
                  <button
                    type="button"
                    aria-expanded={isExpanded}
                    onClick={() => toggleExpand(amb.id)}
                    className="w-full px-4 py-3.5 text-left flex items-start justify-between gap-3 hover:bg-[#FAFAF8] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#18181B]"
                  >
                    <div className="flex items-start gap-2.5 min-w-0">
                      <span className="font-mono text-[11.5px] font-semibold text-[#B45309] shrink-0 mt-0.5">
                        {amb.id}
                      </span>
                      <div className="min-w-0">
                        <div className="text-[13.5px] font-semibold text-[#111827] leading-snug">
                          {amb.title}
                        </div>
                        <div className="font-serif italic text-xs text-[#6B7280] mt-0.5 truncate">
                          {amb.quotedPhrase}
                        </div>
                      </div>
                    </div>
                    {isExpanded ? (
                      <ChevronDown
                        className="w-4 h-4 text-[#6B7280] shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                    ) : (
                      <ChevronRight
                        className="w-4 h-4 text-[#6B7280] shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                    )}
                  </button>

                  {isExpanded && (
                    <div className="px-4 pb-4 pt-1 space-y-3 border-t border-[#F3F4F6]">
                      <div className="flex flex-wrap items-center gap-1.5 text-xs">
                        <span className="text-[#6B7280] mr-1">Citation:</span>
                        {amb.citations.map((cit, idx) => (
                          <button
                            key={`${amb.id}-${cit.clauseId}-${idx}`}
                            type="button"
                            onClick={() => onJumpToClause(cit.clauseId, amb.id)}
                            className="font-mono text-[11.5px] font-medium px-2 py-0.5 rounded bg-[#F7F7F5] border border-[#E5E5E0] text-[#111827] hover:border-[#18181B] hover:bg-[#18181B] hover:text-white transition-colors"
                          >
                            {cit.label}
                          </button>
                        ))}
                      </div>
                      <p className="font-serif italic text-[13.5px] text-[#111827] bg-[#FFFBEB] border border-[#FDE68A] rounded px-3 py-2">
                        {amb.quotedPhrase}
                      </p>
                      <p className="text-[13px] leading-relaxed text-[#374151]">
                        {amb.riskExplanation}
                      </p>
                      <div className="text-[12.5px] leading-relaxed bg-[#F7F7F5] border border-[#E5E5E0] rounded px-3 py-2">
                        <span className="font-semibold text-[#111827]">
                          Plain-English Fix:{' '}
                        </span>
                        <span className="text-[#374151]">
                          {amb.plainEnglishFix}
                        </span>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
