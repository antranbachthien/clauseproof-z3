import { useMemo, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { ContractAuditBundle } from '../types/clauseproof';
import {
  buildMaskedCloudPayload,
  getPiiCategorySummary,
} from '../services/clauseproofService';

interface PrivacyAuditTabProps {
  contract: ContractAuditBundle;
}

function renderSyntaxTintedJson(obj: object) {
  const jsonStr = JSON.stringify(obj, null, 2);
  return jsonStr.split('\n').map((line, lineIdx) => {
    const match = line.match(/^(\s*)"([^"]+)":\s*(.*)$/);
    if (!match) {
      return (
        <div key={lineIdx} className="text-[#6B7280]">
          {line}
        </div>
      );
    }
    const [, indent, key, rawVal] = match;
    const isString = rawVal.startsWith('"');
    const isBoolOrNull =
      rawVal.startsWith('true') ||
      rawVal.startsWith('false') ||
      rawVal.startsWith('null');
    const isNumber = /^-?\d/.test(rawVal);

    const valClass = isString
      ? 'text-[#047857]'
      : isNumber
        ? 'text-[#B45309]'
        : isBoolOrNull
          ? 'text-[#B91C1C]'
          : 'text-[#111827]';

    return (
      <div key={lineIdx}>
        <span>{indent}</span>
        <span className="text-[#111827] font-medium">&quot;{key}&quot;</span>
        <span className="text-[#6B7280]">: </span>
        <span className={valClass}>{rawVal}</span>
      </div>
    );
  });
}

