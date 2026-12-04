import random
from dataclasses import dataclass

from src.exchange.simulator import Simulator
from src.models import Order, Side, Trade


@dataclass(frozen=True, slots=True)
class DemoMetrics:
    seed: int
    events: int
    trades: int
    volume: int
    final_mid: float


class SeededNoiseTrader:
    def __init__(self, seed: int, tick_size: float) -> None:
        self.rng = random.Random(seed)
        self.tick_size = tick_size

    def next_order(self, fair_price: float, timestamp: int) -> Order:
        side = Side.BUY if self.rng.random() < 0.5 else Side.SELL
        offset = self.rng.choice([-2, -1, 0, 1, 2])
        price = round((fair_price + offset * self.tick_size) / self.tick_size) * self.tick_size
        size = self.rng.randint(1, 3)
        return Order(f"noise-{timestamp}", side, price, size)


def run_demo(seed: int, tick_size: float, events: int) -> tuple[Simulator, list[Trade], DemoMetrics]:
    simulator = Simulator(tick_size)
    fair_price = 100.0
    trader = SeededNoiseTrader(seed, tick_size)
    trades: list[Trade] = []

    simulator.submit(Order("seed-bid", Side.BUY, 99.0, 100))
    simulator.submit(Order("seed-ask", Side.SELL, 101.0, 100))
    for timestamp in range(events):
        snapshot = simulator.snapshot()
        if snapshot.best_bid is not None and snapshot.best_ask is not None:
            fair_price = (snapshot.best_bid + snapshot.best_ask) / 2
        trades.extend(
            simulator.submit(trader.next_order(fair_price, timestamp))
        )

    snapshot = simulator.snapshot()
    mid = (
        (snapshot.best_bid + snapshot.best_ask) / 2
        if snapshot.best_bid is not None and snapshot.best_ask is not None
        else fair_price
    )
    metrics = DemoMetrics(
        seed=seed,
        events=events,
        trades=len(trades),
        volume=sum(trade.size for trade in trades),
        final_mid=mid,
    )
    return simulator, trades, metrics
