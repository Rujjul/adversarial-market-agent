from dataclasses import dataclass
from enum import Enum


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"


@dataclass(frozen=True, slots=True)
class Order:
    order_id: str
    side: Side
    price: float
    size: int


@dataclass(frozen=True, slots=True)
class Trade:
    timestamp: float
    buy_order_id: str
    sell_order_id: str
    price: float
    size: int


@dataclass(frozen=True, slots=True)
class BookSnapshot:
    timestamp: float
    best_bid: float | None
    best_ask: float | None
    bid_size: int
    ask_size: int

