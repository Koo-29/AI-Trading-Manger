import type { CSSProperties } from 'react';
import {
  Activity,
  CandlestickChart,
  Globe,
  Gauge,
  Lock,
  Newspaper,
  Radar,
  Shield,
  Sparkles,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type {
  EngineMetricsResponse,
  NodeId,
  PlaybookTodayResponse,
  PremarketRunState,
  SchedulerStatusResponse,
} from '../types/dashboard';

type Tone = 'emerald' | 'amber' | 'rose' | 'slate';

const TONE_CLASSES: Record<Tone, string> = {
  emerald: 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300',
  amber: 'bg-amber-500/10 border-amber-500/30 text-amber-300',
  rose: 'bg-rose-500/10 border-rose-500/30 text-rose-300',
  slate: 'bg-canvas border-hairline text-ink-secondary',
};

interface PipelineNodeSpec {
  readonly id: NodeId;
  readonly title: string;
  readonly time: string;
  readonly deterministic: boolean;
  readonly headline: string;
  readonly metric: string;
  readonly status: { readonly label: string; readonly tone: Tone };
  readonly Icon: LucideIcon;
}

interface PipelineNodeProps {
  readonly spec: PipelineNodeSpec;
  readonly selected: boolean;
  readonly running: boolean;
  readonly delayMs: number;
  readonly compact?: boolean;
  readonly onSelect: (id: NodeId) => void;
}

function PipelineNode({
  spec,
  selected,
  running,
  delayMs,
  compact = false,
  onSelect,
}: PipelineNodeProps): JSX.Element {
  const { Icon } = spec;
  const accent = spec.deterministic ? 'text-signal-engine' : 'text-amber-300';
  const ring = selected
    ? spec.deterministic
      ? 'ring-1 ring-signal-engine/70 shadow-[0_0_24px_-6px_rgba(56,189,248,0.55)]'
      : 'ring-1 ring-amber-400/70 shadow-[0_0_24px_-6px_rgba(245,158,11,0.5)]'
    : '';
  const style: CSSProperties = running ? { animationDelay: `${delayMs}ms` } : {};

  return (
    <button
      type="button"
      onClick={() => onSelect(spec.id)}
      style={style}
      className={`group relative w-full text-left rounded-lg bg-surface/95 border border-hairline hover:border-ink-muted/60 transition-all cursor-pointer ${
        compact ? 'px-2.5 py-1.5' : 'px-3 py-2.5 h-full'
      } ${ring} ${running ? 'node-running' : ''}`}
    >
      {/* Connection ports */}
      <span className="absolute -left-[3px] top-1/2 -translate-y-1/2 w-1.5 h-1.5 rounded-full bg-canvas border border-ink-muted" />
      <span className="absolute -right-[3px] top-1/2 -translate-y-1/2 w-1.5 h-1.5 rounded-full bg-canvas border border-ink-muted" />

      <div className="flex items-center gap-2 min-w-0">
        <span
          className={`shrink-0 inline-flex items-center justify-center rounded-md bg-canvas border border-hairline ${
            compact ? 'w-5 h-5' : 'w-7 h-7'
          }`}
        >
          <Icon className={`${compact ? 'w-3 h-3' : 'w-3.5 h-3.5'} ${accent}`} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <span
              className={`truncate font-semibold text-ink-primary ${compact ? 'text-[11px]' : 'text-xs'}`}
            >
              {spec.title}
            </span>
            <span
              className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                spec.deterministic ? 'bg-signal-engine' : 'bg-amber-400'
              }`}
              title={spec.deterministic ? 'Deterministic · Zero-LLM' : 'Generative · Pydantic JSON'}
            />
          </div>
          {!compact && (
            <span className="text-[10px] font-mono text-ink-muted">
              {spec.time} · {spec.deterministic ? 'engine' : 'agent'}
            </span>
          )}
        </div>
        <span
          className={`shrink-0 px-1.5 py-0.5 rounded border text-[9px] font-mono uppercase ${TONE_CLASSES[spec.status.tone]}`}
        >
          {spec.status.label}
        </span>
      </div>

      {compact ? (
        <div className="mt-0.5 text-[10px] font-mono tabular-decimal text-ink-secondary truncate">
          {spec.metric}
        </div>
      ) : (
        <>
          <p className="mt-2 text-[11px] leading-snug text-ink-secondary line-clamp-2">
            {spec.headline}
          </p>
          <div className="mt-1 text-sm font-mono tabular-decimal font-semibold text-ink-primary truncate">
            {spec.metric}
          </div>
        </>
      )}
    </button>
  );
}

function StraightConnector({ running }: { readonly running: boolean }): JSX.Element {
  return (
    <div className="relative w-8 shrink-0 self-center h-3 flex items-center" aria-hidden>
      <div
        className={`h-px w-full ${running ? 'connector-flow' : 'bg-gradient-to-r from-signal-engine/30 to-signal-engine/70'} shadow-[0_0_6px_rgba(56,189,248,0.5)]`}
      />
      <span className="absolute right-0 w-0 h-0 border-y-[4px] border-y-transparent border-l-[6px] border-l-signal-engine/80" />
    </div>
  );
}

function BranchConnector({
  direction,
  running,
}: {
  readonly direction: 'fan-out' | 'fan-in';
  readonly running: boolean;
}): JSX.Element {
  const targets = [17, 50, 83];
  const paths = targets.map((y) =>
    direction === 'fan-out' ? `M0,50 C20,50 20,${y} 40,${y}` : `M0,${y} C20,${y} 20,50 40,50`,
  );
  return (
    <svg
      className="w-10 shrink-0 self-stretch overflow-visible"
      viewBox="0 0 40 100"
      preserveAspectRatio="none"
      aria-hidden
    >
      {paths.map((d) => (
        <path
          key={d}
          d={d}
          fill="none"
          stroke="rgba(56,189,248,0.6)"
          strokeWidth={1.25}
          vectorEffect="non-scaling-stroke"
          className={running ? 'flow-dash' : ''}
          style={{ filter: 'drop-shadow(0 0 3px rgba(56,189,248,0.45))' }}
        />
      ))}
    </svg>
  );
}

function FeedbackConnector({
  rounds,
  approved,
  running,
}: {
  readonly rounds: number;
  readonly approved: boolean;
  readonly running: boolean;
}): JSX.Element {
  return (
    <div className="relative w-20 shrink-0 self-stretch flex flex-col justify-center" aria-hidden>
      <svg className="w-full h-16 overflow-visible" viewBox="0 0 80 60" preserveAspectRatio="none">
        {/* Forward draft path */}
        <path
          d="M0,22 L80,22"
          fill="none"
          stroke="rgba(56,189,248,0.7)"
          strokeWidth={1.25}
          vectorEffect="non-scaling-stroke"
          className={running ? 'flow-dash' : ''}
        />
        {/* Curved amber rejection feedback arc */}
        <path
          d="M80,30 C60,62 20,62 0,30"
          fill="none"
          stroke="rgba(245,158,11,0.85)"
          strokeWidth={1.25}
          strokeDasharray="4 3"
          vectorEffect="non-scaling-stroke"
          className={running ? 'flow-dash' : ''}
          style={{ filter: 'drop-shadow(0 0 3px rgba(245,158,11,0.5))' }}
        />
      </svg>
      <span className="absolute left-1/2 -translate-x-1/2 bottom-1 whitespace-nowrap text-[9px] font-mono text-amber-300/90">
        {rounds > 1 ? `Rev #1 ✗ → Rev #${rounds} ${approved ? '✓' : '✗'}` : `Rev #1 ${approved ? '✓' : '✗'}`}
      </span>
    </div>
  );
}

