import { useEffect, useState } from 'react';
import { RefreshCw, X } from 'lucide-react';
import type { ModelConfig } from '../types/clauseproof';

interface SettingsModalProps {
  isOpen: boolean;
  config: ModelConfig;
  onSave: (next: ModelConfig) => void;
  onRefreshHealth: (baseUrl?: string) => void;
  onClose: () => void;
}

export function SettingsModal({
  isOpen,
  config,
  onSave,
  onRefreshHealth,
  onClose,
}: SettingsModalProps) {
  const [backendBaseUrl, setBackendBaseUrl] = useState(config.backendBaseUrl);
  const [primaryModel, setPrimaryModel] = useState(config.primaryModel);
  const [fallbackModel, setFallbackModel] = useState(config.fallbackModel);
  const [apiKeyOverride, setApiKeyOverride] = useState(config.apiKeyOverride);

  useEffect(() => {
    setBackendBaseUrl(config.backendBaseUrl);
    setPrimaryModel(config.primaryModel);
    setFallbackModel(config.fallbackModel);
    setApiKeyOverride(config.apiKeyOverride);
  }, [config, isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSave({
      ...config,
      backendBaseUrl: backendBaseUrl.trim() || '/api',
      primaryModel: primaryModel.trim() || config.primaryModel,
      fallbackModel: fallbackModel.trim() || config.fallbackModel,
      apiKeyOverride: apiKeyOverride.trim(),
    });
    onClose();
  };

  const healthBadge =
    config.healthStatus === 'connected'
      ? { label: 'CONNECTED · FASTAPI', cls: 'text-[#047857] bg-[#ECFDF5] border-[#A7F3D0]' }
      : config.healthStatus === 'error'
        ? { label: 'OFFLINE / ERROR', cls: 'text-[#B91C1C] bg-[#FEF2F2] border-[#FECACA]' }
        : { label: 'CONNECTING…', cls: 'text-[#6B7280] bg-[#F7F7F5] border-[#E5E5E0]' };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/25 p-4"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-modal-title"
        className="w-full max-w-lg bg-[#FFFFFF] border border-[#E5E5E0] rounded-lg overflow-hidden"
      >
        <div className="px-5 py-4 border-b border-[#E5E5E0] flex items-center justify-between">
          <div>
            <h2
              id="settings-modal-title"
              className="text-[15px] font-semibold text-[#111827]"
            >
              Verification Engine &amp; Model Configuration
            </h2>
            <p className="text-xs text-[#6B7280] mt-0.5">
              Live FastAPI backend health, solver version, and model routing
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings modal"
            className="w-8 h-8 inline-flex items-center justify-center rounded-md text-[#6B7280] hover:text-[#111827] hover:bg-[#F7F7F5] transition-colors"
          >
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-5">
          {/* Live /api/health Status */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <div className="text-xs font-medium text-[#111827]">
                Live Backend Stack (/api/health)
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`font-mono text-[10.5px] font-semibold px-2 py-0.5 rounded border ${healthBadge.cls}`}
                >
                  {healthBadge.label}
                </span>
                <button
                  type="button"
                  onClick={() => onRefreshHealth(backendBaseUrl)}
                  aria-label="Refresh backend health"
                  className="p-1 rounded border border-[#E5E5E0] text-[#6B7280] hover:text-[#111827] hover:bg-[#F7F7F5]"
                >
                  <RefreshCw className="w-3 h-3" aria-hidden="true" />
                </button>
              </div>
            </div>
            <div className="bg-[#F7F7F5] border border-[#E5E5E0] rounded-md px-3.5 py-2.5 font-mono text-xs text-[#111827] space-y-1">
              <div>
                Primary: <span className="font-semibold">{primaryModel}</span> ·
                Fallback: <span className="font-semibold">{fallbackModel}</span>
              </div>
              <div className="text-[#6B7280]">
                Solver: {config.solverVersion}
              </div>
              <div className="text-[#6B7280]">
                Server GEMINI_API_KEY:{' '}
                <span
                  className={
                    config.apiKeyConfigured
                      ? 'text-[#047857] font-medium'
                      : 'text-[#B45309] font-medium'
                  }
                >
                  {config.apiKeyConfigured ? 'Configured' : 'Not set (use override below)'}
                </span>
              </div>
            </div>
          </div>

          {/* Backend Endpoint */}
          <div className="space-y-1.5">
            <label
              htmlFor="fastapi-base-url"
              className="block text-xs font-medium text-[#111827]"
            >
              FastAPI Endpoint Base Path
            </label>
            <input
              id="fastapi-base-url"
              type="text"
              value={backendBaseUrl}
              onChange={(e) => setBackendBaseUrl(e.target.value)}
              placeholder="/api"
              className="w-full px-3 py-2 text-xs font-mono bg-white border border-[#E5E5E0] rounded-md text-[#111827] focus:outline-none focus:border-[#18181B]"
            />
          </div>

          {/* Model Override */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <label
                htmlFor="primary-model-input"
                className="block text-xs font-medium text-[#111827]"
              >
                Primary Formalizer Model
              </label>
              <input
                id="primary-model-input"
                type="text"
                value={primaryModel}
                onChange={(e) => setPrimaryModel(e.target.value)}
                className="w-full px-3 py-2 text-xs font-mono bg-white border border-[#E5E5E0] rounded-md text-[#111827] focus:outline-none focus:border-[#18181B]"
              />
            </div>
            <div className="space-y-1.5">
              <label
                htmlFor="fallback-model-input"
                className="block text-xs font-medium text-[#111827]"
              >
                Fallback Formalizer Model
              </label>
              <input
                id="fallback-model-input"
                type="text"
                value={fallbackModel}
                onChange={(e) => setFallbackModel(e.target.value)}
                className="w-full px-3 py-2 text-xs font-mono bg-white border border-[#E5E5E0] rounded-md text-[#111827] focus:outline-none focus:border-[#18181B]"
              />
            </div>
          </div>

          {/* Optional Session API Key Override */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label
                htmlFor="api-key-override-input"
                className="block text-xs font-medium text-[#111827]"
              >
                Optional Gemini API Key Override (Session Only)
              </label>
              {apiKeyOverride && (
                <button
                  type="button"
                  onClick={() => setApiKeyOverride('')}
                  className="text-[11px] font-mono text-[#6B7280] hover:text-[#111827]"
                >
                  Clear
                </button>
              )}
            </div>
            <input
              id="api-key-override-input"
              type="password"
              autoComplete="off"
              value={apiKeyOverride}
              onChange={(e) => setApiKeyOverride(e.target.value)}
              placeholder="Leave blank to use server GEMINI_API_KEY"
              className="w-full px-3 py-2 text-xs font-mono bg-white border border-[#E5E5E0] rounded-md text-[#111827] focus:outline-none focus:border-[#18181B]"
            />
            <p className="text-[11px] text-[#6B7280] leading-relaxed">
              Held strictly in React memory (never persisted to localStorage) and
              sent only to <span className="font-mono">/api/verify</span> after
              local PII masking completes.
            </p>
          </div>

          <div className="pt-1 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 text-xs font-medium text-[#6B7280] hover:text-[#111827] rounded-md transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 text-xs font-medium text-white bg-[#18181B] hover:bg-[#27272A] rounded-md transition-colors"
            >
              Save Configuration
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
