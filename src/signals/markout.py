from collections import defaultdict
from dataclasses import dataclass, field

from src.models import Side


@dataclass(slots=True)
class _PendingFill:
    timestamp: float
    side: Side
    price: float
    size: int
    remaining_horizons: set[float]


@dataclass(slots=True)
class MarkoutTracker:
    horizons_seconds: tuple[float, ...]
    _pending: list[_PendingFill] = field(default_factory=list, init=False)
    _markouts: dict[float, list[tuple[float, int]]] = field(
        default_factory=lambda: defaultdict(list),
        init=False,
    )

    def __post_init__(self) -> None:
        if not self.horizons_seconds or any(horizon <= 0 for horizon in self.horizons_seconds):
            raise ValueError("Markout horizons must be positive")
        if tuple(sorted(set(self.horizons_seconds))) != self.horizons_seconds:
            raise ValueError("Markout horizons must be sorted and unique")

    def record_fill(self, timestamp: float, side: Side, price: float, size: int) -> None:
        if price <= 0 or size <= 0:
            raise ValueError("Fill price and size must be positive")
        self._pending.append(
            _PendingFill(
                timestamp,
                side,
                price,
                size,
                set(self.horizons_seconds),
            )
        )

    def observe_mid(self, timestamp: float, mid_price: float) -> None:
        if mid_price <= 0:
            raise ValueError("Mark price must be positive")
        remaining: list[_PendingFill] = []
        for fill in self._pending:
            due = [
                horizon
                for horizon in fill.remaining_horizons
                if timestamp >= fill.timestamp + horizon
            ]
            for horizon in due:
                signed_change = (
                    mid_price - fill.price
                    if fill.side == Side.BUY
                    else fill.price - mid_price
                )
                self._markouts[horizon].append((signed_change, fill.size))
                fill.remaining_horizons.remove(horizon)
            if fill.remaining_horizons:
                remaining.append(fill)
        self._pending = remaining

    def average(self, horizon_seconds: float) -> float | None:
        observations = self._markouts.get(horizon_seconds, [])
        if not observations:
            return None
        total_size = sum(size for _, size in observations)
        return sum(markout * size for markout, size in observations) / total_size

    @property
    def averages(self) -> dict[str, float | None]:
        return {
            f"{horizon:g}s": self.average(horizon)
            for horizon in self.horizons_seconds
        }
