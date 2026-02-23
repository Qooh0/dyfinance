"""Cached drop-in replacement for yfinance.download()."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from dfinance._constants import CACHEABLE_INTERVALS


def download(
    tickers: str | list[str],
    start: str | datetime | None = None,
    end: str | datetime | None = None,
    actions: bool = False,
    threads: bool | int = True,
    ignore_tz: bool | None = None,
    group_by: str = "column",
    auto_adjust: bool = True,
    back_adjust: bool = False,
    repair: bool = False,
    keepna: bool = False,
    progress: bool = True,
    period: str | None = None,
    interval: str = "1d",
    prepost: bool = False,
    rounding: bool = False,
    timeout: float = 10,
    session: Any = None,
    multi_level_index: bool = True,
) -> pd.DataFrame | None:
    """Cached drop-in replacement for yfinance.download().

    For cacheable daily intervals, fetches per-ticker via dfinance.Ticker.history()
    to leverage the DuckDB cache. For intraday or non-cacheable configurations,
    falls through to yfinance.download() directly.
    """
    if interval.lower() not in CACHEABLE_INTERVALS:
        import yfinance

        result: pd.DataFrame = yfinance.download(
            tickers, start=start, end=end, actions=actions, threads=threads,
            ignore_tz=ignore_tz, group_by=group_by, auto_adjust=auto_adjust,
            back_adjust=back_adjust, repair=repair, keepna=keepna,
            progress=progress, period=period, interval=interval,
            prepost=prepost, rounding=rounding, timeout=timeout,
            session=session, multi_level_index=multi_level_index,
        )
        return result

    # Normalize ticker list
    if isinstance(tickers, str):
        ticker_list = tickers.replace(",", " ").split()
    elif isinstance(tickers, (list, set, tuple)):
        ticker_list = list(tickers)
    else:
        ticker_list = [str(tickers)]

    ticker_list = sorted(set(t.upper() for t in ticker_list))

    # Fetch each ticker through cache
    from dfinance._ticker import Ticker

    dfs: dict[str, pd.DataFrame] = {}
    for symbol in ticker_list:
        t = Ticker(symbol, session=session)
        df = t.history(
            period=period, interval=interval, start=start, end=end,
            prepost=prepost, actions=actions, auto_adjust=auto_adjust,
            back_adjust=back_adjust, repair=repair, keepna=keepna,
            rounding=rounding, timeout=timeout,
        )
        dfs[symbol] = df

    if ignore_tz is None:
        ignore_tz = interval[-1] not in ("m", "h")

    if ignore_tz:
        for tkr in dfs:
            if dfs[tkr] is not None and not dfs[tkr].empty:
                idx = dfs[tkr].index
                if isinstance(idx, pd.DatetimeIndex) and idx.tz is not None:
                    dfs[tkr].index = idx.tz_localize(None)

    if len(ticker_list) == 1 and not multi_level_index:
        result = dfs[ticker_list[0]]
        result.index.name = "Date"
        return result

    data = pd.concat(
        dfs.values(), axis=1, sort=True,
        keys=dfs.keys(), names=["Ticker", "Price"],
    )

    if group_by == "column" and isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.swaplevel(0, 1)
        data = data.sort_index(level=0, axis=1)

    data.index.name = "Date"
    return data
