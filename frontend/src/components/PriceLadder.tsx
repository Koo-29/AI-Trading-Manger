import type { DecimalString } from '../types/dashboard';

export interface PriceLadderProps {
  readonly invalidation: DecimalString;
  readonly pullbackLow: DecimalString;
  readonly pullbackHigh: DecimalString;
  readonly spot: DecimalString;
  readonly breakout: DecimalString;
  readonly target: DecimalString;
}

function toPct(val: number, min: number, max: number): number {
  if (max <= min) {
    return 0;
  }
  const clamped = Math.min(Math.max(val, min), max);
  return ((clamped - min) / (max - min)) * 100;
}

export function PriceLadder({
  invalidation,
  pullbackLow,
  pullbackHigh,
  spot,
  breakout,
  target,
}: PriceLadderProps): JSX.Element {
  const minPrice = Number(invalidation);
  const maxPrice = Number(target);
  const pbLowNum = Number(pullbackLow);
  const pbHighNum = Number(pullbackHigh);
  const spotNum = Number(spot);
  const breakoutNum = Number(breakout);

  const pbLeftPct = toPct(pbLowNum, minPrice, maxPrice);
  const pbWidthPct = Math.max(toPct(pbHighNum, minPrice, maxPrice) - pbLeftPct, 2);
  const spotPct = toPct(spotNum, minPrice, maxPrice);
  const breakoutPct = toPct(breakoutNum, minPrice, maxPrice);

  const risk = spotNum - minPrice;
  const reward = maxPrice - spotNum;
  const rrRatio = risk > 0 ? (reward / risk).toFixed(2) : '0.00';

  return (
    <div className="rounded-lg bg-surface border border-hairline px-4 py-3.5 space-y-3">
      <div className="flex items-center justify-between text-[11px] font-mono">
        <span className="uppercase tracking-wider text-ink-secondary">
          Intraday Price Ladder
        </span>
        <span className="text-ink-secondary">
          Spot R:R{' '}
          <strong className="text-emerald-400 font-semibold tabular-decimal">
            1 : {rrRatio}
          </strong>
        </span>
      </div>

      {/* Proportional Horizontal Scale */}
      <div className="relative pt-5 pb-6">
        {/* Base Rail */}
        <div className="h-1.5 w-full rounded-full bg-canvas border border-hairline relative">
          {/* Pullback Zone Band */}
          <div
            className="absolute top-0 bottom-0 rounded-full bg-signal-engine/35"
            style={{ left: `${pbLeftPct}%`, width: `${pbWidthPct}%` }}
            title={`Pullback Zone ${pullbackLow} – ${pullbackHigh}`}
          />

          {/* Invalidation Marker (0%) */}
          <div className="absolute left-0 top-1/2 -translate-y-1/2 w-2 h-2 rounded-full bg-rose-400" />

          {/* Breakout Marker */}
          <div
            className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 w-2 h-2 rounded-full bg-emerald-400"
            style={{ left: `${breakoutPct}%` }}
            title={`Breakout ${breakout}`}
          />

          {/* Target Marker (100%) */}
          <div className="absolute right-0 top-1/2 -translate-y-1/2 w-2 h-2 rounded-full bg-emerald-400" />

          {/* Current Spot Pulsing Dot */}
          <div
            className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 flex items-center justify-center"
            style={{ left: `${spotPct}%` }}
          >
            <span className="absolute w-4 h-4 rounded-full bg-ink-primary/30 animate-ping" />
            <span className="relative w-2.5 h-2.5 rounded-full bg-ink-primary ring-2 ring-canvas" />
          </div>
        </div>

        {/* Top Floating Label: Current Spot */}
        <div
          className="absolute top-0 -translate-x-1/2 text-[10px] font-mono tabular-decimal font-semibold text-ink-primary whitespace-nowrap"
          style={{ left: `${spotPct}%` }}
        >
          Spot {spot}
        </div>

        {/* Bottom Labels */}
        <div className="flex items-center justify-between text-[10px] font-mono tabular-decimal mt-2.5 gap-2">
          <span className="text-rose-400" title="Stop Loss (Hard Invalidation)">
            SL {invalidation}
          </span>
          <span className="text-ink-muted hidden sm:inline">
            Pullback {pullbackLow}–{pullbackHigh}
          </span>
          <span className="text-emerald-400">Brk {breakout}</span>
          <span className="text-emerald-400">Tgt {target}</span>
        </div>
      </div>
    </div>
  );
}
