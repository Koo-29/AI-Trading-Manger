import { useState } from 'react';
import { toPlotNumber } from '../lib/decimal';
import type { PriceLadderLevels } from '../types/dashboard';

export interface PriceLadderProps {
  readonly levels: PriceLadderLevels;
}

type TierKey = 'top-outer' | 'top-inner' | 'bottom-inner' | 'bottom-outer';

interface RawItem {
  readonly key: string;
  readonly text: string;
  readonly tooltip: string;
  readonly posPct: number;
  readonly tickClass: string;
  readonly lineClass: string;
  readonly textClass: string;
  readonly isSpot?: boolean;
  readonly isRange?: boolean;
}

interface PlacedItem extends RawItem {
  readonly tier: TierKey;
  readonly align: 'left' | 'center' | 'right';
}

const TIER_TEXT_TOP: Record<TierKey, string> = {
  'top-outer': 'top-[0px]',
  'top-inner': 'top-[22px]',
  'bottom-inner': 'top-[76px]',
  'bottom-outer': 'top-[98px]',
};

const TIER_LEADER_POS: Record<TierKey, string> = {
  'top-outer': 'top-[15px] h-[43px]',
  'top-inner': 'top-[37px] h-[21px]',
  'bottom-inner': 'top-[62px] h-[14px]',
  'bottom-outer': 'top-[62px] h-[36px]',
};

function pct(val: number, min: number, max: number): number {
  if (!Number.isFinite(val) || max <= min) {
    return 0;
  }
  return ((Math.min(Math.max(val, min), max) - min) / (max - min)) * 100;
}

function isTopTier(tier: TierKey): boolean {
  return tier === 'top-inner' || tier === 'top-outer';
}

function estimateInterval(posPct: number, text: string): {
  readonly left: number;
  readonly right: number;
  readonly align: 'left' | 'center' | 'right';
} {
  // Approximate label width as % of ladder rail (~1.25% per monospace char, minimum 14%).
  const widthPct = Math.max(14, text.length * 1.25);
  if (posPct <= 10) {
    return { left: Math.max(0, posPct - 2), right: posPct + widthPct, align: 'left' };
  }
  if (posPct >= 90) {
    return { left: posPct - widthPct, right: Math.min(100, posPct + 2), align: 'right' };
  }
  return {
    left: posPct - widthPct / 2,
    right: posPct + widthPct / 2,
    align: 'center',
  };
}

/**
 * Assign staggered top/bottom tiers so markers within 8% horizontally always alternate
 * sides and labels on the same vertical row never collide.
 */
function layoutStaggeredMarkers(items: readonly RawItem[]): PlacedItem[] {
  const sorted = [...items].sort((a, b) => a.posPct - b.posPct);
  const tierRightEdge: Record<TierKey, number> = {
    'top-outer': -Infinity,
    'top-inner': -Infinity,
    'bottom-inner': -Infinity,
    'bottom-outer': -Infinity,
  };

  const placed: PlacedItem[] = [];
  let prevPos = -Infinity;
  let prevTop = true;

  for (const item of sorted) {
    const { left, right, align } = estimateInterval(item.posPct, item.text);
    const closeNeighbor = Math.abs(item.posPct - prevPos) <= 8;
    const preferTop = closeNeighbor ? !prevTop : item.isSpot ? true : !prevTop;

    const candidateOrder: readonly TierKey[] = preferTop
      ? ['top-inner', 'top-outer', 'bottom-inner', 'bottom-outer']
      : ['bottom-inner', 'bottom-outer', 'top-inner', 'top-outer'];

    let chosen: TierKey | null = null;
    for (const tier of candidateOrder) {
      if (left >= tierRightEdge[tier] + 2) {
        chosen = tier;
        break;
      }
    }

    if (chosen === null) {
      // Fallback if all 4 tiers overlap: pick the tier with the earliest ending right edge,
      // prioritizing the opposite vertical side when within 8%.
      const sideFiltered = closeNeighbor
        ? candidateOrder.slice(0, 2)
        : candidateOrder;
      chosen = sideFiltered.reduce((best, cur) =>
        tierRightEdge[cur] < tierRightEdge[best] ? cur : best,
      );
    }

    tierRightEdge[chosen] = Math.max(tierRightEdge[chosen], right);
    prevPos = item.posPct;
    prevTop = isTopTier(chosen);
    placed.push({ ...item, tier: chosen, align });
  }

  return placed;
}

/**
 * Proportional horizontal ladder. Decimal strings are rendered verbatim; numbers are
 * derived strictly to position markers on the scale (never displayed or used for money math).
 */
