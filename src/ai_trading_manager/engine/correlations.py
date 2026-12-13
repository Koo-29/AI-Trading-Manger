"""Deterministic Cross-Asset Market Pulse & Correlation Engine (Zero LLM, Decimal-only).

This module has ZERO LLM calls, ZERO HTTP calls, and ZERO database/ORM imports.
All correlation and regime anomaly calculations strictly use `decimal.Decimal`.
"""

from collections.abc import Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from ai_trading_manager.schemas.market import CorrelationPulseOutput, MarketFeedBundle

CORR_QUANT = Decimal("0.0001")
PRICE_QUANT = Decimal("0.0001")
ZERO = Decimal("0")
ONE = Decimal("1")
NEG_ONE = Decimal("-1")
CO_RALLY_CORR_THRESHOLD = Decimal("0.35")
EQUITY_DIV_THRESHOLD = Decimal("-0.50")


def compute_returns(closes: Sequence[Decimal]) -> list[Decimal]:
    """Compute simple period-over-period returns from closing prices in Decimal."""
    returns: list[Decimal] = []
    for idx in range(1, len(closes)):
        prev = closes[idx - 1]
        if prev <= ZERO:
            returns.append(ZERO)
        else:
            returns.append((closes[idx] - prev) / prev)
    return returns


def pearson_correlation_decimal(xs: Sequence[Decimal], ys: Sequence[Decimal]) -> Decimal:
    """Compute Pearson correlation coefficient using pure Decimal arithmetic.

    Aligns the trailing `n = min(len(xs), len(ys))` observations and guards against
    short series (`n < 2`) or zero-variance inputs.
    """
    n = min(len(xs), len(ys))
    if n < 2:
        return ZERO.quantize(CORR_QUANT)

    xs_tail = xs[-n:]
    ys_tail = ys[-n:]
    n_dec = Decimal(n)

    mean_x = sum(xs_tail, ZERO) / n_dec
    mean_y = sum(ys_tail, ZERO) / n_dec

    cov = sum(
        ((x - mean_x) * (y - mean_y) for x, y in zip(xs_tail, ys_tail, strict=True)),
        ZERO,
    )
    var_x = sum(((x - mean_x) ** 2 for x in xs_tail), ZERO)
    var_y = sum(((y - mean_y) ** 2 for y in ys_tail), ZERO)

    if var_x <= ZERO or var_y <= ZERO:
        return ZERO.quantize(CORR_QUANT)

    denom = (var_x * var_y).sqrt()
    if denom <= ZERO:
        return ZERO.quantize(CORR_QUANT)

    corr = cov / denom
    if corr > ONE:
        corr = ONE
    elif corr < NEG_ONE:
        corr = NEG_ONE
    return corr.quantize(CORR_QUANT, rounding=ROUND_HALF_UP)


def _format_signed_2(value: Decimal) -> str:
    """Format Decimal correlation to 2 decimal places with explicit sign."""
    rounded = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "+" if rounded >= ZERO else ""
    return f"{sign}{rounded:.2f}"


def analyze_market_pulse(
    trading_date: date,
    bundle: MarketFeedBundle,
    window: int = 20,
) -> CorrelationPulseOutput:
    """Scan cross-asset prices, compute rolling correlations, and flag regime anomalies."""
    asset_prices: dict[str, Decimal] = {}
    asset_changes_pct: dict[str, Decimal] = {}
    returns_by_symbol: dict[str, list[Decimal]] = {}

    for symbol, series in bundle.daily_assets.items():
        asset_prices[symbol] = series.latest_price.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP)
        asset_changes_pct[symbol] = series.change_pct.quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        tail_bars = series.bars[-(window + 1) :]
        returns_by_symbol[symbol] = compute_returns([bar.close for bar in tail_bars])

    xau_rets = returns_by_symbol.get("XAUUSD", [])
    dxy_rets = returns_by_symbol.get("DXY", [])
    btc_rets = returns_by_symbol.get("BTCUSD", [])
    spx_rets = returns_by_symbol.get("SPX", [])

    corr_xau_dxy = pearson_correlation_decimal(xau_rets, dxy_rets)
    corr_xau_btc = pearson_correlation_decimal(xau_rets, btc_rets)
    corr_xau_equities = pearson_correlation_decimal(xau_rets, spx_rets)

    xau_chg = asset_changes_pct.get("XAUUSD", ZERO)
    dxy_chg = asset_changes_pct.get("DXY", ZERO)

    anomaly_tags: list[str] = []
    if (corr_xau_dxy > ZERO and xau_chg > ZERO and dxy_chg > ZERO) or (
        corr_xau_dxy > CO_RALLY_CORR_THRESHOLD
    ):
        anomaly_tags.append("GOLD_DXY_CO_RALLY")
    elif corr_xau_dxy > ZERO and xau_chg < ZERO and dxy_chg < ZERO:
        anomaly_tags.append("GOLD_DXY_CO_SELLOFF")

    if corr_xau_equities < EQUITY_DIV_THRESHOLD:
        anomaly_tags.append("GOLD_EQUITIES_DIVERGENCE")

    anomaly_detected = len(anomaly_tags) > 0
    if "GOLD_DXY_CO_RALLY" in anomaly_tags or "GOLD_DXY_CO_SELLOFF" in anomaly_tags:
        correlation_haircut = Decimal("0.8500")
    else:
        correlation_haircut = Decimal("1.0000")

    dxy_corr_str = _format_signed_2(corr_xau_dxy)
    if "GOLD_DXY_CO_RALLY" in anomaly_tags:
        anomaly_label = f"Anomaly: Gold & DXY Co-Rally (corr {dxy_corr_str})"
    elif "GOLD_DXY_CO_SELLOFF" in anomaly_tags:
        anomaly_label = f"Anomaly: Gold & DXY Co-Selloff (corr {dxy_corr_str})"
    elif "GOLD_EQUITIES_DIVERGENCE" in anomaly_tags:
        eq_corr_str = _format_signed_2(corr_xau_equities)
        anomaly_label = f"Anomaly: Gold/Equities Divergence (corr {eq_corr_str})"
    else:
        anomaly_label = f"Normal Regime (XAU×DXY corr {dxy_corr_str})"

    return CorrelationPulseOutput(
        trading_date=trading_date,
        symbol="XAUUSD",
        source_status=bundle.source_status,
        asset_prices=asset_prices,
        asset_changes_pct=asset_changes_pct,
        corr_xau_dxy=corr_xau_dxy,
        corr_xau_btc=corr_xau_btc,
        corr_xau_equities=corr_xau_equities,
        anomaly_detected=anomaly_detected,
        anomaly_tags=anomaly_tags,
        anomaly_label=anomaly_label,
        correlation_haircut=correlation_haircut,
    )
