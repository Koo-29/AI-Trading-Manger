import type { NodeId, NodeKind } from '../types/dashboard';

export interface NodeCardProps {
  readonly nodeId: NodeId;
  readonly timeLabel: string;
  readonly title: string;
  readonly kind: NodeKind;
  readonly summary: string;
  readonly metricLabel: string;
  readonly metricTone?: 'neutral' | 'long' | 'danger' | 'amber';
  readonly selected: boolean;
  readonly onSelect: (nodeId: NodeId) => void;
}

function getMetricColor(tone: NodeCardProps['metricTone']): string {
  switch (tone) {
    case 'long':
      return 'text-signal-long';
    case 'danger':
      return 'text-signal-danger';
    case 'amber':
      return 'text-signal-amber';
    default:
      return 'text-ink-primary';
  }
}

export function NodeCard({
  nodeId,
  timeLabel,
  title,
  kind,
  summary,
  metricLabel,
  metricTone = 'neutral',
  selected,
  onSelect,
}: NodeCardProps): JSX.Element {
  const isDeterministic = kind === 'deterministic';

  return (
    <button
      type="button"
      onClick={() => onSelect(nodeId)}
      className={`w-full text-left rounded-lg px-4 py-3 bg-surface dark:bg-surface border transition-colors cursor-pointer ${
        selected
          ? 'border-ink-secondary bg-surface-hover'
          : 'border-hairline hover:border-ink-muted/60 hover:bg-surface-hover/60'
      }`}
    >
      {/* Top Meta Line: Time + Title + Minimal 10px Engine/Agent Dot */}
      <div className="flex items-center justify-between gap-2 mb-1.5">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[11px] font-mono text-ink-muted shrink-0">{timeLabel}</span>
          <span className="text-sm font-medium text-ink-primary truncate">{title}</span>
          <span className="inline-flex items-center gap-1 text-[10px] font-mono text-ink-muted shrink-0">
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                isDeterministic ? 'bg-signal-engine' : 'bg-signal-amber'
              }`}
            />
            {isDeterministic ? 'engine' : 'agent'}
          </span>
        </div>
      </div>

      {/* Single-Line Core Conclusion + Key Monospace Metric */}
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-xs text-ink-secondary truncate">{summary}</span>
        <span
          className={`text-xs font-mono tabular-decimal font-semibold shrink-0 ${getMetricColor(
            metricTone,
          )}`}
        >
          {metricLabel}
        </span>
      </div>
    </button>
  );
}
