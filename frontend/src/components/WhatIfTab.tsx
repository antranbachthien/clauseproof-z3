import { useEffect, useRef, useState } from 'react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type {
  ContractAuditBundle,
  ModelConfig,
  WhatIfInputs,
  WhatIfSimulationBundle,
} from '../types/clauseproof';
import {
  formatHkd,
  simulateContractWhatIf,
} from '../services/clauseproofService';

interface WhatIfTabProps {
  contract: ContractAuditBundle;
  modelConfig: ModelConfig;
  inputs: WhatIfInputs;
  onChangeInputs: (next: WhatIfInputs) => void;
}

export function WhatIfTab({
  contract,
  modelConfig,
  inputs,
  onChangeInputs,
}: WhatIfTabProps) {
  const [simBundle, setSimBundle] = useState<WhatIfSimulationBundle>(
    contract.whatIfInitial
  );
  const [simError, setSimError] = useState<string | null>(null);
  const [isSyncing, setIsSyncing] = useState(false);

  const lastContractIdRef = useRef<string>(contract.id);
  const skipFirstFetchRef = useRef<boolean>(true);

  // Sync back to initial deterministic Z3 bundle whenever a new contract is audited
  useEffect(() => {
    if (lastContractIdRef.current !== contract.id) {
      lastContractIdRef.current = contract.id;
      skipFirstFetchRef.current = true;
      setSimBundle(contract.whatIfInitial);
      setSimError(null);
    }
  }, [contract.id, contract.whatIfInitial]);

  // Debounced (~60ms) deterministic POST /api/simulate on slider change (0 LLM tokens)
  useEffect(() => {
    const isInitialDefault =
      skipFirstFetchRef.current &&
      inputs.exitMonth === 6 &&
      inputs.noticeDays === 30 &&
      inputs.rentDelayDays === 0;

    if (isInitialDefault) {
      skipFirstFetchRef.current = false;
      setSimBundle(contract.whatIfInitial);
      return;
    }
    skipFirstFetchRef.current = false;

    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setIsSyncing(true);
      try {
        const next = await simulateContractWhatIf({
          ir: contract.rawIr,
          exitMonth: inputs.exitMonth,
          noticeDays: inputs.noticeDays,
          lateDays: inputs.rentDelayDays,
          currency: contract.currency,
          baseUrl: modelConfig.backendBaseUrl,
          signal: controller.signal,
        });
        if (!controller.signal.aborted) {
          setSimBundle(next);
          setSimError(null);
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setSimError(
            err instanceof Error ? err.message : 'Simulation request failed.'
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setIsSyncing(false);
        }
      }
    }, 60);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [
    contract.id,
    contract.rawIr,
    contract.currency,
    contract.whatIfInitial,
    inputs.exitMonth,
    inputs.noticeDays,
    inputs.rentDelayDays,
    modelConfig.backendBaseUrl,
  ]);

  const { result, curve: series } = simBundle;

  const outcomeStyles =
    result.tone === 'conflict'
      ? {
          box: 'bg-[#FEF2F2] border-[#FECACA]',
          label: 'text-[#B91C1C]',
          tag: 'CONFLICT / LOSS TRIGGERED',
        }
      : result.tone === 'warning'
        ? {
            box: 'bg-[#FFFBEB] border-[#FDE68A]',
            label: 'text-[#B45309]',
            tag: 'FINANCIAL PENALTY APPLIES',
          }
        : {
            box: 'bg-[#ECFDF5] border-[#A7F3D0]',
            label: 'text-[#047857]',
            tag: 'CLEAN & LAWFUL SCENARIO',
          };

  return (
    <div className="space-y-3.5 pt-0.5">
      {/* Top Caption Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-1.5 border-b border-[#E5E5E0]">
        <div className="text-[13px] font-semibold text-[#111827]">
          Deterministic Z3 Scenario Engine
        </div>
        <div
          data-testid="whatif-telemetry"
          className="font-mono text-[11.5px] text-[#6B7280]"
        >
          0 LLM TOKENS · {result.computeTimeMs.toFixed(2)} ms
          {isSyncing ? ' · syncing…' : ''}
        </div>
      </div>

      {/* 3 Precision Sliders inside a #F7F7F5 bordered bar (unclipped labels & thumbs) */}
      <div
        data-testid="whatif-sliders-container"
        className="bg-[#F7F7F5] border border-[#E5E5E0] rounded-md px-4 py-3.5 grid grid-cols-1 sm:grid-cols-3 gap-4 overflow-visible"
      >
        {/* Slider 1: Exit Month */}
        <div className="space-y-2 overflow-visible">
          <div className="flex items-center justify-between gap-2">
            <label
              htmlFor="slider-exit-month"
              className="text-xs font-medium text-[#111827] whitespace-nowrap"
            >
              Exit Month
            </label>
            <span className="font-mono text-xs font-semibold text-[#111827] whitespace-nowrap">
              Month {inputs.exitMonth}
            </span>
          </div>
          <div className="py-1.5 flex items-center overflow-visible">
            <input
              id="slider-exit-month"
              type="range"
              min={1}
              max={12}
              step={1}
              value={inputs.exitMonth}
              onChange={(e) =>
                onChangeInputs({ ...inputs, exitMonth: Number(e.target.value) })
              }
              className="cp-slider"
            />
          </div>
          <div className="flex justify-between font-mono text-[10.5px] text-[#6B7280]">
            <span>M1</span>
            <span>M6</span>
            <span>M12</span>
          </div>
        </div>

        {/* Slider 2: Notice Given (Days) */}
        <div className="space-y-2 overflow-visible">
          <div className="flex items-center justify-between gap-2">
            <label
              htmlFor="slider-notice-days"
              className="text-xs font-medium text-[#111827] whitespace-nowrap"
            >
              Notice Given
            </label>
            <span className="font-mono text-xs font-semibold text-[#111827] whitespace-nowrap">
              {inputs.noticeDays} days
            </span>
          </div>
          <div className="py-1.5 flex items-center overflow-visible">
            <input
              id="slider-notice-days"
              type="range"
              min={0}
              max={90}
              step={1}
              value={inputs.noticeDays}
              onChange={(e) =>
                onChangeInputs({ ...inputs, noticeDays: Number(e.target.value) })
              }
              className="cp-slider"
            />
          </div>
          <div className="flex justify-between font-mono text-[10.5px] text-[#6B7280]">
            <span>0d</span>
            <span>30d</span>
            <span>60d</span>
            <span>90d</span>
          </div>
        </div>

        {/* Slider 3: Rent Delay (Days) */}
        <div className="space-y-2 overflow-visible">
          <div className="flex items-center justify-between gap-2">
            <label
              htmlFor="slider-rent-delay"
              className="text-xs font-medium text-[#111827] whitespace-nowrap"
            >
              Rent Delay
            </label>
            <span className="font-mono text-xs font-semibold text-[#111827] whitespace-nowrap">
              {inputs.rentDelayDays} days
            </span>
          </div>
          <div className="py-1.5 flex items-center overflow-visible">
            <input
              id="slider-rent-delay"
              type="range"
              min={0}
              max={30}
              step={1}
              value={inputs.rentDelayDays}
              onChange={(e) =>
                onChangeInputs({
                  ...inputs,
                  rentDelayDays: Number(e.target.value),
                })
              }
              className="cp-slider"
            />
          </div>
          <div className="flex justify-between font-mono text-[10.5px] text-[#6B7280]">
            <span>0d</span>
            <span>15d</span>
            <span>30d</span>
          </div>
        </div>
      </div>

      {simError && (
        <div
          role="alert"
          className="text-xs font-mono text-[#B91C1C] bg-[#FEF2F2] border border-[#FECACA] rounded-md px-3 py-2"
        >
          {simError}
        </div>
      )}

      {/* Outcome Notice Bar */}
      <div className={`border rounded-md px-4 py-3 ${outcomeStyles.box}`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className={`font-mono text-[11px] font-semibold tracking-[0.04em] ${outcomeStyles.label}`}
          >
            {outcomeStyles.tag}
          </span>
          {result.triggeredRuleIds.length > 0 && (
            <span className="font-mono text-[11px] text-[#6B7280]">
              Triggered: {result.triggeredRuleIds.join(' · ')}
            </span>
          )}
        </div>
        <div className="text-[13.5px] font-semibold text-[#111827] mt-1">
          {result.headline}
        </div>
        <p className="text-[12.5px] text-[#374151] mt-0.5 leading-relaxed">
          {result.detail}
        </p>
      </div>

      {/* Highlighted Total Financial Loss + 4 Inline Breakdown Numbers */}
      <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md overflow-hidden">
        <div className="px-4 py-3.5 border-b border-[#E5E5E0] flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <div className="text-xs font-medium text-[#6B7280]">
              Total Financial Loss (Month {inputs.exitMonth})
            </div>
            {result.lateFee > 0 && (
              <div className="font-mono text-[11px] text-[#B45309] mt-0.5">
                Includes {formatHkd(result.lateFee, contract.currency)} late fee (
                {inputs.rentDelayDays}d delay)
              </div>
            )}
          </div>
          <div
            data-testid="whatif-total-loss"
            className={`font-mono text-[22px] font-semibold tracking-[-0.02em] ${
              result.totalFinancialLoss > 0 ? 'text-[#B91C1C]' : 'text-[#047857]'
            }`}
          >
            {formatHkd(result.totalFinancialLoss, contract.currency)}
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-[#E5E5E0]">
          <div className="px-3.5 py-3">
            <div className="text-[11px] text-[#6B7280]">Initial Deposit</div>
            <div className="font-mono text-[13px] font-semibold text-[#111827] mt-1">
              {formatHkd(result.initialDeposit, contract.currency)}
            </div>
          </div>
          <div className="px-3.5 py-3">
            <div className="text-[11px] text-[#6B7280]">Early Exit Penalty</div>
            <div className="font-mono text-[13px] font-semibold text-[#111827] mt-1">
              {formatHkd(result.earlyExitPenalty, contract.currency)}
            </div>
          </div>
          <div className="px-3.5 py-3">
            <div className="text-[11px] text-[#6B7280]">Forfeited Deposit</div>
            <div
              className={`font-mono text-[13px] font-semibold mt-1 ${
                result.forfeitedDeposit > 0 ? 'text-[#B91C1C]' : 'text-[#111827]'
              }`}
            >
              {formatHkd(result.forfeitedDeposit, contract.currency)}
            </div>
          </div>
          <div className="px-3.5 py-3">
            <div className="text-[11px] text-[#6B7280]">Net Deposit Refund</div>
            <div
              className={`font-mono text-[13px] font-semibold mt-1 ${
                result.netDepositRefund > 0 ? 'text-[#047857]' : 'text-[#6B7280]'
              }`}
            >
              {formatHkd(result.netDepositRefund, contract.currency)}
            </div>
          </div>
        </div>
      </div>

      {/* Recharts Visualization: Financial Impact Across Lease Months 1-12 */}
      <div className="bg-[#FFFFFF] border border-[#E5E5E0] rounded-md p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <h4 className="text-[12.5px] font-semibold text-[#111827]">
            Financial Impact Across Lease Months 1–12
          </h4>
          <div className="flex items-center gap-4 text-[11.5px] text-[#6B7280]">
            <span className="inline-flex items-center gap-1.5">
              <span
                className="w-2.5 h-[2px] bg-[#B91C1C] inline-block"
                aria-hidden="true"
              />
              Total Financial Loss
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span
                className="w-2.5 h-[2px] bg-[#047857] inline-block"
                aria-hidden="true"
              />
              Net Deposit Refund
            </span>
          </div>
        </div>

        <div className="h-[195px] w-full" data-testid="whatif-chart">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={series}
              margin={{ top: 8, right: 12, left: 4, bottom: 0 }}
            >
              <CartesianGrid
                stroke="#E5E5E0"
                strokeDasharray="0"
                vertical={false}
              />
              <XAxis
                dataKey="monthLabel"
                tick={{ fontSize: 11, fill: '#6B7280', fontFamily: 'JetBrains Mono' }}
                axisLine={{ stroke: '#E5E5E0' }}
                tickLine={false}
              />
              <YAxis
                tickFormatter={(v: number) =>
                  v === 0 ? '0' : `${Math.round(v / 1000)}k`
                }
                tick={{ fontSize: 11, fill: '#6B7280', fontFamily: 'JetBrains Mono' }}
                axisLine={false}
                tickLine={false}
                width={42}
              />
              <Tooltip
                formatter={(value: unknown, name: unknown) => [
                  formatHkd(Number(value), contract.currency),
                  name === 'totalFinancialLoss'
                    ? 'Total Financial Loss'
                    : 'Net Deposit Refund',
                ]}
                labelFormatter={(label) =>
                  `Exit at Month ${String(label).replace('M', '')}`
                }
                contentStyle={{
                  backgroundColor: '#FFFFFF',
                  borderColor: '#E5E5E0',
                  borderRadius: '6px',
                  fontSize: '12px',
                  fontFamily: 'JetBrains Mono, monospace',
                  boxShadow: 'none',
                }}
              />
              <ReferenceLine
                x={`M${inputs.exitMonth}`}
                stroke="#18181B"
                strokeDasharray="3 3"
                strokeWidth={1.25}
              />
              <Line
                type="monotone"
                dataKey="totalFinancialLoss"
                name="totalFinancialLoss"
                stroke="#B91C1C"
                strokeWidth={2}
                dot={{ r: 2.5, fill: '#B91C1C', strokeWidth: 0 }}
                activeDot={{
                  r: 4.5,
                  fill: '#B91C1C',
                  stroke: '#FFFFFF',
                  strokeWidth: 1.5,
                }}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="netDepositRefund"
                name="netDepositRefund"
                stroke="#047857"
                strokeWidth={2}
                dot={{ r: 2.5, fill: '#047857', strokeWidth: 0 }}
                activeDot={{
                  r: 4.5,
                  fill: '#047857',
                  stroke: '#FFFFFF',
                  strokeWidth: 1.5,
                }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
