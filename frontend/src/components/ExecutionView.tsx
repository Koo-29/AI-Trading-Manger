import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Calculator,
  Check,
  Copy,
  ShieldAlert,
  Smartphone,
  Zap,
} from 'lucide-react';
import { MOCK_PLAYBOOK_TODAY } from '../data/mockData';
import {
  calculateMt5Sizing,
  cleanTimeframeText,
  deriveDefaultBalance,
  halveLots,
  isoClock,
  type Mt5SizingResult,
} from '../lib/decimal';
import type {
  EngineMetricsResponse,
  PlaybookTodayResponse,
  PriceLadderLevels,
  ReviewHistory,
  SchedulerStatusResponse,
} from '../types/dashboard';

export interface ExecutionViewProps {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
  readonly reviewHistory: ReviewHistory;
  readonly schedulerStatus: SchedulerStatusResponse | null;
}

const STORAGE_BALANCE_KEY = 'atm.execAccountBalance';
const STORAGE_RISK_PCT_KEY = 'atm.execRiskPct';
const RISK_PCT_OPTIONS = ['0.5', '1.0', '1.5', '2.0'] as const;

function loadStoredString(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function saveStoredString(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Ignore private mode / storage quota failures
  }
}

function resolveLadder(
  metrics: EngineMetricsResponse,
  playbook: PlaybookTodayResponse,
): PriceLadderLevels {
  if (playbook.priceLadder) {
    return playbook.priceLadder;
  }
  const fallback = MOCK_PLAYBOOK_TODAY.priceLadder as PriceLadderLevels;
  return { ...fallback, stopLoss: metrics.hardInvalidationLevel, spot: metrics.spotPrice };
}

interface TapToCopyRowProps {
  readonly fieldId: string;
  readonly label: string;
  readonly subLabel?: string;
  readonly copyValue: string;
  readonly displaySuffix?: string;
  readonly secondaryRight?: string;
  readonly toneClass?: string;
  readonly prominent?: boolean;
  readonly copiedId: string | null;
  readonly onCopy: (id: string, value: string, label: string) => void;
}

