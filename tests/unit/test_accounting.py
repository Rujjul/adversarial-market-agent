from src.backtest.accounting import Account
from src.models import Trade


def test_account_marks_inventory_to_market() -> None:
    account = Account.create(1000.0)
    account.apply_trade(Trade(1, "bid", "ask", 100.0, 2), agent_buy_order=True)

    assert account.inventory == 2
    assert account.cash == 800.0
    assert account.pnl(110.0) == 20.0
