import { useRef, useState } from 'react';
import { ArrowRight, FileText, Loader2, Upload } from 'lucide-react';
import type {
  AuditPipelineStage,
  SampleListItem,
} from '../types/clauseproof';

interface LandingViewProps {
  samples: SampleListItem[];
  isLoadingSamples: boolean;
  isVerifying: boolean;
  verifyingLabel: string | null;
  pipelineStage: AuditPipelineStage;
  onSelectSample: (sampleId: string) => void;
  onUploadFile: (file: File) => void;
  onRetry?: () => void;
  uploadNotice: string | null;
}

const STAGE_LABELS: Record<AuditPipelineStage, string> = {
  idle: '',
  pii_shield: 'Stage 01/04 · Masking PII locally on-device…',
  gemini_formalizer: 'Stage 02/04 · Extracting TenancyContractIR via Gemini (masked text only)…',
  z3_solver: 'Stage 03/04 · Running deterministic Z3 SMT proofs & worst-case optimization…',
  ready: 'Stage 04/04 · Verification complete — opening inspector…',
};

export function LandingView({
  samples,
  isLoadingSamples,
  isVerifying,
  verifyingLabel,
  pipelineStage,
  onSelectSample,
  onUploadFile,
  onRetry,
  uploadNotice,
}: LandingViewProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0 || isVerifying) return;
    onUploadFile(files[0]);
  };

  return (
    <main className="min-h-[calc(100vh-56px)] bg-[#F7F7F5] px-5 sm:px-6 py-8 sm:py-10">
      <div className="max-w-3xl mx-auto">
        {/* 1. Unboxed Editorial Header */}
        <section className="space-y-3">
          <h1 className="text-[30px] sm:text-[36px] font-semibold tracking-[-0.025em] leading-[1.15] text-[#111827] [text-wrap:balance]">
            Verify residential leases before you sign.
          </h1>
          <p className="text-[15px] leading-[1.6] text-[#6B7280] max-w-[68ch]">
            Upload an English tenancy agreement to detect cross-page
            contradictions and hidden financial traps. Personal data is masked
            locally on your device before Gemini extracts structured terms for
            deterministic mathematical proof in the Z3 solver.
          </p>
        </section>

        {/* 2. Slim 4-Stage Pipeline Hairline Strip (Single line on desktop, zero right-edge crowding) */}
        <div
          aria-label="Four-stage verification pipeline"
          className="mt-6 py-3 border-y border-[#E5E5E0] flex flex-wrap sm:flex-nowrap items-center sm:justify-between gap-x-2 gap-y-1.5 text-[11px] sm:text-[11.5px] tracking-[-0.01em] text-[#6B7280]"
        >
          <span className="font-mono text-[#111827] whitespace-nowrap">
            01 Local PII Shield
          </span>
          <span className="text-[#9CA3AF]" aria-hidden="true">
            →
          </span>
          <span className="font-mono text-[#111827] whitespace-nowrap">
            02 Gemini Formalizer
          </span>
          <span className="text-[#9CA3AF]" aria-hidden="true">
            →
          </span>
          <span className="font-mono text-[#111827] whitespace-nowrap">
            03 Z3 Formal Proof
          </span>
          <span className="text-[#9CA3AF]" aria-hidden="true">
            →
          </span>
          <span className="font-mono text-[#111827] whitespace-nowrap">
            04 What-If &amp; Redline
          </span>
        </div>

        {/* Live Verification Progress Banner (shown while awaiting real Gemini + Z3 backend) */}
        {isVerifying && (
          <div
            role="status"
            aria-live="polite"
            className="mt-5 bg-[#FFFFFF] border border-[#18181B] rounded-lg px-4 py-3.5 flex items-center justify-between gap-3"
          >
            <div className="flex items-center gap-3 min-w-0">
              <Loader2
                className="w-4 h-4 text-[#18181B] animate-spin shrink-0"
                aria-hidden="true"
              />
              <div className="min-w-0">
                <div className="text-[13px] font-medium text-[#111827] truncate">
                  Auditing {verifyingLabel || 'tenancy contract'}
                </div>
                <div className="font-mono text-[11.5px] text-[#6B7280] mt-0.5">
                  {STAGE_LABELS[pipelineStage] || 'Running neuro-symbolic verification…'}
                </div>
              </div>
            </div>
            <span className="font-mono text-[11px] text-[#047857] bg-[#ECFDF5] border border-[#A7F3D0] rounded px-2 py-0.5 whitespace-nowrap shrink-0">
              ZERO RAW PII SENT
            </span>
          </div>
        )}

        {/* 3. Single White Upload Workspace */}
        <section className="mt-6" aria-label="Upload tenancy contract">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              if (!isVerifying) setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragging(false);
              handleFiles(e.dataTransfer.files);
            }}
            className={`bg-[#FFFFFF] border rounded-lg px-6 py-7 text-center transition-colors ${
              isDragging
                ? 'border-[#18181B] bg-[#FAFAF8]'
                : 'border-[#E5E5E0]'
            } ${isVerifying ? 'opacity-70' : ''}`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.txt,text/plain,application/pdf"
              disabled={isVerifying}
              className="sr-only"
              aria-label="Choose a contract file"
              onChange={(e) => {
                handleFiles(e.target.files);
                e.target.value = '';
              }}
            />

            <div className="mx-auto w-9 h-9 rounded-md border border-[#E5E5E0] bg-[#F7F7F5] flex items-center justify-center text-[#111827]">
              <Upload className="w-4 h-4" aria-hidden="true" />
            </div>

            <p className="mt-3 text-[14px] font-medium text-[#111827]">
              Drop a Hong Kong tenancy agreement (.pdf or .txt) here
            </p>
            <p className="mt-1 text-[13px] text-[#6B7280]">
              Masked locally before cloud processing — zero raw PII transmitted.
            </p>

            <div className="mt-4">
              <button
                type="button"
                disabled={isVerifying}
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-2 px-4 py-2 text-[13px] font-medium text-white bg-[#18181B] hover:bg-[#27272A] disabled:opacity-60 rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-[#18181B]"
              >
                <FileText className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Choose a contract file</span>
              </button>
            </div>

            {uploadNotice && (
              <div
                role="alert"
                className="mt-3.5 text-xs font-mono text-[#B91C1C] bg-[#FEF2F2] border border-[#FECACA] rounded-md px-3.5 py-2.5 inline-flex flex-col sm:flex-row sm:items-center gap-2.5 text-left max-w-xl"
              >
                <span className="break-words">{uploadNotice}</span>
                {onRetry && !isVerifying && (
                  <button
                    type="button"
                    onClick={onRetry}
                    className="px-2.5 py-1 text-[11.5px] font-medium text-white bg-[#B91C1C] hover:bg-[#991B1B] rounded whitespace-nowrap shrink-0 self-start sm:self-center transition-colors"
                  >
                    Retry Audit
                  </button>
                )}
              </div>
            )}
          </div>
        </section>

        {/* 4. Compact 3-Row Sample Audit List */}
        <section className="mt-7" aria-labelledby="sample-audit-heading">
          <div
            id="sample-audit-heading"
            className="text-[11px] font-medium tracking-[0.06em] text-[#6B7280] mb-2"
          >
            OR AUDIT A BUILT-IN HONG KONG TENANCY SAMPLE
          </div>

          <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-lg divide-y divide-[#E5E5E0]">
            {isLoadingSamples && samples.length === 0 ? (
              <div className="px-5 py-6 text-center text-xs font-mono text-[#6B7280]">
                Loading built-in Hong Kong tenancy samples from /api/samples…
              </div>
            ) : (
              samples.map((sample) => {
                const indicatorColor =
                  sample.accentHint === 'CRITICAL_CONFLICT'
                    ? 'bg-[#B91C1C]'
                    : sample.accentHint === 'FINANCIAL_TRAP_WARNING'
                      ? 'bg-[#B45309]'
                      : 'bg-[#047857]';

                return (
                  <div
                    key={sample.id}
                    className="px-4 sm:px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-[#FAFAF8] transition-colors"
                  >
                    <div className="flex items-start gap-3 min-w-0">
                      <span
                        className={`w-[2px] self-stretch rounded-full shrink-0 ${indicatorColor}`}
                        aria-hidden="true"
                      />
                      <div className="min-w-0">
                        <div className="text-[14px] font-medium text-[#111827] leading-snug">
                          {sample.label}
                        </div>
                        <p className="text-[12.5px] text-[#6B7280] mt-0.5 leading-snug">
                          {sample.shortDescription}
                        </p>
                      </div>
                    </div>

                    <button
                      type="button"
                      disabled={isVerifying}
                      onClick={() => onSelectSample(sample.id)}
                      aria-label={`Audit ${sample.label}`}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-[12.5px] font-medium text-[#111827] border border-[#E5E5E0] bg-[#FFFFFF] hover:bg-[#18181B] hover:text-white hover:border-[#18181B] disabled:opacity-55 rounded-md transition-colors whitespace-nowrap shrink-0 self-start sm:self-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#18181B]"
                    >
                      <span>Audit Sample</span>
                      <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </section>

        {/* 5. Quiet Footer Disclaimer */}
        <footer className="mt-7 text-center text-[12px] text-[#6B7280]">
          ClauseProof performs deterministic neuro-symbolic mathematical
          verification of contract clauses and does not constitute formal legal
          advice.
        </footer>
      </div>
    </main>
  );
}