export function PriceLadder({ levels }: PriceLadderProps): JSX.Element {
  const [hovered, setHovered] = useState<string | null>(null);
  const sl = toPlotNumber(levels.stopLoss);
  const tp2 = toPlotNumber(levels.tp2);
  const spot = toPlotNumber(levels.spot);
  const pbLow = toPlotNumber(levels.pullbackLow);
  const pbHigh = toPlotNumber(levels.pullbackHigh);
  const bo = toPlotNumber(levels.breakout);
  const tp1 = toPlotNumber(levels.tp1);

  const allNums = [sl, pbLow, pbHigh, spot, bo, tp1, tp2].filter((n) => Number.isFinite(n));
  const min = allNums.length > 0 ? Math.min(...allNums) : 0;
  const max = allNums.length > 0 ? Math.max(...allNums) : 1;
  const pad = Math.max((max - min) * 0.04, 0.5);
  const lo = min - pad;
  const hi = max + pad;

  const slPct = pct(sl, lo, hi);
  const spotPct = pct(spot, lo, hi);
  const tp2Pct = pct(tp2, lo, hi);
  const pbLeft = pct(pbLow, lo, hi);
  const pbRight = pct(pbHigh, lo, hi);
  const pbWidth = Math.max(pbRight - pbLeft, 1.5);
  const pbMid = pbLeft + pbWidth / 2;

  const rawItems: readonly RawItem[] = [
    {
      key: 'sl',
      text: `SL ${levels.stopLoss}`,
      tooltip: `Stop Loss (Hard Invalidation): ${levels.stopLoss}`,
      posPct: slPct,
      tickClass: 'bg-rose-400',
      lineClass: 'bg-rose-400/45',
      textClass: 'text-rose-400',
    },
    {
      key: 'pb',
      text: `PB ${levels.pullbackLow}–${levels.pullbackHigh}`,
      tooltip: `Pullback Zone: ${levels.pullbackLow} – ${levels.pullbackHigh}`,
      posPct: pbMid,
      tickClass: 'bg-signal-engine',
      lineClass: 'bg-signal-engine/45',
      textClass: 'text-signal-engine',
      isRange: true,
    },
    {
      key: 'spot',
      text: `Spot ${levels.spot}`,
      tooltip: `Current Spot Price: ${levels.spot}`,
      posPct: spotPct,
      tickClass: 'bg-ink-primary',
      lineClass: 'bg-ink-primary/50',
      textClass: 'text-ink-primary font-semibold',
      isSpot: true,
    },
    {
      key: 'bo',
      text: `BO ${levels.breakout}`,
      tooltip: `Breakout Trigger: ${levels.breakout}`,
      posPct: pct(bo, lo, hi),
      tickClass: 'bg-emerald-400',
      lineClass: 'bg-emerald-400/45',
      textClass: 'text-emerald-400',
    },
    {
      key: 'tp1',
      text: `TP1 ${levels.tp1}`,
      tooltip: `Take Profit 1: ${levels.tp1}`,
      posPct: pct(tp1, lo, hi),
      tickClass: 'bg-emerald-300',
      lineClass: 'bg-emerald-300/45',
      textClass: 'text-emerald-300',
    },
    {
      key: 'tp2',
      text: `TP2 ${levels.tp2}`,
      tooltip: `Take Profit 2: ${levels.tp2}`,
      posPct: tp2Pct,
      tickClass: 'bg-emerald-300',
      lineClass: 'bg-emerald-300/45',
      textClass: 'text-emerald-300',
    },
  ];

  const placedItems = layoutStaggeredMarkers(rawItems);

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

      <div className="relative mt-3 mx-2 h-[116px]">
        {/* Base Rail at vertical center (top-[56px], h-2 -> center y=60px) */}
        <div className="absolute left-0 right-0 top-[56px] h-2 rounded-full bg-canvas border border-hairline">
          <div
            className="absolute top-0 bottom-0 bg-rose-500/20 rounded-l-full"
            style={{ left: `${slPct}%`, width: `${Math.max(spotPct - slPct, 0)}%` }}
          />
          <div
            className="absolute top-0 bottom-0 bg-emerald-500/20 rounded-r-full"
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

        {/* Staggered Markers + Vertical Leader Lines */}
        {placedItems.map((item) => {
          const active = hovered === item.key;
          const alignCls =
            item.align === 'left'
              ? 'translate-x-0'
              : item.align === 'right'
                ? '-translate-x-full'
                : '-translate-x-1/2';

          return (
            <div
              key={item.key}
              className="absolute top-0 bottom-0 cursor-help"
              style={{ left: `${item.posPct}%` }}
              title={item.tooltip}
              onMouseEnter={() => setHovered(item.key)}
              onMouseLeave={() => setHovered(null)}
            >
              {/* Thin vertical leader line connecting rail to staggered tier */}
              <div
                className={`absolute -translate-x-1/2 w-px ${TIER_LEADER_POS[item.tier]} ${
                  active ? item.tickClass : item.lineClass
                }`}
              />

              {/* Rail tick or live Spot pulse */}
              {item.isSpot ? (
                <>
                  <span className="absolute -translate-x-1/2 top-[54px] w-3 h-3 rounded-full bg-ink-primary/30 animate-ping" />
                  <span className="absolute -translate-x-1/2 top-[54.5px] w-2.5 h-2.5 rounded-full bg-ink-primary ring-2 ring-canvas" />
                </>
              ) : !item.isRange ? (
                <div
                  className={`absolute -translate-x-1/2 top-[52px] w-[2px] h-[16px] rounded ${
                    item.tickClass
                  } ${active ? 'opacity-100' : 'opacity-85'}`}
                />
              ) : null}

              {/* Staggered non-colliding label chip */}
              <div
                className={`absolute ${alignCls} ${TIER_TEXT_TOP[item.tier]} whitespace-nowrap px-1 rounded bg-surface/90 text-[10px] font-mono tabular-decimal ${
                  item.textClass
                } ${active ? 'font-bold ring-1 ring-hairline z-10' : ''}`}
              >
                {item.text}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
