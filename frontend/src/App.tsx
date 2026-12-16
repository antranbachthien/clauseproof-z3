import { useCallback, useEffect, useRef, useState } from 'react';
import type {
  AuditPipelineStage,
  ContractAuditBundle,
  ModelConfig,
  SampleListItem,
  WhatIfInputs,
} from './types/clauseproof';
import {
  DEFAULT_MODEL_CONFIG,
  fetchHealth,
  fetchSamples,
  verifyContract,
} from './services/clauseproofService';
import { TopBar } from './components/TopBar';
import { LandingView } from './components/LandingView';
import { ContractViewer } from './components/ContractViewer';
import { InspectorPane, type InspectorTabId } from './components/InspectorPane';
import { SettingsModal } from './components/SettingsModal';

const DEFAULT_WHAT_IF: WhatIfInputs = {
  exitMonth: 6,
  noticeDays: 30,
  rentDelayDays: 0,
};

type VerifySource =
  | { kind: 'sample'; sampleId: string; label: string }
  | { kind: 'file'; file: File; label: string };

export default function App() {
  const [samples, setSamples] = useState<SampleListItem[]>([]);
  const [isLoadingSamples, setIsLoadingSamples] = useState(true);
  const [activeContract, setActiveContract] =
    useState<ContractAuditBundle | null>(null);
  const [lastSource, setLastSource] = useState<VerifySource | null>(null);
  const [activeTab, setActiveTab] = useState<InspectorTabId>('risk');
  const [activeFindingId, setActiveFindingId] = useState<string | null>(null);
  const [scrollRequest, setScrollRequest] = useState<{
    clauseId: string;
    nonce: number;
  } | null>(null);
  const [whatIfInputs, setWhatIfInputs] =
    useState<WhatIfInputs>(DEFAULT_WHAT_IF);
  const [pipelineStage, setPipelineStage] =
    useState<AuditPipelineStage>('idle');
  const [isVerifying, setIsVerifying] = useState(false);
  const [verifyingLabel, setVerifyingLabel] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [modelConfig, setModelConfig] =
    useState<ModelConfig>(DEFAULT_MODEL_CONFIG);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);

  const hiddenUploadRef = useRef<HTMLInputElement>(null);
  const pipelineTimersRef = useRef<number[]>([]);
  const activeVerifyAbortRef = useRef<AbortController | null>(null);
  const inFlightKeyRef = useRef<string | null>(null);

  const clearPipelineTimers = useCallback(() => {
    for (const id of pipelineTimersRef.current) {
      window.clearTimeout(id);
    }
    pipelineTimersRef.current = [];
  }, []);

  useEffect(() => {
    return () => {
      clearPipelineTimers();
      activeVerifyAbortRef.current?.abort();
    };
  }, [clearPipelineTimers]);

  const loadHealthAndSamples = useCallback(async (baseUrl = '/api') => {
    setIsLoadingSamples(true);
    try {
      const [health, sampleList] = await Promise.all([
        fetchHealth(baseUrl),
        fetchSamples(baseUrl),
      ]);
      setModelConfig((prev) => ({
        ...prev,
        backendBaseUrl: baseUrl,
        primaryModel: health.primary_model,
        fallbackModel: health.fallback_model,
        solverVersion: `Z3 ${health.z3_version} (SMT / Optimize)`,
        apiKeyConfigured: health.api_key_configured,
        healthStatus: 'connected',
      }));
      setSamples(sampleList);
      setUploadNotice(null);
    } catch (err) {
      setModelConfig((prev) => ({
        ...prev,
        healthStatus: 'error',
      }));
      setUploadNotice(
        err instanceof Error
          ? `Backend connection error: ${err.message}`
          : 'Unable to reach ClauseProof FastAPI backend.'
      );
    } finally {
      setIsLoadingSamples(false);
    }
  }, []);

  useEffect(() => {
    void loadHealthAndSamples('/api');
  }, [loadHealthAndSamples]);

  const executeVerification = useCallback(
    async (source: VerifySource, bypassCache = false) => {
      const requestKey =
        source.kind === 'sample'
          ? `sample:${source.sampleId}`
          : `file:${source.file.name}:${source.file.size}:${source.file.lastModified}`;
      if (inFlightKeyRef.current === requestKey) {
        return;
      }

      activeVerifyAbortRef.current?.abort();
      const controller = new AbortController();
      activeVerifyAbortRef.current = controller;
      inFlightKeyRef.current = requestKey;

      clearPipelineTimers();
      setLastSource(source);
      setIsVerifying(true);
      setVerifyingLabel(source.label);
      setUploadNotice(null);
      setPipelineStage('pii_shield');

      // Realistic progressive visual stages while waiting for FastAPI + Gemini + Z3
      const t1 = window.setTimeout(
        () => setPipelineStage('gemini_formalizer'),
        220
      );
      const t2 = window.setTimeout(() => setPipelineStage('z3_solver'), 1800);
      pipelineTimersRef.current = [t1, t2];

      try {
        const sampleMeta =
          source.kind === 'sample'
            ? samples.find((s) => s.id === source.sampleId)
            : undefined;

        const bundle = await verifyContract({
          sampleId: source.kind === 'sample' ? source.sampleId : undefined,
          sampleMeta,
          file: source.kind === 'file' ? source.file : undefined,
          baseUrl: modelConfig.backendBaseUrl,
          apiKeyOverride: modelConfig.apiKeyOverride,
          primaryModel: modelConfig.primaryModel,
          fallbackModel: modelConfig.fallbackModel,
          bypassCache,
          signal: controller.signal,
        });

        if (controller.signal.aborted) return;

        clearPipelineTimers();
        setLastSource(source);
        setActiveContract(bundle);
        setActiveTab('risk');
        setActiveFindingId(
          bundle.conflicts[0]?.id ??
            bundle.traps[0]?.id ??
            bundle.ambiguousClauses[0]?.id ??
            null
        );
        setWhatIfInputs(DEFAULT_WHAT_IF);
        setScrollRequest(null);
        setPipelineStage('ready');

        const tDone = window.setTimeout(() => setPipelineStage('idle'), 2600);
        pipelineTimersRef.current = [tDone];
      } catch (err) {
        if (controller.signal.aborted) return;
        clearPipelineTimers();
        setPipelineStage('idle');
        setUploadNotice(
          err instanceof Error
            ? err.message
            : 'Verification failed. Please check the backend logs or API key.'
        );
      } finally {
        if (inFlightKeyRef.current === requestKey) {
          inFlightKeyRef.current = null;
        }
        if (!controller.signal.aborted) {
          setIsVerifying(false);
          setVerifyingLabel(null);
        }
      }
    },
    [
      clearPipelineTimers,
      modelConfig.apiKeyOverride,
      modelConfig.backendBaseUrl,
      modelConfig.fallbackModel,
      modelConfig.primaryModel,
      samples,
    ]
  );

  const handleSelectSample = useCallback(
    (sampleId: string) => {
      const found = samples.find((s) => s.id === sampleId);
      void executeVerification({
        kind: 'sample',
        sampleId,
        label: found?.label || sampleId,
      });
    },
    [executeVerification, samples]
  );

  const handleUploadFile = useCallback(
    (file: File) => {
      const lowerName = file.name.toLowerCase();
      if (!lowerName.endsWith('.txt') && !lowerName.endsWith('.pdf')) {
        setUploadNotice(
          'Unsupported file format. Please select a .pdf or .txt residential tenancy contract.'
        );
        return;
      }
      void executeVerification({
        kind: 'file',
        file,
        label: file.name,
      });
    },
    [executeVerification]
  );

  const handleRerunAudit = useCallback(() => {
    if (lastSource) {
      void executeVerification(lastSource, true);
    } else if (activeContract?.sampleId) {
      void executeVerification(
        {
          kind: 'sample',
          sampleId: activeContract.sampleId,
          label: activeContract.listTitle,
        },
        true
      );
    }
  }, [activeContract, executeVerification, lastSource]);

  const handleReturnHome = useCallback(() => {
    activeVerifyAbortRef.current?.abort();
    inFlightKeyRef.current = null;
    clearPipelineTimers();
    setIsVerifying(false);
    setVerifyingLabel(null);
    setPipelineStage('idle');
    setActiveContract(null);
  }, [clearPipelineTimers]);

  const handleJumpToClause = useCallback(
    (clauseId: string, findingId: string) => {
      setActiveFindingId(findingId);
      setScrollRequest({ clauseId, nonce: Date.now() });
    },
    []
  );

  const handleSelectFindingFromDoc = useCallback((findingId: string) => {
    setActiveTab('risk');
    setActiveFindingId(findingId);
  }, []);

  return (
    <div
      className={`min-h-screen bg-[#F7F7F5] text-[#111827] flex flex-col ${
        activeContract ? 'lg:h-screen lg:overflow-hidden' : ''
      }`}
    >
      {/* Hidden file input triggered from TopBar dropdown */}
      <input
        ref={hiddenUploadRef}
        type="file"
        accept=".pdf,.txt,text/plain,application/pdf"
        className="sr-only"
        aria-label="Upload local contract from navigation menu"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) handleUploadFile(f);
          e.target.value = '';
        }}
      />

      <TopBar
        activeContract={activeContract}
        samples={samples}
        pipelineStage={pipelineStage}
        isVerifying={isVerifying}
        onReturnHome={handleReturnHome}
        onSelectSample={handleSelectSample}
        onTriggerUpload={() => hiddenUploadRef.current?.click()}
        onRerunAudit={handleRerunAudit}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      {/* State A: Calm Editorial Landing View */}
      {!activeContract ? (
        <LandingView
          samples={samples}
          isLoadingSamples={isLoadingSamples}
          isVerifying={isVerifying}
          verifyingLabel={verifyingLabel}
          pipelineStage={pipelineStage}
          onSelectSample={handleSelectSample}
          onUploadFile={handleUploadFile}
          onRetry={lastSource ? () => void executeVerification(lastSource) : undefined}
          uploadNotice={uploadNotice}
        />
      ) : (
        /* State B: Split-Screen Document Inspector (calc(100vh - 56px), independent scrolling) */
        <main className="flex-1 min-h-0 flex flex-col lg:flex-row lg:overflow-hidden">
          {uploadNotice && (
            <div
              role="alert"
              className="lg:hidden px-4 py-2 text-xs font-mono text-[#B91C1C] bg-[#FEF2F2] border-b border-[#FECACA]"
            >
              {uploadNotice}
            </div>
          )}

          <div className="w-full lg:w-[52%] lg:h-full lg:min-h-0 lg:border-r border-[#E5E5E0] min-h-[540px]">
            <ContractViewer
              contract={activeContract}
              activeFindingId={activeFindingId}
              scrollRequest={scrollRequest}
              onSelectFinding={handleSelectFindingFromDoc}
            />
          </div>

          <div className="w-full lg:w-[48%] lg:h-full lg:min-h-0 border-t lg:border-t-0 border-[#E5E5E0] min-h-[600px]">
            <InspectorPane
              contract={activeContract}
              modelConfig={modelConfig}
              activeTab={activeTab}
              onChangeTab={setActiveTab}
              activeFindingId={activeFindingId}
              onSelectFinding={setActiveFindingId}
              onJumpToClause={handleJumpToClause}
              whatIfInputs={whatIfInputs}
              onChangeWhatIfInputs={setWhatIfInputs}
            />
          </div>
        </main>
      )}

      <SettingsModal
        isOpen={settingsOpen}
        config={modelConfig}
        onSave={setModelConfig}
        onRefreshHealth={(baseUrl) => {
          void loadHealthAndSamples(baseUrl || modelConfig.backendBaseUrl);
        }}
        onClose={() => setSettingsOpen(false)}
      />
    </div>
  );
}
