/**
 * Exact string representation of backend `decimal.Decimal` (`Numeric(18, 8)`).
 * Never parse to JS `number` for display — render verbatim in monospace.
 */
export type DecimalString = string;

export type PlaybookStatus =
  | 'DRAFT'
  | 'RED_TEAM_REVIEW'
  | 'REJECTED'
  | 'RISK_APPROVED'
  | 'WATCHING'
  | 'TRIGGERED'
  | 'REVIEWED';

export type NodeKind = 'deterministic' | 'generative-amber' | 'generative-coral';

export type NodeId =
  | 'engine/correlations'
  | 'agents/news'
  | 'agents/macro'
  | 'engine/indicators'
  | 'agents/sentiment'
  | 'agents/strategist'
  | 'agents/red_team'
  | 'engine/risk'
  | 'engine/trigger'
  | 'agents/reviewer';

export interface CrossAssetQuote {
  readonly symbol: string;
  readonly changePct: DecimalString;
  readonly direction: 'up' | 'down' | 'flat';
}

export interface TimeframeSignal {
  readonly timeframe: '1H' | '4H' | 'Daily';
  readonly macdStatus: string;
  readonly ema52Level: DecimalString;
  readonly bullish: boolean;
}

export type ResonanceTierKey =
  | 'MACRO_BIAS'
  | 'INTRADAY_SWING'
  | 'TRANSITION'
  | 'EXECUTION_TRIGGER';

export interface MatrixTimeframeRow {
  readonly timeframe: string;
  readonly tier: ResonanceTierKey;
  readonly bar_count: number;
  readonly latest_close: DecimalString;
  readonly ema_52: DecimalString;
  readonly ema_52_bias: 'SUPPORT' | 'RESISTANCE' | 'AT_LEVEL';
  readonly ema_52_deviation_pct: DecimalString;
  readonly atr_14: DecimalString;
  readonly macd_line: DecimalString;
  readonly signal_line: DecimalString;
  readonly histogram: DecimalString;
  readonly cross_state: string;
  readonly divergence: 'BULLISH_DIVERGENCE' | 'BEARISH_DIVERGENCE' | 'NONE';
  readonly macd_summary: string;
  readonly bullish: boolean;
}

export interface ResonanceTierSummary {
  readonly tier: ResonanceTierKey;
  readonly label: string;
  readonly timeframes: readonly string[];
  readonly total_count: number;
  readonly bullish_count: number;
  readonly bearish_count: number;
  readonly alignment_label: string;
  readonly active_divergences: readonly string[];
}

export interface ScenarioCardData {
  readonly code: 'A' | 'B' | 'C' | 'HEDGE';
  readonly title: string;
  readonly badge: string;
  readonly variant: 'emerald' | 'cyan' | 'coral' | 'amber';
  readonly condition: string;
  readonly targetPrice?: DecimalString;
  readonly watchZone?: string;
  readonly confirmationNote?: string;
  readonly invalidationLevel?: DecimalString;
  readonly maxPositionSize?: string;
  readonly actionText?: string;
  readonly addedBy?: string;
}

export interface EngineMetricsResponse {
  readonly symbol: string;
  readonly spotPrice: DecimalString;
  readonly tradingDate: string;
  readonly riskBudgetPct: DecimalString;
  readonly riskBudgetUsd: DecimalString;
  readonly atr14: DecimalString;
  readonly hardInvalidationLevel: DecimalString;
  readonly maxPositionSizeOz: DecimalString;
  readonly maxPositionSizeLots: DecimalString;
  readonly telegramConnected: boolean;
  readonly lastPollTime: string;
  readonly crossAssets: readonly CrossAssetQuote[];
  readonly anomalyAlert: {
    readonly detected: boolean;
    readonly label: string;
    readonly corrXauDxy: DecimalString;
  };
  readonly chartSignals: readonly TimeframeSignal[];
}

export interface EconomicEvent {
  readonly event_id: string;
  readonly title: string;
  readonly country: string;
  readonly impact: 'High' | 'Medium';
  readonly scheduled_at_utc: string;
  readonly scheduled_at_myt: string;
  readonly forecast: string;
  readonly previous: string;
}

/** Deterministic Decimal ladder levels from `engine/` (exact 4dp strings). */
export interface PriceLadderLevels {
  readonly stopLoss: DecimalString;
  readonly pullbackLow: DecimalString;
  readonly pullbackHigh: DecimalString;
  readonly spot: DecimalString;
  readonly breakout: DecimalString;
  readonly tp1: DecimalString;
  readonly tp2: DecimalString;
}

