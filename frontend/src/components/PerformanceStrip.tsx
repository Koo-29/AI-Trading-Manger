import { useState } from 'react';
import { Activity, ShieldCheck, TrendingUp } from 'lucide-react';
import { SAMPLE_PERFORMANCE_SUMMARY } from '../data/mockData';
import { toPlotNumber } from '../lib/decimal';
import type { EquityCurvePoint, PerformanceSummaryResponse } from '../types/dashboard';

export interface PerformanceStripProps {
  readonly performance: PerformanceSummaryResponse;
}

type PerfSource = 'live' | 'sample';

function WinRateGauge({ winRate }: { readonly winRate: string }): JSX.Element {
  const numeric = Math.min(100, Math.max(0, toPlotNumber(winRate) || 0));
  // Semi-circular arc (radius 28, span 180deg -> length = pi * 28 ≈ 87.96)
  const arcLen = Math.PI * 28;
  const dashOffset = arcLen - (numeric / 100) * arcLen;
  const strokeColor =
    numeric >= 55 ? '#10B981' : numeric >= 40 ? '#F59E0B' : numeric > 0 ? '#EF4444' : '#334155';

  return (
    <svg width="76" height="44" viewBox="0 0 76 44" aria-hidden className="shrink-0">
      <path
        d="M 10 38 A 28 28 0 0 1 66 38"
        fill="none"
        stroke="#1F2633"
        strokeWidth="6"
        strokeLinecap="round"
      />
      <path
        d="M 10 38 A 28 28 0 0 1 66 38"
        fill="none"
        stroke={strokeColor}
        strokeWidth="6"
        strokeLinecap="round"
        strokeDasharray={`${arcLen}`}
        strokeDashoffset={`${dashOffset}`}
        className="transition-all duration-300"
      />
    </svg>
  );
}

