from collections import deque
from dataclasses import dataclass
import math
from typing import Any

from src.models import BookSnapshot, Side, Trade


@dataclass(frozen=True, slots=True)
class SignalSnapshot:
    timestamp: float
    fair_value: float | None
    microprice: float | None
    order_flow_imbalance: float
    trade_sign_imbalance: float
    vpin: float
    volatility: float
    toxicity: float
    direction: float
    effective_bid_size: float
    effective_ask_size: float


class SignalEngine:
    def __init__(self, config: dict[str, Any]) -> None:
        self.trade_imbalance_window = int(config["trade_imbalance_window"])
        self.volume_bucket_size = int(config["volume_bucket_size"])
        self.vpin_window_buckets = int(config["vpin_window_buckets"])
        self.volatility_ewma_alpha = float(config["volatility_ewma_alpha"])
        self.depth_age_tau_seconds = float(config["depth_age_tau_seconds"])
        self.cancel_window_seconds = float(config["cancel_window_seconds"])
        self.cancel_penalty_weight = float(config["cancel_penalty_weight"])
        weights = config["toxicity_weights"]
        self.ofi_weight = float(weights["ofi"])
        self.trade_sign_weight = float(weights["trade_sign"])
        self.vpin_weight = float(weights["vpin"])
        weight_sum = self.ofi_weight + self.trade_sign_weight + self.vpin_weight
        if min(self.ofi_weight, self.trade_sign_weight, self.vpin_weight) < 0:
            raise ValueError("Toxicity weights cannot be negative")
        if weight_sum <= 0:
            raise ValueError("At least one toxicity weight must be positive")
        if min(
            self.trade_imbalance_window,
            self.volume_bucket_size,
            self.vpin_window_buckets,
        ) <= 0:
            raise ValueError("Signal windows and volume bucket size must be positive")
        if not 0 < self.volatility_ewma_alpha <= 1:
            raise ValueError("Volatility EWMA alpha must be in (0, 1]")
        if self.depth_age_tau_seconds <= 0 or self.cancel_window_seconds <= 0:
            raise ValueError("Depth and cancellation windows must be positive")
        if self.cancel_penalty_weight < 0:
            raise ValueError("Cancellation penalty cannot be negative")
        self.ofi_weight /= weight_sum
        self.trade_sign_weight /= weight_sum
        self.vpin_weight /= weight_sum
        self._trade_signs: deque[tuple[int, int]] = deque(
            maxlen=self.trade_imbalance_window
        )
        self._vpin_buckets: deque[float] = deque(maxlen=self.vpin_window_buckets)
        self._bucket_buy_volume = 0
        self._bucket_sell_volume = 0
        self._cancellations: deque[tuple[float, Side, int]] = deque()
        self._top_price_since: dict[Side, tuple[float | None, float]] = {
            Side.BUY: (None, 0.0),
            Side.SELL: (None, 0.0),
        }
        self._previous_book: tuple[float | None, float, float | None, float] | None = None
        self._previous_mid: float | None = None
        self._variance = 0.0
        self._signals = SignalSnapshot(0.0, None, None, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    @property
    def snapshot(self) -> SignalSnapshot:
        return self._signals

    def record_cancel(self, side: Side, size: int, timestamp: float) -> None:
        if size <= 0:
            raise ValueError("Cancelled size must be positive")
        self._prune_cancellations(timestamp)
        self._cancellations.append((timestamp, side, size))

    def record_trades(self, trades: list[Trade], aggressor_side: Side) -> None:
        for trade in trades:
            signed_volume = trade.size if aggressor_side == Side.BUY else -trade.size
            self._trade_signs.append((1 if signed_volume > 0 else -1, trade.size))
            remaining = trade.size
            while remaining > 0:
                used = min(
                    remaining,
                    self.volume_bucket_size
                    - self._bucket_buy_volume
                    - self._bucket_sell_volume,
                )
                if aggressor_side == Side.BUY:
                    self._bucket_buy_volume += used
                else:
                    self._bucket_sell_volume += used
                remaining -= used
                bucket_volume = self._bucket_buy_volume + self._bucket_sell_volume
                if bucket_volume == self.volume_bucket_size:
                    self._vpin_buckets.append(
                        abs(self._bucket_buy_volume - self._bucket_sell_volume)
                        / self.volume_bucket_size
                    )
                    self._bucket_buy_volume = 0
                    self._bucket_sell_volume = 0

    def update_book(self, book: BookSnapshot) -> SignalSnapshot:
        self._prune_cancellations(book.timestamp)
        bid_size = self._effective_depth(Side.BUY, book.best_bid, book.bid_size, book.timestamp)
        ask_size = self._effective_depth(Side.SELL, book.best_ask, book.ask_size, book.timestamp)
        mid = (
            (book.best_bid + book.best_ask) / 2.0
            if book.best_bid is not None and book.best_ask is not None
            else None
        )
        microprice: float | None = None
        if (
            book.best_bid is not None
            and book.best_ask is not None
            and bid_size + ask_size > 0
        ):
            microprice = (
                book.best_bid * ask_size + book.best_ask * bid_size
            ) / (bid_size + ask_size)

        ofi = self._calculate_ofi(
            book.best_bid,
            bid_size,
            book.best_ask,
            ask_size,
        )
        if mid is not None and self._previous_mid is not None:
            change = mid - self._previous_mid
            self._variance = (
                self.volatility_ewma_alpha * change * change
                + (1.0 - self.volatility_ewma_alpha) * self._variance
            )
        if mid is not None:
            self._previous_mid = mid

        signed = sum(sign * size for sign, size in self._trade_signs)
        total_trade_volume = sum(size for _, size in self._trade_signs)
        trade_imbalance = signed / total_trade_volume if total_trade_volume else 0.0
        vpin = sum(self._vpin_buckets) / len(self._vpin_buckets) if self._vpin_buckets else 0.0
        toxicity = min(
            1.0,
            self.ofi_weight * abs(ofi)
            + self.trade_sign_weight * abs(trade_imbalance)
            + self.vpin_weight * vpin,
        )
        directional_weight = self.ofi_weight + self.trade_sign_weight
        direction = (
            (
                self.ofi_weight * ofi
                + self.trade_sign_weight * trade_imbalance
            )
            / directional_weight
            if directional_weight > 0
            else 0.0
        )
        fair_value = microprice if microprice is not None else mid
        self._signals = SignalSnapshot(
            timestamp=book.timestamp,
            fair_value=fair_value,
            microprice=microprice,
            order_flow_imbalance=ofi,
            trade_sign_imbalance=trade_imbalance,
            vpin=vpin,
            volatility=math.sqrt(max(0.0, self._variance)),
            toxicity=toxicity,
            direction=max(-1.0, min(1.0, direction)),
            effective_bid_size=bid_size,
            effective_ask_size=ask_size,
        )
        self._previous_book = (
            book.best_bid,
            bid_size,
            book.best_ask,
            ask_size,
        )
        return self._signals

    def _effective_depth(
        self,
        side: Side,
        price: float | None,
        size: int,
        timestamp: float,
    ) -> float:
        previous_price, since = self._top_price_since[side]
        if price != previous_price:
            since = timestamp
            self._top_price_since[side] = (price, since)
        if price is None or size <= 0:
            return 0.0
        age_weight = 1.0 - math.exp(-max(0.0, timestamp - since) / self.depth_age_tau_seconds)
        cancelled = sum(
            amount
            for time, cancel_side, amount in self._cancellations
            if cancel_side == side and time >= timestamp - self.cancel_window_seconds
        )
        cancel_ratio = cancelled / (cancelled + size) if cancelled else 0.0
        cancel_weight = max(0.0, 1.0 - self.cancel_penalty_weight * cancel_ratio)
        return size * age_weight * cancel_weight

    def _calculate_ofi(
        self,
        bid: float | None,
        bid_size: float,
        ask: float | None,
        ask_size: float,
    ) -> float:
        if self._previous_book is None:
            self._previous_book = (bid, bid_size, ask, ask_size)
            return 0.0
        previous_bid, previous_bid_size, previous_ask, previous_ask_size = self._previous_book
        if bid is None:
            bid_flow = -previous_bid_size
        elif previous_bid is None or bid > previous_bid:
            bid_flow = bid_size
        elif bid == previous_bid:
            bid_flow = bid_size - previous_bid_size
        else:
            bid_flow = -previous_bid_size
        if ask is None:
            ask_flow = previous_ask_size
        elif previous_ask is None or ask < previous_ask:
            ask_flow = -ask_size
        elif ask == previous_ask:
            ask_flow = previous_ask_size - ask_size
        else:
            ask_flow = previous_ask_size
        normalizer = max(
            1.0,
            bid_size + ask_size + previous_bid_size + previous_ask_size,
        )
        return max(-1.0, min(1.0, (bid_flow + ask_flow) / normalizer))

    def _prune_cancellations(self, timestamp: float) -> None:
        while (
            self._cancellations
            and timestamp - self._cancellations[0][0] > self.cancel_window_seconds
        ):
            self._cancellations.popleft()
