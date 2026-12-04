from dataclasses import dataclass
import math

from src.models import BookSnapshot, Order


@dataclass(frozen=True, slots=True)
class LadderConfig:
    widen_threshold: float
    size_reduce_threshold: float
    skew_threshold: float
    pull_threshold: float
    max_widen_ticks: int
    reduced_size_multiplier: float
    toxic_side_size_multiplier: float
    max_skew_ticks: int
    cooldown_seconds: float
    reentry_steps: int
    reentry_widen_ticks: int
    lot_size: int


class ToxicityResponseLadder:
    def __init__(self, config: LadderConfig) -> None:
        if not (
            0 <= config.widen_threshold
            < config.size_reduce_threshold
            < config.skew_threshold
            < config.pull_threshold
            <= 1
        ):
            raise ValueError("Ladder thresholds must increase from zero through one")
        if not 0 <= config.reduced_size_multiplier <= 1:
            raise ValueError("Reduced size multiplier must be in [0, 1]")
        if not 0 <= config.toxic_side_size_multiplier <= 1:
            raise ValueError("Toxic-side size multiplier must be in [0, 1]")
        if min(config.max_widen_ticks, config.max_skew_ticks, config.reentry_widen_ticks) < 0:
            raise ValueError("Ladder tick adjustments cannot be negative")
        if config.cooldown_seconds < 0 or config.reentry_steps <= 0 or config.lot_size <= 0:
            raise ValueError("Cooldown, re-entry steps, and lot size are invalid")
        self.config = config
        self.cooldown_until: float | None = None
        self._reentry_step = 0
        self._last_reentry_timestamp: float | None = None

    @classmethod
    def from_config(cls, config: dict[str, int | float], lot_size: int) -> "ToxicityResponseLadder":
        return cls(
            LadderConfig(
                widen_threshold=float(config["widen_threshold"]),
                size_reduce_threshold=float(config["size_reduce_threshold"]),
                skew_threshold=float(config["skew_threshold"]),
                pull_threshold=float(config["pull_threshold"]),
                max_widen_ticks=int(config["max_widen_ticks"]),
                reduced_size_multiplier=float(config["reduced_size_multiplier"]),
                toxic_side_size_multiplier=float(config["toxic_side_size_multiplier"]),
                max_skew_ticks=int(config["max_skew_ticks"]),
                cooldown_seconds=float(config["cooldown_seconds"]),
                reentry_steps=int(config["reentry_steps"]),
                reentry_widen_ticks=int(config["reentry_widen_ticks"]),
                lot_size=lot_size,
            )
        )

    def adjust(
        self,
        bid: Order | None,
        ask: Order | None,
        snapshot: BookSnapshot,
        now: float,
        toxicity: float,
        direction: float,
        tick_size: float,
    ) -> tuple[Order | None, Order | None]:
        toxicity = max(0.0, min(1.0, toxicity))
        direction = max(-1.0, min(1.0, direction))
        if toxicity >= self.config.pull_threshold:
            self.cooldown_until = now + self.config.cooldown_seconds
            self._reentry_step = 0
            self._last_reentry_timestamp = None
            return None, None
        if self.cooldown_until is not None and now < self.cooldown_until:
            return None, None

        reentry_progress = self._reentry_progress(now)
        widen_ticks = self._widen_ticks(toxicity)
        widen_ticks += math.ceil(
            self.config.reentry_widen_ticks * (1.0 - reentry_progress)
        )
        skew_ticks = self._skew_ticks(toxicity, direction)
        if bid is None and ask is None:
            return None, None

        buy_pressure = direction > 0
        sell_pressure = direction < 0
        adjusted_bid = self._adjust_order(
            bid,
            price_delta_ticks=-(widen_ticks + (skew_ticks if sell_pressure else 0)),
            size_multiplier=self._size_multiplier(
                toxicity,
                toxic_side=sell_pressure,
                reentry_progress=reentry_progress,
            ),
            tick_size=tick_size,
        )
        adjusted_ask = self._adjust_order(
            ask,
            price_delta_ticks=widen_ticks + (skew_ticks if buy_pressure else 0),
            size_multiplier=self._size_multiplier(
                toxicity,
                toxic_side=buy_pressure,
                reentry_progress=reentry_progress,
            ),
            tick_size=tick_size,
        )
        if (
            adjusted_bid is not None
            and adjusted_ask is not None
            and adjusted_bid.price >= adjusted_ask.price
        ):
            return None, None
        return adjusted_bid, adjusted_ask

    def _reentry_progress(self, now: float) -> float:
        if self.cooldown_until is None:
            return 1.0
        if self._last_reentry_timestamp != now:
            self._reentry_step = min(self.config.reentry_steps, self._reentry_step + 1)
            self._last_reentry_timestamp = now
        progress = self._reentry_step / self.config.reentry_steps
        if self._reentry_step >= self.config.reentry_steps:
            self.cooldown_until = None
            self._last_reentry_timestamp = None
        return progress

    def _widen_ticks(self, toxicity: float) -> int:
        if toxicity < self.config.widen_threshold:
            return 0
        proportion = (toxicity - self.config.widen_threshold) / (
            self.config.pull_threshold - self.config.widen_threshold
        )
        return math.ceil(self.config.max_widen_ticks * proportion)

    def _skew_ticks(self, toxicity: float, direction: float) -> int:
        if toxicity < self.config.skew_threshold or direction == 0:
            return 0
        proportion = (toxicity - self.config.skew_threshold) / (
            self.config.pull_threshold - self.config.skew_threshold
        )
        return math.ceil(self.config.max_skew_ticks * abs(direction) * proportion)

    def _size_multiplier(
        self,
        toxicity: float,
        toxic_side: bool,
        reentry_progress: float,
    ) -> float:
        multiplier = 1.0
        if toxicity >= self.config.size_reduce_threshold:
            proportion = (toxicity - self.config.size_reduce_threshold) / (
                self.config.pull_threshold - self.config.size_reduce_threshold
            )
            multiplier = 1.0 - proportion * (
                1.0 - self.config.reduced_size_multiplier
            )
        if toxic_side:
            multiplier *= self.config.toxic_side_size_multiplier
        return multiplier * reentry_progress

    def _adjust_order(
        self,
        order: Order | None,
        price_delta_ticks: int,
        size_multiplier: float,
        tick_size: float,
    ) -> Order | None:
        if order is None:
            return None
        size = (
            math.floor(order.size * size_multiplier / self.config.lot_size)
            * self.config.lot_size
        )
        price = order.price + price_delta_ticks * tick_size
        if size <= 0 or price <= 0:
            return None
        return Order(order.order_id, order.side, price, size)
