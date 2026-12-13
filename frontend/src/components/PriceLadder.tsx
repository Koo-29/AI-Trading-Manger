import { useState } from 'react';
import { toPlotNumber } from '../lib/decimal';
import type { PriceLadderLevels } from '../types/dashboard';

export interface PriceLadderProps {
  readonly levels: PriceLadderLevels;
}

interface Marker {
  readonly key: string;
  readonly label: string;
  readonly value: string;
  readonly barClass: string;
  readonly textClass: string;
  readonly placement: 'top' | 'bottom';
}

function pct(val: number, min: number, max: number): number {
  if (!Number.isFinite(val) || max <= min) {
    return 0;
  }
  return ((Math.min(Math.max(val, min), max) - min) / (max - min)) * 100;
}

/**
 * Proportional horizontal ladder. Decimal strings are rendered verbatim; numbers are
 * derived only to position markers on the scale (never displayed or used for money math).
 */
export function PriceLadder({ levels }: PriceLadderProps): JSX.Element {
  const [hovered, setHovered] = useState<string | null>(null);
  const sl = toPlotNumber(levels.stopLoss);
  const tp2 = toPlotNumber(levels.tp2);
  const spot = toPlotNumber(levels.spot);
  const min = Math.min(sl, spot);
  const max = Math.max(tp2, spot);
  const pad = (max - min) * 0.05;
  const lo = min - pad;
  const hi = max + pad;

  const slPct = pct(sl, lo, hi);
  const spotPct = pct(spot, lo, hi);
  const tp2Pct = pct(tp2, lo, hi);
  const pbLeft = pct(toPlotNumber(levels.pullbackLow), lo, hi);
  const pbWidth = Math.max(pct(toPlotNumber(levels.pullbackHigh), lo, hi) - pbLeft, 1.5);

  const markers: readonly Marker[] = [
    {
      key: 'sl',
      label: 'SL',
      value: levels.stopLoss,
      barClass: 'bg-rose-400',
      textClass: 'text-rose-400',
      placement: 'bottom',
    },
    {
      key: 'breakout',
      label: 'Breakout',
      value: levels.breakout,
      barClass: 'bg-emerald-400',
      textClass: 'text-emerald-400',
      placement: 'bottom',
    },
    {
      key: 'tp1',
      label: 'TP1',
      value: levels.tp1,
      barClass: 'bg-emerald-300',
      textClass: 'text-emerald-300',
      placement: 'top',
    },
    {
      key: 'tp2',
      label: 'TP2',
      value: levels.tp2,
      barClass: 'bg-emerald-300',
      textClass: 'text-emerald-300',
      placement: 'bottom',
    },
  ];

  const risk = spot - sl;
  const reward = tp2 - spot;
  const rr = risk > 0 ? (reward / risk).toFixed(2) : '—';

  return (
    <div className="rounded-xl bg-surface border border-hairline px-5 py-4">
      <div className="flex items-center justify-between text-[11px] font-mono">
        <span className="uppercase tracking-wider text-ink-secondary">Visual Price Ladder</span>
        <span className="text-ink-secondary">
          Spot → TP2 R:R{' '}
          <strong className="text-emerald-400 font-semibold tabular-decimal">1 : {rr}</strong>
        </span>
      </div>

      <div className="relative mt-3 mx-6 h-[84px]">
        {/* Rail with risk (SL→spot) and reward (spot→TP2) segments */}
        <div className="absolute left-0 right-0 top-[40px] h-2 rounded-full bg-canvas border border-hairline">
          <div
            className="absolute top-0 bottom-0 bg-rose-500/20"
            style={{ left: `${slPct}%`, width: `${Math.max(spotPct - slPct, 0)}%` }}
          />
          <div
            className="absolute top-0 bottom-0 bg-emerald-500/20"
            style={{ left: `${spotPct}%`, width: `${Math.max(tp2Pct - spotPct, 0)}%` }}
          />
          <div
            className="absolute -top-0.5 -bottom-0.5 rounded bg-signal-engine/35 border border-signal-engine/60 cursor-help"
            style={{ left: `${pbLeft}%`, width: `${pbWidth}%` }}
            title={`Pullback Zone ${levels.pullbackLow} – ${levels.pullbackHigh}`}
            onMouseEnter={() => setHovered('pb')}
            onMouseLeave={() => setHovered(null)}
          />
        </div>

        <div
          className={`absolute top-[18px] -translate-x-1/2 text-[10px] font-mono tabular-decimal whitespace-nowrap ${
            hovered === 'pb' ? 'text-signal-engine font-semibold' : 'text-ink-muted'
          }`}
          style={{ left: `${pbLeft + pbWidth / 2}%` }}
        >
          PB {levels.pullbackLow}–{levels.pullbackHigh}
        </div>

        {markers.map((m) => {
          const left = pct(toPlotNumber(m.value), lo, hi);
          const active = hovered === m.key;
          return (
            <div
              key={m.key}
              className="absolute top-0 bottom-0 cursor-help"
              style={{ left: `${left}%` }}
              title={`${m.label} ${m.value}`}
              onMouseEnter={() => setHovered(m.key)}
              onMouseLeave={() => setHovered(null)}
            >
              <div
                className={`absolute -translate-x-1/2 top-[34px] w-[2px] h-[20px] rounded ${m.barClass} ${
                  active ? 'opacity-100' : 'opacity-75'
                }`}
              />
              <div
                className={`absolute -translate-x-1/2 whitespace-nowrap text-[10px] font-mono tabular-decimal ${m.textClass} ${
                  m.placement === 'top' ? 'top-[18px]' : 'top-[60px]'
                } ${active ? 'font-semibold' : ''}`}
              >
                {m.label} {m.value}
              </div>
            </div>
          );
        })}

        {/* Spot pulse */}
        <div className="absolute top-0 bottom-0" style={{ left: `${spotPct}%` }}>
          <div className="absolute -translate-x-1/2 top-0 whitespace-nowrap text-[10px] font-mono tabular-decimal font-semibold text-ink-primary">
            Spot {levels.spot}
          </div>
          <span className="absolute -translate-x-1/2 top-[38px] w-3 h-3 rounded-full bg-ink-primary/30 animate-ping" />
          <span className="absolute -translate-x-1/2 top-[38.5px] w-2.5 h-2.5 rounded-full bg-ink-primary ring-2 ring-canvas" />
        </div>
      </div>
    </div>
  );
}
