import {
  BarChart3,
  ChevronDown,
  ChevronUp,
  LayoutDashboard,
  Loader2,
  Lock,
  Play,
  Send,
} from 'lucide-react';
import type {
  EngineMetricsResponse,
  NotifyResult,
  PlaybookTodayResponse,
  PremarketRunState,
  WorkspaceMode,
} from '../types/dashboard';

const MODE_TABS: readonly { mode: WorkspaceMode; label: string; Icon: typeof LayoutDashboard }[] = [
  { mode: 'command', label: 'Command', Icon: LayoutDashboard },
  { mode: 'analytics', label: 'Analytics & Review', Icon: BarChart3 },
];

export interface HeaderBarProps {
  readonly metrics: EngineMetricsResponse;
  readonly playbook: PlaybookTodayResponse;
  readonly dataSource: 'live' | 'mock';
  readonly notifyResult: NotifyResult;
  readonly premarketRun: PremarketRunState;
  readonly mode: WorkspaceMode;
  readonly pipelineCollapsed: boolean;
  readonly onModeChange: (mode: WorkspaceMode) => void;
  readonly onTogglePipeline: () => void;
  readonly onPushTelegram: () => Promise<void>;
  readonly onRunPremarket: () => Promise<void>;
}

function getStatusBadge(
  notifyResult: NotifyResult,
  dataSource: 'live' | 'mock',
): { label: string; tooltip: string; toneClass: string } | null {
  switch (notifyResult.status) {
    case 'success':
      return {
        label: 'TG · Sent',
        tooltip: notifyResult.message,
        toneClass: 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400',
      };
    case 'mocked':
      return {
        label: 'TG · Mock Preview',
        tooltip: notifyResult.message,
        toneClass: 'bg-amber-500/10 border-amber-500/30 text-amber-300',
      };
    case 'error':
      return {
        label: 'TG · Error',
        tooltip: notifyResult.message,
        toneClass: 'bg-rose-500/10 border-rose-500/30 text-rose-400',
      };
    case 'idle':
      return dataSource === 'live'
        ? {
            label: 'API · Live',
            tooltip:
              'Connected to FastAPI /api/v1/* backend & deterministic Decimal Risk Engine',
            toneClass: 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400',
          }
        : {
            label: 'API · Mock',
            tooltip: 'FastAPI backend offline — displaying local Decimal mock snapshot',
            toneClass: 'bg-amber-500/10 border-amber-500/30 text-amber-300',
          };
    default:
      return null;
  }
}

