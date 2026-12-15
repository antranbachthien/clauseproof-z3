import { useEffect, useMemo, useRef, useState } from 'react';
import type {
  ContractAuditBundle,
  ContractClause,
  FindingSeverity,
  PiiEntity,
} from '../types/clauseproof';

interface ContractViewerProps {
  contract: ContractAuditBundle;
  activeFindingId: string | null;
  scrollRequest: { clauseId: string; nonce: number } | null;
  onSelectFinding: (findingId: string, clauseId: string) => void;
}

type PiiViewMode = 'masked' | 'original';

function renderClauseTokens(
  maskedText: string,
  piiEntities: PiiEntity[],
  mode: PiiViewMode
) {
  const entityMap = new Map<string, PiiEntity>();
  for (const entity of piiEntities) {
    entityMap.set(entity.token, entity);
  }

  const parts = maskedText.split(/(\[[A-Z_]+_\d+\])/g);
  return parts.map((part, idx) => {
    const entity = entityMap.get(part);
    if (!entity) {
      return <span key={idx}>{part}</span>;
    }

    if (mode === 'masked') {
      return (
        <span
          key={idx}
          title={`Masked ${entity.category} (stays on device)`}
          className="inline-block font-mono text-[11.5px] leading-snug px-1.5 py-[1px] mx-[1px] rounded bg-[#F3F4F6] text-[#111827] border border-[#E5E5E0] align-baseline"
        >
          {entity.token}
        </span>
      );
    }

    return (
      <span
        key={idx}
        title={`Local ${entity.category} value (never sent to cloud)`}
        className="inline bg-[#ECFDF5] text-[#065F46] px-1 py-[1px] rounded-sm border-b border-[#A7F3D0]"
      >
        {entity.originalValue}
      </span>
    );
  });
}

function getClauseSeverity(clause: ContractClause): FindingSeverity | null {
  if (!clause.findingTags || clause.findingTags.length === 0) return null;
  if (clause.findingTags.some((t) => t.severity === 'conflict')) {
    return 'conflict';
  }
  if (clause.findingTags.some((t) => t.severity === 'trap')) {
    return 'trap';
  }
  return 'ambiguous';
}

