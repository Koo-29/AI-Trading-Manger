import { useCallback, useEffect, useRef, useState } from 'react';
import { CalendarClock, Check, ClipboardCopy, ShieldAlert, Zap } from 'lucide-react';
import { CopyableValue } from './CopyableValue';
import { PriceLadder } from './PriceLadder';
import { MOCK_PLAYBOOK_TODAY } from '../data/mockData';
import { halveLots, isoClock, cleanTimeframeText } from '../lib/decimal';
import { deriveMarketBias } from '../lib/marketBias';
import type {
  EngineMetricsResponse,
  PlaybookTodayResponse,
  PriceLadderLevels,
  ScenarioCardData,
} from '../types/dashboard';

export interface PlaybookWorkspaceProps {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
  readonly fullHeight?: boolean;
  readonly inspectorOpen?: boolean;
}

type Side = 'BUY' | 'SELL' | 'HEDGE';

interface ScenarioView {
  readonly code: ScenarioCardData['code'];
  readonly heading: string;
  readonly side: Side;
  readonly sideLabel: string;
  readonly accentBar: string;
  readonly trigger: string;
  readonly note: string;
  readonly rows: readonly { label: string; value: string; tone?: string }[];
  readonly mt5: string;
}

const SIDE_BADGE: Record<Side, string> = {
  BUY: 'bg-emerald-500/15 border-emerald-400/50 text-emerald-300',
  SELL: 'bg-rose-500/15 border-rose-400/50 text-rose-300',
  HEDGE: 'bg-amber-500/15 border-amber-400/50 text-amber-300',
};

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

function buildScenarioViews(
  metrics: EngineMetricsResponse,
  playbook: PlaybookTodayResponse,
  ladder: PriceLadderLevels,
): ScenarioView[] {
  const lots = metrics.maxPositionSizeLots;
  const oz = metrics.maxPositionSizeOz;
  const sl = ladder.stopLoss;
  const views: ScenarioView[] = [];

  for (const s of playbook.scenarios) {
    if (s.code === 'A') {
      views.push({
        code: 'A',
        heading: 'Breakout → Trend Long',
        side: 'BUY',
        sideLabel: 'BUY STOP',
        accentBar: 'border-l-emerald-500',
        trigger: `≥ ${ladder.breakout}`,
        note: cleanTimeframeText(s.condition),
        rows: [
          { label: 'Entry', value: ladder.breakout, tone: 'text-emerald-400' },
          { label: 'Stop Loss', value: sl, tone: 'text-rose-400' },
          { label: 'TP1', value: ladder.tp1, tone: 'text-emerald-300' },
          { label: 'TP2', value: ladder.tp2, tone: 'text-emerald-300' },
          { label: 'Size', value: `${lots} Lots (${oz} oz)` },
        ],
        mt5: `XAUUSD BUY STOP ${lots} lots @ ${ladder.breakout} | SL ${sl} | TP1 ${ladder.tp1} | TP2 ${ladder.tp2}`,
      });
    } else if (s.code === 'B') {
      views.push({
        code: 'B',
        heading: 'Pullback → Wait Confirmation',
        side: 'BUY',
        sideLabel: 'BUY LIMIT',
        accentBar: 'border-l-signal-engine',
        trigger: `${ladder.pullbackLow} – ${ladder.pullbackHigh}`,
        note: cleanTimeframeText(s.confirmationNote ?? s.condition),
        rows: [
          { label: 'Entry Zone', value: `${ladder.pullbackLow} – ${ladder.pullbackHigh}` },
          { label: 'Stop Loss', value: sl, tone: 'text-rose-400' },
          { label: 'TP1', value: ladder.breakout, tone: 'text-emerald-300' },
          { label: 'TP2', value: ladder.tp2, tone: 'text-emerald-300' },
          { label: 'Size', value: `${lots} Lots (${oz} oz)` },
        ],
        mt5: `XAUUSD BUY LIMIT ${lots} lots @ ${ladder.pullbackHigh} (zone ${ladder.pullbackLow}-${ladder.pullbackHigh}) | SL ${sl} | TP1 ${ladder.breakout} | TP2 ${ladder.tp2}`,
      });
    } else if (s.code === 'C') {
      views.push({
        code: 'C',
        heading: 'Breakdown → Stand Aside',
        side: 'SELL',
        sideLabel: 'SELL · CLOSE ALL',
        accentBar: 'border-l-rose-500',
        trigger: `< ${sl}`,
        note: s.actionText ?? 'No Trade / Exit All Longs',
        rows: [
          { label: 'Hard Stop', value: sl, tone: 'text-rose-400' },
          { label: 'Action', value: 'Close all longs · no new entries' },
        ],
        mt5: `XAUUSD CLOSE ALL LONGS if price < ${sl} | No new entries (Stop Out)`,
      });
    } else {
      const half = halveLots(lots);
      views.push({
        code: 'HEDGE',
        heading: 'Red Team Hedge Patch',
        side: 'HEDGE',
        sideLabel: 'CLOSE 50%',
        accentBar: 'border-l-amber-500',
        trigger: s.condition,
        note: s.addedBy ?? 'Added by Red Team Loop',
        rows: [{ label: 'Target Cap', value: `${half} Lots`, tone: 'text-amber-300' }],
        mt5: `XAUUSD CLOSE 50% | ${s.condition} | Target cap ${half} lots`,
      });
    }
  }
  return views;
}

