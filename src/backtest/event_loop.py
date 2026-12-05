from dataclasses import dataclass
import math
from statistics import mean, pstdev
from time import perf_counter_ns
from typing import Any

from src.adversaries.agents import AdversaryAction, create_adversary
from src.backtest.accounting import Account
from src.config import load_scenario
from src.exchange.simulator import Simulator
from src.models import BookSnapshot, Order, Side, Trade
from src.risk.manager import RiskManager
from src.signals.engine import SignalEngine, SignalSnapshot
from src.signals.markout import MarkoutTracker
from src.strategy.avellaneda_stoikov import AvellanedaStoikovQuoter
from src.strategy.fixed_spread import FixedSpreadQuoter
from src.strategy.response_ladder import ToxicityResponseLadder


@dataclass(frozen=True, slots=True)
class DemoMetrics:
    seed: int
    strategy: str
    scenario: str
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
    event_sharpe: float
    max_drawdown: float
    agent_order_submissions: int
    filled_order_count: int
    fill_rate: float
    spread_capture_pnl: float
    non_spread_pnl: float
    unrealized_pnl: float
    mean_inventory: float
    inventory_std_dev: float
    min_inventory: int
    max_inventory: int
    toxicity: float
    order_flow_imbalance: float
    trade_sign_imbalance: float
    vpin: float
    volatility: float
    markout_averages: dict[str, float | None]
    peak_agent_messages: int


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
    scenario_name: str | None = None,
    quote_latency_samples_ms: list[float] | None = None,
) -> tuple[Simulator, list[Trade], DemoMetrics]:
    if events is None:
        events = int(config["simulation"]["demo_events"])
    if events < 0:
        raise ValueError("Event count cannot be negative")

    market = config["market"]
    strategy_config = config["strategy"]
    simulation = config["simulation"]
    scenario_name = scenario_name or str(simulation["scenario"])
    scenario = load_scenario(scenario_name)
    risk_config = {**config["risk"], **scenario.get("risk_overrides", {})}
    effective_config = {**config, "risk": risk_config}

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
    signal_engine = SignalEngine(config["signals"])
    signal_engine.update_book(simulator.snapshot())
    markout_tracker = MarkoutTracker(
        tuple(float(value) for value in config["signals"]["markout_horizons_seconds"])
    )
    account = Account.create(float(market["starting_cash"]))
    risk_manager = RiskManager.from_config(effective_config)
    ladder = ToxicityResponseLadder.from_config(
        config["response_ladder"],
        int(market["lot_size"]),
    )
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

    noise_config = simulation["noise"]
    adversaries = [
        create_adversary(
            str(spec["type"]),
            seed + int(spec["seed_offset"]),
            tick_size,
            spec.get("parameters", noise_config),
        )
        for spec in scenario["agents"]
    ]
    shocks = {int(shock["at_event"]): shock for shock in scenario.get("shocks", [])}
    if any(event_index < 0 for event_index in shocks):
        raise ValueError("Regime shock event indices cannot be negative")

    quote_refresh_events = int(strategy_config["quote_refresh_events"])
    if quote_refresh_events <= 0:
        raise ValueError("Quote refresh interval must be positive")
    market_data_timestamp = simulator.timestamp
    trades: list[Trade] = []
    quote_cycle = 0
    fair_price = initial_mid
    agent_order_submissions = 0
    filled_order_ids: set[str] = set()
    spread_capture_pnl = 0.0
    equity_curve: list[float] = []
    drawdown_curve: list[float] = []
    inventory_curve: list[int] = []
    latency_started_ns: int | None = None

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

    equity_curve.append(account.mark_to_market(current_mid()))
    drawdown_curve.append(account.mark_to_market(current_mid()))
    inventory_curve.append(account.inventory)

    def cancel_agent_orders() -> None:
        risk_manager.cancel_all(
            simulator,
            agent_orders(),
            simulator.timestamp,
        )
        signal_engine.update_book(simulator.snapshot())
        risk_manager.assert_invariants(
            account.inventory,
            agent_orders(),
            simulator.timestamp,
        )

    def monitor_equity() -> None:
        if risk_manager.observe_equity(account.mark_to_market(current_mid())):
            cancel_agent_orders()
        drawdown_curve.append(account.mark_to_market(current_mid()))
        risk_manager.assert_invariants(
            account.inventory,
            agent_orders(),
            simulator.timestamp,
        )

    def record_market_state(
        new_trades: list[Trade],
        aggressor_side: Side | None = None,
        reference_mid: float | None = None,
    ) -> None:
        nonlocal spread_capture_pnl
        _record_trades(new_trades, trades, account)
        for trade in new_trades:
            agent_bought = trade.buy_order_id.startswith("agent-")
            agent_sold = trade.sell_order_id.startswith("agent-")
            if (
                agent_bought
                and bool(config["signals"]["markout_enabled"])
            ):
                filled_order_ids.add(trade.buy_order_id)
                if reference_mid is not None:
                    spread_capture_pnl += (reference_mid - trade.price) * trade.size
                markout_tracker.record_fill(
                    trade.timestamp, Side.BUY, trade.price, trade.size
                )
            elif agent_bought:
                filled_order_ids.add(trade.buy_order_id)
                if reference_mid is not None:
                    spread_capture_pnl += (reference_mid - trade.price) * trade.size
            elif agent_sold and bool(config["signals"]["markout_enabled"]):
                filled_order_ids.add(trade.sell_order_id)
                if reference_mid is not None:
                    spread_capture_pnl += (trade.price - reference_mid) * trade.size
                markout_tracker.record_fill(
                    trade.timestamp, Side.SELL, trade.price, trade.size
                )
            elif agent_sold:
                filled_order_ids.add(trade.sell_order_id)
                if reference_mid is not None:
                    spread_capture_pnl += (trade.price - reference_mid) * trade.size
        if new_trades and aggressor_side is not None:
            signal_engine.record_trades(new_trades, aggressor_side)
        signals = signal_engine.update_book(simulator.snapshot())
        if (
            signals.fair_value is not None
            and bool(config["signals"]["markout_enabled"])
        ):
            markout_tracker.observe_mid(simulator.timestamp, current_mid())
        monitor_equity()

    def submit_strategy_order(order: Order) -> bool:
        nonlocal agent_order_submissions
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
        agent_order_submissions += 1
        reference_mid = current_mid()
        record_market_state(
            simulator.submit(approved),
            reference_mid=reference_mid,
        )
        return True

    def _refresh_quotes() -> None:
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
        signals: SignalSnapshot = signal_engine.snapshot
        if isinstance(quoter, AvellanedaStoikovQuoter):
            volatility = max(
                quoter.volatility,
                signals.volatility * float(strategy_config["signal_volatility_scale"]),
            )
            fair_price_for_quotes = (
                signals.fair_value
                if bool(strategy_config["use_microprice"])
                else (snapshot.best_bid + snapshot.best_ask) / 2.0
            )
            bid, ask = quoter.quote(
                snapshot,
                account.inventory,
                simulator.timestamp,
                tick_size,
                prefix,
                fair_price=fair_price_for_quotes,
                volatility=volatility,
            )
        else:
            bid, ask = quoter.quote(snapshot, tick_size, prefix)
        if bool(config["response_ladder"]["enabled"]):
            bid, ask = ladder.adjust(
                bid,
                ask,
                snapshot,
                simulator.timestamp,
                signals.toxicity
                if bool(config["response_ladder"]["toxicity_enabled"])
                else 0.0,
                signals.direction
                if bool(config["response_ladder"]["toxicity_enabled"])
                else 0.0,
                tick_size,
            )
        if not risk_manager.quote_prices_are_valid(bid, ask):
            return
        for order in (bid, ask):
            if order is not None:
                submit_strategy_order(order)
                if risk_manager.kill_switch_triggered:
                    break

    def refresh_quotes() -> None:
        nonlocal latency_started_ns
        started = latency_started_ns
        try:
            _refresh_quotes()
        finally:
            if quote_latency_samples_ms is not None and started is not None:
                quote_latency_samples_ms.append(
                    (perf_counter_ns() - started) / 1_000_000.0
                )
            latency_started_ns = None

    def process_action(action: AdversaryAction) -> None:
        nonlocal latency_started_ns
        for order in action.cancellations:
            if quote_latency_samples_ms is not None:
                latency_started_ns = perf_counter_ns()
            if simulator.cancel(order.order_id):
                signal_engine.record_cancel(order.side, order.size, simulator.timestamp)
                record_market_state([])
                if scenario.get("respond_after_each_message", False):
                    refresh_quotes()
        for order in action.orders:
            if quote_latency_samples_ms is not None:
                latency_started_ns = perf_counter_ns()
            reference_mid = current_mid()
            new_trades = simulator.submit(order)
            record_market_state(new_trades, order.side, reference_mid)
            nonlocal market_data_timestamp
            market_data_timestamp = simulator.timestamp
            if scenario.get("respond_after_each_message", False):
                refresh_quotes()

    monitor_equity()
    refresh_quotes()
    for event_index in range(events):
        simulator.advance_time(event_interval)
        snapshot = simulator.snapshot()
        if snapshot.best_bid is not None and snapshot.best_ask is not None:
            fair_price = (snapshot.best_bid + snapshot.best_ask) / 2.0

        for adversary in adversaries:
            actions = adversary.actions(
                event_index,
                simulator.snapshot(),
                fair_price,
                tick_size,
                shocks,
            )
            for action in actions:
                process_action(action)

        shock = shocks.get(event_index)
        if shock is not None:
            side = Side.BUY if int(shock["direction"]) > 0 else Side.SELL
            shock_order = _create_shock_order(
                event_index,
                side,
                int(shock["size"]),
                int(shock["aggressive_offset_ticks"]),
                simulator.snapshot(),
                fair_price,
                tick_size,
            )
            process_action(AdversaryAction(orders=(shock_order,)))

        if (event_index + 1) % quote_refresh_events == 0:
            market_data_timestamp = simulator.timestamp
            refresh_quotes()
        equity_curve.append(account.mark_to_market(current_mid()))
        inventory_curve.append(account.inventory)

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
    final_signals = signal_engine.snapshot
    event_pnls = [
        current - previous
        for previous, current in zip(equity_curve, equity_curve[1:])
    ]
    event_pnl_std_dev = pstdev(event_pnls) if event_pnls else 0.0
    event_sharpe = (
        mean(event_pnls) / event_pnl_std_dev
        if event_pnl_std_dev > 0
        else 0.0
    )
    peak_equity = drawdown_curve[0]
    max_drawdown = 0.0
    for equity in drawdown_curve:
        peak_equity = max(peak_equity, equity)
        max_drawdown = max(max_drawdown, peak_equity - equity)
    unrealized_pnl = (
        account.inventory * (final_mid - account.average_entry_price)
        if account.inventory
        else 0.0
    )
    metrics = DemoMetrics(
        seed=seed,
        strategy=model,
        scenario=scenario_name,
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
        event_sharpe=event_sharpe,
        max_drawdown=max_drawdown,
        agent_order_submissions=agent_order_submissions,
        filled_order_count=len(filled_order_ids),
        fill_rate=(
            len(filled_order_ids) / agent_order_submissions
            if agent_order_submissions
            else 0.0
        ),
        spread_capture_pnl=spread_capture_pnl,
        non_spread_pnl=account.pnl(final_mid) - spread_capture_pnl,
        unrealized_pnl=unrealized_pnl,
        mean_inventory=mean(inventory_curve),
        inventory_std_dev=pstdev(inventory_curve),
        min_inventory=min(inventory_curve),
        max_inventory=max(inventory_curve),
        toxicity=final_signals.toxicity,
        order_flow_imbalance=final_signals.order_flow_imbalance,
        trade_sign_imbalance=final_signals.trade_sign_imbalance,
        vpin=final_signals.vpin,
        volatility=final_signals.volatility,
        markout_averages=markout_tracker.averages,
        peak_agent_messages=risk_manager.peak_message_count,
    )
    return simulator, trades, metrics


def _create_shock_order(
    event_index: int,
    side: Side,
    size: int,
    aggressive_offset_ticks: int,
    snapshot: BookSnapshot,
    fair_price: float,
    tick_size: float,
) -> Order:
    if size <= 0 or aggressive_offset_ticks < 0:
        raise ValueError("Regime shock size and aggressive offset are invalid")
    if side == Side.BUY:
        base_price = snapshot.best_ask if snapshot.best_ask is not None else fair_price
        price = base_price + aggressive_offset_ticks * tick_size
        price = math.ceil(price / tick_size - 1e-12) * tick_size
    else:
        base_price = snapshot.best_bid if snapshot.best_bid is not None else fair_price
        price = base_price - aggressive_offset_ticks * tick_size
        price = math.floor(price / tick_size + 1e-12) * tick_size
    return Order(f"shock-{event_index}", side, max(tick_size, price), size)
