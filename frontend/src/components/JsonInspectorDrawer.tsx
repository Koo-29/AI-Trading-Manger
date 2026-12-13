import { Fragment, useState } from 'react';
import { Check, Copy, X } from 'lucide-react';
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

export function JsonInspectorDrawer({
  selectedNode,
  isOpen,
  metrics,
  payloads,
  onClose,
}: JsonInspectorDrawerProps): JSX.Element | null {
  const [copied, setCopied] = useState<boolean>(false);

  if (!isOpen) {
    return null;
  }

  const activePayload = payloads[selectedNode];
  const formattedJson = JSON.stringify(activePayload, null, 2);

  const matrixRows =
    selectedNode === 'engine/indicators' && Array.isArray(activePayload?.matrix)
      ? (activePayload.matrix as readonly MatrixTimeframeRow[])
      : [];
  const tierSummaries =
    selectedNode === 'engine/indicators' && Array.isArray(activePayload?.tiers)
      ? (activePayload.tiers as readonly ResonanceTierSummary[])
      : [];

  const handleCopy = (): void => {
    void navigator.clipboard?.writeText(formattedJson);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };

  return (
    <section className="border-t border-hairline bg-surface dark:bg-surface">
      <div className="flex items-center justify-between gap-3 px-5 py-2.5 border-b border-hairline">
        <div className="flex items-center gap-2.5">
          <span className="text-xs font-mono font-semibold text-ink-primary">{selectedNode}</span>
          <span className="text-[11px] font-mono text-ink-muted">
            Pydantic v2 Structured Output
          </span>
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

      <div className="p-4 bg-canvas space-y-3 max-h-96 overflow-y-auto custom-scrollbar">
        {/* Contextual Indicator / Cross-Asset Table for Deterministic Engine Nodes */}
        {selectedNode === 'engine/indicators' && matrixRows.length > 0 && (
          <div className="space-y-3 border-b border-hairline pb-3">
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
                  <th className="text-right pb-1.5">EMA 52 (Dist)</th>
                  <th className="text-left pl-3 pb-1.5">MACD Hist / Zero-Line</th>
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
                        timeframes: matrixRows.map((r) => r.timeframe),
                        total_count: matrixRows.length,
                        bullish_count: 0,
                        bearish_count: 0,
                        alignment_label: '',
                        active_divergences: [],
                      },
                    ]
                ).map((tier) => {
                  const rowsForTier = matrixRows.filter((row) =>
                    tierSummaries.length > 0 ? row.tier === tier.tier : true,
                  );
                  if (rowsForTier.length === 0) {
                    return null;
                  }
                  return (
                    <Fragment key={tier.tier}>
                      <tr className="bg-surface/70">
                        <td
                          colSpan={4}
                          className="py-1 px-1.5 text-[10px] font-mono uppercase tracking-wider text-ink-secondary"
                        >
                          {tier.label}
                          {tier.alignment_label ? ` · ${tier.alignment_label}` : ''}
                        </td>
                      </tr>
                      {rowsForTier.map((row) => {
                        const distSign = row.ema_52_deviation_pct.startsWith('-') ? '' : '+';
                        const histNum = row.histogram;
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
                            <td className="py-1 font-mono font-semibold text-ink-primary">
                              {row.timeframe}
                            </td>
                            <td className="py-1 text-right font-mono tabular-decimal">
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
                            <td className="py-1 pl-3 font-mono">
                              <span
                                className={row.bullish ? 'text-signal-long' : 'text-signal-danger'}
                              >
                                {histNum}
                              </span>{' '}
                              <span className="text-ink-secondary">{row.cross_state}</span>
                            </td>
                            <td className="py-1 text-right">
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
        )}

        {selectedNode === 'engine/indicators' && matrixRows.length === 0 && (
          <table className="w-full text-xs border-b border-hairline pb-2">
            <thead>
              <tr className="text-[10px] font-mono uppercase text-ink-muted border-b border-hairline">
                <th className="text-left pb-1.5">TF</th>
                <th className="text-left pb-1.5">MACD Zero-Line & Divergence</th>
                <th className="text-right pb-1.5">EMA 52</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline/60">
              {metrics.chartSignals.map((row) => (
                <tr key={row.timeframe}>
                  <td className="py-1.5 font-mono text-ink-primary">{row.timeframe}</td>
                  <td className="py-1.5 text-signal-long">{row.macdStatus}</td>
                  <td className="py-1.5 text-right font-mono tabular-decimal text-ink-primary">
                    {row.ema52Level}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {selectedNode === 'engine/correlations' && (
          <div className="grid grid-cols-5 gap-2 pb-2 border-b border-hairline text-xs">
            {metrics.crossAssets.map((asset) => (
              <div key={asset.symbol} className="flex flex-col">
                <span className="text-[10px] text-ink-muted">{asset.symbol}</span>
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

        <pre className="text-xs font-mono tabular-decimal text-ink-secondary leading-relaxed overflow-x-auto">
          {formattedJson}
        </pre>
      </div>
    </section>
  );
}
