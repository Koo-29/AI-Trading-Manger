import { useCallback, useRef, useState } from 'react';
import type { CSSProperties, PointerEvent as ReactPointerEvent } from 'react';
import {
  Activity,
  CandlestickChart,
  ChevronUp,
  Gauge,
  Globe,
  GripHorizontal,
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

export const MIN_PIPELINE_HEIGHT = 140;
export const MAX_PIPELINE_HEIGHT = 360;
export const DEFAULT_PIPELINE_HEIGHT = 220;

export function clampPipelineHeight(value: number): number {
  if (!Number.isFinite(value)) {
    return DEFAULT_PIPELINE_HEIGHT;
  }
  return Math.min(MAX_PIPELINE_HEIGHT, Math.max(MIN_PIPELINE_HEIGHT, Math.round(value)));
}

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

type NodeDensity = 'full' | 'compact' | 'micro';

interface PipelineNodeProps {
  readonly spec: PipelineNodeSpec;
  readonly selected: boolean;
  readonly running: boolean;
  readonly delayMs: number;
  readonly density: NodeDensity;
  readonly onSelect: (id: NodeId) => void;
}

function PipelineNode({
  spec,
  selected,
  running,
  delayMs,
  density,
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

  const paddingCls =
    density === 'micro'
      ? 'px-2 py-1'
      : density === 'compact'
        ? 'px-2.5 py-1.5'
        : 'px-3 py-2.5 h-full flex flex-col justify-between';

  return (
    <button
      type="button"
      onClick={() => onSelect(spec.id)}
      style={style}
      className={`group relative w-full text-left rounded-lg bg-surface/95 border border-hairline hover:border-ink-muted/60 transition-all cursor-pointer ${paddingCls} ${ring} ${
        running ? 'node-running' : ''
      }`}
    >
      {/* Connection ports */}
      <span className="absolute -left-[3px] top-1/2 -translate-y-1/2 w-1.5 h-1.5 rounded-full bg-canvas border border-ink-muted" />
      <span className="absolute -right-[3px] top-1/2 -translate-y-1/2 w-1.5 h-1.5 rounded-full bg-canvas border border-ink-muted" />

      <div className="flex items-center gap-2 min-w-0">
        <span
          className={`shrink-0 inline-flex items-center justify-center rounded-md bg-canvas border border-hairline ${
            density === 'full' ? 'w-7 h-7' : 'w-5 h-5'
          }`}
        >
          <Icon className={`${density === 'full' ? 'w-3.5 h-3.5' : 'w-3 h-3'} ${accent}`} />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <span
              className={`truncate font-semibold text-ink-primary ${
                density === 'full' ? 'text-xs' : 'text-[11px]'
              }`}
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
          {density === 'full' && (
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

      {density === 'micro' ? null : density === 'compact' ? (
        <div className="mt-0.5 text-[10px] font-mono tabular-decimal text-ink-secondary truncate">
          {spec.metric}
        </div>
      ) : (
        <div className="mt-2 space-y-1">
          <p className="text-[11px] leading-snug text-ink-secondary line-clamp-2">
            {spec.headline}
          </p>
          <div className="text-sm font-mono tabular-decimal font-semibold text-ink-primary truncate">
            {spec.metric}
          </div>
        </div>
      )}
    </button>
  );
}

function StraightConnector({ running }: { readonly running: boolean }): JSX.Element {
  return (
    <div className="relative w-7 shrink-0 self-center h-3 flex items-center" aria-hidden>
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
      className="w-9 shrink-0 self-stretch overflow-visible"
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
      <svg className="w-full h-14 overflow-visible" viewBox="0 0 80 60" preserveAspectRatio="none">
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
      <span className="absolute left-1/2 -translate-x-1/2 bottom-0.5 whitespace-nowrap text-[9px] font-mono text-amber-300/90">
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
  readonly height: number;
  readonly onHeightChange: (nextHeight: number) => void;
  readonly onHidePipeline: () => void;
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
  height,
  onHeightChange,
  onHidePipeline,
  onSelectNode,
}: HorizontalPipelineProps): JSX.Element {
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const dragStateRef = useRef<{
    startY: number;
    startHeight: number;
    didDrag: boolean;
    collapseOnClick: boolean;
  } | null>(null);

  const startResize = useCallback(
    (e: ReactPointerEvent<HTMLElement>, collapseOnClick: boolean) => {
      e.preventDefault();
      e.stopPropagation();
      const target = e.currentTarget;
      target.setPointerCapture(e.pointerId);
      dragStateRef.current = {
        startY: e.clientY,
        startHeight: height,
        didDrag: false,
        collapseOnClick,
      };
      setIsDragging(true);
      document.body.style.userSelect = 'none';
      document.body.style.cursor = 'row-resize';
    },
    [height],
  );

  const moveResize = useCallback(
    (e: ReactPointerEvent<HTMLElement>) => {
      const state = dragStateRef.current;
      if (!state) {
        return;
      }
      const deltaY = e.clientY - state.startY;
      if (Math.abs(deltaY) >= 3) {
        state.didDrag = true;
      }
      if (state.didDrag) {
        onHeightChange(clampPipelineHeight(state.startHeight + deltaY));
      }
    },
    [onHeightChange],
  );

  const endResize = useCallback(
    (e: ReactPointerEvent<HTMLElement>) => {
      const state = dragStateRef.current;
      if (!state) {
        return;
      }
      if (e.currentTarget.hasPointerCapture(e.pointerId)) {
        e.currentTarget.releasePointerCapture(e.pointerId);
      }
      dragStateRef.current = null;
      setIsDragging(false);
      document.body.style.userSelect = '';
      document.body.style.cursor = '';
      if (!state.didDrag && state.collapseOnClick) {
        onHidePipeline();
      }
    },
    [onHidePipeline],
  );

  const specs = buildPipelineSpecs(metrics, playbook);
  const running = premarketRun.status === 'running';
  const isSelected = (id: NodeId): boolean => inspectorOpen && selectedNode === id;

  const primaryDensity: NodeDensity = height < 185 ? 'compact' : 'full';
  const stackedDensity: NodeDensity = height < 185 ? 'micro' : 'compact';

  const node = (spec: PipelineNodeSpec, delayMs: number, density: NodeDensity): JSX.Element => (
    <PipelineNode
      spec={spec}
      selected={isSelected(spec.id)}
      running={running}
      delayMs={delayMs}
      density={density}
      onSelect={onSelectNode}
    />
  );

  return (
    <section
      style={{ height: `${height}px` }}
      className="relative pipeline-dot-grid shrink-0 border-b border-hairline select-none"
    >
      {/* Top-right floating Hide Pipeline button & active resize height indicator */}
      <div className="absolute top-2 right-4 z-20 flex items-center gap-1.5">
        {isDragging && (
          <span className="px-2 py-0.5 rounded bg-canvas/95 border border-signal-engine/50 text-[10px] font-mono tabular-decimal text-signal-engine">
            {height}px
          </span>
        )}
        <button
          type="button"
          onClick={onHidePipeline}
          title="Collapse pipeline into compact status ribbon"
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-canvas/90 hover:bg-surface border border-hairline hover:border-ink-muted/60 text-[10px] font-mono text-ink-secondary hover:text-ink-primary transition-colors cursor-pointer"
        >
          <ChevronUp className="w-3 h-3 text-signal-engine" />
          <span>Hide Pipeline</span>
        </button>
      </div>

      {/* Horizontal Scrollable Node Graph */}
      <div className="h-full w-full overflow-x-auto overflow-y-hidden custom-scrollbar">
        <div
          className={`h-full min-w-[1080px] flex items-stretch px-5 ${
            height < 175 ? 'py-2' : 'py-3.5'
          }`}
        >
          <div className="flex-1 min-w-[150px] flex items-center">
            {node(specs.pulse, 0, primaryDensity)}
          </div>
          <StraightConnector running={running} />
          <div className="flex-1 min-w-[150px] flex items-center">
            {node(specs.chart, 150, primaryDensity)}
          </div>
          <BranchConnector direction="fan-out" running={running} />
          <div className="flex-1 min-w-[170px] flex flex-col justify-between gap-1">
            {node(specs.news, 300, stackedDensity)}
            {node(specs.macro, 350, stackedDensity)}
            {node(specs.sentiment, 400, stackedDensity)}
          </div>
          <BranchConnector direction="fan-in" running={running} />
          <div className="flex-1 min-w-[150px] flex items-center">
            {node(specs.strategist, 550, primaryDensity)}
          </div>
          <FeedbackConnector
            rounds={playbook.revisionRound}
            approved={playbook.redTeamVerdict === 'APPROVED'}
            running={running}
          />
          <div className="flex-1 min-w-[150px] flex items-center">
            {node(specs.redTeam, 700, primaryDensity)}
          </div>
          <StraightConnector running={running} />

          {/* Downstream deterministic lock & watcher */}
          <div className="w-[152px] shrink-0 flex flex-col justify-center gap-1.5">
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
      </div>

      {/* Full-width Draggable Bottom Resize Rail */}
      <div
        role="separator"
        aria-orientation="horizontal"
        aria-label="Resize node pipeline height"
        aria-valuemin={MIN_PIPELINE_HEIGHT}
        aria-valuemax={MAX_PIPELINE_HEIGHT}
        aria-valuenow={height}
        onPointerDown={(e) => startResize(e, false)}
        onPointerMove={moveResize}
        onPointerUp={endResize}
        onPointerCancel={endResize}
        className={`absolute inset-x-0 -bottom-1.5 h-3 z-20 cursor-row-resize group flex items-center justify-center ${
          isDragging ? 'bg-signal-engine/20' : 'hover:bg-signal-engine/10'
        }`}
      />

      {/* Centered Handle Pill on Bottom Border (drag to resize, click to collapse) */}
      <button
        type="button"
        title="Drag to resize (140–360px) · Click to hide pipeline"
        aria-label="Drag to resize or click to hide pipeline"
        onPointerDown={(e) => startResize(e, true)}
        onPointerMove={moveResize}
        onPointerUp={endResize}
        onPointerCancel={endResize}
        className={`absolute left-1/2 -translate-x-1/2 -bottom-2.5 z-30 inline-flex items-center gap-1 px-2.5 h-4 rounded-full bg-surface border transition-colors shadow cursor-row-resize ${
          isDragging
            ? 'border-signal-engine text-signal-engine'
            : 'border-hairline hover:border-signal-engine/60 text-ink-muted hover:text-ink-primary'
        }`}
      >
        <GripHorizontal className="w-3 h-3" />
        <ChevronUp className="w-2.5 h-2.5 text-signal-engine" />
      </button>
    </section>
  );
}
