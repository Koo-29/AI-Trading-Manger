"""Deterministic Decimal unit tests for engine/correlations.py."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from ai_trading_manager.engine.correlations import (
    analyze_market_pulse,
    compute_returns,
    pearson_correlation_decimal,
)
from ai_trading_manager.schemas.market import AssetSeries, MarketFeedBundle, OHLCVBar


def _make_series(
    logical_symbol: str,
    ticker: str,
    closes: list[Decimal],
) -> AssetSeries:
    start = datetime(2026, 11, 1, tzinfo=UTC)
    bars: list[OHLCVBar] = []
    for idx, close_px in enumerate(closes):
        bars.append(
            OHLCVBar(
                timestamp=start + timedelta(days=idx),
                open=close_px,
                high=close_px + Decimal("2.00"),
                low=close_px - Decimal("2.00"),
                close=close_px,
                volume=Decimal("1000"),
            )
        )
    latest = bars[-1].close
    prev = bars[-2].close
    chg_pct = (((latest - prev) / prev) * Decimal("100")).quantize(Decimal("0.01"))
    return AssetSeries(
        logical_symbol=logical_symbol,
        ticker=ticker,
        latest_price=latest,
        change_pct=chg_pct,
        bars=bars,
        source_status="LIVE",
    )


def _make_bundle(
    xau_closes: list[Decimal],
    dxy_closes: list[Decimal],
    btc_closes: list[Decimal],
    spx_closes: list[Decimal],
) -> MarketFeedBundle:
    xau_series = _make_series("XAUUSD", "GC=F", xau_closes)
    return MarketFeedBundle(
        fetched_at=datetime(2026, 12, 12, tzinfo=UTC),
        source_status="LIVE",
        daily_assets={
            "XAUUSD": xau_series,
            "DXY": _make_series("DXY", "DX-Y.NYB", dxy_closes),
            "BTCUSD": _make_series("BTCUSD", "BTC-USD", btc_closes),
            "SPX": _make_series("SPX", "^GSPC", spx_closes),
        },
        gold_1h_bars=xau_series.bars,
        gold_4h_bars=xau_series.bars,
        gold_1d_bars=xau_series.bars,
    )


def test_detects_gold_dxy_co_rally_and_applies_haircut() -> None:
    """Simultaneous Gold & DXY rally with positive correlation triggers anomaly + 0.85 haircut."""
    # Vary step sizes slightly so returns have non-zero variance and positive correlation
    steps = [Decimal("0.5"), Decimal("1.2"), Decimal("0.3"), Decimal("1.5"), Decimal("0.7")] * 5
    xau_closes = [Decimal("2650")]
    dxy_closes = [Decimal("100")]
    btc_closes = [Decimal("90000")]
    spx_closes = [Decimal("5900")]
    for idx, step in enumerate(steps):
        xau_closes.append(xau_closes[-1] + (step * Decimal("5")))
        dxy_closes.append(dxy_closes[-1] + (step * Decimal("0.3")))
        btc_closes.append(btc_closes[-1] + (step * Decimal("200")))
        spx_closes.append(spx_closes[-1] + (Decimal("5") if idx % 2 == 0 else Decimal("-2")))

    bundle = _make_bundle(xau_closes, dxy_closes, btc_closes, spx_closes)
    pulse = analyze_market_pulse(date(2026, 12, 12), bundle)

    assert isinstance(pulse.corr_xau_dxy, Decimal)
    assert isinstance(pulse.corr_xau_btc, Decimal)
    assert isinstance(pulse.corr_xau_equities, Decimal)
    assert isinstance(pulse.correlation_haircut, Decimal)
    assert pulse.corr_xau_dxy > Decimal("0.9000")
    assert pulse.anomaly_detected is True
    assert "GOLD_DXY_CO_RALLY" in pulse.anomaly_tags
    assert pulse.correlation_haircut == Decimal("0.8500")
    assert "Co-Rally" in pulse.anomaly_label


def test_normal_inverse_gold_dxy_regime_has_no_haircut() -> None:
    """Classic negative Gold×DXY correlation produces Normal Regime and 1.0000 haircut."""
    steps = [Decimal("0.4"), Decimal("1.1"), Decimal("-0.3"), Decimal("1.4"), Decimal("-0.5")] * 5
    xau_closes = [Decimal("2700")]
    dxy_closes = [Decimal("105")]
    btc_closes = [Decimal("95000")]
    spx_closes = [Decimal("6000")]
    for idx, step in enumerate(steps):
        xau_closes.append(xau_closes[-1] + (step * Decimal("4")))
        dxy_closes.append(dxy_closes[-1] - (step * Decimal("0.25")))
        btc_closes.append(btc_closes[-1] + (Decimal("100") if idx % 2 == 0 else Decimal("-90")))
        spx_closes.append(spx_closes[-1] + (Decimal("4") if idx % 3 == 0 else Decimal("-1")))

    bundle = _make_bundle(xau_closes, dxy_closes, btc_closes, spx_closes)
    pulse = analyze_market_pulse(date(2026, 12, 12), bundle)

    assert pulse.corr_xau_dxy < Decimal("0")
    assert "GOLD_DXY_CO_RALLY" not in pulse.anomaly_tags
    assert pulse.correlation_haircut == Decimal("1.0000")


def test_correlation_guards_short_and_zero_variance_series() -> None:
    """Short or constant series return Decimal('0.0000') without division-by-zero errors."""
    assert pearson_correlation_decimal([], []) == Decimal("0.0000")
    assert pearson_correlation_decimal([Decimal("1")], [Decimal("2")]) == Decimal("0.0000")
    constant = [Decimal("100"), Decimal("100"), Decimal("100"), Decimal("100")]
    assert pearson_correlation_decimal(constant, constant) == Decimal("0.0000")
    assert compute_returns([Decimal("0"), Decimal("100")]) == [Decimal("0")]