function TapToCopyRow({
  fieldId,
  label,
  subLabel,
  copyValue,
  displaySuffix,
  secondaryRight,
  toneClass = 'text-ink-primary',
  prominent = false,
  copiedId,
  onCopy,
}: TapToCopyRowProps): JSX.Element {
  const isCopied = copiedId === fieldId;
  return (
    <div className="flex items-center justify-between gap-3 py-2.5 border-b border-hairline/70 last:border-b-0">
      <div className="min-w-0">
        <div className="text-xs font-mono uppercase tracking-wider text-ink-secondary">
          {label}
        </div>
        {subLabel && (
          <div className="text-[11px] font-mono text-ink-muted mt-0.5 truncate">{subLabel}</div>
        )}
      </div>

      <div className="shrink-0 flex flex-col items-end gap-1">
        <button
          type="button"
          onClick={() => onCopy(fieldId, copyValue, label)}
          title={`Tap to copy ${copyValue}`}
          className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 font-mono tabular-decimal font-bold transition-colors cursor-pointer ${
            isCopied
              ? 'bg-emerald-500/15 border-emerald-400/60 text-emerald-300'
              : 'bg-canvas border-hairline hover:border-signal-engine/60 active:scale-[0.99]'
          } ${prominent ? 'text-xl' : 'text-base'} ${isCopied ? '' : toneClass}`}
        >
          <span>{copyValue}</span>
          {displaySuffix && (
            <span className="text-xs font-normal text-ink-secondary">{displaySuffix}</span>
          )}
          {isCopied ? (
            <Check className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
          ) : (
            <Copy className="w-3.5 h-3.5 text-ink-muted shrink-0" />
          )}
        </button>
        {secondaryRight && (
          <span className="text-[11px] font-mono tabular-decimal text-emerald-400/90">
            {secondaryRight}
          </span>
        )}
      </div>
    </div>
  );
}

interface Mt5TicketCardProps {
  readonly code: 'A' | 'B';
  readonly orderType: 'BUY STOP' | 'BUY LIMIT';
  readonly heading: string;
  readonly conditionNote: string;
  readonly entryPrice: string;
  readonly entrySubLabel: string;
  readonly stopLoss: string;
  readonly tp1: string;
  readonly tp2: string;
  readonly sizing: Mt5SizingResult;
  readonly copiedId: string | null;
  readonly onCopy: (id: string, value: string, label: string) => void;
}

function Mt5TicketCard({
  code,
  orderType,
  heading,
  conditionNote,
  entryPrice,
  entrySubLabel,
  stopLoss,
  tp1,
  tp2,
  sizing,
  copiedId,
  onCopy,
}: Mt5TicketCardProps): JSX.Element {
  const accentBorder =
    code === 'A' ? 'border-l-emerald-500' : 'border-l-signal-engine';
  const badgeTone =
    code === 'A'
      ? 'bg-emerald-500/15 border-emerald-400/50 text-emerald-300'
      : 'bg-signal-engine/15 border-signal-engine/50 text-signal-engine';

  return (
    <article
      className={`rounded-xl bg-surface border border-hairline border-l-[3px] ${accentBorder} p-4 sm:p-5 flex flex-col`}
    >
      <header className="flex items-start justify-between gap-3 pb-3 border-b border-hairline">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono font-bold text-ink-secondary">[{code}]</span>
            <h3 className="text-base font-semibold text-ink-primary">{heading}</h3>
          </div>
          <p className="mt-1 text-xs text-ink-secondary">{conditionNote}</p>
        </div>
        <span
          className={`shrink-0 px-2.5 py-1 rounded-md border text-[11px] font-mono font-bold tracking-wide ${badgeTone}`}
        >
          {orderType}
        </span>
      </header>

      {/* Top-to-bottom iOS MT5 order entry field sequence: Volume -> Price -> Stop Loss -> TP1 -> TP2 */}
      <div className="mt-1 divide-y divide-hairline/0">
        <TapToCopyRow
          fieldId={`${code}-volume`}
          label="Volume"
          subLabel={
            sizing.belowMinLot
              ? 'Below 0.01 min lot at current balance/risk'
              : `${sizing.oz} oz · Risk $${sizing.effectiveRiskUsd}`
          }
          copyValue={sizing.lots}
          displaySuffix="Lots"
          toneClass={sizing.belowMinLot ? 'text-amber-300' : 'text-ink-primary'}
          prominent
          copiedId={copiedId}
          onCopy={onCopy}
        />

        <TapToCopyRow
          fieldId={`${code}-price`}
          label="Price"
          subLabel={entrySubLabel}
          copyValue={entryPrice}
          toneClass={code === 'A' ? 'text-emerald-400' : 'text-signal-engine'}
          copiedId={copiedId}
          onCopy={onCopy}
        />

        <TapToCopyRow
          fieldId={`${code}-sl`}
          label="Stop Loss"
          subLabel="Hard Invalidation · engine/risk"
          copyValue={stopLoss}
          toneClass="text-rose-400"
          copiedId={copiedId}
          onCopy={onCopy}
        />

        <TapToCopyRow
          fieldId={`${code}-tp1`}
          label="Take Profit 1"
          subLabel="Scale 50% / Move SL to BE"
          copyValue={tp1}
          secondaryRight={`+$${sizing.tp1ProfitUsd}`}
          toneClass="text-emerald-300"
          copiedId={copiedId}
          onCopy={onCopy}
        />

        <TapToCopyRow
          fieldId={`${code}-tp2`}
          label="Take Profit 2"
          subLabel="Full Target"
          copyValue={tp2}
          secondaryRight={`+$${sizing.tp2ProfitUsd}`}
          toneClass="text-emerald-300"
          copiedId={copiedId}
          onCopy={onCopy}
        />
      </div>
    </article>
  );
}

export function ExecutionView({
  metrics,
  playbook,
  reviewHistory,
  schedulerStatus,
}: ExecutionViewProps): JSX.Element {
  const defaultBalance = deriveDefaultBalance(metrics.riskBudgetUsd, metrics.riskBudgetPct);
  const events = playbook.highImpactEvents ?? [];
  const hasHighImpact = events.length > 0;

  const [balanceUsd, setBalanceUsd] = useState<string>(
    () => loadStoredString(STORAGE_BALANCE_KEY) ?? defaultBalance,
  );
  const [riskPct, setRiskPct] = useState<string>(
    () => loadStoredString(STORAGE_RISK_PCT_KEY) ?? '1.0',
  );
  const [haircut50, setHaircut50] = useState<boolean>(hasHighImpact);
  const [haircutOverridden, setHaircutOverridden] = useState<boolean>(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [toast, setToast] = useState<{ readonly label: string; readonly value: string } | null>(
    null,
  );
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    if (!haircutOverridden) {
      setHaircut50(hasHighImpact);
    }
  }, [hasHighImpact, haircutOverridden]);

  useEffect(
    () => () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    },
    [],
  );

  const handleBalanceChange = (next: string): void => {
    setBalanceUsd(next);
    saveStoredString(STORAGE_BALANCE_KEY, next);
  };

  const handleRiskPctChange = (next: string): void => {
    setRiskPct(next);
    saveStoredString(STORAGE_RISK_PCT_KEY, next);
  };

  const handleCopy = useCallback((fieldId: string, value: string, label: string) => {
    void navigator.clipboard?.writeText(value);
    setCopiedId(fieldId);
    setToast({ label, value });
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
    }
    timerRef.current = window.setTimeout(() => {
      setCopiedId(null);
      setToast(null);
    }, 1600);
  }, []);

  const ladder = resolveLadder(metrics, playbook);
  const scenarioA = playbook.scenarios.find((s) => s.code === 'A');
  const scenarioB = playbook.scenarios.find((s) => s.code === 'B');
  const scenarioC = playbook.scenarios.find((s) => s.code === 'C');
  const hedgeScenario = playbook.scenarios.find((s) => s.code === 'HEDGE');

  const triggeredCodes = new Set(reviewHistory.triggers.map((t) => t.scenario_code));
  const aTriggered = triggeredCodes.has('A');
  const bTriggered = triggeredCodes.has('B');
  const slTriggered = triggeredCodes.has('C') || triggeredCodes.has('INVALIDATION');

  const sizingA = calculateMt5Sizing({
    balanceUsd,
    riskPct,
    haircut50,
    entry: ladder.breakout,
    stopLoss: ladder.stopLoss,
    tp1: ladder.tp1,
    tp2: ladder.tp2,
  });

  const sizingB = calculateMt5Sizing({
    balanceUsd,
    riskPct,
    haircut50,
    entry: ladder.pullbackHigh,
    stopLoss: ladder.stopLoss,
    tp1: ladder.breakout,
    tp2: ladder.tp2,
  });

  return (
    <section className="relative flex-1 min-h-0 overflow-y-auto custom-scrollbar bg-canvas">
      <div className="max-w-5xl mx-auto px-4 sm:px-6 py-4 sm:py-5 space-y-4">
        {/* 1. Top Live Rule & Guardrail Status Strip */}
        <div className="flex flex-wrap items-center gap-2 rounded-xl bg-surface border border-hairline px-3.5 py-2.5 text-[11px] font-mono">
          <span
            className={`px-2 py-0.5 rounded border font-semibold ${
              aTriggered
                ? 'bg-emerald-500/20 border-emerald-400 text-emerald-200'
                : 'bg-canvas border-emerald-500/35 text-emerald-400'
            }`}
          >
            Scenario A: {aTriggered ? 'TRIGGERED' : 'ARMED'}
          </span>

          <span
            className={`px-2 py-0.5 rounded border font-semibold ${
              bTriggered
                ? 'bg-signal-engine/20 border-signal-engine text-cyan-200'
                : 'bg-canvas border-signal-engine/35 text-signal-engine'
            }`}
          >
            Scenario B: {bTriggered ? 'TRIGGERED' : 'ARMED'}
          </span>

          <span
            className={`px-2 py-0.5 rounded border font-semibold ${
              slTriggered
                ? 'bg-rose-500/25 border-rose-400 text-rose-200'
                : 'bg-canvas border-rose-500/35 text-rose-400'
            }`}
          >
            Hard SL: {slTriggered ? 'TRIGGERED' : 'ARMED'}
          </span>

          <span
            className={`px-2 py-0.5 rounded border font-semibold ${
              hasHighImpact
                ? 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
            }`}
            title={
              hasHighImpact
                ? events.map((e) => `${isoClock(e.scheduled_at_myt)} ${e.title}`).join(', ')
                : 'No high-impact USD releases today'
            }
          >
            Forex Factory Guardrail: {hasHighImpact ? '50% CAP' : 'CLEAR'}
          </span>

          <span className="sm:ml-auto inline-flex items-center gap-1.5 text-ink-muted">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
            <span>
              24/7 Watcher · {schedulerStatus?.last_poll_display ?? metrics.lastPollTime}
            </span>
          </span>
        </div>

        {/* 2. Compact Position Sizing Calculator (Exact Decimal / BigInt Math) */}
        <div className="rounded-xl bg-surface border border-hairline p-4 sm:p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Calculator className="w-4 h-4 text-signal-engine" />
              <h2 className="text-sm font-display font-semibold text-ink-primary">
                Mobile MT5 Position Sizing Calculator
              </h2>
            </div>
            <span className="text-[11px] font-mono text-ink-muted">
              1.00 Lot = 100 oz · ROUND_DOWN to 0.01
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
            {/* Editable Account Balance */}
            <label className="block space-y-1">
              <span className="text-[10px] font-mono uppercase tracking-wider text-ink-secondary">
                Account Balance (USD)
              </span>
              <div className="relative">
                <span className="absolute left-3 top-1/2 -translate-y-1/2 text-xs font-mono text-ink-muted">
                  $
                </span>
                <input
                  type="text"
                  inputMode="decimal"
                  aria-label="Account Balance (USD)"
                  value={balanceUsd}
                  onChange={(e) => handleBalanceChange(e.target.value)}
                  className="w-full rounded-lg bg-canvas border border-hairline focus:border-signal-engine focus:outline-none pl-7 pr-3 py-2 text-sm font-mono tabular-decimal font-semibold text-ink-primary"
                />
              </div>
            </label>

            {/* Quick Risk % Selector Pills */}
            <div className="space-y-1">
              <span className="text-[10px] font-mono uppercase tracking-wider text-ink-secondary block">
                Risk per Trade (%)
              </span>
              <div className="grid grid-cols-4 gap-1.5">
                {RISK_PCT_OPTIONS.map((pctOpt) => {
                  const active = riskPct === pctOpt;
                  return (
                    <button
                      key={pctOpt}
                      type="button"
                      aria-pressed={active}
                      onClick={() => handleRiskPctChange(pctOpt)}
                      className={`py-2 rounded-lg border text-xs font-mono font-semibold transition-colors cursor-pointer ${
                        active
                          ? 'bg-signal-engine/20 border-signal-engine text-ink-primary'
                          : 'bg-canvas border-hairline text-ink-secondary hover:text-ink-primary'
                      }`}
                    >
                      {pctOpt}%
                    </button>
                  );
                })}
              </div>
            </div>

            {/* USD High-Impact 50% Haircut Toggle */}
            <div className="flex items-center justify-between gap-3 rounded-lg bg-canvas border border-hairline px-3 py-2">
              <div className="min-w-0">
                <div className="text-xs font-medium text-ink-primary">
                  USD Event 50% Haircut
                </div>
                <div className="text-[10px] font-mono text-ink-muted truncate">
                  {hasHighImpact
                    ? `${events.length} high-impact USD today`
                    : 'No high-impact USD today'}
                </div>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={haircut50}
                aria-label="Toggle USD High-Impact 50% Haircut"
                onClick={() => {
                  setHaircutOverridden(true);
                  setHaircut50((prev) => !prev);
                }}
                className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors cursor-pointer ${
                  haircut50
                    ? 'bg-amber-500/30 border-amber-400'
                    : 'bg-surface border-hairline'
                }`}
              >
                <span
                  className={`inline-block h-4 w-4 rounded-full transition-transform ${
                    haircut50
                      ? 'translate-x-6 bg-amber-300'
                      : 'translate-x-1 bg-ink-secondary'
                  }`}
                />
              </button>
            </div>
          </div>

          {/* Live Calculated Output Bar */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-2 border-t border-hairline text-xs font-mono tabular-decimal">
            <div className="rounded-lg bg-canvas border border-hairline px-3 py-2">
              <span className="text-[10px] uppercase text-ink-muted block">Effective Risk Budget</span>
              <span className="text-sm font-bold text-ink-primary">
                ${sizingA.effectiveRiskUsd}
              </span>
              {haircut50 && (
                <span className="ml-1.5 text-[10px] text-amber-300">(50% capped)</span>
              )}
            </div>
            <div className="rounded-lg bg-canvas border border-hairline px-3 py-2">
              <span className="text-[10px] uppercase text-ink-muted block">[A] Breakout Size · P&amp;L</span>
              <span className="text-sm font-bold text-emerald-400">{sizingA.lots} Lots</span>
              <span className="text-[11px] text-ink-secondary ml-2">
                TP1 +${sizingA.tp1ProfitUsd} · TP2 +${sizingA.tp2ProfitUsd}
              </span>
            </div>
            <div className="rounded-lg bg-canvas border border-hairline px-3 py-2">
              <span className="text-[10px] uppercase text-ink-muted block">[B] Pullback Size · P&amp;L</span>
              <span className="text-sm font-bold text-signal-engine">{sizingB.lots} Lots</span>
              <span className="text-[11px] text-ink-secondary ml-2">
                TP1 +${sizingB.tp1ProfitUsd} · TP2 +${sizingB.tp2ProfitUsd}
              </span>
            </div>
          </div>
        </div>

        {/* 3. Mobile MT5 Vertical Order Tickets ([A] BUY STOP & [B] BUY LIMIT) */}
        <div className="flex items-center justify-between text-xs font-mono text-ink-muted px-0.5">
          <span className="inline-flex items-center gap-1.5">
            <Smartphone className="w-3.5 h-3.5 text-signal-engine" />
            <span>iOS MT5 Order Sequence · Tap any numeric pill to copy</span>
          </span>
          <span>Spot {ladder.spot}</span>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Mt5TicketCard
            code="A"
            orderType="BUY STOP"
            heading="Breakout · Trend Long"
            conditionNote={cleanTimeframeText(
              scenarioA?.condition ?? `XAU/USD >= ${ladder.breakout}`,
            )}
            entryPrice={ladder.breakout}
            entrySubLabel="Breakout Trigger"
            stopLoss={ladder.stopLoss}
            tp1={ladder.tp1}
            tp2={ladder.tp2}
            sizing={sizingA}
            copiedId={copiedId}
            onCopy={handleCopy}
          />

          <Mt5TicketCard
            code="B"
            orderType="BUY LIMIT"
            heading="Pullback · Limit Long"
            conditionNote={cleanTimeframeText(
              scenarioB?.confirmationNote ?? scenarioB?.condition ?? '1H bullish close above EMA 52',
            )}
            entryPrice={ladder.pullbackHigh}
            entrySubLabel={`Zone ${ladder.pullbackLow} – ${ladder.pullbackHigh}`}
            stopLoss={ladder.stopLoss}
            tp1={ladder.breakout}
            tp2={ladder.tp2}
            sizing={sizingB}
            copiedId={copiedId}
            onCopy={handleCopy}
          />
        </div>

        {/* 4. Hard Invalidation & Red Team Hedge Guardrails */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="rounded-xl bg-rose-500/[0.06] border border-rose-500/30 px-4 py-3 flex items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-rose-300">
                <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                <span>[C] Breakdown · CLOSE ALL</span>
              </div>
              <p className="text-[11px] font-mono text-ink-secondary mt-0.5 truncate">
                {scenarioC?.actionText ?? 'No Trade / Exit All Longs'}
              </p>
            </div>
            <button
              type="button"
              onClick={() => handleCopy('C-sl', ladder.stopLoss, 'Hard Stop Loss')}
              className="shrink-0 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-canvas border border-rose-500/40 font-mono tabular-decimal text-sm font-bold text-rose-400 hover:border-rose-400 cursor-pointer"
            >
              <span>&lt; {ladder.stopLoss}</span>
              {copiedId === 'C-sl' ? (
                <Check className="w-3 h-3 text-emerald-400" />
              ) : (
                <Copy className="w-3 h-3 text-rose-400/70" />
              )}
            </button>
          </div>

          <div className="rounded-xl bg-amber-500/[0.06] border border-amber-500/30 px-4 py-3 flex items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                <span>[+] Red Team Hedge · CLOSE 50%</span>
              </div>
              <p className="text-[11px] font-mono text-amber-200/90 mt-0.5 truncate">
                {hedgeScenario?.condition ?? 'If DXY > 105.2000 -> Cut exposure 50%'}
              </p>
            </div>
            <span className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-canvas border border-amber-500/40 text-xs font-mono tabular-decimal text-amber-300">
              <Zap className="w-3 h-3" />
              Cap {halveLots(sizingA.lots)} Lots
            </span>
          </div>
        </div>
      </div>

      {toast !== null && (
        <div
          role="status"
          className="toast-in fixed bottom-5 right-5 z-50 rounded-lg bg-surface border border-emerald-500/40 shadow-xl px-4 py-2.5"
        >
          <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
            <Check className="w-3.5 h-3.5" /> Copied {toast.label}:{' '}
            <span className="font-mono tabular-decimal text-ink-primary">{toast.value}</span>
          </div>
        </div>
      )}
    </section>
  );
}
