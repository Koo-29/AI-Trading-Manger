import type { ReactNode } from 'react';
import type { NodeId, NodeKind } from '../types/dashboard';

export type PortSide = 'top' | 'bottom' | 'left' | 'right';

export interface NodeCardProps {
  readonly nodeId: NodeId;
  readonly timeLabel: string;
  readonly title: string;
  readonly kind: NodeKind;
  readonly icon: ReactNode;
  readonly summary: string;
  readonly metricLabel: string;
  readonly metricTone?: 'neutral' | 'long' | 'danger' | 'amber';
  readonly ports?: readonly PortSide[];
  readonly livePulse?: boolean;
  readonly selected: boolean;
  readonly onSelect: (nodeId: NodeId) => void;
}

function getMetricColor(tone: NodeCardProps['metricTone']): string {
  switch (tone) {
    case 'long':
      return 'text-emerald-400';
    case 'danger':
      return 'text-rose-400';
    case 'amber':
      return 'text-amber-400';
    default:
      return 'text-ink-primary';
  }
}

function getIconBadgeClass(kind: NodeKind): string {
  if (kind === 'deterministic') {
    return 'bg-sky-400/10 text-sky-400 border-sky-400/20';
  }
  if (kind === 'generative-coral') {
    return 'bg-rose-400/10 text-rose-400 border-rose-400/20';
  }
  return 'bg-amber-400/10 text-amber-400 border-amber-400/20';
}

function getSelectedRingClass(kind: NodeKind): string {
  if (kind === 'deterministic') {
    return 'border-sky-400/60 ring-1 ring-sky-400/40 bg-surface-hover shadow-[0_0_22px_rgba(56,189,248,0.12)]';
  }
  if (kind === 'generative-coral') {
    return 'border-rose-400/60 ring-1 ring-rose-400/40 bg-surface-hover shadow-[0_0_22px_rgba(244,63,94,0.12)]';
  }
  return 'border-amber-400/60 ring-1 ring-amber-400/40 bg-surface-hover shadow-[0_0_22px_rgba(245,158,11,0.12)]';
}

function getPortPosition(side: PortSide): string {
  switch (side) {
    case 'top':
      return '-top-[3.5px] left-1/2 -translate-x-1/2';
    case 'bottom':
      return '-bottom-[3.5px] left-1/2 -translate-x-1/2';
    case 'left':
      return 'top-1/2 -left-[3.5px] -translate-y-1/2';
    case 'right':
      return 'top-1/2 -right-[3.5px] -translate-y-1/2';
  }
}

export function NodeCard({
  nodeId,
  timeLabel,
  title,
  kind,
  icon,
  summary,
  metricLabel,
  metricTone = 'neutral',
  ports = ['top', 'bottom'],
  livePulse = false,
  selected,
  onSelect,
}: NodeCardProps): JSX.Element {
  const isDeterministic = kind === 'deterministic';

  return (
    <button
      type="button"
      onClick={() => onSelect(nodeId)}
      className={`relative w-full text-left rounded-lg px-3.5 py-2.5 bg-surface dark:bg-surface border transition-all duration-150 cursor-pointer ${
        selected
          ? getSelectedRingClass(kind)
          : 'border-hairline hover:border-ink-muted/60 hover:bg-surface-hover/70'
      }`}
    >
      {/* Subtle 6px Circular Connection Ports */}
      {ports.map((side) => (
        <span
          key={side}
          aria-hidden="true"
          className={`pointer-events-none absolute w-1.5 h-1.5 rounded-full border ${getPortPosition(
            side,
          )} ${
            selected
              ? isDeterministic
                ? 'bg-sky-400 border-sky-300'
                : 'bg-amber-400 border-amber-300'
              : 'bg-canvas border-ink-muted/60'
          }`}
        />
      ))}

      <div className="flex items-center gap-3">
        {/* Compact 28x28 Rounded Icon Badge */}
        <div
          className={`w-7 h-7 rounded-md border flex items-center justify-center shrink-0 ${getIconBadgeClass(
            kind,
          )}`}
        >
          {icon}
        </div>

        {/* Node Content: Title + Micro Tag + 1-Line Summary & Metric */}
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between gap-2 mb-1">
            <div className="flex items-center gap-1.5 min-w-0">
              <span className="text-[10px] font-mono text-ink-muted shrink-0">{timeLabel}</span>
              <span className="text-sm font-medium text-ink-primary truncate">{title}</span>
              <span className="inline-flex items-center gap-1 text-[10px] font-mono text-ink-muted shrink-0">
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    isDeterministic ? 'bg-sky-400' : 'bg-amber-400'
                  }`}
                />
                {isDeterministic ? 'engine' : 'agent'}
              </span>
            </div>

            {livePulse && (
              <span
                className="relative flex h-2 w-2 shrink-0"
                title="24/7 Deterministic Trigger Watcher Active"
              >
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-400" />
              </span>
            )}
          </div>

          <div className="flex items-baseline justify-between gap-2.5">
            <span className="text-xs text-ink-secondary truncate">{summary}</span>
            <span
              className={`text-xs font-mono tabular-decimal font-semibold shrink-0 ${getMetricColor(
                metricTone,
              )}`}
            >
              {metricLabel}
            </span>
          </div>
        </div>
      </div>
    </button>
  );
}
