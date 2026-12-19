import { useEffect, useRef } from 'react';
import type {
  ContractAuditBundle,
  ModelConfig,
  WhatIfInputs,
} from '../types/clauseproof';
import { formatHkd } from '../services/clauseproofService';
import { RiskReportTab } from './RiskReportTab';
import { WhatIfTab } from './WhatIfTab';
import { PrivacyAuditTab } from './PrivacyAuditTab';
import { RedlineEmailTab } from './RedlineEmailTab';

export type InspectorTabId = 'risk' | 'whatif' | 'privacy' | 'redline';

interface InspectorPaneProps {
  contract: ContractAuditBundle;
  modelConfig: ModelConfig;
  activeTab: InspectorTabId;
  onChangeTab: (tab: InspectorTabId) => void;
  activeFindingId: string | null;
  onSelectFinding: (findingId: string) => void;
  onJumpToClause: (clauseId: string, findingId: string) => void;
  whatIfInputs: WhatIfInputs;
  onChangeWhatIfInputs: (next: WhatIfInputs) => void;
}

const TABS: Array<{ id: InspectorTabId; label: string }> = [
  { id: 'risk', label: 'Risk Report' },
  { id: 'whatif', label: 'What-If Simulator' },
  { id: 'privacy', label: 'Privacy & Audit' },
  { id: 'redline', label: 'Redline Email' },
];

