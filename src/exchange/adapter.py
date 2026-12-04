from abc import ABC, abstractmethod

from src.models import BookSnapshot, Order, Trade


class ExchangeAdapter(ABC):
    @abstractmethod
    def advance_time(self, seconds: float) -> None:
        raise NotImplementedError

    @abstractmethod
    def submit(self, order: Order) -> list[Trade]:
        raise NotImplementedError

    @abstractmethod
    def cancel(self, order_id: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def snapshot(self) -> BookSnapshot:
        raise NotImplementedError