export function PrivacyAuditTab({ contract }: PrivacyAuditTabProps) {
  const [payloadOpen, setPayloadOpen] = useState(false);
  const [irOpen, setIrOpen] = useState(true);

  const categorySummary = useMemo(
    () => getPiiCategorySummary(contract.piiEntities),
    [contract.piiEntities]
  );

  const maskedPayload = useMemo(
    () => buildMaskedCloudPayload(contract),
    [contract]
  );

  return (
    <div className="space-y-6">
      {/* Live Execution Telemetry */}
      <section aria-labelledby="telemetry-heading" className="space-y-2">
        <h3
          id="telemetry-heading"
          className="text-[11.5px] font-semibold tracking-[0.05em] text-[#6B7280]"
        >
          PIPELINE TELEMETRY · LIVE BACKEND RUN
        </h3>
        <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md grid grid-cols-2 divide-y divide-[#E5E5E0]">
          <div className="px-3.5 py-2.5 border-r border-[#E5E5E0]">
            <div className="text-[11px] text-[#6B7280]">Formalizer Model</div>
            <div
              title={contract.telemetry.modelUsed}
              className="font-mono text-[11.5px] font-semibold text-[#111827] mt-0.5 break-all"
            >
              {contract.telemetry.modelUsed}
            </div>
          </div>
          <div className="px-3.5 py-2.5">
            <div className="text-[11px] text-[#6B7280]">Tokens (In / Out)</div>
            <div className="font-mono text-[11.5px] font-semibold text-[#111827] mt-0.5">
              {contract.telemetry.tokensIn.toLocaleString()} /{' '}
              {contract.telemetry.tokensOut.toLocaleString()}
            </div>
          </div>
          <div className="px-3.5 py-2.5 border-r border-[#E5E5E0]">
            <div className="text-[11px] text-[#6B7280]">LLM Latency</div>
            <div className="font-mono text-[11.5px] font-semibold text-[#111827] mt-0.5">
              {contract.telemetry.irSource === 'bundled_sample_ir'
                ? '0 ms (Bundled IR · 0 quota)'
                : contract.telemetry.irSource === 'memory_cache'
                  ? '0 ms (Session cache)'
                  : `${contract.telemetry.llmLatencyMs.toFixed(0)} ms (Live API)`}
            </div>
          </div>
          <div className="px-3.5 py-2.5">
            <div className="text-[11px] text-[#6B7280]">Z3 Solver</div>
            <div className="font-mono text-[11.5px] font-semibold text-[#111827] mt-0.5">
              v{contract.telemetry.z3Version} ({contract.z3SolveTimeMs.toFixed(2)} ms)
            </div>
          </div>
        </div>
        {contract.telemetry.irSource === 'bundled_sample_ir' && (
          <p className="text-[11.5px] text-[#4B5563] bg-[#F7F7F5] border border-[#E5E5E0] rounded px-3 py-2 leading-relaxed">
            Built-in sample loaded from a SHA-256-verified pre-extracted Gemini IR snapshot
            (0 daily API quota consumed). Layer 1 PII Shield, Layer 3 Z3 v
            {contract.telemetry.z3Version} proofs, and Layer 4 Redline ran live on CPU. Click{' '}
            <span className="font-semibold text-[#111827]">Re-run Z3 Audit</span> or upload any
            custom .pdf/.txt to call live Gemini.
          </p>
        )}
      </section>

      {/* Layer 1: Zero-PII Cloud Proof */}
      <section aria-labelledby="layer1-heading" className="space-y-3">
        <div>
          <h3
            id="layer1-heading"
            className="text-[11.5px] font-semibold tracking-[0.05em] text-[#6B7280]"
          >
            LAYER 1 · ZERO-PII CLOUD PROOF
          </h3>
          <p className="font-mono text-xs text-[#111827] mt-1">
            {contract.piiEntities.length} entities masked across{' '}
            {categorySummary.length} categories · 0 raw PII sent to Gemini
          </p>
        </div>

        <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md overflow-hidden">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#E5E5E0] bg-[#F7F7F5] text-[11px] font-medium text-[#6B7280]">
                <th className="px-3.5 py-2">Category</th>
                <th className="px-3.5 py-2">Cloud Tokens</th>
                <th className="px-3.5 py-2 text-right">Masked Count</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E5E0] text-xs">
              {categorySummary.length === 0 ? (
                <tr>
                  <td
                    colSpan={3}
                    className="px-3.5 py-3 font-mono text-[11.5px] text-[#6B7280]"
                  >
                    No personal identifiers detected in this contract.
                  </td>
                </tr>
              ) : (
                categorySummary.map((row) => {
                  const tokens = contract.piiEntities
                    .filter((e) => e.category === row.category)
                    .map((e) => e.token)
                    .join(', ');
                  return (
                    <tr key={row.category}>
                      <td className="px-3.5 py-2 font-mono font-medium text-[#111827]">
                        {row.category}
                      </td>
                      <td className="px-3.5 py-2 font-mono text-[11px] text-[#6B7280]">
                        {tokens}
                      </td>
                      <td className="px-3.5 py-2 font-mono font-semibold text-[#111827] text-right">
                        {row.count}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Expandable Exact Masked Cloud Payload */}
        <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md overflow-hidden">
          <button
            type="button"
            aria-expanded={payloadOpen}
            onClick={() => setPayloadOpen((prev) => !prev)}
            className="w-full px-3.5 py-2.5 flex items-center justify-between text-xs font-medium text-[#111827] hover:bg-[#FAFAF8] transition-colors"
          >
            <span>Inspect Exact Masked Text Sent to Cloud</span>
            <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-[#6B7280]">
              <span>{payloadOpen ? 'Collapse' : 'Expand'}</span>
              {payloadOpen ? (
                <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
              ) : (
                <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
              )}
            </span>
          </button>
          {payloadOpen && (
            <pre className="p-3.5 border-t border-[#E5E5E0] bg-[#F7F7F5] font-mono text-[11.5px] leading-relaxed text-[#111827] max-h-64 overflow-y-auto cp-scroll whitespace-pre-wrap">
              {maskedPayload}
            </pre>
          )}
        </div>
      </section>

      {/* Layer 2: TenancyContractIR */}
      <section aria-labelledby="layer2-heading" className="space-y-2.5">
        <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md overflow-hidden">
          <button
            type="button"
            aria-expanded={irOpen}
            onClick={() => setIrOpen((prev) => !prev)}
            className="w-full px-3.5 py-2.5 flex items-center justify-between text-left hover:bg-[#FAFAF8] transition-colors"
          >
            <div>
              <h3
                id="layer2-heading"
                className="text-[11.5px] font-semibold tracking-[0.05em] text-[#111827]"
              >
                LAYER 2 · TENANCY CONTRACT IR (STRUCTURED JSON)
              </h3>
            </div>
            <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-[#6B7280]">
              <span>TenancyContractIR · Pydantic v2</span>
              {irOpen ? (
                <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
              ) : (
                <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
              )}
            </span>
          </button>

          {irOpen && (
            <div className="p-3.5 border-t border-[#E5E5E0] bg-[#F7F7F5] font-mono text-[11.5px] leading-relaxed overflow-x-auto max-h-80 overflow-y-auto cp-scroll">
              {renderSyntaxTintedJson(contract.rawIr)}
            </div>
          )}
        </div>
      </section>

      {/* Layer 3: Z3 SMT Audit Log */}
      <section aria-labelledby="layer3-heading" className="space-y-2">
        <h3
          id="layer3-heading"
          className="text-[11.5px] font-semibold tracking-[0.05em] text-[#6B7280]"
        >
          LAYER 3 · Z3 SMT AUDIT LOG
        </h3>
        <pre className="p-3.5 bg-[#FFFFFF] border border-[#E5E5E0] rounded-md font-mono text-[11.5px] leading-relaxed text-[#111827] overflow-x-auto whitespace-pre-wrap">
          {contract.z3AuditLog}
        </pre>
      </section>
    </div>
  );
}
