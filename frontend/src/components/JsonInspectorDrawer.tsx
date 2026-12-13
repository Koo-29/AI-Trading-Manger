import { Fragment, useEffect, useState } from 'react';
import { Check, Code2, Copy, Table2, X } from 'lucide-react';
import { MOCK_PLAYBOOK_TODAY } from '../data/mockData';
import type {
  EngineMetricsResponse,
  MatrixTimeframeRow,
  NodeId,
  ResonanceTierSummary,
} from '../types/dashboard';

export interface JsonInspectorDrawerProps {
  readonly selectedNode: NodeId;
  readonly isOpen: boolean;
  readonly metrics: EngineMetricsResponse;
  readonly payloads: Readonly<Record<NodeId, Record<string, unknown>>>;
  readonly onClose: () => void;
}

type InspectorTab = 'matrix' | 'json';

function formatCellValue(value: unknown): string {
  if (value === null || value === undefined) {
    return '—';
  }
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return String(value);
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return '[]';
    }
    if (value.every((item) => typeof item === 'string' || typeof item === 'number')) {
      return value.join(' · ');
    }
    return `${value.length} items (view Raw JSON)`;
  }
  return JSON.stringify(value);
}

function shortCrossState(state: string): string {
  return state
    .replace('GOLDEN_CROSS_ABOVE_ZERO', 'GOLDEN ↑0')
    .replace('GOLDEN_CROSS_BELOW_ZERO', 'GOLDEN ↓0')
    .replace('DEATH_CROSS_BELOW_ZERO', 'DEATH ↓0')
    .replace('DEATH_CROSS_ABOVE_ZERO', 'DEATH ↑0')
    .replace('ABOVE_ZERO_BULLISH', 'BULL >0')
    .replace('ABOVE_ZERO_BEARISH', 'WEAK >0')
    .replace('BELOW_ZERO_BEARISH', 'BEAR <0')
    .replace('BELOW_ZERO_BULLISH', 'RECOV <0');
}

