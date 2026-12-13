import type { DecimalString } from '../types/dashboard';

/**
 * Convert a Decimal string to a JS number strictly for *visual positioning*
 * (ladder scale, heatmap intensity). Never use the result for display or money math.
 */
export function toPlotNumber(value: DecimalString | undefined): number {
  if (value === undefined) {
    return Number.NaN;
  }
  return Number(value.replace(/[,%+\s]/g, ''));
}

/**
 * Strip duplicate adjacent timeframe prefixes (e.g. "4H 4H Momentum Neutral" -> "4H Momentum Neutral")
 * so even previously persisted playbook rows render cleanly.
 */
export function cleanTimeframeText(text: string): string {
  return text.replace(/\b(1H|4H|1D|Daily)\s+\1\b/gi, '$1');
}

/**
 * Halve a 2dp lot string with ROUND_DOWN using integer hundredths (no float math),
 * mirroring the backend 50% hedge target cap. "0.41" -> "0.20".
 */
export function halveLots(lots: DecimalString): DecimalString {
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(lots.trim());
  if (match === null) {
    return lots;
  }
  const whole = match[1] ?? '0';
  const frac = (match[2] ?? '').padEnd(2, '0');
  const hundredths = Number.parseInt(whole, 10) * 100 + Number.parseInt(frac, 10);
  const halved = Math.floor(hundredths / 2);
  return `${Math.floor(halved / 100)}.${String(halved % 100).padStart(2, '0')}`;
}

/** Extract `HH:MM` from an ISO timestamp that already carries the MYT (+08:00) offset. */
export function isoClock(iso: string): string {
  const match = /T(\d{2}:\d{2})/.exec(iso);
  return match?.[1] ?? iso;
}

/** Extract `YYYY-MM-DD HH:MM` from an ISO timestamp (verbatim, no TZ conversion). */
export function isoDateClock(iso: string | null): string {
  if (iso === null) {
    return '—';
  }
  const match = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/.exec(iso);
  return match ? `${match[1]} ${match[2]}` : iso;
}

const SCALE_4 = 10000n;

/**
 * Parse a decimal string into a scaled 4dp BigInt (`1.0000` -> `10000n`).
 * Strips commas, `$`, `%`, and whitespace cleanly without float arithmetic.
 */
export function parseScaled4(raw: string): bigint | null {
  const cleaned = raw.replace(/[$,%\s]/g, '').trim();
  if (cleaned.length === 0) {
    return null;
  }
  const match = /^(-)?(\d+)(?:\.(\d+))?$/.exec(cleaned);
  if (match === null) {
    return null;
  }
  const neg = match[1] === '-';
  const whole = BigInt(match[2] ?? '0');
  const fracRaw = match[3] ?? '';
  const fracPadded = fracRaw.slice(0, 4).padEnd(4, '0');
  const combined = whole * SCALE_4 + BigInt(fracPadded);
  return neg ? -combined : combined;
}

/** Format a 4dp scaled BigInt as a 2dp decimal string (truncated toward zero). */
export function formatScaled2(val4: bigint): string {
  const neg = val4 < 0n;
  const abs = neg ? -val4 : val4;
  const scaled2 = abs / 100n;
  const whole = scaled2 / 100n;
  const frac = String(scaled2 % 100n).padStart(2, '0');
  return `${neg ? '-' : ''}${whole}.${frac}`;
}

/**
 * Derive default account balance from backend `riskBudgetUsd` and `riskBudgetPct`
 * (`balance = riskUsd * 100 / riskPct`), falling back to `"10000.00"` if invalid.
 */
export function deriveDefaultBalance(riskUsd: DecimalString, riskPct: DecimalString): string {
  const usd4 = parseScaled4(riskUsd);
  const pct4 = parseScaled4(riskPct);
  if (usd4 === null || pct4 === null || usd4 <= 0n || pct4 <= 0n) {
    return '10000.00';
  }
  // balance4 = usd4 * 100 * 10000 / pct4
  const balance4 = (usd4 * 100n * SCALE_4) / pct4;
  return formatScaled2(balance4);
}

