import math

from src.models import BookSnapshot, Order, Side


class AvellanedaStoikovQuoter:
    def __init__(
        self,
        risk_aversion: float,
        volatility: float,
        market_order_intensity: float,
        horizon_seconds: float,
        minimum_half_spread_ticks: int,
        fee_per_unit: float,
        quote_size: int,
        lot_size: int,
        position_limit: int,
    ) -> None:
        if risk_aversion <= 0 or market_order_intensity <= 0 or horizon_seconds <= 0:
            raise ValueError("Risk aversion, intensity, and horizon must be positive")
        if volatility < 0 or fee_per_unit < 0:
            raise ValueError("Volatility and fees cannot be negative")
        if min(minimum_half_spread_ticks, quote_size, lot_size, position_limit) <= 0:
            raise ValueError("Spread, size, lot, and position limits must be positive")
        self.risk_aversion = risk_aversion
        self.volatility = volatility
        self.market_order_intensity = market_order_intensity
        self.horizon_seconds = horizon_seconds
        self.minimum_half_spread_ticks = minimum_half_spread_ticks
        self.fee_per_unit = fee_per_unit
        self.quote_size = quote_size
        self.lot_size = lot_size
        self.position_limit = position_limit

    def reservation_price_and_half_spread(
        self,
        fair_price: float,
        inventory: int,
        elapsed_seconds: float,
        tick_size: float,
        volatility: float | None = None,
    ) -> tuple[float, float]:
        if fair_price <= 0 or tick_size <= 0 or elapsed_seconds < 0:
            raise ValueError("Fair price and tick must be positive; elapsed time cannot be negative")
        sigma = self.volatility if volatility is None else volatility
        if sigma < 0:
            raise ValueError("Volatility cannot be negative")
        remaining = max(0.0, self.horizon_seconds - elapsed_seconds)
        risk_term = (
            self.risk_aversion * sigma**2 * remaining
        )
        reservation_price = fair_price - inventory * risk_term
        full_spread = risk_term + (
            2.0
            / self.risk_aversion
            * math.log1p(self.risk_aversion / self.market_order_intensity)
        )
        half_spread = max(
            full_spread / 2.0,
            self.minimum_half_spread_ticks * tick_size + self.fee_per_unit,
        )
        return reservation_price, half_spread

    def quote(
        self,
        snapshot: BookSnapshot,
        inventory: int,
        elapsed_seconds: float,
        tick_size: float,
        order_id_prefix: str,
        fair_price: float | None = None,
        volatility: float | None = None,
    ) -> tuple[Order | None, Order | None]:
        if snapshot.best_bid is None or snapshot.best_ask is None:
            return None, None
        if inventory < -self.position_limit or inventory > self.position_limit:
            return None, None

        fair_price = (
            (snapshot.best_bid + snapshot.best_ask) / 2.0
            if fair_price is None
            else fair_price
        )
        reservation, half_spread = self.reservation_price_and_half_spread(
            fair_price,
            inventory,
            elapsed_seconds,
            tick_size,
            volatility,
        )
        bid_price = (
            math.floor((reservation - half_spread) / tick_size + 1e-12) * tick_size
        )
        ask_price = (
            math.ceil((reservation + half_spread) / tick_size - 1e-12) * tick_size
        )

        bid_size = self._inventory_scaled_size(
            self.quote_size * (self.position_limit - inventory) / self.position_limit
        )
        ask_size = self._inventory_scaled_size(
            self.quote_size * (self.position_limit + inventory) / self.position_limit
        )
        bid = (
            Order(f"{order_id_prefix}-bid", Side.BUY, bid_price, bid_size)
            if bid_size > 0 and bid_price > 0
            else None
        )
        ask = (
            Order(f"{order_id_prefix}-ask", Side.SELL, ask_price, ask_size)
            if ask_size > 0 and ask_price > 0
            else None
        )
        return bid, ask

    def _inventory_scaled_size(self, raw_size: float) -> int:
        lots = math.floor(raw_size / self.lot_size)
        return lots * self.lot_size
