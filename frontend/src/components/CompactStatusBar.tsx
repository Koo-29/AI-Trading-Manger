import { Loader2 } from 'lucide-react';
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
  readonly onSelectNode: (id: NodeId) => void;
}

export function CompactStatusBar({
  metrics,
  playbook,
  schedulerStatus,
  premarketRun,
  onSelectNode,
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
    <div className="shrink-0 flex flex-wrap items-center gap-x-1 gap-y-1 px-5 py-2 border-b border-hairline bg-surface/60 text-[11px] font-mono">
      {premarketRun.status === 'running' && (
        <Loader2 className="w-3.5 h-3.5 mr-1 animate-spin text-signal-engine" />
      )}
      {pills.map((pill, idx) => (
        <span key={pill.id} className="inline-flex items-center">
          <button
            type="button"
            onClick={() => onSelectNode(pill.id)}
            className="px-1.5 py-0.5 rounded text-ink-secondary hover:text-ink-primary hover:bg-canvas cursor-pointer"
          >
            {pill.label} <span className="text-emerald-400">✓</span>
          </button>
          {idx < pills.length - 1 && <span className="text-ink-muted">·</span>}
        </span>
      ))}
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
      <span className="ml-auto inline-flex items-center gap-1.5 text-ink-muted">
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
        24/7 Watcher · Poll {schedulerStatus?.last_poll_display ?? metrics.lastPollTime}
        {schedulerStatus ? ` · Next ${schedulerStatus.next_run_label}` : ''}
      </span>
    </div>
  );
}