export function JsonInspectorDrawer({
  selectedNode,
  isOpen,
  metrics,
  payloads,
  onClose,
}: JsonInspectorDrawerProps): JSX.Element | null {
  const [activeTab, setActiveTab] = useState<InspectorTab>('matrix');
  const [copied, setCopied] = useState<boolean>(false);

  useEffect(() => {
    setActiveTab('matrix');
  }, [selectedNode]);

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent): void => {
      if (event.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen, onClose]);

  if (!isOpen) {
    return null;
  }

  const activePayload = payloads[selectedNode] ?? {};
  const formattedJson = JSON.stringify(activePayload, null, 2);

  const fallbackIndicators = MOCK_PLAYBOOK_TODAY.nodePayloads['engine/indicators'];
  const rawMatrix =
    selectedNode === 'engine/indicators'
      ? Array.isArray(activePayload.matrix) && activePayload.matrix.length > 0
        ? (activePayload.matrix as readonly MatrixTimeframeRow[])
        : Array.isArray(fallbackIndicators?.matrix)
          ? (fallbackIndicators.matrix as readonly MatrixTimeframeRow[])
          : []
      : [];

  const tierSummaries =
    selectedNode === 'engine/indicators'
      ? Array.isArray(activePayload.tiers) && activePayload.tiers.length > 0
        ? (activePayload.tiers as readonly ResonanceTierSummary[])
        : Array.isArray(fallbackIndicators?.tiers)
          ? (fallbackIndicators.tiers as readonly ResonanceTierSummary[])
          : []
      : [];

  const handleCopy = (): void => {
    void navigator.clipboard?.writeText(formattedJson);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };

  const scalarEntries = Object.entries(activePayload).filter(
    ([key]) => key !== 'matrix' && key !== 'tiers',
  );

  return (
    <aside
      role="dialog"
      aria-label={`Node inspector for ${selectedNode}`}
      className="drawer-slide-in absolute inset-y-0 right-0 w-[480px] max-w-[92vw] z-40 flex flex-col bg-surface border-l border-hairline shadow-[-20px_0_48px_rgba(0,0,0,0.65)]"
    >
      {/* Slide-Over Drawer Header with Title, Close Controls, and [Matrix Table] / [Raw JSON] Tabs */}
      <div className="shrink-0 px-4 py-3 border-b border-hairline bg-surface space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="min-w-0">
            <div className="text-xs font-mono font-semibold text-ink-primary truncate">
              {selectedNode}
            </div>
            <div className="text-[10px] font-mono text-ink-muted">
              Pydantic v2 Structured Node Output · Press Esc to close
            </div>
          </div>

          <div className="shrink-0 flex items-center gap-1.5">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-mono bg-canvas border border-hairline text-ink-secondary hover:text-ink-primary transition-colors cursor-pointer"
            >
              {copied ? (
                <Check className="w-3 h-3 text-signal-long" />
              ) : (
                <Copy className="w-3 h-3" />
              )}
              <span>{copied ? 'Copied' : 'Copy JSON'}</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              title="Close inspector (Esc)"
              aria-label="Close inspector drawer"
              className="p-1.5 rounded bg-canvas border border-hairline text-ink-secondary hover:text-ink-primary hover:border-ink-muted/60 transition-colors cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div
          role="tablist"
          aria-label="Node inspector view"
          className="grid grid-cols-2 gap-1 p-0.5 rounded-md bg-canvas border border-hairline"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'matrix'}
            onClick={() => setActiveTab('matrix')}
            className={`inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded text-[11px] font-mono transition-colors cursor-pointer ${
              activeTab === 'matrix'
                ? 'bg-surface-hover text-ink-primary shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]'
                : 'text-ink-secondary hover:text-ink-primary'
            }`}
          >
            <Table2 className="w-3.5 h-3.5 text-signal-engine" />
            <span>Matrix Table</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'json'}
            onClick={() => setActiveTab('json')}
            className={`inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded text-[11px] font-mono transition-colors cursor-pointer ${
              activeTab === 'json'
                ? 'bg-surface-hover text-ink-primary shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]'
                : 'text-ink-secondary hover:text-ink-primary'
            }`}
          >
            <Code2 className="w-3.5 h-3.5 text-amber-300" />
            <span>Raw JSON</span>
          </button>
        </div>
      </div>

      {/* Scrollable Drawer Body */}
      <div className="flex-1 min-h-0 px-4 py-3.5 bg-canvas overflow-y-auto custom-scrollbar">
        {activeTab === 'json' ? (
          <pre className="text-xs font-mono tabular-decimal text-ink-secondary leading-relaxed overflow-x-auto">
            {formattedJson}
          </pre>
        ) : selectedNode === 'engine/indicators' && rawMatrix.length > 0 ? (
          <div className="space-y-3">
            {tierSummaries.length > 0 && (
              <div className="grid grid-cols-2 gap-2">
                {tierSummaries.map((tier) => {
                  const tone = tier.alignment_label.startsWith('BULLISH')
                    ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
                    : tier.alignment_label.startsWith('BEARISH')
                      ? 'border-rose-500/35 bg-rose-500/10 text-rose-300'
                      : 'border-amber-500/35 bg-amber-500/10 text-amber-300';
                  return (
                    <div key={tier.tier} className={`rounded border px-2.5 py-1.5 ${tone}`}>
                      <div className="text-[10px] font-mono uppercase opacity-80">{tier.label}</div>
                      <div className="text-xs font-mono font-semibold mt-0.5">
                        {tier.alignment_label}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <table className="w-full text-[11px]">
              <thead>
                <tr className="text-[10px] font-mono uppercase text-ink-muted border-b border-hairline">
                  <th className="text-left pb-1.5">TF</th>
                  <th className="text-right pb-1.5">EMA 52 (Dist)</th>
                  <th className="text-left pl-3 pb-1.5">MACD Hist / State</th>
                  <th className="text-right pb-1.5">Div</th>
                </tr>
              </thead>
              <tbody>
                {(tierSummaries.length > 0
                  ? tierSummaries
                  : [
                      {
                        tier: 'MACRO_BIAS' as const,
                        label: 'All Timeframes',
                        timeframes: rawMatrix.map((r) => r.timeframe),
                        total_count: rawMatrix.length,
                        bullish_count: 0,
                        bearish_count: 0,
                        alignment_label: '',
                        active_divergences: [],
                      },
                    ]
                ).map((tier) => {
                  const rowsForTier = rawMatrix.filter((row) =>
                    tierSummaries.length > 0 ? row.tier === tier.tier : true,
                  );
                  if (rowsForTier.length === 0) {
                    return null;
                  }
                  return (
                    <Fragment key={tier.tier}>
                      <tr className="bg-surface/80">
                        <td
                          colSpan={4}
                          className="py-1 px-2 text-[10px] font-mono uppercase tracking-wider text-ink-secondary"
                        >
                          {tier.label}
                          {tier.alignment_label ? ` · ${tier.alignment_label}` : ''}
                        </td>
                      </tr>
                      {rowsForTier.map((row) => {
                        const distSign = row.ema_52_deviation_pct.startsWith('-') ? '' : '+';
                        const divBadge =
                          row.divergence === 'BULLISH_DIVERGENCE'
                            ? {
                                text: 'Bull',
                                cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
                              }
                            : row.divergence === 'BEARISH_DIVERGENCE'
                              ? {
                                  text: 'Bear',
                                  cls: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
                                }
                              : {
                                  text: '—',
                                  cls: 'text-ink-muted border-transparent',
                                };
                        return (
                          <tr
                            key={row.timeframe}
                            title={`Close ${row.latest_close} · ATR ${row.atr_14} · ${row.cross_state}`}
                            className="border-t border-hairline/50 hover:bg-surface/50"
                          >
                            <td className="py-1.5 font-mono font-semibold text-ink-primary">
                              {row.timeframe}
                            </td>
                            <td className="py-1.5 text-right font-mono tabular-decimal">
                              <span className="text-ink-primary">{row.ema_52}</span>{' '}
                              <span
                                className={
                                  row.ema_52_bias === 'SUPPORT'
                                    ? 'text-emerald-400'
                                    : row.ema_52_bias === 'RESISTANCE'
                                      ? 'text-rose-400'
                                      : 'text-ink-muted'
                                }
                              >
                                ({distSign}
                                {row.ema_52_deviation_pct}%)
                              </span>
                            </td>
                            <td className="py-1.5 pl-3 font-mono tabular-decimal">
                              <span
                                className={row.bullish ? 'text-signal-long' : 'text-signal-danger'}
                              >
                                {row.histogram}
                              </span>{' '}
                              <span className="text-ink-secondary text-[10px]">
                                {shortCrossState(row.cross_state)}
                              </span>
                            </td>
                            <td className="py-1.5 text-right">
                              <span
                                className={`inline-block px-1.5 py-0.5 rounded border text-[10px] font-mono ${divBadge.cls}`}
                              >
                                {divBadge.text}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="space-y-3">
            {selectedNode === 'engine/correlations' && (
              <div className="grid grid-cols-3 gap-2 pb-2.5 border-b border-hairline text-xs">
                {metrics.crossAssets.map((asset) => (
                  <div
                    key={asset.symbol}
                    className="rounded bg-surface border border-hairline px-2.5 py-1.5 flex flex-col"
                  >
                    <span className="text-[10px] font-mono text-ink-muted">{asset.symbol}</span>
                    <span
                      className={`font-mono tabular-decimal font-semibold ${
                        asset.direction === 'up' ? 'text-signal-long' : 'text-signal-danger'
                      }`}
                    >
                      {asset.changePct}
                    </span>
                  </div>
                ))}
              </div>
            )}

            <table className="w-full text-xs">
              <thead>
                <tr className="text-[10px] font-mono uppercase text-ink-muted border-b border-hairline">
                  <th className="text-left pb-1.5 w-40">Field</th>
                  <th className="text-left pb-1.5">Structured Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline/50">
                {scalarEntries.map(([key, val]) => (
                  <tr key={key} className="hover:bg-surface/40">
                    <td className="py-1.5 pr-3 font-mono text-ink-secondary align-top">{key}</td>
                    <td className="py-1.5 font-mono tabular-decimal text-ink-primary break-words">
                      {formatCellValue(val)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </aside>
  );
}
