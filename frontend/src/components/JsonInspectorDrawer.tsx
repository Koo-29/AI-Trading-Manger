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
    <section className="shrink-0 border-t border-hairline bg-surface shadow-2xl z-30">
      {/* Drawer Header with [Matrix Table] & [Raw JSON] Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-2.5 border-b border-hairline">
        <div className="flex items-center gap-3">
          <span className="text-xs font-mono font-semibold text-ink-primary">{selectedNode}</span>
          <span className="text-[11px] font-mono text-ink-muted hidden sm:inline">
            Pydantic v2 Inspector
          </span>

          <div
            role="tablist"
            aria-label="Node inspector view"
            className="inline-flex items-center gap-0.5 p-0.5 rounded-md bg-canvas border border-hairline"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'matrix'}
              onClick={() => setActiveTab('matrix')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-[11px] font-mono transition-colors cursor-pointer ${
                activeTab === 'matrix'
                  ? 'bg-surface-hover text-ink-primary shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]'
                  : 'text-ink-secondary hover:text-ink-primary'
              }`}
            >
              <Table2 className="w-3 h-3 text-signal-engine" />
              <span>Matrix Table</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'json'}
              onClick={() => setActiveTab('json')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-[11px] font-mono transition-colors cursor-pointer ${
                activeTab === 'json'
                  ? 'bg-surface-hover text-ink-primary shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]'
                  : 'text-ink-secondary hover:text-ink-primary'
              }`}
            >
              <Code2 className="w-3 h-3 text-amber-300" />
              <span>Raw JSON</span>
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-mono bg-canvas border border-hairline text-ink-secondary hover:text-ink-primary transition-colors cursor-pointer"
          >
            {copied ? <Check className="w-3 h-3 text-signal-long" /> : <Copy className="w-3 h-3" />}
            <span>{copied ? 'Copied' : 'Copy JSON'}</span>
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close inspector drawer"
            className="p-1 rounded text-ink-secondary hover:text-ink-primary hover:bg-canvas transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Drawer Content */}
      <div className="px-5 py-3.5 bg-canvas max-h-80 overflow-y-auto custom-scrollbar">
        {activeTab === 'json' ? (
          <pre className="text-xs font-mono tabular-decimal text-ink-secondary leading-relaxed overflow-x-auto">
            {formattedJson}
          </pre>
        ) : selectedNode === 'engine/indicators' && rawMatrix.length > 0 ? (
          <div className="space-y-3">
            {tierSummaries.length > 0 && (
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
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

            <table className="w-full text-xs">
              <thead>
                <tr className="text-[10px] font-mono uppercase text-ink-muted border-b border-hairline">
                  <th className="text-left pb-1.5">TF</th>
                  <th className="text-right pb-1.5">Close</th>
                  <th className="text-right pb-1.5">EMA 52 (Dist)</th>
                  <th className="text-left pl-4 pb-1.5">MACD Hist / Zero-Line</th>
                  <th className="text-right pb-1.5">ATR 14</th>
                  <th className="text-right pb-1.5">Divergence</th>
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
                      <tr className="bg-surface/70">
                        <td
                          colSpan={6}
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
                                text: 'Bull Div',
                                cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
                              }
                            : row.divergence === 'BEARISH_DIVERGENCE'
                              ? {
                                  text: 'Bear Div',
                                  cls: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
                                }
                              : {
                                  text: '—',
                                  cls: 'text-ink-muted border-transparent',
                                };
                        return (
                          <tr
                            key={row.timeframe}
                            className="border-t border-hairline/50 hover:bg-surface/40"
                          >
                            <td className="py-1.5 font-mono font-semibold text-ink-primary">
                              {row.timeframe}
                            </td>
                            <td className="py-1.5 text-right font-mono tabular-decimal text-ink-secondary">
                              {row.latest_close}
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
                            <td className="py-1.5 pl-4 font-mono">
                              <span
                                className={row.bullish ? 'text-signal-long' : 'text-signal-danger'}
                              >
                                {row.histogram}
                              </span>{' '}
                              <span className="text-ink-secondary">{row.cross_state}</span>
                            </td>
                            <td className="py-1.5 text-right font-mono tabular-decimal text-ink-muted">
                              {row.atr_14}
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
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pb-2.5 border-b border-hairline text-xs">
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
                  <th className="text-left pb-1.5 w-52">Field</th>
                  <th className="text-left pb-1.5">Structured Value</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline/50">
                {scalarEntries.map(([key, val]) => (
                  <tr key={key} className="hover:bg-surface/40">
                    <td className="py-1.5 pr-4 font-mono text-ink-secondary">{key}</td>
                    <td className="py-1.5 font-mono tabular-decimal text-ink-primary break-all">
                      {formatCellValue(val)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