export interface HorizontalPipelineProps {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
  readonly schedulerStatus: SchedulerStatusResponse | null;
  readonly premarketRun: PremarketRunState;
  readonly selectedNode: NodeId;
  readonly inspectorOpen: boolean;
  readonly onSelectNode: (id: NodeId) => void;
}

function readString(payload: Record<string, unknown> | undefined, key: string): string | null {
  const value = payload?.[key];
  return typeof value === 'string' && value.length > 0 ? value : null;
}

export function buildPipelineSpecs(
  metrics: EngineMetricsResponse,
  playbook: PlaybookTodayResponse,
): Record<
  'pulse' | 'chart' | 'news' | 'macro' | 'sentiment' | 'strategist' | 'redTeam',
  PipelineNodeSpec
> {
  const payloads = playbook.nodePayloads;
  const sourceStatus = readString(payloads['engine/correlations'], 'source_status') ?? 'SEED';
  const matrix = payloads['engine/indicators']?.matrix;
  const tfCount = Array.isArray(matrix) ? matrix.length : metrics.chartSignals.length;
  const fourH = metrics.chartSignals.find((s) => s.timeframe === '4H');
  const newsBias = readString(payloads['agents/news'], 'bias') ?? 'NEUTRAL';
  const approved = playbook.redTeamVerdict === 'APPROVED';

  return {
    pulse: {
      id: 'engine/correlations',
      title: 'Market Pulse',
      time: '05:00',
      deterministic: true,
      headline: metrics.anomalyAlert.detected ? metrics.anomalyAlert.label : 'No cross-asset anomaly',
      metric: `corr ${metrics.anomalyAlert.corrXauDxy}`,
      status: { label: sourceStatus, tone: sourceStatus === 'LIVE' ? 'emerald' : 'amber' },
      Icon: Radar,
    },
    chart: {
      id: 'engine/indicators',
      title: 'Chart Engine',
      time: '06:23',
      deterministic: true,
      headline: fourH ? fourH.macdStatus : 'MACD 12/26/9 · EMA 52',
      metric: `EMA52 ${fourH?.ema52Level ?? '—'}`,
      status: { label: `${tfCount}-TF ✓`, tone: tfCount >= 18 ? 'emerald' : 'slate' },
      Icon: CandlestickChart,
    },
    news: {
      id: 'agents/news',
      title: 'News',
      time: '05:33',
      deterministic: false,
      headline: playbook.newsCatalysts[0] ?? 'No catalysts',
      metric: `${playbook.newsCatalysts.length} catalysts · ${newsBias}`,
      status: { label: newsBias.slice(0, 4), tone: newsBias === 'BEARISH' ? 'rose' : 'emerald' },
      Icon: Newspaper,
    },
    macro: {
      id: 'agents/macro',
      title: 'Macro',
      time: '05:33',
      deterministic: false,
      headline: playbook.macroMetrics.regimeTag,
      metric: `30Y ${playbook.macroMetrics.ust30yYield} · Cut ${playbook.macroMetrics.rateCutProbPct}`,
      status: { label: '✓', tone: 'emerald' },
      Icon: Globe,
    },
    sentiment: {
      id: 'agents/sentiment',
      title: 'Sentiment',
      time: '06:34',
      deterministic: false,
      headline: playbook.sentimentMetrics.priceInLabel,
      metric: `Price-in ${playbook.sentimentMetrics.priceInScore}/100`,
      status: {
        label: `${playbook.sentimentMetrics.priceInScore}`,
        tone: playbook.sentimentMetrics.priceInScore >= 75 ? 'rose' : 'emerald',
      },
      Icon: Gauge,
    },
    strategist: {
      id: 'agents/strategist',
      title: 'Strategist',
      time: '06:53',
      deterministic: false,
      headline: playbook.strategistSummary,
      metric: `A/B/C · Rev #${playbook.revisionRound}`,
      status: { label: `R${playbook.revisionRound}`, tone: 'slate' },
      Icon: Sparkles,
    },
    redTeam: {
      id: 'agents/red_team',
      title: 'Red Team',
      time: '07:24',
      deterministic: false,
      headline: playbook.redTeamLoopLabel,
      metric: approved ? 'Hedge appended' : 'Rewrite required',
      status: { label: playbook.redTeamVerdict, tone: approved ? 'emerald' : 'rose' },
      Icon: Shield,
    },
  };
}