function ScenarioCard({
  view,
  copied,
  onCopy,
}: {
  readonly view: ScenarioView;
  readonly copied: boolean;
  readonly onCopy: (key: string, text: string) => void;
}): JSX.Element {
  const isHedge = view.side === 'HEDGE';
  return (
    <article
      className={`rounded-xl border border-l-[3px] ${view.accentBar} px-5 py-4 ${
        isHedge ? 'bg-amber-500/[0.06] border-amber-500/30' : 'bg-surface border-hairline'
      }`}
    >
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono font-bold text-ink-secondary">
              [{view.code === 'HEDGE' ? '+' : view.code}]
            </span>
            <h3 className="text-base font-semibold text-ink-primary">{view.heading}</h3>
          </div>
          <div
            className={`mt-1 text-sm font-mono tabular-decimal font-semibold ${
              view.side === 'SELL'
                ? 'text-rose-400'
                : view.side === 'HEDGE'
                  ? 'text-amber-200'
                  : 'text-emerald-400'
            }`}
          >
            {view.trigger}
          </div>
          <p className="mt-0.5 text-xs text-ink-secondary line-clamp-2">{view.note}</p>
        </div>
        <div className="shrink-0 flex flex-col items-end gap-2">
          <span
            className={`px-2 py-0.5 rounded-md border text-[11px] font-mono font-bold tracking-wide ${SIDE_BADGE[view.side]}`}
          >
            {view.sideLabel}
          </span>
          <button
            type="button"
            onClick={() => onCopy(view.code, view.mt5)}
            title={view.mt5}
            className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-canvas border border-hairline text-[11px] font-mono text-ink-secondary hover:text-ink-primary hover:border-ink-muted/60 transition-colors cursor-pointer"
          >
            {copied ? (
              <Check className="w-3 h-3 text-emerald-400" />
            ) : (
              <ClipboardCopy className="w-3 h-3" />
            )}
            {copied ? 'Copied!' : 'Copy MT5'}
          </button>
        </div>
      </header>

      <dl className="mt-3 grid grid-cols-2 xl:grid-cols-3 gap-x-4 gap-y-2">
        {view.rows.map((row) => (
          <div key={row.label} className="min-w-0">
            <dt className="text-[10px] font-mono uppercase tracking-wider text-ink-muted">
              {row.label}
            </dt>
            <dd>
              <CopyableValue
                value={row.value}
                className={`text-sm font-semibold ${row.tone ?? 'text-ink-primary'}`}
              />
            </dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

export function PlaybookWorkspace({
  metrics,
  playbook,
  fullHeight = false,
  inspectorOpen = false,
}: PlaybookWorkspaceProps): JSX.Element {
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    },
    [],
  );

  const handleCopy = useCallback((key: string, text: string) => {
    void navigator.clipboard?.writeText(text);
    setCopiedKey(key);
    setToast(text);
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
    }
    timerRef.current = window.setTimeout(() => {
      setCopiedKey(null);
      setToast(null);
    }, 1800);
  }, []);

  const ladder = resolveLadder(metrics, playbook);
  const bias = deriveMarketBias(metrics, playbook);
  const views = buildScenarioViews(metrics, playbook, ladder);
  const events = playbook.highImpactEvents ?? [];
  const capActive = events.length > 0;
  const biasTagCls =
    bias.overall === 'BULLISH'
      ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
      : bias.overall === 'BEARISH'
        ? 'bg-rose-500/10 border-rose-500/30 text-rose-300'
        : 'bg-amber-500/10 border-amber-500/30 text-amber-300';

  return (
    <section
      className={`relative flex-1 min-h-0 overflow-y-auto custom-scrollbar ${fullHeight ? '' : ''}`}
    >
      <div
        className={`px-5 md:px-6 py-5 transition-[padding] duration-150 ${
          inspectorOpen ? '2xl:pr-[496px]' : ''
        }`}
      >
        <div className="flex flex-wrap items-baseline justify-between gap-3 mb-4">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-lg font-display font-semibold tracking-tight text-ink-primary">
                Today&apos;s Playbook · Gold
              </h2>
              <span
                className={`px-2 py-0.5 rounded-md border text-[11px] font-mono font-medium ${biasTagCls}`}
              >
                {bias.playbookRegimeLabel}
              </span>
            </div>
            <p className="text-xs text-ink-secondary mt-0.5">
              {playbook.symbol} · {playbook.tradingDate} · Rev #{playbook.revisionRound} · Red Team{' '}
              {playbook.redTeamVerdict} · {playbook.status}
            </p>
          </div>
          <span className="text-xs font-mono text-ink-muted tabular-decimal">
            Risk Cap ${metrics.riskBudgetUsd} / {metrics.riskBudgetPct}% · ATR {metrics.atr14}
          </span>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] gap-5">
          {/* Left column: risk anchors, ladder, calendar guardrail */}
          <div className="space-y-4 min-w-0">
            <div className="grid grid-cols-2 gap-4">
              <div className="rounded-xl bg-rose-500/[0.07] border border-rose-500/30 px-5 py-4">
                <div className="flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-wider text-rose-300/90">
                  <ShieldAlert className="w-3.5 h-3.5" /> Stop Loss
                </div>
                <CopyableValue
                  value={ladder.stopLoss}
                  className="mt-2 text-3xl font-bold text-rose-400"
                />
                <div className="mt-1 text-[11px] font-mono text-ink-muted">
                  Hard Invalidation · engine/risk
                </div>
              </div>
              <div className="rounded-xl bg-surface border border-hairline px-5 py-4">
                <div className="text-[11px] font-mono uppercase tracking-wider text-ink-secondary">
                  Max Size
                </div>
                <div className="mt-2 flex items-baseline gap-1.5">
                  <CopyableValue
                    value={metrics.maxPositionSizeLots}
                    className="text-3xl font-bold text-ink-primary"
                  />
                  <span className="text-sm font-mono text-ink-secondary">Lots</span>
                </div>
                <div className="mt-1 text-[11px] font-mono tabular-decimal text-ink-muted">
                  {metrics.maxPositionSizeOz} oz{capActive ? ' · 50% event cap applied' : ''}
                </div>
              </div>
            </div>

            <PriceLadder levels={ladder} />

            <div className="rounded-xl bg-surface border border-hairline px-5 py-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-[11px] font-mono uppercase tracking-wider text-ink-secondary">
                  <CalendarClock className="w-3.5 h-3.5" /> USD Calendar Guardrail
                </div>
                <span
                  className={`px-2 py-0.5 rounded-md border text-[10px] font-mono font-semibold ${
                    capActive
                      ? 'bg-amber-500/10 border-amber-500/30 text-amber-300'
                      : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                  }`}
                >
                  {capActive ? '50% Size Cap · ACTIVE' : 'Full Size · No High-Impact'}
                </span>
              </div>
              {events.length === 0 ? (
                <p className="mt-3 text-xs text-ink-muted">
                  No high-impact USD releases scheduled for today (Forex Factory).
                </p>
              ) : (
                <table className="mt-3 w-full text-xs">
                  <thead>
                    <tr className="text-[10px] font-mono uppercase text-ink-muted border-b border-hairline">
                      <th className="text-left pb-1.5 font-normal">MYT</th>
                      <th className="text-left pb-1.5 font-normal">Event</th>
                      <th className="text-right pb-1.5 font-normal">Fcst</th>
                      <th className="text-right pb-1.5 font-normal">Prev</th>
                    </tr>
                  </thead>
                  <tbody>
                    {events.map((ev) => (
                      <tr key={ev.event_id} className="border-t border-hairline/50">
                        <td className="py-1.5 font-mono tabular-decimal text-amber-300">
                          {isoClock(ev.scheduled_at_myt)}
                        </td>
                        <td className="py-1.5 text-ink-primary">
                          <span className="inline-block w-1.5 h-1.5 rounded-full bg-rose-400 mr-1.5 align-middle" />
                          {ev.title}
                        </td>
                        <td className="py-1.5 text-right font-mono tabular-decimal text-ink-secondary">
                          {ev.forecast || '—'}
                        </td>
                        <td className="py-1.5 text-right font-mono tabular-decimal text-ink-muted">
                          {ev.previous || '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          {/* Right column: scenario cards */}
          <div className="space-y-3 min-w-0">
            {views.map((view) => (
              <ScenarioCard
                key={view.code}
                view={view}
                copied={copiedKey === view.code}
                onCopy={handleCopy}
              />
            ))}
            {views.length === 0 && (
              <div className="rounded-xl border border-dashed border-hairline px-5 py-8 text-center text-sm text-ink-muted">
                <Zap className="w-4 h-4 mx-auto mb-2" />
                No scenarios yet — run Premarket to generate today&apos;s playbook.
              </div>
            )}
          </div>
        </div>
      </div>

      {toast !== null && (
        <div
          role="status"
          className={`toast-in fixed bottom-5 z-50 max-w-md rounded-lg bg-surface border border-emerald-500/40 shadow-xl px-4 py-2.5 ${
            inspectorOpen ? 'right-5 lg:right-[496px]' : 'right-5'
          }`}
        >
          <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
            <Check className="w-3.5 h-3.5" /> Copied!
          </div>
          <div className="mt-0.5 text-[11px] font-mono tabular-decimal text-ink-secondary break-all">
            {toast}
          </div>
        </div>
      )}
    </section>
  );
}
