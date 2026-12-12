import { NodeCard } from './NodeCard';
import type { EngineMetricsResponse, NodeId, PlaybookTodayResponse } from '../types/dashboard';

export interface TopologyCanvasProps {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
  readonly selectedNode: NodeId;
  readonly onSelectNode: (nodeId: NodeId) => void;
}

function VerticalConnector(): JSX.Element {
  return (
    <div className="flex justify-center py-0.5" aria-hidden="true">
      <svg width="16" height="22" viewBox="0 0 16 22" fill="none">
        <line x1="8" y1="0" x2="8" y2="16" stroke="#2E384B" strokeWidth="1.25" />
        <path
          d="M4.5 13.5L8 18L11.5 13.5"
          stroke="#64748B"
          strokeWidth="1.25"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
}

function BidirectionalConnector(): JSX.Element {
  return (
    <div className="hidden md:flex items-center justify-center px-1" aria-hidden="true">
      <svg width="28" height="20" viewBox="0 0 28 20" fill="none">
        <line x1="4" y1="6" x2="24" y2="6" stroke="#64748B" strokeWidth="1.25" />
        <path
          d="M21 3L24.5 6L21 9"
          stroke="#64748B"
          strokeWidth="1.25"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <line x1="24" y1="14" x2="4" y2="14" stroke="#F59E0B" strokeWidth="1.25" />
        <path
          d="M7 11L3.5 14L7 17"
          stroke="#F59E0B"
          strokeWidth="1.25"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
}

export function TopologyCanvas({
  metrics,
  playbook,
  selectedNode,
  onSelectNode,
}: TopologyCanvasProps): JSX.Element {
  return (
    <div className="flex-1 min-h-0 p-5 md:p-6 overflow-y-auto custom-scrollbar">
      {/* Minimal Pipeline Header */}
      <div className="flex items-center justify-between gap-3 mb-5">
        <div>
          <h2 className="text-sm font-display font-semibold tracking-tight text-ink-primary">
            24-Hour Node Pipeline
          </h2>
          <p className="text-xs text-ink-muted mt-0.5">
            Select any node to expand indicator tables and Pydantic v2 JSON
          </p>
        </div>

        <div className="flex items-center gap-4 text-[11px] font-mono text-ink-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-signal-engine" />
            engine (zero-llm)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-signal-amber" />
            agent (json)
          </span>
        </div>
      </div>

      {/* Stage 1: 05:00 Market Pulse */}
      <NodeCard
        nodeId="engine/correlations"
        timeLabel="05:00"
        title="Market Pulse"
        kind="deterministic"
        summary="⚠️ Gold & DXY Co-Rally Anomaly"
        metricLabel={`corr ${metrics.anomalyAlert.corrXauDxy}`}
        metricTone="amber"
        selected={selectedNode === 'engine/correlations'}
        onSelect={onSelectNode}
      />

      <VerticalConnector />

      {/* Stage 2: 05:33 News & Macro */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <NodeCard
          nodeId="agents/news"
          timeLabel="05:33"
          title="News Analyst"
          kind="generative-amber"
          summary={playbook.newsCatalysts[0] ?? 'Central Bank Gold Buying'}
          metricLabel={`${playbook.newsCatalysts.length} catalysts`}
          selected={selectedNode === 'agents/news'}
          onSelect={onSelectNode}
        />
        <NodeCard
          nodeId="agents/macro"
          timeLabel="05:33"
          title="Macro Analyst"
          kind="generative-amber"
          summary={`30Y UST ${playbook.macroMetrics.ust30yYield} · ${playbook.macroMetrics.regimeTag}`}
          metricLabel={`Cut ${playbook.macroMetrics.rateCutProbPct}`}
          metricTone="long"
          selected={selectedNode === 'agents/macro'}
          onSelect={onSelectNode}
        />
      </div>

      <VerticalConnector />

      {/* Stage 3: 06:23 Chart & Sentiment */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <NodeCard
          nodeId="engine/indicators"
          timeLabel="06:23"
          title="Chart Engine"
          kind="deterministic"
          summary="4H MACD Zero-Line Golden Cross"
          metricLabel={`EMA 52: ${metrics.chartSignals[1]?.ema52Level ?? '2728.4000'}`}
          metricTone="long"
          selected={selectedNode === 'engine/indicators'}
          onSelect={onSelectNode}
        />
        <NodeCard
          nodeId="agents/sentiment"
          timeLabel="06:34"
          title="Sentiment"
          kind="generative-amber"
          summary={`ETF ${playbook.sentimentMetrics.etfFlowsUsd} · Moderate Crowding`}
          metricLabel={`Price-in ${playbook.sentimentMetrics.priceInScore}/100`}
          selected={selectedNode === 'agents/sentiment'}
          onSelect={onSelectNode}
        />
      </div>

      <VerticalConnector />

      {/* Stage 4: 06:53 Strategist ⇄ Red Team */}
      <div className="flex flex-col md:flex-row items-stretch gap-3 md:gap-0">
        <div className="flex-1">
          <NodeCard
            nodeId="agents/strategist"
            timeLabel="06:53"
            title="Strategist"
            kind="generative-amber"
            summary="Playbook A/B/C synthesized + DXY hedge"
            metricLabel={`Rev #${playbook.revisionRound}`}
            selected={selectedNode === 'agents/strategist'}
            onSelect={onSelectNode}
          />
        </div>

        <BidirectionalConnector />

        <div className="flex-1">
          <NodeCard
            nodeId="agents/red_team"
            timeLabel="07:24"
            title="Red Team"
            kind="generative-coral"
            summary="R1 Rejected → Hedge Appended"
            metricLabel={playbook.redTeamVerdict}
            metricTone="long"
            selected={selectedNode === 'agents/red_team'}
            onSelect={onSelectNode}
          />
        </div>
      </div>

      <VerticalConnector />

      {/* Stage 5: 07:53 Risk Lock -> 24/7 Trigger Watcher & ↻ Next-Day Reviewer Loop */}
      <NodeCard
        nodeId="engine/risk"
        timeLabel="07:53"
        title="Risk Lock"
        kind="deterministic"
        summary={`Hard Invalidation ${metrics.hardInvalidationLevel}`}
        metricLabel={`Max ${metrics.maxPositionSizeOz} oz`}
        metricTone="danger"
        selected={selectedNode === 'engine/risk'}
        onSelect={onSelectNode}
      />

      {/* Split Connectors: Left Downward Arrow (Risk -> Trigger) | Right Upward Dashed Loop (Reviewer -> Next-Day Rules) */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 py-0.5" aria-hidden="true">
        <div className="flex justify-center">
          <svg width="16" height="24" viewBox="0 0 16 24" fill="none">
            <line x1="8" y1="0" x2="8" y2="18" stroke="#2E384B" strokeWidth="1.25" />
            <path
              d="M4.5 15L8 19.5L11.5 15"
              stroke="#64748B"
              strokeWidth="1.25"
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
              strokeOpacity="0.65"
              strokeWidth="1.25"
              strokeDasharray="3 3"
            />
            <path
              d="M4.5 8.5L8 4L11.5 8.5"
              stroke="#F59E0B"
              strokeOpacity="0.8"
              strokeWidth="1.25"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <span className="text-[10px] font-mono text-amber-400/80">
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
          summary={`Silent · Last Poll ${metrics.lastPollTime}`}
          metricLabel="0 noise"
          metricTone="long"
          selected={selectedNode === 'engine/trigger'}
          onSelect={onSelectNode}
        />
        <NodeCard
          nodeId="agents/reviewer"
          timeLabel="04:43"
          title="Reviewer"
          kind="generative-amber"
          summary={`Yesterday Lesson · ${playbook.reviewerSummary.newLessonChip}`}
          metricLabel={`Score ${playbook.reviewerSummary.thesisAccuracyScore}`}
          selected={selectedNode === 'agents/reviewer'}
          onSelect={onSelectNode}
        />
      </div>
    </div>
  );
}
