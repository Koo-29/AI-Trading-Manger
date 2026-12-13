import { toPlotNumber } from './decimal';
import type {
  EngineMetricsResponse,
  MatrixTimeframeRow,
  PlaybookTodayResponse,
} from '../types/dashboard';

export type OverallBias = 'BULLISH' | 'BEARISH' | 'NEUTRAL';
export type ShortBias = 'BULL' | 'BEAR' | 'NEUT';
export type TfDirection = 'BULL' | 'BEAR' | 'MIXED';
export type Ema4hRelation = 'Above EMA52' | 'Below EMA52' | 'At EMA52';

export interface MarketBiasSummary {
  readonly overall: OverallBias;
  readonly headerLabel: string;
  readonly ema4hRelation: Ema4hRelation;
  readonly playbookRegimeLabel: string;
  readonly tfTotal: number;
  readonly tfBullCount: number;
  readonly tfBearCount: number;
  readonly tfDirection: TfDirection;
  readonly tfLabel: string;
  readonly newsBias: ShortBias;
  readonly macroBias: ShortBias | null;
}

function parseShortBias(raw: unknown): ShortBias | null {
  if (typeof raw !== 'string') {
    return null;
  }
  const upper = raw.trim().toUpperCase();
  if (upper.startsWith('BULL')) {
    return 'BULL';
  }
  if (upper.startsWith('BEAR')) {
    return 'BEAR';
  }
  if (upper.length > 0) {
    return 'NEUT';
  }
  return null;
}

export function deriveMarketBias(
  metrics: EngineMetricsResponse,
  playbook: PlaybookTodayResponse,
): MarketBiasSummary {
  const payloads = playbook.nodePayloads;
  const rawMatrix = payloads['engine/indicators']?.matrix;
  const matrix = Array.isArray(rawMatrix) ? (rawMatrix as readonly MatrixTimeframeRow[]) : [];

  let tfTotal = 0;
  let tfBullCount = 0;

  if (matrix.length > 0) {
    tfTotal = matrix.length;
    tfBullCount = matrix.filter((row) => row.bullish).length;
  } else {
    tfTotal = metrics.chartSignals.length;
    tfBullCount = metrics.chartSignals.filter((row) => row.bullish).length;
  }

  const tfBearCount = Math.max(0, tfTotal - tfBullCount);
  const tfDirection: TfDirection =
    tfTotal > 0 && tfBullCount === tfTotal
      ? 'BULL'
      : tfTotal > 0 && tfBearCount === tfTotal
        ? 'BEAR'
        : tfBullCount >= Math.ceil(tfTotal * 0.65)
          ? 'BULL'
          : tfBearCount >= Math.ceil(tfTotal * 0.65)
            ? 'BEAR'
            : 'MIXED';

  const tfCountTag =
    tfDirection === 'BULL'
      ? `(${tfBullCount}/${tfTotal})`
      : tfDirection === 'BEAR'
        ? `(${tfBearCount}/${tfTotal})`
        : `(${tfBullCount}B/${tfBearCount}S)`;
  const tfLabel = `${tfTotal}-TF: ${tfDirection} ${tfCountTag}`;

  const row4h = matrix.find((row) => row.timeframe === '4hr');
  const signal4h = metrics.chartSignals.find((row) => row.timeframe === '4H');
  const fourHBullish = row4h ? row4h.bullish : (signal4h?.bullish ?? false);

  let ema4hRelation: Ema4hRelation = 'At EMA52';
  if (row4h?.ema_52_bias === 'SUPPORT') {
    ema4hRelation = 'Above EMA52';
  } else if (row4h?.ema_52_bias === 'RESISTANCE') {
    ema4hRelation = 'Below EMA52';
  } else if (signal4h) {
    const spotNum = toPlotNumber(metrics.spotPrice);
    const emaNum = toPlotNumber(signal4h.ema52Level);
    if (Number.isFinite(spotNum) && Number.isFinite(emaNum)) {
      if (spotNum > emaNum) {
        ema4hRelation = 'Above EMA52';
      } else if (spotNum < emaNum) {
        ema4hRelation = 'Below EMA52';
      }
    }
  }

  const newsBias: ShortBias = parseShortBias(payloads['agents/news']?.bias) ?? 'NEUT';
  const macroBias: ShortBias | null = parseShortBias(payloads['agents/macro']?.bias);

  let overall: OverallBias = 'NEUTRAL';
  if (
    ((!fourHBullish || ema4hRelation === 'Below EMA52') &&
      (tfDirection === 'BEAR' || newsBias === 'BEAR' || macroBias === 'BEAR')) ||
    (tfTotal > 0 && tfBearCount >= Math.ceil(tfTotal * 0.65))
  ) {
    overall = 'BEARISH';
  } else if (
    (fourHBullish &&
      ema4hRelation === 'Above EMA52' &&
      (tfDirection === 'BULL' || newsBias === 'BULL' || macroBias === 'BULL')) ||
    (tfTotal > 0 && tfBullCount >= Math.ceil(tfTotal * 0.65))
  ) {
    overall = 'BULLISH';
  }

  const headerLabel =
    overall === 'BULLISH'
      ? '▲ BULLISH BIAS'
      : overall === 'BEARISH'
        ? '▼ BEARISH BIAS'
        : '◆ NEUTRAL';

  const overallTitle =
    overall === 'BULLISH' ? 'Bullish' : overall === 'BEARISH' ? 'Bearish' : 'Neutral';

  return {
    overall,
    headerLabel,
    ema4hRelation,
    playbookRegimeLabel: `Bias: ${overallTitle} (4H ${ema4hRelation})`,
    tfTotal,
    tfBullCount,
    tfBearCount,
    tfDirection,
    tfLabel,
    newsBias,
    macroBias,
  };
}
