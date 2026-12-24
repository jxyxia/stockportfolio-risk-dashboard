import time

import yfinance as yf
import pandas as pd
from fastapi import HTTPException

DOWNLOAD_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 1


def _download_closes(tickers: list[str], period: str) -> pd.DataFrame:
    data = yf.download(tickers, period=period)["Close"]
    if isinstance(data, pd.Series):
        data = data.to_frame(name=tickers[0])
    return data


def _tickers_without_prices(data: pd.DataFrame, tickers: list[str]) -> list[str]:
    # yfinance keeps a failed ticker as an all-NaN column instead of raising.
    return [t for t in tickers if t not in data.columns or data[t].isna().all()]


def fetch_prices(tickers: list[str], period: str = "1y") -> pd.DataFrame:
    """Fetch historical closing prices for given tickers."""
    for attempt in range(DOWNLOAD_ATTEMPTS):
        if attempt:
            time.sleep(RETRY_DELAY_SECONDS)
        data = _download_closes(tickers, period)
        missing = _tickers_without_prices(data, tickers)
        if not missing:
            break

    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"No price data found for: {', '.join(missing)}. "
                   "Check for typos or delisted symbols, or try again in a moment."
        )

    prices = data.dropna()
    if prices.empty:
        raise HTTPException(
            status_code=400,
            detail=f"No dates where all of these have prices: {', '.join(tickers)}."
        )
    return prices