export interface Mt5SizingInput {
  readonly balanceUsd: string;
  readonly riskPct: string;
  readonly haircut50: boolean;
  readonly entry: DecimalString;
  readonly stopLoss: DecimalString;
  readonly tp1: DecimalString;
  readonly tp2: DecimalString;
}

export interface Mt5SizingResult {
  readonly effectiveRiskUsd: string;
  readonly lots: string;
  readonly oz: string;
  readonly belowMinLot: boolean;
  readonly tp1ProfitUsd: string;
  readonly tp2ProfitUsd: string;
}

/**
 * Deterministic MT5 Lot & P&L calculator (`1.00 Lot = 100 oz`, `ROUND_DOWN` to `0.01`).
 * Uses purely BigInt integer math so there is zero floating-point drift.
 */
export function calculateMt5Sizing(params: Mt5SizingInput): Mt5SizingResult {
  const balance4 = parseScaled4(params.balanceUsd) ?? 0n;
  const pct4 = parseScaled4(params.riskPct) ?? 0n;
  const entry4 = parseScaled4(params.entry) ?? 0n;
  const sl4 = parseScaled4(params.stopLoss) ?? 0n;
  const tp14 = parseScaled4(params.tp1) ?? 0n;
  const tp24 = parseScaled4(params.tp2) ?? 0n;

  if (balance4 <= 0n || pct4 <= 0n) {
    return {
      effectiveRiskUsd: '0.00',
      lots: '0.00',
      oz: '0.00',
      belowMinLot: false,
      tp1ProfitUsd: '0.00',
      tp2ProfitUsd: '0.00',
    };
  }

  // effectiveRisk4 = (balance4 * pct4) / (100 * 10000) [* 1/2 if haircut50]
  let effectiveRisk4 = (balance4 * pct4) / (100n * SCALE_4);
  if (params.haircut50) {
    effectiveRisk4 = effectiveRisk4 / 2n;
  }

  const stopDist4 = entry4 - sl4;
  if (stopDist4 <= 0n) {
    return {
      effectiveRiskUsd: formatScaled2(effectiveRisk4),
      lots: '0.00',
      oz: '0.00',
      belowMinLot: false,
      tp1ProfitUsd: '0.00',
      tp2ProfitUsd: '0.00',
    };
  }

  // 1.00 Lot = 100 oz; 0.01 Lot = 1 oz.
  // oz4 = (effectiveRisk4 * 10000) / stopDist4
  // lotsHundredths = floor(oz4 / 10000) since 0.01 lot = 1.0000 oz (= 10000n in oz4)!
  const oz4 = (effectiveRisk4 * SCALE_4) / stopDist4;
  const lotsHundredths = oz4 / SCALE_4;
  const belowMinLot = effectiveRisk4 > 0n && lotsHundredths < 1n;

  // Executable oz matches exact rounded-down Lots * 100 oz
  const execOzWhole = lotsHundredths;
  const execLotsWhole = lotsHundredths / 100n;
  const execLotsFrac = String(lotsHundredths % 100n).padStart(2, '0');
  const lotsStr = `${execLotsWhole}.${execLotsFrac}`;
  const ozStr = `${execOzWhole}.00`;

  const tp1Delta4 = tp14 > entry4 ? tp14 - entry4 : 0n;
  const tp2Delta4 = tp24 > entry4 ? tp24 - entry4 : 0n;
  const tp1Profit4 = execOzWhole * tp1Delta4;
  const tp2Profit4 = execOzWhole * tp2Delta4;

  return {
    effectiveRiskUsd: formatScaled2(effectiveRisk4),
    lots: lotsStr,
    oz: ozStr,
    belowMinLot,
    tp1ProfitUsd: formatScaled2(tp1Profit4),
    tp2ProfitUsd: formatScaled2(tp2Profit4),
  };
}