export interface PlaybookTodayResponse {
  readonly playbookId: number;
  readonly tradingDate: string;
  readonly symbol: string;
  readonly status: PlaybookStatus;
  readonly stageTimestampLabel: string;
  readonly revisionRound: number;
  readonly redTeamVerdict: 'APPROVED' | 'REJECTED';
  readonly newsCatalysts: readonly string[];
  readonly macroMetrics: {
    readonly ust30yYield: DecimalString;
    readonly rateCutProbPct: DecimalString;
    readonly regimeTag: string;
  };
  readonly sentimentMetrics: {
    readonly cotNetLong: string;
    readonly etfFlowsUsd: string;
    readonly priceInScore: number;
    readonly priceInLabel: string;
  };
  readonly strategistSummary: string;
  readonly redTeamLoopLabel: string;
  readonly reviewerSummary: {
    readonly thesisAccuracyScore: string;
    readonly newLessonChip: string;
  };
  readonly maxPositionSizeOz: DecimalString;
  readonly maxPositionSizeLots: DecimalString;
  readonly highImpactEvents?: readonly EconomicEvent[];
  readonly priceLadder?: PriceLadderLevels;
  readonly scenarios: readonly ScenarioCardData[];
  readonly nodePayloads: Readonly<Record<NodeId, Record<string, unknown>>>;
}

export interface NotifyResult {
  readonly status: 'idle' | 'sending' | 'success' | 'mocked' | 'error';
  readonly message: string;
}

export interface SchedulerStatusResponse {
  readonly enabled: boolean;
  readonly running: boolean;
  readonly timezone: string;
  readonly poll_interval_seconds: number;
  readonly watcher_active: boolean;
  readonly next_review_run_utc: string;
  readonly next_premarket_run_utc: string;
  readonly next_briefing_run_utc: string;
  readonly next_run_label: string;
  readonly last_review_at_utc: string | null;
  readonly last_premarket_at_utc: string | null;
  readonly last_briefing_at_utc: string | null;
  readonly last_trigger_poll_at_utc: string | null;
  readonly last_poll_display: string;
  readonly last_error: string | null;
}

export interface PremarketRunState {
  readonly status: 'idle' | 'running' | 'success' | 'error';
  readonly message: string;
}

export type WorkspaceMode = 'command' | 'analytics';

export interface LessonRule {
  readonly id: number;
  readonly symbol: string;
  readonly category: string;
  readonly rule_text: string;
  readonly confidence_weight: number;
  readonly is_active: boolean;
  readonly created_at: string;
}

export interface TriggerEventRecord {
  readonly id: number;
  readonly playbook_id: number;
  readonly scenario_code: string;
  readonly direction: string;
  readonly trigger_price: DecimalString;
  readonly invalidation_level: DecimalString;
  readonly max_position_size: DecimalString;
  readonly max_position_size_lots: DecimalString;
  readonly rule_matched: string;
  readonly notified_at: string | null;
  readonly triggered_at: string;
}

export interface RedTeamReviewRecord {
  readonly id: number;
  readonly playbook_id: number;
  readonly revision_round: number;
  readonly verdict: string;
  readonly bear_case_summary: string;
  readonly flaws_found: readonly string[];
  readonly required_hedges: readonly string[];
  readonly referenced_lesson_ids: readonly number[];
  readonly created_at: string;
}

export interface ReviewHistory {
  readonly lessons: readonly LessonRule[];
  readonly triggers: readonly TriggerEventRecord[];
  readonly reviews: readonly RedTeamReviewRecord[];
}

export interface EquityCurvePoint {
  readonly date: string;
  readonly playbookId: number;
  readonly outcome: string;
  readonly tradeR: DecimalString;
  readonly cumulativeR: DecimalString;
}

export interface PerformanceSummaryResponse {
  readonly symbol: string;
  readonly winRate: DecimalString;
  readonly totalTriggered: number;
  readonly wins: number;
  readonly losses: number;
  readonly openOrExpired: number;
  readonly noTradeCount: number;
  readonly netR: DecimalString;
  readonly avgWinR: DecimalString;
  readonly guardrailSaves: number;
  readonly equityCurve: readonly EquityCurvePoint[];
}
