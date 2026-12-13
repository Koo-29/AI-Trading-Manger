import { useState } from 'react';
import { AlertTriangle, Award, Bell, BookOpen, CheckCircle2, Layers, Shield } from 'lucide-react';
import { MOCK_PLAYBOOK_TODAY } from '../data/mockData';
import { isoDateClock, toPlotNumber } from '../lib/decimal';
import { PerformanceStrip } from './PerformanceStrip';
import type {
  EngineMetricsResponse,
  MatrixTimeframeRow,
  PerformanceSummaryResponse,
  PlaybookTodayResponse,
  ResonanceTierKey,
  ResonanceTierSummary,
  ReviewHistory,
} from '../types/dashboard';

export interface AnalyticsReviewViewProps {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
  readonly performance: PerformanceSummaryResponse;
  readonly reviewHistory: ReviewHistory;
}

const DEFAULT_LOG_LIMIT = 5;

const CANONICAL_TIERS: readonly { key: ResonanceTierKey; label: string }[] = [
  { key: 'MACRO_BIAS', label: 'Macro Bias (1w – 1d)' },
  { key: 'INTRADAY_SWING', label: 'Intraday Swing (12hr – 2hr)' },
  { key: 'TRANSITION', label: 'Transition (90m – 1hr)' },
  { key: 'EXECUTION_TRIGGER', label: 'Execution Trigger (45m – 15m)' },
];

function extractMatrixData(playbook: PlaybookTodayResponse): {
  readonly rows: readonly MatrixTimeframeRow[];
  readonly tiers: readonly ResonanceTierSummary[];
  readonly confluenceSummary: string;
} {
  const liveIndicators = playbook.nodePayloads['engine/indicators'];
  const fallbackIndicators = MOCK_PLAYBOOK_TODAY.nodePayloads['engine/indicators'];

  const rows = Array.isArray(liveIndicators?.matrix) && liveIndicators.matrix.length > 0
    ? (liveIndicators.matrix as readonly MatrixTimeframeRow[])
    : Array.isArray(fallbackIndicators?.matrix)
      ? (fallbackIndicators.matrix as readonly MatrixTimeframeRow[])
      : [];

  const tiers = Array.isArray(liveIndicators?.tiers) && liveIndicators.tiers.length > 0
    ? (liveIndicators.tiers as readonly ResonanceTierSummary[])
    : Array.isArray(fallbackIndicators?.tiers)
      ? (fallbackIndicators.tiers as readonly ResonanceTierSummary[])
      : [];

  const confluenceSummary =
    typeof liveIndicators?.confluence_summary === 'string' && liveIndicators.confluence_summary.length > 0
      ? liveIndicators.confluence_summary
      : 'Multi-tier deterministic MACD (12, 26, 9) & EMA 52 confluence matrix across 18 resampled spot timeframes.';

  return { rows, tiers, confluenceSummary };
}

function emaDistanceCellClass(deviationPct: string): string {
  const val = toPlotNumber(deviationPct);
  if (!Number.isFinite(val)) {
    return 'bg-surface border-hairline text-ink-secondary';
  }
  if (val >= 3.0) {
    return 'bg-emerald-500/25 border-emerald-400/50 text-emerald-200';
  }
  if (val >= 0.75) {
    return 'bg-emerald-500/15 border-emerald-500/35 text-emerald-300';
  }
  if (val > 0) {
    return 'bg-emerald-500/[0.08] border-emerald-500/25 text-emerald-300/90';
  }
  if (val <= -3.0) {
    return 'bg-rose-500/25 border-rose-400/50 text-rose-200';
  }
  if (val <= -0.75) {
    return 'bg-rose-500/15 border-rose-500/35 text-rose-300';
  }
  if (val < 0) {
    return 'bg-rose-500/[0.08] border-rose-500/25 text-rose-300/90';
  }
  return 'bg-surface border-hairline text-ink-secondary';
}

function macdMomentumBadge(row: MatrixTimeframeRow): {
  readonly tone: string;
  readonly barPct: number;
  readonly barColor: string;
} {
  const hist = toPlotNumber(row.histogram);
  const absMag = Number.isFinite(hist) ? Math.min(Math.abs(hist) * 18, 100) : 15;
  const barPct = Math.max(absMag, 8);

  if (row.bullish) {
    return {
      tone: row.cross_state.includes('GOLDEN_CROSS')
        ? 'text-emerald-300 font-semibold'
        : 'text-emerald-400',
      barPct,
      barColor: 'bg-emerald-400/80',
    };
  }
  return {
    tone: row.cross_state.includes('DEATH_CROSS')
      ? 'text-rose-300 font-semibold'
      : 'text-rose-400',
    barPct,
    barColor: 'bg-rose-400/80',
  };
}

