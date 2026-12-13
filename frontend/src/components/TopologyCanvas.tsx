import {
  CandlestickChart,
  Eye,
  Gauge,
  GitBranch,
  Globe,
  Lock,
  Newspaper,
  Radar,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { NodeCard } from './NodeCard';
import type {
  EngineMetricsResponse,
  NodeId,
  PlaybookTodayResponse,
  SchedulerStatusResponse,
} from '../types/dashboard';

export interface TopologyCanvasProps {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
  readonly schedulerStatus: SchedulerStatusResponse | null;
  readonly selectedNode: NodeId;
  readonly onSelectNode: (nodeId: NodeId) => void;
}

interface PhaseDividerProps {
  readonly label: string;
}

function PhaseDivider({ label }: PhaseDividerProps): JSX.Element {
  return (
    <div className="flex items-center gap-3 my-3">
      <span className="text-[10px] font-mono uppercase tracking-[0.14em] text-ink-muted shrink-0">
        {label}
      </span>
      <div className="h-px flex-1 bg-hairline/80" />
    </div>
  );
}

/** Smooth SVG 1 -> 2 branching curves (e.g., Market Pulse -> News & Macro) */
function BranchSplitConnector(): JSX.Element {
  return (
    <div className="w-full h-7 flex items-center justify-center" aria-hidden="true">
      <svg
        className="w-full h-full overflow-visible"
        viewBox="0 0 400 28"
        preserveAspectRatio="none"
        fill="none"
      >
        <path
          d="M 200 0 C 200 14, 100 10, 100 28"
          stroke="#2E384B"
          strokeWidth="1.4"
          vectorEffect="non-scaling-stroke"
        />
        <path
          d="M 200 0 C 200 14, 300 10, 300 28"
          stroke="#2E384B"
          strokeWidth="1.4"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
    </div>
  );
}

/** Smooth SVG 2 -> 2 parallel connectors (News & Macro -> Chart & Sentiment) */
function ParallelConnectors(): JSX.Element {
  return (
    <div className="w-full h-6 flex items-center justify-center" aria-hidden="true">
      <svg
        className="w-full h-full overflow-visible"
        viewBox="0 0 400 24"
        preserveAspectRatio="none"
        fill="none"
      >
        <path
          d="M 100 0 L 100 24"
          stroke="#2E384B"
          strokeWidth="1.4"
          vectorEffect="non-scaling-stroke"
        />
        <path
          d="M 300 0 L 300 24"
          stroke="#2E384B"
          strokeWidth="1.4"
          vectorEffect="non-scaling-stroke"
        />
        {/* Subtle cross-feed curve from Chart/Macro */}
        <path
          d="M 100 0 C 100 12, 300 12, 300 24"
          stroke="#1F2633"
          strokeWidth="1.1"
          strokeDasharray="3 3"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
    </div>
  );
}

/** Smooth SVG 2 -> 1 merge curves (Chart & Sentiment -> Strategist) */
function MergeIntoLeftConnector(): JSX.Element {
  return (
    <div className="w-full h-7 flex items-center justify-center" aria-hidden="true">
      <svg
        className="w-full h-full overflow-visible"
        viewBox="0 0 400 28"
        preserveAspectRatio="none"
        fill="none"
      >
        <path
          d="M 100 0 L 100 28"
          stroke="#2E384B"
          strokeWidth="1.4"
          vectorEffect="non-scaling-stroke"
        />
        <path
          d="M 300 0 C 300 16, 100 12, 100 28"
          stroke="#2E384B"
          strokeWidth="1.4"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
    </div>
  );
}

/** Explicit Curved Amber Feedback Arc between Strategist & Red Team */
function RedTeamFeedbackArc(): JSX.Element {
  return (
    <div className="w-full pt-1 pb-0.5 flex flex-col items-center" aria-hidden="true">
      <svg
        className="w-full h-7 overflow-visible"
        viewBox="0 0 400 28"
        preserveAspectRatio="none"
        fill="none"
      >
        {/* Forward path: Strategist -> Red Team */}
        <path
          d="M 100 0 C 100 14, 300 14, 300 0"
          stroke="#F59E0B"
          strokeOpacity="0.7"
          strokeWidth="1.4"
          strokeDasharray="4 3"
          vectorEffect="non-scaling-stroke"
        />
        {/* Return arrowhead pointing back up to Strategist */}
        <path
          d="M 96 5 L 100 0 L 104 5"
          stroke="#F59E0B"
          strokeOpacity="0.9"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
        />
        {/* Approved drop path from Red Team -> Risk Lock center */}
        <path
          d="M 300 0 C 300 18, 200 12, 200 28"
          stroke="#10B981"
          strokeOpacity="0.65"
          strokeWidth="1.4"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <span className="-mt-4 mb-1 px-2 py-0.5 rounded bg-canvas border border-amber-500/30 text-[10px] font-mono text-amber-300">
        ↻ Rev #1 Rejected → Rev #2 Approved
      </span>
    </div>
  );
}

export function TopologyCanvas({
  metrics,
  playbook,
  schedulerStatus,
  selectedNode,
  onSelectNode,
}: TopologyCanvasProps): JSX.Element {
  return (
    <div className="pipeline-dot-grid flex-1 min-h-0 px-5 py-4 md:px-6 md:py-5 overflow-y-auto custom-scrollbar">
      {/* Canvas Header */}
      <div className="flex items-center justify-between gap-3 mb-3">
        <div>
          <h2 className="text-sm font-display font-semibold tracking-tight text-ink-primary">
            24-Hour Node Pipeline
          </h2>
          <p className="text-xs text-ink-muted mt-0.5">
            Click any node to inspect indicator tables &amp; Pydantic v2 JSON
          </p>
        </div>

        <div className="flex items-center gap-3.5 text-[10px] font-mono text-ink-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-sky-400" />
            engine
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
            agent
          </span>
        </div>
      </div>

      {/* PHASE 1: PRE-MARKET SCAN 05:00–06:34 */}
      <PhaseDivider label="PRE-MARKET SCAN · 05:00–06:34" />

      <NodeCard
        nodeId="engine/correlations"
        timeLabel="05:00"
        title="Market Pulse"
        kind="deterministic"
        icon={<Radar className="w-3.5 h-3.5" />}
        summary="⚠️ Gold & DXY Co-Rally Anomaly"
        metricLabel={`corr ${metrics.anomalyAlert.corrXauDxy}`}
        metricTone="amber"
        ports={['bottom']}
        selected={selectedNode === 'engine/correlations'}
        onSelect={onSelectNode}
      />

      <BranchSplitConnector />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <NodeCard
          nodeId="agents/news"
          timeLabel="05:33"
          title="News Analyst"
          kind="generative-amber"
          icon={<Newspaper className="w-3.5 h-3.5" />}
          summary={playbook.newsCatalysts[0] ?? 'Central Bank Gold Buying'}
          metricLabel={`${playbook.newsCatalysts.length} catalysts`}
          ports={['top', 'bottom']}
          selected={selectedNode === 'agents/news'}
          onSelect={onSelectNode}
        />
        <NodeCard
          nodeId="agents/macro"
          timeLabel="05:33"
          title="Macro Analyst"
          kind="generative-amber"
          icon={<Globe className="w-3.5 h-3.5" />}
          summary={`30Y UST ${playbook.macroMetrics.ust30yYield} · ${playbook.macroMetrics.regimeTag}`}
          metricLabel={`Cut ${playbook.macroMetrics.rateCutProbPct}`}
          metricTone="long"
          ports={['top', 'bottom']}
          selected={selectedNode === 'agents/macro'}
          onSelect={onSelectNode}
        />
      </div>

      <ParallelConnectors />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <NodeCard
          nodeId="engine/indicators"
          timeLabel="06:23"
          title="Chart Engine"
          kind="deterministic"
          icon={<CandlestickChart className="w-3.5 h-3.5" />}
          summary="4H MACD Zero-Line Golden Cross"
          metricLabel={`EMA 52: ${metrics.chartSignals[1]?.ema52Level ?? '2728.4000'}`}
          metricTone="long"
          ports={['top', 'bottom']}
          selected={selectedNode === 'engine/indicators'}
          onSelect={onSelectNode}
        />
        <NodeCard
          nodeId="agents/sentiment"
          timeLabel="06:34"
          title="Sentiment"
          kind="generative-amber"
          icon={<Gauge className="w-3.5 h-3.5" />}
          summary={`ETF ${playbook.sentimentMetrics.etfFlowsUsd} · Moderate`}
          metricLabel={`Price-in ${playbook.sentimentMetrics.priceInScore}/100`}
          ports={['top', 'bottom']}
          selected={selectedNode === 'agents/sentiment'}
          onSelect={onSelectNode}
        />
      </div>

      {/* PHASE 2: SYNTHESIS & RISK LOCK 06:53–07:53 */}
      <PhaseDivider label="SYNTHESIS & RISK LOCK · 06:53–07:53" />

      <MergeIntoLeftConnector />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 relative">
        <NodeCard
          nodeId="agents/strategist"
          timeLabel="06:53"
          title="Strategist"
          kind="generative-amber"
          icon={<GitBranch className="w-3.5 h-3.5" />}
          summary="Playbook A/B/C + DXY hedge"
          metricLabel={`Rev #${playbook.revisionRound}`}
          ports={['top', 'bottom', 'right']}
          selected={selectedNode === 'agents/strategist'}
          onSelect={onSelectNode}
        />
        <NodeCard
          nodeId="agents/red_team"
          timeLabel="07:24"
          title="Red Team"
          kind="generative-coral"
          icon={<ShieldAlert className="w-3.5 h-3.5" />}
          summary="Bear Case & Past Thesis Audit"
          metricLabel={playbook.redTeamVerdict}
          metricTone="long"
          ports={['left', 'bottom']}
          selected={selectedNode === 'agents/red_team'}
          onSelect={onSelectNode}
        />
      </div>

      <RedTeamFeedbackArc />

      <NodeCard
        nodeId="engine/risk"
        timeLabel="07:53"
        title="Risk Lock"
        kind="deterministic"
        icon={<Lock className="w-3.5 h-3.5" />}
        summary={`Hard Invalidation ${metrics.hardInvalidationLevel}`}
        metricLabel={`Max ${metrics.maxPositionSizeOz} oz`}
        metricTone="danger"
        ports={['top', 'bottom']}
        selected={selectedNode === 'engine/risk'}
        onSelect={onSelectNode}
      />

      {/* PHASE 3: EXECUTION & EVOLUTION 24/7–04:43 */}
      <PhaseDivider label="EXECUTION & EVOLUTION · 24/7–04:43" />

      {/* Smooth Branch from Risk Lock -> Trigger Watcher | Upward Dashed Loop from Reviewer */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pb-0.5" aria-hidden="true">
        <div className="flex justify-center">
          <svg width="20" height="24" viewBox="0 0 20 24" fill="none">
            <path d="M 10 0 L 10 19" stroke="#2E384B" strokeWidth="1.4" />
            <path
              d="M 6.5 15.5 L 10 20 L 13.5 15.5"
              stroke="#64748B"
              strokeWidth="1.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </div>

        <div className="flex items-center justify-center gap-1.5">
          <svg width="16" height="24" viewBox="0 0 16 24" fill="none">
            <line
              x1="8"
              y1="22"
              x2="8"
              y2="5"
              stroke="#F59E0B"
              strokeOpacity="0.7"
              strokeWidth="1.4"
              strokeDasharray="3 3"
            />
            <path
              d="M 4.5 8.5 L 8 4 L 11.5 8.5"
              stroke="#F59E0B"
              strokeOpacity="0.9"
              strokeWidth="1.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <span className="text-[10px] font-mono text-amber-400/85">
            ↻ Next-Day Rule Loop
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <NodeCard
          nodeId="engine/trigger"
          timeLabel="24/7"
          title="Trigger Watcher"
          kind="deterministic"
          icon={<Eye className="w-3.5 h-3.5" />}
          summary={`Last Poll ${
            schedulerStatus?.last_poll_display &&
            schedulerStatus.last_poll_display !== 'Pending'
              ? schedulerStatus.last_poll_display
              : metrics.lastPollTime
          } · Next ${schedulerStatus?.next_run_label ?? '04:43 Review'}`}
          metricLabel={schedulerStatus?.running ? 'Scheduler ON' : '0 noise'}
          metricTone="long"
          ports={['top']}
          livePulse
          selected={selectedNode === 'engine/trigger'}
          onSelect={onSelectNode}
        />
        <NodeCard
          nodeId="agents/reviewer"
          timeLabel="04:43"
          title="Reviewer"
          kind="generative-amber"
          icon={<RefreshCw className="w-3.5 h-3.5" />}
          summary={`Lesson · ${playbook.reviewerSummary.newLessonChip}`}
          metricLabel={`Score ${playbook.reviewerSummary.thesisAccuracyScore}`}
          ports={['top']}
          selected={selectedNode === 'agents/reviewer'}
          onSelect={onSelectNode}
        />
      </div>
    </div>
  );
}
