import { ChevronDown, Loader2 } from 'lucide-react';
import { deriveMarketBias, type ShortBias, type TfDirection } from '../lib/marketBias';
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

function tfToneClass(dir: TfDirection): string {
  if (dir === 'BULL') {
    return 'text-emerald-300';
  }
  if (dir === 'BEAR') {
    return 'text-rose-300';
  }
  return 'text-amber-300';
}

function shortBiasClass(bias: ShortBias): string {
  if (bias === 'BULL') {
    return 'text-emerald-300';
  }
  if (bias === 'BEAR') {
    return 'text-rose-300';
  }
  return 'text-amber-300';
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
  const bias = deriveMarketBias(metrics, playbook);
  const approved = playbook.redTeamVerdict === 'APPROVED';

  const pillBtnClass = (id: NodeId): string => {
    const active = inspectorOpen && selectedNode === id;
    return `px-1.5 py-0.5 rounded transition-colors cursor-pointer ${
      active
        ? 'bg-signal-engine/15 text-ink-primary ring-1 ring-signal-engine/50'
        : 'text-ink-secondary hover:text-ink-primary hover:bg-canvas'
    }`;
  };

  return (
    <div className="shrink-0 flex flex-wrap items-center gap-x-1 gap-y-1 px-5 py-2 border-b border-hairline bg-surface/75 text-[11px] font-mono">
      {premarketRun.status === 'running' && (
        <Loader2 className="w-3.5 h-3.5 mr-1 animate-spin text-signal-engine" />
      )}

      <button
        type="button"
        onClick={() => onSelectNode('engine/correlations')}
        className={pillBtnClass('engine/correlations')}
      >
        Pulse{' '}
        <span className={metrics.anomalyAlert.detected ? 'text-amber-300' : 'text-emerald-400'}>
          {metrics.anomalyAlert.detected ? '⚠' : '✓'}
        </span>
      </button>

      <span className="text-ink-muted">·</span>

      <button
        type="button"
        onClick={() => onSelectNode('engine/indicators')}
        className={pillBtnClass('engine/indicators')}
      >
        <span className={`font-semibold ${tfToneClass(bias.tfDirection)}`}>{bias.tfLabel}</span>
      </button>

      <span className="text-ink-muted">·</span>

      <button
        type="button"
        onClick={() => onSelectNode('agents/news')}
        className={pillBtnClass('agents/news')}
      >
        News: <span className={`font-semibold ${shortBiasClass(bias.newsBias)}`}>{bias.newsBias}</span>
      </button>

      <span className="text-ink-muted">·</span>

      <button
        type="button"
        onClick={() => onSelectNode('agents/macro')}
        className={pillBtnClass('agents/macro')}
      >
        {bias.macroBias !== null ? (
          <>
            Macro:{' '}
            <span className={`font-semibold ${shortBiasClass(bias.macroBias)}`}>
              {bias.macroBias}
            </span>
          </>
        ) : (
          <>
            Macro <span className="text-emerald-400">✓</span>
          </>
        )}
      </button>

      <span className="text-ink-muted">·</span>

      <button
        type="button"
        onClick={() => onSelectNode('agents/sentiment')}
        className={pillBtnClass('agents/sentiment')}
      >
        Sentiment {playbook.sentimentMetrics.priceInScore}/100
      </button>

      <span className="text-ink-muted">·</span>

      <button
        type="button"
        onClick={() => onSelectNode('agents/strategist')}
        className={pillBtnClass('agents/strategist')}
      >
        Strategist R{playbook.revisionRound} <span className="text-emerald-400">✓</span>
      </button>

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
    </div>
  );
}
