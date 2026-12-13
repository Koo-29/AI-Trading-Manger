import { Zap } from 'lucide-react';
import { CopyableValue } from './CopyableValue';
import { PriceLadder } from './PriceLadder';
import type { EngineMetricsResponse, PlaybookTodayResponse } from '../types/dashboard';

export interface PlaybookSidebarProps {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
}

export function PlaybookSidebar({ metrics, playbook }: PlaybookSidebarProps): JSX.Element {
  const scenarioA = playbook.scenarios.find((s) => s.code === 'A');
  const scenarioB = playbook.scenarios.find((s) => s.code === 'B');
  const scenarioC = playbook.scenarios.find((s) => s.code === 'C');
  const hedgeScenario = playbook.scenarios.find((s) => s.code === 'HEDGE');

  const breakoutPrice = '2748.0000';
  const targetPrice = scenarioA?.targetPrice ?? '2775.0000';

  return (
    <aside className="w-full lg:w-[45%] min-h-0 overflow-y-auto custom-scrollbar flex flex-col justify-between bg-canvas border-t lg:border-t-0 lg:border-l border-hairline p-5 md:p-6">
      <div className="space-y-4">
        {/* Playbook Header */}
        <div className="flex items-baseline justify-between gap-3">
          <div>
            <h2 className="text-lg font-display font-semibold tracking-tight text-ink-primary">
              Today&apos;s Playbook · Gold
            </h2>
            <p className="text-xs text-ink-secondary mt-0.5">
              {playbook.symbol} · Rev #{playbook.revisionRound} · Red Team {playbook.redTeamVerdict}
            </p>
          </div>
          <span className="text-xs font-mono text-ink-muted tabular-decimal shrink-0">
            24/7 Trigger Active · {metrics.lastPollTime}
          </span>
        </div>

        {/* Hard Risk Anchor Strip (Flat, High-Contrast Monospace, Click-to-Copy) */}
        <div className="grid grid-cols-2 gap-4 py-3.5 px-4 rounded-lg bg-surface border border-hairline">
          <div>
            <div className="text-[11px] font-mono uppercase tracking-wider text-ink-secondary">
              Stop Loss (Hard Invalidation)
            </div>
            <div className="mt-1">
              <CopyableValue
                value={metrics.hardInvalidationLevel}
                className="text-2xl font-bold text-rose-400"
              />
            </div>
          </div>
          <div className="text-right">
            <div className="text-[11px] font-mono uppercase tracking-wider text-ink-secondary">
              Max Size
            </div>
            <div className="mt-1 flex items-baseline justify-end gap-1.5">
              <CopyableValue
                value={metrics.maxPositionSizeLots}
                className="text-2xl font-bold text-ink-primary"
              />
              <span className="text-sm font-mono text-ink-secondary">Lots</span>
            </div>
            <div className="text-[11px] font-mono tabular-decimal text-ink-muted mt-0.5">
              {metrics.maxPositionSizeOz} oz
            </div>
          </div>
        </div>

        {/* Intraday Price Ladder */}
        <PriceLadder
          invalidation={metrics.hardInvalidationLevel}
          pullbackLow="2728.4000"
          pullbackHigh="2732.0000"
          spot={metrics.spotPrice}
          breakout={breakoutPrice}
          target={targetPrice}
        />

        {/* Horizontally Aligned Scenario Cards: Left Trigger Condition | Right Key Numbers */}
        <div className="space-y-3">
          {/* [A] Breakout Long — 3px Emerald Indicator Bar */}
          {scenarioA && (
            <article className="rounded-lg bg-surface border border-hairline border-l-[3px] border-l-emerald-500 px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono font-bold text-emerald-400">[A]</span>
                  <h3 className="text-base font-semibold text-ink-primary">
                    Breakout → BUY (Trend Long)
                  </h3>
                </div>
                <div className="flex items-center gap-1 text-sm font-mono text-emerald-400">
                  <span>≥</span>
                  <CopyableValue value={breakoutPrice} className="text-sm font-semibold text-emerald-400" />
                </div>
                <p className="text-xs text-ink-secondary">
                  4H MACD Zero-Line + EMA 52 Confluence
                </p>
              </div>

              <div className="sm:text-right shrink-0 space-y-1">
                <div className="flex items-baseline sm:justify-end gap-1.5 text-[11px] font-mono text-ink-secondary">
                  <span>Target</span>
                  <CopyableValue
                    value={targetPrice}
                    className="text-base font-bold text-emerald-400"
                  />
                </div>
                <div className="flex items-baseline sm:justify-end gap-1.5 text-xs font-mono text-ink-secondary">
                  <span>Max</span>
                  <CopyableValue
                    value={metrics.maxPositionSizeLots}
                    displayText={`${metrics.maxPositionSizeLots} Lots`}
                    className="text-xs font-semibold text-ink-primary"
                  />
                  <span className="text-[11px] text-ink-muted">
                    ({metrics.maxPositionSizeOz} oz)
                  </span>
                </div>
              </div>
            </article>
          )}

          {/* [B] Pullback Wait */}
          {scenarioB && (
            <article className="rounded-lg bg-surface border border-hairline px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono font-bold text-ink-secondary">[B]</span>
                  <h3 className="text-base font-semibold text-ink-primary">
                    Pullback → Wait Confirmation
                  </h3>
                </div>
                <div>
                  <CopyableValue
                    value={scenarioB.watchZone ?? '2728.4000 – 2732.0000'}
                    className="text-sm text-ink-primary"
                  />
                </div>
                <p className="text-xs text-ink-secondary">
                  {scenarioB.confirmationNote ?? '1H bullish close above EMA 52'}
                </p>
              </div>

              <div className="sm:text-right shrink-0 space-y-1">
                <div className="flex items-baseline sm:justify-end gap-1.5 text-[11px] font-mono text-ink-secondary">
                  <span>Stop Loss</span>
                  <CopyableValue
                    value={metrics.hardInvalidationLevel}
                    className="text-base font-bold text-rose-400"
                  />
                </div>
                <div className="flex items-baseline sm:justify-end gap-1.5 text-xs font-mono text-ink-secondary">
                  <span>Max</span>
                  <CopyableValue
                    value={metrics.maxPositionSizeLots}
                    displayText={`${metrics.maxPositionSizeLots} Lots`}
                    className="text-xs font-semibold text-ink-primary"
                  />
                  <span className="text-[11px] text-ink-muted">
                    ({metrics.maxPositionSizeOz} oz)
                  </span>
                </div>
              </div>
            </article>
          )}

          {/* [C] Breakdown Invalidation — Soft Coral-Red Stop Line */}
          {scenarioC && (
            <article className="rounded-lg bg-surface border border-hairline px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono font-bold text-rose-400">[C]</span>
                  <h3 className="text-base font-semibold text-ink-primary">
                    Breakdown → Stand Aside
                  </h3>
                </div>
                <div className="flex items-center gap-1 text-sm font-mono text-rose-400">
                  <span>&lt;</span>
                  <CopyableValue
                    value={metrics.hardInvalidationLevel}
                    className="text-sm font-semibold text-rose-400"
                  />
                </div>
                <p className="text-xs text-ink-secondary">
                  {scenarioC.actionText ?? 'No Trade / Exit All Longs'}
                </p>
              </div>

              <div className="sm:text-right shrink-0 space-y-1">
                <div className="text-[11px] font-mono text-ink-secondary">Stop Loss Floor</div>
                <CopyableValue
                  value={metrics.hardInvalidationLevel}
                  className="text-lg font-bold text-rose-400"
                />
              </div>
            </article>
          )}
        </div>
      </div>

      {/* Bottom Dark-Amber Glow Banner: Red Team Hedge Patch */}
      <div className="mt-5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-300 px-4 py-3.5 flex items-center gap-3">
        <Zap className="w-4 h-4 text-amber-400 shrink-0" />
        <p className="text-sm font-medium">
          <span className="font-semibold text-amber-300">Red Team Patch:</span>{' '}
          <span className="font-mono tabular-decimal text-amber-200/95">
            {hedgeScenario?.condition ?? 'If DXY > 105.2000 → Cut exposure 50%'}
          </span>
        </p>
      </div>
    </aside>
  );
}
