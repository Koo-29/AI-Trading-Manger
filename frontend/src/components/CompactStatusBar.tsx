import { ChevronDown, Loader2 } from 'lucide-react';
import { buildPipelineSpecs } from './HorizontalPipeline';
import type {
  EngineMetricsResponse,
  NodeId,
  PlaybookTodayResponse,
  PremarketRunState,
  SchedulerStatusResponse,
} from '../types/dashboard';

export interface CompactStatusBarProps {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
  readonly schedulerStatus: SchedulerStatusResponse | null;
  readonly premarketRun: PremarketRunState;
  readonly selectedNode?: NodeId;
  readonly inspectorOpen?: boolean;
  readonly onSelectNode: (id: NodeId) => void;
  readonly onShowPipeline?: () => void;
}

export function CompactStatusBar({
  metrics,
  playbook,
  schedulerStatus,
  premarketRun,
  selectedNode,
  inspectorOpen = false,
  onSelectNode,
  onShowPipeline,
}: CompactStatusBarProps): JSX.Element {
  const specs = buildPipelineSpecs(metrics, playbook);
  const approved = playbook.redTeamVerdict === 'APPROVED';
  const pills: readonly { id: NodeId; label: string }[] = [
    { id: 'engine/correlations', label: 'Pulse' },
    { id: 'engine/indicators', label: specs.chart.status.label.replace(' ✓', '') },
    { id: 'agents/news', label: 'News' },
    { id: 'agents/macro', label: 'Macro' },
    { id: 'agents/sentiment', label: 'Sentiment' },
    { id: 'agents/strategist', label: `Strategist R${playbook.revisionRound}` },
  ];

  return (
    <div className="relative shrink-0 flex flex-wrap items-center gap-x-1 gap-y-1 px-5 py-2 border-b border-hairline bg-surface/75 text-[11px] font-mono">
      {premarketRun.status === 'running' && (
        <Loader2 className="w-3.5 h-3.5 mr-1 animate-spin text-signal-engine" />
      )}
      {pills.map((pill, idx) => {
        const active = inspectorOpen && selectedNode === pill.id;
        return (
          <span key={pill.id} className="inline-flex items-center">
            <button
              type="button"
              onClick={() => onSelectNode(pill.id)}
              className={`px-1.5 py-0.5 rounded transition-colors cursor-pointer ${
                active
                  ? 'bg-signal-engine/15 text-ink-primary ring-1 ring-signal-engine/50'
                  : 'text-ink-secondary hover:text-ink-primary hover:bg-canvas'
              }`}
            >
              {pill.label} <span className="text-emerald-400">✓</span>
            </button>
            {idx < pills.length - 1 && <span className="text-ink-muted">·</span>}
          </span>
        );
      })}
      <span className="text-ink-muted">·</span>
      <button
        type="button"
        onClick={() => onSelectNode('agents/red_team')}
        className={`px-1.5 py-0.5 rounded border cursor-pointer ${
          approved
            ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
            : 'border-rose-500/30 bg-rose-500/10 text-rose-300'
        }`}
      >
        Red Team {playbook.redTeamVerdict}
      </button>

      <div className="ml-auto flex items-center gap-3">
        <span className="hidden md:inline-flex items-center gap-1.5 text-ink-muted">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          24/7 Watcher · Poll {schedulerStatus?.last_poll_display ?? metrics.lastPollTime}
          {schedulerStatus ? ` · Next ${schedulerStatus.next_run_label}` : ''}
        </span>

        {onShowPipeline && (
          <button
            type="button"
            onClick={onShowPipeline}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-canvas border border-hairline text-[11px] font-mono text-ink-secondary hover:text-ink-primary hover:border-signal-engine/50 transition-colors cursor-pointer"
          >
            <ChevronDown className="w-3 h-3 text-signal-engine" />
            <span>Show Pipeline</span>
          </button>
        )}
      </div>

      {/* Centered bottom-border expand handle pill */}
      {onShowPipeline && (
        <button
          type="button"
          onClick={onShowPipeline}
          title="Show Pipeline"
          aria-label="Show Pipeline"
          className="absolute left-1/2 -translate-x-1/2 -bottom-2.5 z-20 inline-flex items-center gap-1 px-2.5 h-4 rounded-full bg-surface border border-hairline hover:border-signal-engine/60 text-[9px] font-mono text-ink-muted hover:text-ink-primary shadow cursor-pointer transition-colors"
        >
          <span className="w-5 h-0.5 rounded-full bg-ink-muted/70" />
          <ChevronDown className="w-2.5 h-2.5 text-signal-engine" />
        </button>
      )}
    </div>
  );
}