function CumulativeRChart({
  points,
  onPreviewSample,
}: {
  readonly points: readonly EquityCurvePoint[];
  readonly onPreviewSample: () => void;
}): JSX.Element {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (points.length === 0) {
    return (
      <div className="h-[118px] rounded-lg bg-canvas border border-hairline flex flex-col items-center justify-center gap-2 px-4 text-center">
        <p className="text-xs font-mono text-ink-muted">
          No graded live setups yet — 04:43 MYT Reviewer grades triggered playbooks automatically.
        </p>
        <button
          type="button"
          onClick={onPreviewSample}
          className="px-2.5 py-1 rounded-md bg-surface border border-hairline hover:border-signal-engine/60 text-[11px] font-mono text-signal-engine transition-colors cursor-pointer"
        >
          Preview Sample Curve
        </button>
      </div>
    );
  }

  const W = 520;
  const H = 112;
  const PAD_X = 14;
  const PAD_Y = 14;

  const cumVals = points.map((p) => {
    const val = toPlotNumber(p.cumulativeR);
    return Number.isFinite(val) ? val : 0;
  });
  const series = [0, ...cumVals];
  const minVal = Math.min(...series, 0);
  const maxVal = Math.max(...series, 1);
  const span = Math.max(maxVal - minVal, 0.5);

  const toX = (idx: number): number => {
    if (series.length <= 1) {
      return PAD_X;
    }
    return PAD_X + (idx / (series.length - 1)) * (W - PAD_X * 2);
  };
  const toY = (val: number): number => H - PAD_Y - ((val - minVal) / span) * (H - PAD_Y * 2);

  const coords = series.map((val, idx) => ({ x: toX(idx), y: toY(val) }));
  const linePath = coords.map((pt, idx) => `${idx === 0 ? 'M' : 'L'}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(' ');
  const zeroY = toY(0);
  const areaPath = `${linePath} L${coords[coords.length - 1]!.x.toFixed(1)},${zeroY.toFixed(1)} L${coords[0]!.x.toFixed(1)},${zeroY.toFixed(1)} Z`;

  const latestCum = cumVals[cumVals.length - 1] ?? 0;
  const isPositive = latestCum >= 0;
  const strokeHex = isPositive ? '#10B981' : '#EF4444';
  const activePt = hoveredIdx !== null ? points[hoveredIdx] ?? null : null;

  return (
    <div className="relative rounded-lg bg-canvas border border-hairline px-3 py-2">
      <div className="flex items-center justify-between text-[10px] font-mono text-ink-muted mb-1">
        <span className="inline-flex items-center gap-1.5 uppercase tracking-wider">
          <TrendingUp className="w-3 h-3 text-signal-engine" />
          Cumulative Net R Curve ({points.length} graded setups)
        </span>
        {activePt ? (
          <span className="text-ink-primary tabular-decimal">
            {activePt.date} · #{activePt.playbookId} ·{' '}
            <strong
              className={
                activePt.tradeR.startsWith('-') ? 'text-rose-400' : 'text-emerald-400'
              }
            >
              {activePt.tradeR.startsWith('-') ? activePt.tradeR : `+${activePt.tradeR}`}R
            </strong>{' '}
            (Cum {activePt.cumulativeR.startsWith('-') ? activePt.cumulativeR : `+${activePt.cumulativeR}`}R)
          </span>
        ) : (
          <span>Hover points to inspect trade R</span>
        )}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-[88px] overflow-visible">
        <defs>
          <linearGradient id="cumRGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={strokeHex} stopOpacity="0.28" />
            <stop offset="100%" stopColor={strokeHex} stopOpacity="0.02" />
          </linearGradient>
        </defs>

        {/* Zero baseline */}
        <line
          x1={PAD_X}
          y1={zeroY}
          x2={W - PAD_X}
          y2={zeroY}
          stroke="#2E384B"
          strokeDasharray="3 3"
          strokeWidth="1"
        />
        <text x={PAD_X} y={zeroY - 4} fill="#64748B" fontSize="9" fontFamily="monospace">
          0.0R
        </text>

        <path d={areaPath} fill="url(#cumRGrad)" />
        <path d={linePath} fill="none" stroke={strokeHex} strokeWidth="2" />

        {points.map((pt, idx) => {
          const c = coords[idx + 1]!;
          const win = pt.outcome === 'WIN';
          const dotColor = win ? '#10B981' : pt.outcome === 'LOSS' ? '#EF4444' : '#F59E0B';
          const active = hoveredIdx === idx;
          return (
            <circle
              key={`${pt.playbookId}-${idx}`}
              cx={c.x}
              cy={c.y}
              r={active ? 5 : 3.5}
              fill={dotColor}
              stroke="#0B0E14"
              strokeWidth="1.5"
              className="cursor-pointer transition-all"
              onMouseEnter={() => setHoveredIdx(idx)}
              onMouseLeave={() => setHoveredIdx(null)}
            />
          );
        })}
      </svg>
    </div>
  );
}

export function PerformanceStrip({ performance }: PerformanceStripProps): JSX.Element {
  const [source, setSource] = useState<PerfSource>('live');
  const active = source === 'live' ? performance : SAMPLE_PERFORMANCE_SUMMARY;
  const netRPositive = !active.netR.startsWith('-');
  const netRSigned = active.netR === '0.00' ? '0.00R' : `${netRPositive ? '+' : ''}${active.netR}R`;

  return (
    <div className="rounded-xl bg-surface border border-hairline p-4 sm:p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-emerald-400" />
          <h2 className="text-sm font-display font-semibold text-ink-primary">
            Manager Signal Performance · Automated 04:43 MYT Grading
          </h2>
          {source === 'sample' && (
            <span className="px-1.5 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-[10px] font-mono text-amber-300">
              SAMPLE DATA
            </span>
          )}
        </div>

        <div
          role="tablist"
          aria-label="Performance data source"
          className="inline-flex items-center gap-0.5 p-0.5 rounded-md bg-canvas border border-hairline text-[11px] font-mono"
        >
          <button
            type="button"
            role="tab"
            aria-selected={source === 'live'}
            onClick={() => setSource('live')}
            className={`px-2.5 py-1 rounded transition-colors cursor-pointer ${
              source === 'live'
                ? 'bg-surface-hover text-ink-primary shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]'
                : 'text-ink-secondary hover:text-ink-primary'
            }`}
          >
            Live DB
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={source === 'sample'}
            onClick={() => setSource('sample')}
            className={`px-2.5 py-1 rounded transition-colors cursor-pointer ${
              source === 'sample'
                ? 'bg-surface-hover text-ink-primary shadow-[inset_0_0_0_1px_rgba(56,189,248,0.35)]'
                : 'text-ink-secondary hover:text-ink-primary'
            }`}
          >
            Sample Preview
          </button>
        </div>
      </div>

      {/* 4 Dark KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
        <div className="rounded-lg bg-canvas border border-hairline px-4 py-3 flex items-center justify-between gap-3">
          <div>
            <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted block">
              Signal Win Rate
            </span>
            <span className="text-2xl font-mono tabular-decimal font-bold text-ink-primary">
              {active.winRate}%
            </span>
            <span className="block text-[11px] font-mono text-ink-secondary mt-0.5">
              {active.wins}W · {active.losses}L · {active.openOrExpired} Open
            </span>
          </div>
          <WinRateGauge winRate={active.winRate} />
        </div>

        <div className="rounded-lg bg-canvas border border-hairline px-4 py-3">
          <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted block">
            Cumulative Net R
          </span>
          <span
            className={`mt-1 block text-2xl font-mono tabular-decimal font-bold ${
              active.netR === '0.00'
                ? 'text-ink-primary'
                : netRPositive
                  ? 'text-emerald-400'
                  : 'text-rose-400'
            }`}
          >
            {netRSigned}
          </span>
          <span className="block text-[11px] font-mono text-ink-secondary mt-0.5">
            {active.totalTriggered} triggered ({active.noTradeCount} no-trade excl.)
          </span>
        </div>

        <div className="rounded-lg bg-canvas border border-hairline px-4 py-3">
          <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted block">
            Avg Realized R:R
          </span>
          <span className="mt-1 block text-2xl font-mono tabular-decimal font-bold text-signal-engine">
            {active.avgWinR}R
          </span>
          <span className="block text-[11px] font-mono text-ink-secondary mt-0.5">
            Across {active.wins} winning setup{active.wins === 1 ? '' : 's'}
          </span>
        </div>

        <div className="rounded-lg bg-canvas border border-hairline px-4 py-3">
          <span className="text-[10px] font-mono uppercase tracking-wider text-ink-muted flex items-center gap-1">
            <ShieldCheck className="w-3 h-3 text-amber-400" />
            Guardrail Saves
          </span>
          <span className="mt-1 block text-2xl font-mono tabular-decimal font-bold text-amber-300">
            {active.guardrailSaves}
          </span>
          <span className="block text-[11px] font-mono text-ink-secondary mt-0.5">
            Red Team / Calendar / Stop saves
          </span>
        </div>
      </div>

      {/* Compact Cumulative R Area Curve */}
      <CumulativeRChart
        points={active.equityCurve}
        onPreviewSample={() => setSource('sample')}
      />
    </div>
  );
}
