import random
from dataclasses import dataclass
from typing import Any

from src.backtest.accounting import Account
from src.exchange.simulator import Simulator
from src.models import Order, Side, Trade
from src.risk.manager import RiskManager
from src.strategy.avellaneda_stoikov import AvellanedaStoikovQuoter
from src.strategy.fixed_spread import FixedSpreadQuoter


@dataclass(frozen=True, slots=True)
class DemoMetrics:
    seed: int
    strategy: str
    events: int
    trades: int
    volume: int
    agent_fills: int
    agent_volume: int
    inventory: int
    cash: float
    pnl: float
    realized_pnl: float
    final_mid: float


class SeededNoiseTrader:
    def __init__(
        self,
        seed: int,
        tick_size: float,
        price_offset_ticks: list[int],
        min_order_size: int,
        max_order_size: int,
    ) -> None:
        self.rng = random.Random(seed)
        self.tick_size = tick_size
        self.price_offset_ticks = price_offset_ticks
        self.min_order_size = min_order_size
        self.max_order_size = max_order_size

    def next_order(self, fair_price: float, timestamp: int) -> Order:
        side = Side.BUY if self.rng.random() < 0.5 else Side.SELL
        offset = self.rng.choice(self.price_offset_ticks)
        price = round((fair_price + offset * self.tick_size) / self.tick_size) * self.tick_size
        price = max(self.tick_size, price)
        size = self.rng.randint(self.min_order_size, self.max_order_size)
        return Order(f"noise-{timestamp}", side, price, size)


def _record_trades(
    new_trades: list[Trade],
    trades: list[Trade],
    account: Account,
) -> None:
    trades.extend(new_trades)
    for trade in new_trades:
        agent_bought = trade.buy_order_id.startswith("agent-")
        agent_sold = trade.sell_order_id.startswith("agent-")
        if agent_bought and agent_sold:
            raise RuntimeError("The baseline strategy traded against itself")
        if agent_bought:
            account.apply_trade(trade, agent_buy_order=True)
        elif agent_sold:
            account.apply_trade(trade, agent_buy_order=False)


