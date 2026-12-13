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
