import pytest

from src.models import BookSnapshot, Side, Trade
from src.signals.engine import SignalEngine
from src.signals.markout import MarkoutTracker


def signal_config() -> dict[str, object]:
    return {
        "trade_imbalance_window": 10,
        "volume_bucket_size": 4,
        "vpin_window_buckets": 3,
        "volatility_ewma_alpha": 0.5,
        "depth_age_tau_seconds": 1.0,
        "cancel_window_seconds": 5.0,
        "cancel_penalty_weight": 1.0,
        "toxicity_weights": {"ofi": 0.3, "trade_sign": 0.4, "vpin": 0.3},
    }


def test_microprice_uses_only_visible_weighted_top_depth() -> None:
    engine = SignalEngine(signal_config())
    engine.update_book(BookSnapshot(0.0, 99.0, 101.0, 2, 6))
    result = engine.update_book(BookSnapshot(1.0, 99.0, 101.0, 2, 6))

    assert result.microprice == pytest.approx((99 * 6 + 101 * 2) / 8)


def test_trade_imbalance_vpin_and_volatility_are_causal() -> None:
    engine = SignalEngine(signal_config())
    engine.update_book(BookSnapshot(0.0, 99.0, 101.0, 10, 10))
    engine.record_trades([Trade(1.0, "buyer", "seller", 100.0, 3)], Side.BUY)
    engine.record_trades([Trade(1.0, "buyer", "seller", 100.0, 1)], Side.SELL)
    result = engine.update_book(BookSnapshot(1.0, 100.0, 102.0, 10, 10))

    assert result.trade_sign_imbalance == pytest.approx(0.5)
    assert result.vpin == pytest.approx(0.5)
    assert result.volatility > 0
    assert result.toxicity > 0


def test_recent_cancellations_discount_apparent_depth() -> None:
    engine = SignalEngine(signal_config())
    engine.update_book(BookSnapshot(0.0, 99.0, 101.0, 10, 10))
    baseline = engine.update_book(BookSnapshot(2.0, 99.0, 101.0, 10, 10))
    engine.record_cancel(Side.BUY, 100, 2.0)
    discounted = engine.update_book(BookSnapshot(2.0, 99.0, 101.0, 10, 10))

    assert discounted.effective_bid_size < baseline.effective_bid_size


def test_markout_uses_future_midpoints_not_fill_event_midpoint() -> None:
    tracker = MarkoutTracker((1.0, 2.0))
    tracker.record_fill(0.0, Side.BUY, 100.0, 2)

    tracker.observe_mid(0.0, 150.0)
    assert tracker.average(1.0) is None
    tracker.observe_mid(1.0, 102.0)
    assert tracker.average(1.0) == pytest.approx(2.0)
    assert tracker.average(2.0) is None
    tracker.observe_mid(2.0, 95.0)
    assert tracker.average(2.0) == pytest.approx(-5.0)
