import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from app.services import data_fetcher

GOOD = {"AAPL": [100.0, 101.0], "MSFT": [200.0, 201.0]}
MSFT_FAILED = {"AAPL": [100.0, 101.0], "MSFT": [np.nan, np.nan]}


@pytest.fixture
def downloads(monkeypatch):
    """Queue up fake yfinance responses; returns the list of calls made."""
    calls = []

    def queue(*responses):
        remaining = list(responses)

        def fake_download(tickers, period):
            calls.append(tickers)
            return {"Close": pd.DataFrame(remaining.pop(0))}

        monkeypatch.setattr(data_fetcher.yf, "download", fake_download)
        return calls

    monkeypatch.setattr(data_fetcher.time, "sleep", lambda seconds: None)
    return queue


def test_good_download_is_not_retried(downloads):
    calls = downloads(GOOD)
    assert len(data_fetcher.fetch_prices(["AAPL", "MSFT"])) == 2
    assert len(calls) == 1


def test_brief_failure_is_retried(downloads):
    calls = downloads(MSFT_FAILED, GOOD)
    assert len(data_fetcher.fetch_prices(["AAPL", "MSFT"])) == 2
    assert len(calls) == 2


def test_repeated_failure_names_only_the_failed_ticker(downloads):
    downloads(MSFT_FAILED, MSFT_FAILED)
    with pytest.raises(HTTPException) as err:
        data_fetcher.fetch_prices(["AAPL", "MSFT"])
    assert err.value.status_code == 400
    assert "MSFT" in err.value.detail
    assert "AAPL" not in err.value.detail


def test_missing_column_is_reported(downloads):
    only_aapl = {"AAPL": [100.0, 101.0]}
    downloads(only_aapl, only_aapl)
    with pytest.raises(HTTPException, match="MSFT"):
        data_fetcher.fetch_prices(["AAPL", "MSFT"])


def test_no_shared_dates_is_an_error_not_an_empty_list(downloads):
    downloads({"AAPL": [100.0, np.nan], "MSFT": [np.nan, 201.0]})
    with pytest.raises(HTTPException) as err:
        data_fetcher.fetch_prices(["AAPL", "MSFT"])
    assert err.value.status_code == 400
