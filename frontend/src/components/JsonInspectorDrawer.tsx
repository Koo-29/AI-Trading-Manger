import { useState } from 'react';
import { Check, Copy, X } from 'lucide-react';
import type { EngineMetricsResponse, NodeId } from '../types/dashboard';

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

      <div className="p-4 bg-canvas space-y-3 max-h-64 overflow-y-auto custom-scrollbar">
        {/* Contextual Indicator / Cross-Asset Table for Deterministic Engine Nodes */}
        {selectedNode === 'engine/indicators' && (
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