export function ContractViewer({
  contract,
  activeFindingId,
  scrollRequest,
  onSelectFinding,
}: ContractViewerProps) {
  const [pageFilter, setPageFilter] = useState<'all' | number>('all');
  const [piiMode, setPiiMode] = useState<PiiViewMode>('masked');
  const [pulsingClauseId, setPulsingClauseId] = useState<string | null>(null);
  const clauseRefs = useRef<Record<string, HTMLElement | null>>({});
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);

  // Reset page filter when switching contracts
  useEffect(() => {
    setPageFilter('all');
    if (scrollContainerRef.current) {
      scrollContainerRef.current.scrollTop = 0;
    }
  }, [contract.id]);

  // Handle bidirectional scroll + pulse when a citation is clicked in the Right Pane
  useEffect(() => {
    if (!scrollRequest) return;
    const { clauseId } = scrollRequest;

    // Ensure the target page is visible
    const targetPage = contract.pages.find((p) =>
      p.clauses.some((c) => c.id === clauseId)
    );
    if (targetPage && pageFilter !== 'all' && pageFilter !== targetPage.pageNumber) {
      setPageFilter('all');
    }

    const timer = window.setTimeout(() => {
      const el = clauseRefs.current[clauseId];
      const container = scrollContainerRef.current;
      if (el && container) {
        const containerRect = container.getBoundingClientRect();
        const elRect = el.getBoundingClientRect();
        const offsetTop =
          elRect.top - containerRect.top + container.scrollTop;
        const targetScrollTop = Math.max(
          0,
          offsetTop - container.clientHeight / 2 + elRect.height / 2
        );
        container.scrollTo({ top: targetScrollTop, behavior: 'smooth' });
        setPulsingClauseId(clauseId);
        window.setTimeout(() => {
          setPulsingClauseId((prev) => (prev === clauseId ? null : prev));
        }, 950);
      }
    }, 45);

    return () => window.clearTimeout(timer);
  }, [scrollRequest, contract.pages, pageFilter]);

  const highlightedCount = useMemo(
    () =>
      contract.pages.reduce(
        (sum, page) =>
          sum +
          page.clauses.filter(
            (c) => c.findingTags && c.findingTags.length > 0
          ).length,
        0
      ),
    [contract.pages]
  );

  const visiblePages = useMemo(
    () =>
      pageFilter === 'all'
        ? contract.pages
        : contract.pages.filter((p) => p.pageNumber === pageFilter),
    [contract.pages, pageFilter]
  );

  return (
    <section
      aria-label="Contract document viewer"
      className="flex flex-col h-full min-h-0 bg-[#F7F7F5]"
    >
      {/* Sticky Pane Toolbar (44px) */}
      <div className="min-h-[44px] px-4 py-1.5 bg-[#FFFFFF] border-b border-[#E5E5E0] flex flex-wrap items-center justify-between gap-2 shrink-0">
        {/* Left: Page navigator + highlighted clause count */}
        <div className="flex items-center gap-3 min-w-0">
          <div
            role="group"
            aria-label="Filter document pages"
            className="inline-flex items-center p-0.5 bg-[#F7F7F5] border border-[#E5E5E0] rounded-md"
          >
            <button
              type="button"
              onClick={() => setPageFilter('all')}
              className={`px-2 py-1 text-[11.5px] font-medium rounded transition-colors whitespace-nowrap ${
                pageFilter === 'all'
                  ? 'bg-[#FFFFFF] text-[#111827] shadow-[0_1px_1px_rgba(0,0,0,0.06)]'
                  : 'text-[#6B7280] hover:text-[#111827]'
              }`}
            >
              All Pages
            </button>
            {contract.pages.map((page) => (
              <button
                key={page.pageNumber}
                type="button"
                onClick={() => setPageFilter(page.pageNumber)}
                className={`px-2 py-1 text-[11.5px] font-medium rounded transition-colors whitespace-nowrap ${
                  pageFilter === page.pageNumber
                    ? 'bg-[#FFFFFF] text-[#111827] shadow-[0_1px_1px_rgba(0,0,0,0.06)]'
                    : 'text-[#6B7280] hover:text-[#111827]'
                }`}
              >
                Page {page.pageNumber}
              </button>
            ))}
          </div>

          <span className="hidden xl:inline-block font-mono text-[11.5px] text-[#6B7280] whitespace-nowrap">
            {highlightedCount}{' '}
            {highlightedCount === 1 ? 'flagged clause' : 'flagged clauses'}
          </span>
        </div>

        {/* Right: Segmented PII Mask / Local View toggle */}
        <div
          role="group"
          aria-label="Document privacy view mode"
          className="inline-flex items-center p-0.5 bg-[#F7F7F5] border border-[#E5E5E0] rounded-md shrink-0"
        >
          <button
            type="button"
            aria-pressed={piiMode === 'masked'}
            onClick={() => setPiiMode('masked')}
            className={`px-2.5 py-1 text-[11.5px] font-medium rounded transition-colors whitespace-nowrap ${
              piiMode === 'masked'
                ? 'bg-[#18181B] text-white'
                : 'text-[#6B7280] hover:text-[#111827]'
            }`}
          >
            Cloud Payload: PII Masked
          </button>
          <button
            type="button"
            aria-pressed={piiMode === 'original'}
            onClick={() => setPiiMode('original')}
            className={`px-2.5 py-1 text-[11.5px] font-medium rounded transition-colors whitespace-nowrap ${
              piiMode === 'original'
                ? 'bg-[#FFFFFF] text-[#111827] shadow-[0_1px_1px_rgba(0,0,0,0.06)]'
                : 'text-[#6B7280] hover:text-[#111827]'
            }`}
          >
            Local View: Original
          </button>
        </div>
      </div>

      {/* Independent Scrollable Paper Canvas */}
      <div
        ref={scrollContainerRef}
        className="flex-1 min-h-0 overflow-y-auto cp-scroll px-4 sm:px-6 lg:px-8 py-6"
      >
        <div className="max-w-[700px] mx-auto space-y-6">
          {visiblePages.map((page) => (
            <article
              key={page.pageNumber}
              aria-label={`Page ${page.pageNumber}`}
              className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md px-6 sm:px-10 py-8 sm:py-10"
            >
              {/* Swiss Editorial Page Header */}
              <div className="pb-4 mb-6 border-b border-[#E5E5E0] flex flex-wrap items-baseline justify-between gap-2">
                <div>
                  <div className="font-mono text-[11px] font-semibold tracking-[0.08em] text-[#6B7280]">
                    PAGE {page.pageNumber}
                  </div>
                  <h2 className="font-serif text-[17px] font-semibold text-[#111827] tracking-[-0.01em] mt-0.5">
                    {page.title}
                  </h2>
                </div>
                {page.headerNote && (
                  <div className="font-mono text-[10.5px] text-[#6B7280]">
                    {renderClauseTokens(
                      page.headerNote,
                      contract.piiEntities,
                      piiMode
                    )}
                  </div>
                )}
              </div>

              {/* Clauses in Source Serif 4 */}
              <div className="space-y-5">
                {page.clauses.map((clause) => {
                  const severity = getClauseSeverity(clause);
                  const isPulsing = pulsingClauseId === clause.id;
                  const isMatchedActive =
                    activeFindingId !== null &&
                    Boolean(
                      clause.findingTags?.some(
                        (t) => t.findingId === activeFindingId
                      )
                    );

                  const surfaceClasses =
                    severity === 'conflict'
                      ? 'bg-[#FEF2F2]/75 border-l-2 border-[#B91C1C] pl-4 pr-3.5 py-3.5 rounded-r-md'
                      : severity === 'trap' || severity === 'ambiguous'
                        ? 'bg-[#FFFBEB]/85 border-l-2 border-[#B45309] pl-4 pr-3.5 py-3.5 rounded-r-md'
                        : 'pl-0.5 py-1';

                  const activeRing = isMatchedActive
                    ? severity === 'conflict'
                      ? 'ring-1 ring-[#FECACA]'
                      : 'ring-1 ring-[#FDE68A]'
                    : '';

                  return (
                    <div
                      key={clause.id}
                      id={`clause-${clause.id}`}
                      ref={(el) => {
                        clauseRefs.current[clause.id] = el;
                      }}
                      className={`transition-all duration-200 ${surfaceClasses} ${activeRing} ${
                        isPulsing ? 'clause-pulse' : ''
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                        <div className="flex items-baseline gap-2.5">
                          <span className="font-mono text-[11.5px] font-semibold tracking-[0.02em] text-[#111827]">
                            {clause.number}
                          </span>
                          <span className="font-serif text-[14.5px] font-semibold text-[#111827]">
                            {clause.heading}
                          </span>
                        </div>

                        {/* Interactive inline margin tags */}
                        {clause.findingTags && clause.findingTags.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1.5">
                            {clause.findingTags.map((tag) => {
                              const isTagSelected =
                                activeFindingId === tag.findingId;
                              const tagStyle =
                                tag.severity === 'conflict'
                                  ? isTagSelected
                                    ? 'bg-[#B91C1C] text-white border-[#B91C1C]'
                                    : 'bg-[#FFFFFF] text-[#B91C1C] border-[#FECACA] hover:bg-[#FEF2F2]'
                                  : isTagSelected
                                    ? 'bg-[#B45309] text-white border-[#B45309]'
                                    : 'bg-[#FFFFFF] text-[#B45309] border-[#FDE68A] hover:bg-[#FFFBEB]';

                              return (
                                <button
                                  key={tag.findingId}
                                  type="button"
                                  onClick={() =>
                                    onSelectFinding(tag.findingId, clause.id)
                                  }
                                  aria-label={`Inspect finding ${tag.findingId} on ${clause.number}`}
                                  className={`font-mono text-[10.5px] font-semibold px-1.5 py-0.5 rounded border transition-colors whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#18181B] ${tagStyle}`}
                                >
                                  {tag.findingId}
                                </button>
                              );
                            })}
                          </div>
                        )}
                      </div>

                      <p className="font-serif text-[15px] leading-[1.72] text-[#1F2937] whitespace-pre-line">
                        {renderClauseTokens(
                          clause.maskedText,
                          contract.piiEntities,
                          piiMode
                        )}
                      </p>
                    </div>
                  );
                })}
              </div>

              {/* Quiet Document Footer */}
              <div className="mt-8 pt-4 border-t border-[#E5E5E0] flex items-center justify-between font-mono text-[10.5px] text-[#9CA3AF]">
                <span>{contract.filename}</span>
                <span>
                  PAGE {page.pageNumber} / {contract.pages.length}
                </span>
              </div>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