export function InspectorPane({
  contract,
  modelConfig,
  activeTab,
  onChangeTab,
  activeFindingId,
  onSelectFinding,
  onJumpToClause,
  whatIfInputs,
  onChangeWhatIfInputs,
}: InspectorPaneProps) {
  const tabPanelRef = useRef<HTMLDivElement>(null);

  // Reset vertical scroll cleanly whenever switching tabs or loading a new contract
  // so the top controls (including the 3 What-If sliders) are never clipped.
  useEffect(() => {
    if (tabPanelRef.current) {
      tabPanelRef.current.scrollTop = 0;
    }
  }, [activeTab, contract.id]);

  const verdictAccent =
    contract.verdictStatus === 'CRITICAL_CONFLICT'
      ? {
          bar: 'bg-[#B91C1C]',
          text: 'text-[#B91C1C]',
          kpiExposure: 'text-[#B91C1C]',
        }
      : contract.verdictStatus === 'INCOMPLETE_TEMPLATE'
        ? {
            bar: 'bg-[#475569]',
            text: 'text-[#475569]',
            kpiExposure: 'text-[#64748B]',
          }
        : contract.verdictStatus === 'FINANCIAL_TRAP_WARNING'
          ? {
              bar: 'bg-[#B45309]',
              text: 'text-[#B45309]',
              kpiExposure: 'text-[#B45309]',
            }
          : {
              bar: 'bg-[#047857]',
              text: 'text-[#047857]',
              kpiExposure: 'text-[#047857]',
            };

  return (
    <section
      aria-label="Formal verification inspector"
      className="flex flex-col h-full min-h-0 overflow-hidden bg-[#FFFFFF]"
    >
      {/* 1. Compact Executive Verdict Header */}
      <div className="px-5 pt-4 pb-3.5 border-b border-[#E5E5E0] shrink-0 bg-[#FFFFFF]">
        <div className="flex items-stretch gap-3">
          <span
            className={`w-[2px] rounded-full shrink-0 ${verdictAccent.bar}`}
            aria-hidden="true"
          />
          <div className="min-w-0">
            <div
              className={`font-mono text-[11px] font-semibold tracking-[0.06em] ${verdictAccent.text}`}
            >
              {contract.verdictLabel}
            </div>
            <h1 className="text-[16px] font-semibold text-[#111827] tracking-[-0.015em] leading-snug mt-0.5 truncate">
              {contract.shortTitle}
            </h1>
            <p className="text-[12.5px] text-[#6B7280] mt-0.5 leading-snug">
              {contract.verdictSummary}
            </p>
          </div>
        </div>

        {/* 4-Column KPI Strip separated by hairline vertical dividers */}
        <div className="mt-3.5 pt-3 border-t border-[#E5E5E0] grid grid-cols-2 sm:grid-cols-4 gap-y-3 sm:gap-y-0 sm:divide-x divide-[#E5E5E0]">
          <div className="sm:pr-3">
            <div className="text-[11px] text-[#6B7280]">Formal Conflicts</div>
            <div
              data-testid="kpi-conflicts"
              className={`font-mono text-[15px] font-semibold mt-0.5 ${
                contract.formalConflictsCount > 0
                  ? 'text-[#B91C1C]'
                  : 'text-[#111827]'
              }`}
            >
              {contract.formalConflictsCount}
            </div>
          </div>

          <div className="sm:px-3">
            <div className="text-[11px] text-[#6B7280]">Worst-Case Exposure</div>
            <div
              data-testid="kpi-exposure"
              className={`font-mono text-[15px] font-semibold mt-0.5 ${verdictAccent.kpiExposure}`}
            >
              {formatHkd(contract.worstCaseExposureHkd, contract.currency)}
            </div>
          </div>

          <div className="sm:px-3">
            <div className="text-[11px] text-[#6B7280]">Ambiguous Clauses</div>
            <div
              data-testid="kpi-ambiguous"
              className={`font-mono text-[15px] font-semibold mt-0.5 ${
                contract.ambiguousClausesCount > 0
                  ? 'text-[#B45309]'
                  : 'text-[#111827]'
              }`}
            >
              {contract.ambiguousClausesCount}
            </div>
          </div>

          <div className="sm:pl-3">
            <div className="text-[11px] text-[#6B7280]">Z3 Solve Time</div>
            <div
              data-testid="kpi-z3-ms"
              className="font-mono text-[15px] font-semibold text-[#111827] mt-0.5"
            >
              {contract.z3SolveTimeMs.toFixed(2)} ms
            </div>
          </div>
        </div>
      </div>

      {/* 2. Minimal Underline Tab Navigation */}
      <div
        role="tablist"
        aria-label="Inspector sections"
        className="px-5 border-b border-[#E5E5E0] flex items-center gap-6 overflow-x-auto shrink-0 bg-[#FFFFFF]"
      >
        {TABS.map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`tab-${tab.id}`}
              aria-selected={isActive}
              aria-controls={`tabpanel-${tab.id}`}
              onClick={() => onChangeTab(tab.id)}
              className={`relative py-3 text-[13px] font-medium transition-colors whitespace-nowrap shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#18181B] ${
                isActive
                  ? 'text-[#111827]'
                  : 'text-[#6B7280] hover:text-[#111827]'
              }`}
            >
              {tab.label}
              {isActive && (
                <span
                  className="absolute bottom-0 left-0 right-0 h-[2px] bg-[#18181B]"
                  aria-hidden="true"
                />
              )}
            </button>
          );
        })}
      </div>

      {/* 3. Independently Scrollable Tab Panel Content */}
      <div
        ref={tabPanelRef}
        role="tabpanel"
        id={`tabpanel-${activeTab}`}
        aria-labelledby={`tab-${activeTab}`}
        className="flex-1 min-h-0 overflow-y-auto cp-scroll px-5 py-4 bg-[#FAFAF8]"
      >
        {activeTab === 'risk' && (
          <RiskReportTab
            contract={contract}
            activeFindingId={activeFindingId}
            onSelectFinding={onSelectFinding}
            onJumpToClause={onJumpToClause}
          />
        )}
        {activeTab === 'whatif' && (
          <WhatIfTab
            contract={contract}
            modelConfig={modelConfig}
            inputs={whatIfInputs}
            onChangeInputs={onChangeWhatIfInputs}
          />
        )}
        {activeTab === 'privacy' && <PrivacyAuditTab contract={contract} />}
        {activeTab === 'redline' && (
          <RedlineEmailTab contract={contract} modelConfig={modelConfig} />
        )}
      </div>
    </section>
  );
}
