import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from app.config import TRADING_DAYS_PER_YEAR
from app.routers import metrics
from app.services import risk_calculations as rc


@pytest.fixture
def prices():
    # Alphabetical columns, as yfinance returns them.
    return pd.DataFrame({
        "AAPL": [100.0, 110.0, 99.0, 108.9],
        "MSFT": [200.0, 202.0, 204.02, 206.0602],
    })


def test_calculate_returns(prices):
    returns = rc.calculate_returns(prices)
    assert returns["AAPL"].tolist() == pytest.approx([0.10, -0.10, 0.10])
    assert returns["MSFT"].tolist() == pytest.approx([0.01, 0.01, 0.01])


def test_weights_are_matched_by_ticker_not_position(prices):
    returns = rc.calculate_returns(prices)
    result = rc.portfolio_returns(returns, {"MSFT": 0.75, "AAPL": 0.25})
    expected = 0.75 * returns["MSFT"] + 0.25 * returns["AAPL"]
    assert result.tolist() == pytest.approx(expected.tolist())


def test_portfolio_returns_rejects_mismatched_tickers(prices):
    returns = rc.calculate_returns(prices)
    with pytest.raises(ValueError):
        rc.portfolio_returns(returns, {"MSFT": 1.0})


def test_volatility():
    returns = pd.Series([0.01, -0.01, 0.03])
    assert rc.volatility(returns, annualized=False) == pytest.approx(0.02)
    assert rc.volatility(returns) == pytest.approx(0.02 * np.sqrt(TRADING_DAYS_PER_YEAR))


def test_sharpe_ratio():
    returns = pd.Series([0.01, -0.01, 0.03])
    expected = (0.01 * 252 - 0.045) / (0.02 * np.sqrt(252))
    assert rc.sharpe_ratio(returns, 0.045) == pytest.approx(expected)


def test_historical_var():
    returns = pd.Series(np.arange(-50, 51) / 1000)
    assert rc.historical_var(returns, 0.95) == pytest.approx(-0.045)
    assert rc.historical_var(returns, 0.99) == pytest.approx(-0.049)


def test_max_drawdown():
    assert rc.max_drawdown(pd.Series([0.10, -0.20, -0.10, 0.50])) == pytest.approx(-0.28)


def test_metrics_do_not_depend_on_ticker_order(prices, monkeypatch):
    monkeypatch.setattr(metrics, "fetch_prices", lambda tickers, period: prices)
    a = metrics.get_metrics("MSFT,AAPL", "0.75,0.25")
    b = metrics.get_metrics("AAPL,MSFT", "0.25,0.75")
    assert a.model_dump() == pytest.approx(b.model_dump())


def test_drawdown_does_not_depend_on_ticker_order(prices, monkeypatch):
    monkeypatch.setattr(metrics, "fetch_prices", lambda tickers, period: prices)
    a = metrics.get_drawdown_series("MSFT,AAPL", "0.75,0.25")
    b = metrics.get_drawdown_series("AAPL,MSFT", "0.25,0.75")
    assert [r["Drawdown"] for r in a] == pytest.approx([r["Drawdown"] for r in b])


def test_repeated_tickers_are_combined():
    assert metrics.parse_portfolio("aapl, MSFT,AAPL", "0.25,0.5,0.25") == {"AAPL": 0.5, "MSFT": 0.5}


@pytest.mark.parametrize("weights", ["0.5", "0.5,0.6", "0.5,abc", "0.5,nan"])
def test_invalid_weights_return_400(weights):
    with pytest.raises(HTTPException) as err:
        metrics.parse_portfolio("AAPL,MSFT", weights)
    assert err.value.status_code == 400