export function HorizontalPipeline({
  metrics,
  playbook,
  schedulerStatus,
  premarketRun,
  selectedNode,
  inspectorOpen,
  onSelectNode,
}: HorizontalPipelineProps): JSX.Element {
  const specs = buildPipelineSpecs(metrics, playbook);
  const running = premarketRun.status === 'running';
  const isSelected = (id: NodeId): boolean => inspectorOpen && selectedNode === id;
  const node = (spec: PipelineNodeSpec, delayMs: number, compact = false): JSX.Element => (
    <PipelineNode
      spec={spec}
      selected={isSelected(spec.id)}
      running={running}
      delayMs={delayMs}
      compact={compact}
      onSelect={onSelectNode}
    />
  );

  return (
    <section className="pipeline-dot-grid shrink-0 h-[25vh] min-h-[190px] border-b border-hairline overflow-x-auto custom-scrollbar">
      <div className="h-full min-w-[1080px] flex items-stretch px-5 py-3.5">
        <div className="flex-1 min-w-[150px] flex items-center">{node(specs.pulse, 0)}</div>
        <StraightConnector running={running} />
        <div className="flex-1 min-w-[150px] flex items-center">{node(specs.chart, 150)}</div>
        <BranchConnector direction="fan-out" running={running} />
        <div className="flex-1 min-w-[170px] flex flex-col justify-between gap-1.5">
          {node(specs.news, 300, true)}
          {node(specs.macro, 350, true)}
          {node(specs.sentiment, 400, true)}
        </div>
        <BranchConnector direction="fan-in" running={running} />
        <div className="flex-1 min-w-[150px] flex items-center">{node(specs.strategist, 550)}</div>
        <FeedbackConnector
          rounds={playbook.revisionRound}
          approved={playbook.redTeamVerdict === 'APPROVED'}
          running={running}
        />
        <div className="flex-1 min-w-[150px] flex items-center">{node(specs.redTeam, 700)}</div>
        <StraightConnector running={running} />

        {/* Downstream deterministic lock & watcher */}
        <div className="w-[150px] shrink-0 flex flex-col justify-center gap-1.5">
          <button
            type="button"
            onClick={() => onSelectNode('engine/risk')}
            className={`flex items-center gap-2 rounded-lg bg-surface/95 border border-hairline px-2.5 py-1.5 text-left cursor-pointer hover:border-ink-muted/60 ${
              isSelected('engine/risk') ? 'ring-1 ring-signal-engine/70' : ''
            }`}
          >
            <Lock className="w-3.5 h-3.5 text-signal-engine shrink-0" />
            <div className="min-w-0">
              <div className="text-[11px] font-semibold text-ink-primary">Risk Lock</div>
              <div className="text-[10px] font-mono tabular-decimal text-rose-400 truncate">
                SL {metrics.hardInvalidationLevel}
              </div>
            </div>
          </button>
          <button
            type="button"
            onClick={() => onSelectNode('engine/trigger')}
            className={`flex items-center gap-2 rounded-lg bg-surface/95 border border-hairline px-2.5 py-1.5 text-left cursor-pointer hover:border-ink-muted/60 ${
              isSelected('engine/trigger') ? 'ring-1 ring-signal-engine/70' : ''
            }`}
          >
            <span className="relative flex w-2 h-2 shrink-0">
              <span className="absolute inline-flex w-full h-full rounded-full bg-emerald-400 opacity-60 animate-ping" />
              <span className="relative inline-flex w-2 h-2 rounded-full bg-emerald-400" />
            </span>
            <div className="min-w-0">
              <div className="text-[11px] font-semibold text-ink-primary flex items-center gap-1">
                24/7 Watcher <Activity className="w-3 h-3 text-ink-muted" />
              </div>
              <div className="text-[10px] font-mono text-ink-muted truncate">
                Poll {schedulerStatus?.last_poll_display ?? metrics.lastPollTime}
              </div>
            </div>
          </button>
        </div>
      </div>
    </section>
  );
}
