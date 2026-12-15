import { useEffect, useRef, useState } from 'react';
import {
  Check,
  ChevronDown,
  FileUp,
  RotateCw,
  Settings,
} from 'lucide-react';
import type {
  AuditPipelineStage,
  ContractAuditBundle,
  SampleListItem,
} from '../types/clauseproof';

interface TopBarProps {
  activeContract: ContractAuditBundle | null;
  samples: SampleListItem[];
  pipelineStage: AuditPipelineStage;
  isVerifying: boolean;
  onReturnHome: () => void;
  onSelectSample: (sampleId: string) => void;
  onTriggerUpload: () => void;
  onRerunAudit: () => void;
  onOpenSettings: () => void;
}

const PIPELINE_STEPS: Array<{ key: AuditPipelineStage; label: string }> = [
  { key: 'pii_shield', label: 'Local PII Shield' },
  { key: 'gemini_formalizer', label: 'Gemini Formalizer' },
  { key: 'z3_solver', label: 'Z3 SMT Solver' },
  { key: 'ready', label: 'Ready' },
];

export function TopBar({
  activeContract,
  samples,
  pipelineStage,
  isVerifying,
  onReturnHome,
  onSelectSample,
  onTriggerUpload,
  onRerunAudit,
  onOpenSettings,
}: TopBarProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const handleClickOutside = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [menuOpen]);

  const isAuditing =
    isVerifying || (pipelineStage !== 'idle' && pipelineStage !== 'ready');
  const showPipelineStrip = pipelineStage !== 'idle';
  const activeStepIndex = PIPELINE_STEPS.findIndex(
    (step) => step.key === pipelineStage
  );

  return (
    <div className="sticky top-0 z-30 bg-[#FFFFFF] border-b border-[#E5E5E0]">
      <header className="h-14 px-3 sm:px-6 flex items-center justify-between gap-2 sm:gap-4">
        {/* Left Zone: Brand mark + optional breadcrumb switcher */}
        <div className="flex items-center gap-2 sm:gap-2.5 min-w-0 flex-1">
          <button
            type="button"
            onClick={onReturnHome}
            className="flex items-center gap-2 sm:gap-2.5 text-[#111827] hover:opacity-80 transition-opacity focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#18181B] rounded-md py-1 pr-0.5 shrink-0"
            aria-label="ClauseProof home"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-hidden="true"
              className="shrink-0"
            >
              <rect
                x="2.5"
                y="2.5"
                width="19"
                height="19"
                rx="3.5"
                stroke="#18181B"
                strokeWidth="1.75"
              />
              <path
                d="M7 15.5H17"
                stroke="#18181B"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
              <path
                d="M8.5 11.25L10.85 13.5L15.75 8.25"
                stroke="#18181B"
                strokeWidth="1.75"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span className="text-[15px] font-semibold tracking-[-0.02em] whitespace-nowrap">
              ClauseProof
            </span>
          </button>

          {activeContract && (
            <>
              <span
                className="text-[#D1D5DB] text-sm select-none shrink-0"
                aria-hidden="true"
              >
                /
              </span>
              <div className="relative min-w-0 flex-1 max-w-[320px]" ref={menuRef}>
                <button
                  type="button"
                  onClick={() => setMenuOpen((prev) => !prev)}
                  disabled={isAuditing}
                  aria-expanded={menuOpen}
                  aria-haspopup="menu"
                  className="flex items-center gap-1 sm:gap-1.5 px-2 sm:px-2.5 py-1.5 text-[13px] sm:text-sm font-medium text-[#111827] hover:bg-[#F7F7F5] disabled:opacity-60 rounded-md transition-colors max-w-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#18181B]"
                >
                  <span className="truncate">{activeContract.shortTitle}</span>
                  <ChevronDown
                    className={`w-3.5 h-3.5 text-[#6B7280] shrink-0 transition-transform duration-150 ${
                      menuOpen ? 'rotate-180' : ''
                    }`}
                    aria-hidden="true"
                  />
                </button>

                {menuOpen && (
                  <div
                    role="menu"
                    aria-label="Switch tenancy contract"
                    className="fixed sm:absolute left-3 right-3 sm:left-0 sm:right-auto mt-1.5 sm:w-[380px] bg-[#FFFFFF] border border-[#E5E5E0] rounded-lg py-1.5 z-50"
                  >
                    <div className="px-3 py-1.5 text-[11px] font-medium tracking-[0.04em] text-[#6B7280]">
                      BUILT-IN HONG KONG SAMPLES
                    </div>
                    {samples.map((sample) => {
                      const isCurrent = sample.id === activeContract.sampleId;
                      return (
                        <button
                          key={sample.id}
                          type="button"
                          role="menuitem"
                          onClick={() => {
                            setMenuOpen(false);
                            onSelectSample(sample.id);
                          }}
                          className={`w-full text-left px-3 py-2 flex items-start justify-between gap-3 transition-colors ${
                            isCurrent
                              ? 'bg-[#F7F7F5] text-[#111827]'
                              : 'text-[#111827] hover:bg-[#FAFAF8]'
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="text-[13px] font-medium truncate">
                              {sample.label}
                            </div>
                            <div className="text-[12px] text-[#6B7280] truncate mt-0.5">
                              {sample.filename}
                            </div>
                          </div>
                          {isCurrent && (
                            <Check
                              className="w-3.5 h-3.5 text-[#111827] mt-0.5 shrink-0"
                              aria-hidden="true"
                            />
                          )}
                        </button>
                      );
                    })}
                    <div className="my-1.5 border-t border-[#E5E5E0]" />
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setMenuOpen(false);
                        onTriggerUpload();
                      }}
                      className="w-full text-left px-3 py-2 flex items-center gap-2 text-[13px] font-medium text-[#111827] hover:bg-[#F7F7F5] transition-colors"
                    >
                      <FileUp
                        className="w-3.5 h-3.5 text-[#6B7280]"
                        aria-hidden="true"
                      />
                      <span>Upload local .pdf or .txt contract…</span>
                    </button>
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        {/* Right Zone: Privacy readout, Re-run Z3 Audit CTA, Settings */}
        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          {activeContract && (
            <>
              <span className="hidden lg:inline-block font-mono text-[12px] text-[#6B7280] whitespace-nowrap">
                {activeContract.piiEntities.length} PII Masked · 0 Sent to Cloud
              </span>
              <button
                type="button"
                onClick={onRerunAudit}
                disabled={isAuditing}
                aria-label="Re-run Z3 Audit"
                className="inline-flex items-center gap-1.5 px-2.5 sm:px-3.5 py-2 text-xs font-medium text-white bg-[#18181B] hover:bg-[#27272A] disabled:opacity-65 rounded-md transition-colors whitespace-nowrap shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-[#18181B]"
              >
                <RotateCw
                  className={`w-3.5 h-3.5 ${isAuditing ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
                <span className="hidden sm:inline">
                  {isAuditing ? 'Auditing…' : 'Re-run Z3 Audit'}
                </span>
                <span className="sm:hidden">
                  {isAuditing ? 'Auditing…' : 'Re-run'}
                </span>
              </button>
            </>
          )}

          <button
            type="button"
            onClick={onOpenSettings}
            aria-label="Open model and backend settings"
            className="w-8 h-8 inline-flex items-center justify-center rounded-md border border-[#E5E5E0] text-[#6B7280] hover:text-[#111827] hover:bg-[#F7F7F5] transition-colors shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#18181B]"
          >
            <Settings className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
      </header>

      {/* 4-Stage Pipeline Progress Strip (visible during live verification) */}
      {showPipelineStrip && (
        <div
          role="status"
          aria-live="polite"
          className="px-4 sm:px-6 py-2 bg-[#F7F7F5] border-t border-[#E5E5E0] flex items-center justify-between gap-4 overflow-x-auto"
        >
          <div className="flex items-center gap-2 text-xs font-mono whitespace-nowrap">
            {PIPELINE_STEPS.map((step, idx) => {
              const isCompleted = activeStepIndex > idx || pipelineStage === 'ready';
              const isCurrent = activeStepIndex === idx && pipelineStage !== 'ready';
              return (
                <div key={step.key} className="flex items-center gap-2">
                  <span
                    className={
                      isCompleted
                        ? 'text-[#047857] font-medium'
                        : isCurrent
                          ? 'text-[#111827] font-semibold'
                          : 'text-[#6B7280]'
                    }
                  >
                    {isCompleted ? '✓ ' : isCurrent ? '• ' : ''}
                    {step.label}
                  </span>
                  {idx < PIPELINE_STEPS.length - 1 && (
                    <span className="text-[#9CA3AF]" aria-hidden="true">
                      →
                    </span>
                  )}
                </div>
              );
            })}
          </div>
          <span className="font-mono text-[11px] text-[#6B7280] whitespace-nowrap">
            {pipelineStage === 'ready' && activeContract
              ? `Z3 solved in ${activeContract.z3SolveTimeMs.toFixed(2)} ms · ${activeContract.telemetry.modelUsed}`
              : 'Neuro-symbolic pipeline running…'}
          </span>
        </div>
      )}
    </div>
  );
}