export function HeaderBar({
  metrics,
  playbook,
  dataSource,
  notifyResult,
  premarketRun,
  mode,
  pipelineCollapsed,
  onModeChange,
  onTogglePipeline,
  onPushTelegram,
  onRunPremarket,
}: HeaderBarProps): JSX.Element {
  const statusBadge = getStatusBadge(notifyResult, dataSource);

  return (
    <header className="shrink-0 w-full bg-surface dark:bg-surface border-b border-hairline">
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
        {/* Left: Symbol + Large Bold Spot Price + Compact Stage Pill */}
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-baseline gap-2.5">
            <span className="text-sm font-display font-semibold tracking-tight text-ink-secondary">
              {metrics.symbol}
            </span>
            <span className="text-2xl font-mono tabular-decimal font-bold tracking-tight text-ink-primary">
              {metrics.spotPrice}
            </span>
          </div>

          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-mono bg-canvas border border-hairline text-ink-primary">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
            <span>07:55 AM · {playbook.status}</span>
          </span>

          <span className="text-xs font-mono text-ink-muted hidden xl:inline">
            {metrics.tradingDate}
          </span>
        </div>

        {/* Center: Workspace Mode Switcher + Quick Pipeline Toggle */}
        <div className="flex flex-wrap items-center gap-2">
          <nav
            aria-label="Workspace mode"
            className="inline-flex items-center gap-0.5 p-0.5 rounded-lg bg-canvas border border-hairline"
          >
            {MODE_TABS.map(({ mode: tabMode, label, Icon }) => {
              const active = tabMode === mode;
              return (
                <button
                  key={tabMode}
                  type="button"
                  aria-pressed={active}
                  onClick={() => onModeChange(tabMode)}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                    active
                      ? 'bg-surface-hover text-ink-primary shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]'
                      : 'text-ink-secondary hover:text-ink-primary'
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${active ? 'text-signal-engine' : ''}`} />
                  <span>{label}</span>
                </button>
              );
            })}
          </nav>

          <button
            type="button"
            disabled={mode !== 'command'}
            aria-hidden={mode !== 'command'}
            tabIndex={mode === 'command' ? 0 : -1}
            onClick={onTogglePipeline}
            aria-pressed={!pipelineCollapsed}
            className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-canvas border border-hairline hover:border-ink-muted/60 text-xs font-mono text-ink-secondary hover:text-ink-primary transition-colors ${
              mode === 'command' ? 'cursor-pointer' : 'invisible pointer-events-none'
            }`}
          >
            {pipelineCollapsed ? (
              <>
                <ChevronDown className="w-3.5 h-3.5 text-signal-engine" />
                <span>Show Pipeline</span>
              </>
            ) : (
              <>
                <ChevronUp className="w-3.5 h-3.5 text-signal-engine" />
                <span>Hide Pipeline</span>
              </>
            )}
          </button>
        </div>

        {/* Right: Single-Trade Risk Cap + Compact Telegram Push CTA + Status Tooltip Badge */}
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-md bg-canvas border border-hairline text-xs font-mono tabular-decimal text-ink-secondary">
            <Lock className="w-3.5 h-3.5 text-ink-muted shrink-0" />
            <span>
              Risk Cap{' '}
              <strong className="text-ink-primary font-semibold">
                ${metrics.riskBudgetUsd} / {metrics.riskBudgetPct}%
              </strong>
            </span>
            <span className="text-hairline">|</span>
            <span title={`${metrics.maxPositionSizeOz} oz`}>
              Max Size{' '}
              <strong className="text-ink-primary font-semibold">
                {metrics.maxPositionSizeLots} Lots
              </strong>
              <span className="hidden xl:inline text-ink-muted ml-1">
                ({metrics.maxPositionSizeOz} oz)
              </span>
            </span>
            <span className="text-hairline">|</span>
            <span>
              ATR <strong className="text-ink-primary font-semibold">{metrics.atr14}</strong>
            </span>
          </div>

          <button
            type="button"
            disabled={premarketRun.status === 'running'}
            title={premarketRun.message || 'Run 24h Pre-Market Multi-Agent Pipeline'}
            onClick={() => {
              void onRunPremarket();
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/40 text-cyan-300 text-xs font-medium transition-colors disabled:opacity-50 cursor-pointer"
          >
            {premarketRun.status === 'running' ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Play className="w-3.5 h-3.5" />
            )}
            <span>
              {premarketRun.status === 'running' ? 'Running...' : 'Run Premarket'}
            </span>
          </button>

          <button
            type="button"
            disabled={notifyResult.status === 'sending'}
            onClick={() => {
              void onPushTelegram();
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-400 text-xs font-medium transition-colors disabled:opacity-50 cursor-pointer"
          >
            <Send className="w-3.5 h-3.5" />
            <span>
              {notifyResult.status === 'sending' ? 'Sending...' : 'Push Telegram'}
            </span>
          </button>

          {statusBadge && (
            <div className="relative group">
              <span
                title={statusBadge.tooltip}
                className={`inline-flex items-center px-2.5 py-1 rounded-md border text-[11px] font-mono cursor-help ${statusBadge.toneClass}`}
              >
                {statusBadge.label}
              </span>
              <div className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity absolute right-0 top-full mt-1.5 w-64 rounded-md bg-canvas border border-hairline px-3 py-2 text-[11px] font-mono text-ink-secondary shadow-lg z-50">
                {statusBadge.tooltip}
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