def run_demo(
    config: dict[str, Any],
    events: int | None = None,
) -> tuple[Simulator, list[Trade], DemoMetrics]:
    if events is None:
        events = int(config["simulation"]["demo_events"])
    if events < 0:
        raise ValueError("Event count cannot be negative")

    market = config["market"]
    risk_config = config["risk"]
    strategy_config = config["strategy"]
    simulation = config["simulation"]
    noise_config = simulation["noise"]

    tick_size = float(market["tick_size"])
    initial_mid = float(market["initial_mid_price"])
    initial_half_spread = int(market["initial_half_spread_ticks"])
    initial_liquidity = int(market["initial_liquidity_size"])
    event_interval = float(simulation["event_interval_seconds"])
    if tick_size <= 0 or initial_mid <= 0 or initial_half_spread < 1:
        raise ValueError("Market tick size, initial price, and spread must be positive")
    if initial_liquidity <= 0 or event_interval <= 0:
        raise ValueError("Initial liquidity and event interval must be positive")

    simulator = Simulator(tick_size)
    half_spread = initial_half_spread * tick_size
    simulator.submit(
        Order("seed-bid", Side.BUY, initial_mid - half_spread, initial_liquidity)
    )
    simulator.submit(
        Order("seed-ask", Side.SELL, initial_mid + half_spread, initial_liquidity)
    )

    seed = int(config["seed"])
    noise_trader = SeededNoiseTrader(
        seed,
        tick_size,
        [int(offset) for offset in noise_config["price_offset_ticks"]],
        int(noise_config["min_order_size"]),
        int(noise_config["max_order_size"]),
    )
    account = Account.create(float(market["starting_cash"]))
    risk_manager = RiskManager.from_config(config)
    model = str(strategy_config["model"])
    if model == "avellaneda_stoikov":
        quoter: AvellanedaStoikovQuoter | FixedSpreadQuoter = (
            AvellanedaStoikovQuoter(
                risk_aversion=float(strategy_config["inventory_risk_aversion"]),
                volatility=float(strategy_config["volatility_target"]),
                market_order_intensity=float(strategy_config["market_order_intensity"]),
                horizon_seconds=float(strategy_config["horizon_seconds"]),
                minimum_half_spread_ticks=int(
                    strategy_config["minimum_half_spread_ticks"]
                ),
                fee_per_unit=float(strategy_config["maker_fee_per_unit"]),
                quote_size=int(strategy_config["quote_size"]),
                lot_size=int(market["lot_size"]),
                position_limit=int(risk_config["position_limit"]),
            )
        )
    elif model == "fixed_spread":
        quoter = FixedSpreadQuoter(
            int(strategy_config["quote_size"]),
            int(strategy_config["base_half_spread_ticks"]),
        )
    else:
        raise ValueError(f"Unknown strategy model: {model}")

    quote_refresh_events = int(strategy_config["quote_refresh_events"])
    if quote_refresh_events <= 0:
        raise ValueError("Quote refresh interval must be positive")
    market_data_timestamp = simulator.timestamp
    trades: list[Trade] = []
    quote_cycle = 0
    fair_price = initial_mid

    def agent_orders() -> tuple[Order, ...]:
        return tuple(
            order
            for order in simulator.book.open_orders
            if order.order_id.startswith("agent-")
        )

    def current_mid() -> float:
        snapshot = simulator.snapshot()
        if snapshot.best_bid is not None and snapshot.best_ask is not None:
            return (snapshot.best_bid + snapshot.best_ask) / 2.0
        return fair_price

    def cancel_agent_orders() -> None:
        risk_manager.cancel_all(
            simulator,
            agent_orders(),
            simulator.timestamp,
        )
        risk_manager.assert_invariants(
            account.inventory,
            agent_orders(),
            simulator.timestamp,
        )

    def monitor_equity() -> None:
        if risk_manager.observe_equity(account.mark_to_market(current_mid())):
            cancel_agent_orders()
        risk_manager.assert_invariants(
            account.inventory,
            agent_orders(),
            simulator.timestamp,
        )

    def submit_strategy_order(order: Order) -> bool:
        existing = agent_orders()
        approved = risk_manager.authorize_order(
            order,
            account.inventory,
            existing,
            simulator.timestamp,
            market_data_timestamp,
            account.mark_to_market(current_mid()),
        )
        if approved is None:
            return False
        if not risk_manager.record_submit(
            simulator.timestamp,
            len(existing) + 1,
        ):
            return False
        _record_trades(simulator.submit(approved), trades, account)
        monitor_equity()
        return True

    def refresh_quotes() -> None:
        nonlocal quote_cycle
        if risk_manager.kill_switch_triggered:
            cancel_agent_orders()
            return
        cancel_agent_orders()
        snapshot = simulator.snapshot()
        if snapshot.best_bid is None or snapshot.best_ask is None:
            return
        prefix = f"agent-{quote_cycle:06d}"
        quote_cycle += 1
        if isinstance(quoter, AvellanedaStoikovQuoter):
            bid, ask = quoter.quote(
                snapshot,
                account.inventory,
                simulator.timestamp,
                tick_size,
                prefix,
            )
        else:
            bid, ask = quoter.quote(snapshot, tick_size, prefix)
        if not risk_manager.quote_prices_are_valid(bid, ask):
            return
        for order in (bid, ask):
            if order is not None:
                submit_strategy_order(order)
                if risk_manager.kill_switch_triggered:
                    break

    def record_market_trades(new_trades: list[Trade]) -> None:
        _record_trades(new_trades, trades, account)
        monitor_equity()

    monitor_equity()
    refresh_quotes()
    for event_index in range(events):
        simulator.advance_time(event_interval)
        snapshot = simulator.snapshot()
        if snapshot.best_bid is not None and snapshot.best_ask is not None:
            fair_price = (snapshot.best_bid + snapshot.best_ask) / 2.0
        noise_order = noise_trader.next_order(fair_price, event_index)
        record_market_trades(simulator.submit(noise_order))
        market_data_timestamp = simulator.timestamp

        if (event_index + 1) % quote_refresh_events == 0:
            refresh_quotes()

    monitor_equity()
    snapshot = simulator.snapshot()
    final_mid = (
        (snapshot.best_bid + snapshot.best_ask) / 2.0
        if snapshot.best_bid is not None and snapshot.best_ask is not None
        else fair_price
    )
    agent_fills = [
        trade
        for trade in trades
        if trade.buy_order_id.startswith("agent-")
        or trade.sell_order_id.startswith("agent-")
    ]
    metrics = DemoMetrics(
        seed=seed,
        strategy=model,
        events=events,
        trades=len(trades),
        volume=sum(trade.size for trade in trades),
        agent_fills=len(agent_fills),
        agent_volume=sum(trade.size for trade in agent_fills),
        inventory=account.inventory,
        cash=account.cash,
        pnl=account.pnl(final_mid),
        realized_pnl=account.realized_pnl,
        final_mid=final_mid,
    )
    return simulator, trades, metrics
