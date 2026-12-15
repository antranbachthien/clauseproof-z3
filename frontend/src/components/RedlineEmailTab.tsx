import { useEffect, useState } from 'react';
import { Check, Copy, Download, FileJson, Loader2, Sparkles } from 'lucide-react';
import type { ContractAuditBundle, ModelConfig } from '../types/clauseproof';
import {
  polishRedlineEmail,
  rehydrateText,
} from '../services/clauseproofService';

interface RedlineEmailTabProps {
  contract: ContractAuditBundle;
  modelConfig: ModelConfig;
}

function triggerFileDownload(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

/**
 * Reverse-maps known original values back to PII tokens so editing while rehydrated
 * preserves seamless toggling back to masked mode.
 */
function maskKnownOriginals(
  text: string,
  entities: ContractAuditBundle['piiEntities']
): string {
  let output = text;
  const sorted = [...entities].sort(
    (a, b) => b.originalValue.length - a.originalValue.length
  );
  for (const entity of sorted) {
    if (entity.originalValue) {
      output = output.split(entity.originalValue).join(entity.token);
    }
  }
  return output;
}

export function RedlineEmailTab({ contract, modelConfig }: RedlineEmailTabProps) {
  const [rehydrateLocal, setRehydrateLocal] = useState(false);
  const [maskedSubject, setMaskedSubject] = useState(contract.redlineDraft.subject);
  const [maskedBody, setMaskedBody] = useState(contract.redlineDraft.body);
  const [copied, setCopied] = useState(false);
  const [isPolishing, setIsPolishing] = useState(false);
  const [polishNotice, setPolishNotice] = useState<string | null>(null);

  // Reset draft when switching contracts
  useEffect(() => {
    setRehydrateLocal(false);
    setMaskedSubject(contract.redlineDraft.subject);
    setMaskedBody(contract.redlineDraft.body);
    setCopied(false);
    setPolishNotice(null);
  }, [contract.id, contract.redlineDraft.subject, contract.redlineDraft.body]);

  // 100% client-side local rehydration — ZERO network calls
  const displayedSubject = rehydrateLocal
    ? rehydrateText(maskedSubject, contract.piiEntities)
    : maskedSubject;

  const displayedBody = rehydrateLocal
    ? rehydrateText(maskedBody, contract.piiEntities)
    : maskedBody;

  const handleSubjectChange = (value: string) => {
    setMaskedSubject(
      rehydrateLocal ? maskKnownOriginals(value, contract.piiEntities) : value
    );
  };

  const handleBodyChange = (value: string) => {
    setMaskedBody(
      rehydrateLocal ? maskKnownOriginals(value, contract.piiEntities) : value
    );
  };

  const handlePolishMasked = async () => {
    setIsPolishing(true);
    setPolishNotice(null);
    try {
      const res = await polishRedlineEmail({
        subject: maskedSubject,
        body: maskedBody,
        piiValuesToBlock: contract.piiEntities.map((e) => e.originalValue),
        baseUrl: modelConfig.backendBaseUrl,
        apiKeyOverride: modelConfig.apiKeyOverride,
        primaryModel: modelConfig.primaryModel,
        fallbackModel: modelConfig.fallbackModel,
      });
      setMaskedSubject(res.subject);
      setMaskedBody(res.body);
      setPolishNotice(
        `Polished masked draft via ${res.modelUsed} (${res.tokensIn} in / ${res.tokensOut} out, ${res.latencyMs.toFixed(0)} ms · 0 raw PII sent)`
      );
    } catch (err) {
      setPolishNotice(
        err instanceof Error ? err.message : 'Unable to polish draft.'
      );
    } finally {
      setIsPolishing(false);
    }
  };

  const handleCopyEmail = async () => {
    const fullText = `Subject: ${displayedSubject}\n\n${displayedBody}`;
    try {
      await navigator.clipboard.writeText(fullText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = fullText;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    }
  };

  const handleDownloadTxt = () => {
    const fullText = `Subject: ${displayedSubject}\n\n${displayedBody}\n`;
    const baseName = contract.filename.replace(/\.(pdf|txt)$/i, '');
    triggerFileDownload(
      `${baseName}_redline.txt`,
      fullText,
      'text/plain;charset=utf-8'
    );
  };

  const handleDownloadAuditJson = () => {
    const exportPayload = {
      exported_at: new Date().toISOString(),
      contract_id: contract.id,
      filename: contract.filename,
      verdict: contract.verdictStatus,
      formal_conflicts: contract.conflicts,
      financial_traps: contract.traps,
      ambiguous_clauses: contract.ambiguousClauses,
      ir: contract.rawIr,
      pii_entities_masked_count: contract.piiEntities.length,
      pii_transmitted_to_cloud: 0,
      z3_solve_time_ms: contract.z3SolveTimeMs,
      telemetry: contract.telemetry,
    };
    const baseName = contract.filename.replace(/\.(pdf|txt)$/i, '');
    triggerFileDownload(
      `${baseName}_audit.json`,
      JSON.stringify(exportPayload, null, 2),
      'application/json;charset=utf-8'
    );
  };

  return (
    <div className="space-y-4">
      {/* Clean Action Bar & Local Privacy Rehydration Toggle */}
      <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md divide-y divide-[#E5E5E0]">
        <div className="px-3.5 py-2.5 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleCopyEmail}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-[#18181B] hover:bg-[#27272A] rounded-md transition-colors whitespace-nowrap"
          >
            {copied ? (
              <Check className="w-3.5 h-3.5" aria-hidden="true" />
            ) : (
              <Copy className="w-3.5 h-3.5" aria-hidden="true" />
            )}
            <span>{copied ? 'Copied' : 'Copy Email'}</span>
          </button>

          <button
            type="button"
            onClick={handleDownloadTxt}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium text-[#111827] bg-[#FFFFFF] border border-[#E5E5E0] hover:border-[#18181B] rounded-md transition-colors whitespace-nowrap"
          >
            <Download className="w-3.5 h-3.5 text-[#6B7280]" aria-hidden="true" />
            <span>Download .txt</span>
          </button>

          <button
            type="button"
            onClick={handleDownloadAuditJson}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium text-[#111827] bg-[#FFFFFF] border border-[#E5E5E0] hover:border-[#18181B] rounded-md transition-colors whitespace-nowrap"
          >
            <FileJson className="w-3.5 h-3.5 text-[#6B7280]" aria-hidden="true" />
            <span>Download Audit JSON</span>
          </button>

          <button
            type="button"
            disabled={isPolishing}
            onClick={handlePolishMasked}
            title="Polish the masked draft using Gemini (raw PII is never transmitted)"
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium text-[#111827] bg-[#F7F7F5] border border-[#E5E5E0] hover:border-[#18181B] disabled:opacity-60 rounded-md transition-colors whitespace-nowrap"
          >
            {isPolishing ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-[#6B7280]" aria-hidden="true" />
            ) : (
              <Sparkles className="w-3.5 h-3.5 text-[#6B7280]" aria-hidden="true" />
            )}
            <span>{isPolishing ? 'Polishing…' : 'Polish (Masked)'}</span>
          </button>
        </div>

        {/* Prominent Local Rehydration Toggle */}
        <div className="px-3.5 py-2.5 bg-[#F7F7F5] flex items-center justify-between gap-3">
          <div>
            <div className="text-xs font-medium text-[#111827] leading-tight">
              Rehydrate Real PII Locally
            </div>
            <div className="font-mono text-[10.5px] text-[#6B7280] mt-0.5">
              On-device only · 0 network calls
            </div>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={rehydrateLocal}
            aria-label="Rehydrate Real PII Locally"
            onClick={() => setRehydrateLocal((prev) => !prev)}
            className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-[#18181B] ${
              rehydrateLocal
                ? 'bg-[#047857] border-[#047857]'
                : 'bg-[#E5E5E0] border-[#D1D5DB]'
            }`}
          >
            <span
              className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white transition-transform duration-150 ${
                rehydrateLocal ? 'translate-x-4' : 'translate-x-0.5'
              }`}
            />
          </button>
        </div>
      </div>

      {polishNotice && (
        <div
          role="status"
          className="text-[11.5px] font-mono text-[#374151] bg-[#FFFFFF] border border-[#E5E5E0] rounded-md px-3.5 py-2"
        >
          {polishNotice}
        </div>
      )}

      {/* Spacious Editable Email Surface */}
      <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md overflow-hidden">
        <div className="px-4 py-3 border-b border-[#E5E5E0] flex items-center gap-3">
          <label
            htmlFor="redline-email-subject"
            className="text-xs font-medium text-[#6B7280] shrink-0 w-14"
          >
            Subject
          </label>
          <input
            id="redline-email-subject"
            type="text"
            value={displayedSubject}
            onChange={(e) => handleSubjectChange(e.target.value)}
            className="w-full text-[13px] font-medium text-[#111827] bg-transparent focus:outline-none"
          />
        </div>

        <div className="p-4">
          <label htmlFor="redline-email-body" className="sr-only">
            Redline negotiation email body
          </label>
          <textarea
            id="redline-email-body"
            rows={17}
            value={displayedBody}
            onChange={(e) => handleBodyChange(e.target.value)}
            className="w-full text-[13.5px] leading-[1.68] text-[#111827] bg-transparent resize-y focus:outline-none font-sans"
          />
        </div>

        <div className="px-4 py-2.5 bg-[#F7F7F5] border-t border-[#E5E5E0] flex items-center justify-between text-[11px] font-mono text-[#6B7280]">
          <span>
            Mode:{' '}
            {rehydrateLocal
              ? 'LOCAL REHYDRATED (RAW HK VALUES)'
              : 'MASKED TOKENS (CLOUD-SAFE)'}
          </span>
          <span>Editable · Auto-synced</span>
        </div>
      </div>
    </div>
  );
}