function divergenceBadge(div: MatrixTimeframeRow['divergence']): {
  readonly label: string;
  readonly cls: string;
} {
  if (div === 'BULLISH_DIVERGENCE') {
    return {
      label: 'BULL DIV',
      cls: 'bg-emerald-500/20 border-emerald-400/50 text-emerald-300',
    };
  }
  if (div === 'BEARISH_DIVERGENCE') {
    return {
      label: 'BEAR DIV',
      cls: 'bg-rose-500/20 border-rose-400/50 text-rose-300',
    };
  }
  return {
    label: 'NONE',
    cls: 'bg-canvas border-hairline text-ink-muted',
  };
}

export function AnalyticsReviewView({
  metrics,
  playbook,
  performance,
  reviewHistory,
}: AnalyticsReviewViewProps): JSX.Element {
  const [showAllLessons, setShowAllLessons] = useState<boolean>(false);
  const [showAllTriggers, setShowAllTriggers] = useState<boolean>(false);
  const { rows, tiers, confluenceSummary } = extractMatrixData(playbook);
  const bullishTotal = rows.filter((r) => r.bullish).length;
  const activeDivRows = rows.filter((r) => r.divergence !== 'NONE');

  const visibleLessons = showAllLessons
    ? reviewHistory.lessons
    : reviewHistory.lessons.slice(0, DEFAULT_LOG_LIMIT);
  const hiddenLessonsCount = Math.max(0, reviewHistory.lessons.length - DEFAULT_LOG_LIMIT);

  const visibleTriggers = showAllTriggers
    ? reviewHistory.triggers
    : reviewHistory.triggers.slice(0, DEFAULT_LOG_LIMIT);
  const hiddenTriggersCount = Math.max(0, reviewHistory.triggers.length - DEFAULT_LOG_LIMIT);

  return (
    <section className="flex-1 min-h-0 overflow-y-auto custom-scrollbar bg-canvas px-5 md:px-6 py-5 space-y-6">
      {/* Top Manager Signal Performance Strip & Cumulative R Curve */}
      <PerformanceStrip performance={performance} />

      {/* Top Analytics Summary Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-lg font-display font-semibold tracking-tight text-ink-primary flex items-center gap-2">
            <Layers className="w-4 h-4 text-signal-engine" />
            <span>18-Timeframe Resonance Heatmap &amp; Post-Mortem Audit</span>
          </h1>
          <p className="text-xs text-ink-secondary mt-0.5">{confluenceSummary}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs font-mono">
          <span className="px-2.5 py-1 rounded-md bg-surface border border-hairline text-ink-secondary">
            Bullish Alignment{' '}
            <strong className="text-emerald-400 tabular-decimal">
              {bullishTotal}/{rows.length || 18}
            </strong>
          </span>
          <span className="px-2.5 py-1 rounded-md bg-surface border border-hairline text-ink-secondary">
            Active Divergences{' '}
            <strong className="text-amber-300 tabular-decimal">{activeDivRows.length}</strong>
          </span>
          <span className="px-2.5 py-1 rounded-md bg-surface border border-hairline text-ink-secondary">
            Reviewer Score{' '}
            <strong className="text-signal-engine">
              {playbook.reviewerSummary.thesisAccuracyScore}
            </strong>
          </span>
        </div>
      </div>

      {/* Section 1: Full-Screen 18-Timeframe Resonance Heatmap grouped by 4 Tiers */}
      <div className="rounded-xl bg-surface border border-hairline p-5 space-y-5">
        {/* Tier Summary Strip */}
        {tiers.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
            {tiers.map((tier) => {
              const isBull = tier.alignment_label.startsWith('BULLISH');
              const isBear = tier.alignment_label.startsWith('BEARISH');
              const cardCls = isBull
                ? 'bg-emerald-500/[0.08] border-emerald-500/35 text-emerald-300'
                : isBear
                  ? 'bg-rose-500/[0.08] border-rose-500/35 text-rose-300'
                  : 'bg-amber-500/[0.08] border-amber-500/35 text-amber-300';
              return (
                <div key={tier.tier} className={`rounded-lg border px-3.5 py-2.5 ${cardCls}`}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-mono uppercase tracking-wider opacity-85">
                      {tier.label}
                    </span>
                    <span className="text-xs font-mono font-bold">{tier.alignment_label}</span>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-[11px] font-mono opacity-85">
                    <span>{tier.timeframes.join(' · ')}</span>
                    {tier.active_divergences.length > 0 && (
                      <span className="text-amber-300">
                        {tier.active_divergences.length} div
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* 4 Tier Heatmap Grids */}
        <div className="space-y-4">
          {CANONICAL_TIERS.map((tierMeta) => {
            const tierRows = rows.filter((r) => r.tier === tierMeta.key);
            if (tierRows.length === 0) {
              return null;
            }
            const tierSummary = tiers.find((t) => t.tier === tierMeta.key);

            return (
              <div key={tierMeta.key} className="space-y-2">
                <div className="flex items-center justify-between border-b border-hairline pb-1.5">
                  <span className="text-xs font-mono font-semibold uppercase tracking-wider text-ink-secondary">
                    {tierMeta.label}
                  </span>
                  {tierSummary && (
                    <span className="text-[11px] font-mono text-ink-muted">
                      {tierSummary.alignment_label}
                    </span>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2.5">
                  {tierRows.map((row) => {
                    const cellCls = emaDistanceCellClass(row.ema_52_deviation_pct);
                    const momentum = macdMomentumBadge(row);
                    const div = divergenceBadge(row.divergence);
                    const sign = row.ema_52_deviation_pct.startsWith('-') ? '' : '+';

                    return (
                      <div
                        key={row.timeframe}
                        className={`rounded-lg border px-3.5 py-3 transition-colors ${cellCls}`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-baseline gap-2">
                            <span className="text-sm font-mono font-bold text-ink-primary">
                              {row.timeframe}
                            </span>
                            <span className="text-[11px] font-mono tabular-decimal">
                              {sign}
                              {row.ema_52_deviation_pct}% vs EMA52
                            </span>
                          </div>
                          <span
                            className={`px-1.5 py-0.5 rounded border text-[9px] font-mono font-semibold ${div.cls}`}
                          >
                            {div.label}
                          </span>
                        </div>

                        <div className="mt-2 flex items-baseline justify-between text-[11px] font-mono tabular-decimal">
                          <span className="text-ink-secondary">
                            EMA52 <strong className="text-ink-primary">{row.ema_52}</strong>
                          </span>
                          <span className={momentum.tone}>
                            Hist {row.histogram.startsWith('-') ? row.histogram : `+${row.histogram}`}
                          </span>
                        </div>

                        {/* MACD Histogram Momentum Bar */}
                        <div className="mt-1.5 h-1.5 w-full rounded-full bg-canvas/80 overflow-hidden">
                          <div
                            className={`h-full rounded-full ${momentum.barColor}`}
                            style={{ width: `${momentum.barPct}%` }}
                          />
                        </div>

                        <div className="mt-1.5 flex items-center justify-between text-[10px] font-mono text-ink-muted">
                          <span className="truncate">{row.cross_state}</span>
                          <span className="shrink-0 ml-2">ATR {row.atr_14}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Section 2: Daily Reviewer Lessons & Trigger / Red Team Audit Feed */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        {/* Left: Daily Reviewer Lessons Learned Rules */}
        <div className="rounded-xl bg-surface border border-hairline p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-amber-400" />
              <h2 className="text-sm font-display font-semibold text-ink-primary">
                Daily Reviewer · Dynamic Lessons Learned
              </h2>
            </div>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-signal-engine/30 bg-signal-engine/10 text-[11px] font-mono text-signal-engine">
              <Award className="w-3 h-3" />
              Thesis {playbook.reviewerSummary.thesisAccuracyScore}
            </span>
          </div>

          <div className="rounded-lg bg-canvas border border-hairline px-3.5 py-2.5 text-xs">
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted">
              Latest Active Rule Injected into Strategist &amp; Red Team
            </span>
            <div className="mt-1 font-mono text-amber-300">
              {playbook.reviewerSummary.newLessonChip}
            </div>
          </div>

          <div className="space-y-2.5">
            {reviewHistory.lessons.length === 0 ? (
              <p className="text-xs text-ink-muted">
                No persisted LessonLearnedRule records yet — scheduled Reviewer runs daily at 04:43 MYT.
              </p>
            ) : (
              <>
                {visibleLessons.map((lesson) => (
                  <article
                    key={lesson.id}
                    className="rounded-lg bg-canvas border border-hairline px-3.5 py-3 flex items-start justify-between gap-3"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="px-1.5 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-[10px] font-mono text-amber-300">
                          {lesson.category}
                        </span>
                        <span className="text-[11px] font-mono text-ink-muted">
                          Rule #{lesson.id} · {isoDateClock(lesson.created_at)}
                        </span>
                      </div>
                      <p className="text-xs font-mono text-ink-primary">{lesson.rule_text}</p>
                    </div>
                    <div className="shrink-0 text-right">
                      <span className="text-[10px] font-mono text-ink-muted block">Weight</span>
                      <span className="text-xs font-mono font-bold text-emerald-400">
                        {lesson.confidence_weight}/5
                      </span>
                    </div>
                  </article>
                ))}
                {hiddenLessonsCount > 0 && (
                  <button
                    type="button"
                    onClick={() => setShowAllLessons((prev) => !prev)}
                    className="w-full py-1.5 rounded-md bg-canvas border border-hairline hover:border-signal-engine/60 text-xs font-mono text-ink-secondary hover:text-ink-primary transition-colors cursor-pointer"
                  >
                    {showAllLessons ? 'Show Less' : `Show More (+${hiddenLessonsCount})`}
                  </button>
                )}
              </>
            )}
          </div>

          {/* Red Team Audit Rounds Summary */}
          {reviewHistory.reviews.length > 0 && (
            <div className="pt-3 border-t border-hairline space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-ink-secondary">
                <Shield className="w-3.5 h-3.5 text-amber-400" />
                <span>Red Team Adversarial Audit Trail (Playbook #{playbook.playbookId})</span>
              </div>
              {reviewHistory.reviews.map((rev) => {
                const approved = rev.verdict === 'APPROVED';
                return (
                  <div
                    key={rev.id}
                    className="rounded-lg bg-canvas border border-hairline px-3.5 py-2.5 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold text-ink-primary">
                        Round #{rev.revision_round}
                      </span>
                      <span
                        className={`px-1.5 py-0.5 rounded border text-[10px] font-mono ${
                          approved
                            ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                            : 'bg-rose-500/10 border-rose-500/30 text-rose-300'
                        }`}
                      >
                        {rev.verdict}
                      </span>
                    </div>
                    <p className="text-ink-secondary">{rev.bear_case_summary}</p>
                    {rev.required_hedges.length > 0 && (
                      <div className="text-[11px] font-mono text-amber-300">
                        Hedge: {rev.required_hedges.join(' · ')}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Right: 24/7 Trigger Audit Feed */}
        <div className="rounded-xl bg-surface border border-hairline p-5 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Bell className="w-4 h-4 text-signal-engine" />
              <h2 className="text-sm font-display font-semibold text-ink-primary">
                24/7 Deterministic Trigger Audit Feed
              </h2>
            </div>
            <span className="text-[11px] font-mono text-ink-muted">
              Spot {metrics.spotPrice} · Poll {metrics.lastPollTime}
            </span>
          </div>

          {reviewHistory.triggers.length === 0 ? (
            <div className="rounded-lg bg-canvas border border-hairline px-4 py-8 text-center space-y-2">
              <CheckCircle2 className="w-5 h-5 text-emerald-400 mx-auto" />
              <div className="text-xs font-medium text-ink-primary">
                Silent Watch Active · Zero Noise Alerts Emitted
              </div>
              <p className="text-xs text-ink-muted max-w-md mx-auto">
                No scenario thresholds breached yet for Playbook #{playbook.playbookId}. Single-fire
                per-playbook deduplication and weekend closure silence are enforced.
              </p>
            </div>
          ) : (
            <div className="space-y-2.5">
              {visibleTriggers.map((ev) => {
                const isDanger = ev.scenario_code === 'C' || ev.direction === 'FLAT';
                return (
                  <article
                    key={ev.id}
                    className="rounded-lg bg-canvas border border-hairline px-4 py-3 space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        {isDanger ? (
                          <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />
                        ) : (
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                        )}
                        <span className="text-xs font-mono font-bold text-ink-primary">
                          Scenario [{ev.scenario_code}] · {ev.direction}
                        </span>
                      </div>
                      <span className="text-[11px] font-mono text-ink-muted">
                        {isoDateClock(ev.triggered_at)}
                      </span>
                    </div>

                    <p className="text-xs text-ink-secondary font-mono">{ev.rule_matched}</p>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] font-mono tabular-decimal pt-1 text-ink-secondary">
                      <span>
                        Trigger <strong className="text-ink-primary">{ev.trigger_price}</strong>
                      </span>
                      <span>
                        SL <strong className="text-rose-400">{ev.invalidation_level}</strong>
                      </span>
                      <span>
                        Max{' '}
                        <strong className="text-ink-primary">
                          {ev.max_position_size_lots} Lots
                        </strong>{' '}
                        ({ev.max_position_size} oz)
                      </span>
                      <span className="ml-auto text-emerald-400">
                        {ev.notified_at ? 'TG Dispatched' : 'Recorded'}
                      </span>
                    </div>
                  </article>
                );
              })}
              {hiddenTriggersCount > 0 && (
                <button
                  type="button"
                  onClick={() => setShowAllTriggers((prev) => !prev)}
                  className="w-full py-1.5 rounded-md bg-canvas border border-hairline hover:border-signal-engine/60 text-xs font-mono text-ink-secondary hover:text-ink-primary transition-colors cursor-pointer"
                >
                  {showAllTriggers ? 'Show Less' : `Show More (+${hiddenTriggersCount})`}
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
