"""Ticker proxy class with DuckDB OHLCV caching."""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd
import yfinance

from dfinance._cache import CACHEABLE_INTERVALS, CacheEngine
from dfinance._constants import (
    ACTION_COLUMNS,
    ADJ_CLOSE,
    PRICE_COLUMNS,
    PRICE_COLUMNS_WITH_ADJ,
)


class Ticker:
    """Drop-in replacement for yfinance.Ticker with DuckDB OHLCV caching."""

    def __init__(self, ticker: str, session=None):
        self._yf_ticker = yfinance.Ticker(ticker, session=session)
        self._cache = CacheEngine.default()

    def __repr__(self) -> str:
        return f"dfinance.Ticker object <{self._yf_ticker.ticker}>"

    def __getattr__(self, name: str):
        """Delegate everything except history() to the underlying yfinance Ticker."""
        return getattr(self._yf_ticker, name)

    def history(
        self,
        period: str | None = None,
        interval: str = "1d",
        start: str | datetime | None = None,
        end: str | datetime | None = None,
        prepost: bool = False,
        actions: bool = True,
        auto_adjust: bool = True,
        back_adjust: bool = False,
        repair: bool = False,
        keepna: bool = False,
        rounding: bool = False,
        timeout: float = 10,
        raise_errors: bool = False,
    ) -> pd.DataFrame:
        """Cached version of yfinance Ticker.history().

        Only caches daily-or-above interval data.
        All other configurations (intraday, prepost) fall through to yfinance.
        """
        if not self._is_cacheable(interval):
            return self._yf_ticker.history(
                period=period, interval=interval, start=start, end=end,
                prepost=prepost, actions=actions, auto_adjust=auto_adjust,
                back_adjust=back_adjust, repair=repair, keepna=keepna,
                rounding=rounding, timeout=timeout, raise_errors=raise_errors,
            )

        ticker_symbol = self._yf_ticker.ticker
        resolved_start, resolved_end = self._resolve_date_range(period, start, end)

        cached_df, missing_ranges = self._cache.get_cached_ohlcv(
            ticker_symbol, interval, resolved_start, resolved_end,
        )

        if missing_ranges:
            for fetch_start, fetch_end in missing_ranges:
                fresh_df = self._yf_ticker.history(
                    start=fetch_start.strftime("%Y-%m-%d"),
                    end=fetch_end.strftime("%Y-%m-%d"),
                    interval=interval,
                    prepost=False,
                    actions=True,
                    auto_adjust=False,
                    back_adjust=False,
                    repair=repair,
                    keepna=False,
                    rounding=False,
                    timeout=timeout,
                    raise_errors=raise_errors,
                )
                if not fresh_df.empty:
                    self._cache.store_ohlcv(ticker_symbol, interval, fresh_df)

            cached_df, _ = self._cache.get_cached_ohlcv(
                ticker_symbol, interval, resolved_start, resolved_end,
            )

        return self._apply_post_processing(
            cached_df,
            actions=actions,
            auto_adjust=auto_adjust,
            back_adjust=back_adjust,
            keepna=keepna,
            rounding=rounding,
        )

    @staticmethod
    def _is_cacheable(interval: str) -> bool:
        return interval.lower() in CACHEABLE_INTERVALS

    @staticmethod
    def _resolve_date_range(
        period: str | None,
        start: str | datetime | None,
        end: str | datetime | None,
    ) -> tuple[pd.Timestamp, pd.Timestamp]:
        """Convert period/start/end into concrete UTC timestamps."""
        now = pd.Timestamp.now("UTC").normalize() + pd.Timedelta(days=1)

        if start is not None:
            ts_start = pd.Timestamp(start, tz="UTC")
            ts_end = pd.Timestamp(end, tz="UTC") if end is not None else now
            return ts_start, ts_end

        if end is not None:
            p = period or "1mo"
            delta = _period_to_timedelta(p)
            ts_end = pd.Timestamp(end, tz="UTC")
            return ts_end - delta, ts_end

        if period is not None:
            if period.lower() == "max":
                return pd.Timestamp("1900-01-01", tz="UTC"), now
            delta = _period_to_timedelta(period)
            return now - delta, now

        # Default: 1mo
        delta = _period_to_timedelta("1mo")
        return now - delta, now

    @staticmethod
    def _apply_post_processing(
        df: pd.DataFrame,
        *,
        actions: bool,
        auto_adjust: bool,
        back_adjust: bool,
        keepna: bool,
        rounding: bool,
    ) -> pd.DataFrame:
        """Apply adjustments and filtering on cached raw data."""
        if df.empty:
            return df

        result = df.copy()

        if auto_adjust and ADJ_CLOSE in result.columns:
            result = Ticker._apply_auto_adjust(result)
        elif back_adjust and ADJ_CLOSE in result.columns:
            result = Ticker._apply_back_adjust(result)

        if rounding:
            result = Ticker._apply_rounding(result)

        if not actions:
            result = result.drop(columns=list(ACTION_COLUMNS), errors="ignore")

        if not keepna:
            result = Ticker._drop_empty_rows(result)

        return result

    @staticmethod
    def _apply_auto_adjust(df: pd.DataFrame) -> pd.DataFrame:
        """Adjust OHLC prices using Adj Close / Close ratio and drop Adj Close."""
        ratio = df[ADJ_CLOSE] / df["Close"]
        for col in PRICE_COLUMNS:
            if col in df.columns:
                df[col] = df[col] * ratio
        return df.drop(columns=[ADJ_CLOSE], errors="ignore")

    @staticmethod
    def _apply_back_adjust(df: pd.DataFrame) -> pd.DataFrame:
        """Back-adjust OHLC prices using cumulative ratio and drop Adj Close."""
        ratio = df[ADJ_CLOSE] / df["Close"]
        cumulative = ratio / ratio.iloc[-1]
        for col in PRICE_COLUMNS:
            if col in df.columns:
                df[col] = df[col] * cumulative
        return df.drop(columns=[ADJ_CLOSE], errors="ignore")

    @staticmethod
    def _apply_rounding(df: pd.DataFrame) -> pd.DataFrame:
        """Round price columns to 2 decimal places."""
        price_cols = [c for c in PRICE_COLUMNS_WITH_ADJ if c in df.columns]
        df[price_cols] = np.round(df[price_cols], 2)
        return df

    @staticmethod
    def _drop_empty_rows(df: pd.DataFrame) -> pd.DataFrame:
        """Remove rows where all data columns are 0 or NaN."""
        data_cols = [c for c in df.columns if c not in ("Repaired?",)]
        mask = (df[data_cols].isna() | (df[data_cols] == 0)).all(axis=1)
        return df[~mask]


def _period_to_timedelta(period: str) -> pd.Timedelta:
    """Convert a yfinance period string to a pandas Timedelta."""
    period = period.lower()
    mapping = {
        "1d": pd.Timedelta(days=1),
        "5d": pd.Timedelta(days=5),
        "1mo": pd.DateOffset(months=1),
        "3mo": pd.DateOffset(months=3),
        "6mo": pd.DateOffset(months=6),
        "1y": pd.DateOffset(years=1),
        "2y": pd.DateOffset(years=2),
        "5y": pd.DateOffset(years=5),
        "10y": pd.DateOffset(years=10),
        "ytd": pd.Timestamp.now("UTC") - pd.Timestamp(f"{pd.Timestamp.now().year}-01-01", tz="UTC"),
    }
    if period in mapping:
        result = mapping[period]
        if isinstance(result, pd.DateOffset):
            return result
        return result
    raise ValueError(f"Unknown period: {period!r}")
