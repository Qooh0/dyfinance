"""DuckDB-backed OHLCV cache engine."""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import pandas as pd

from dfinance._constants import ACTION_COLUMNS, ADJ_CLOSE, PRICE_COLUMNS
from dfinance._schema import (
    CREATE_CACHE_META_TABLE,
    CREATE_OHLCV_TABLE,
    CREATE_SCHEMA_VERSION_TABLE,
    SCHEMA_VERSION,
)

_DEFAULT_DB_PATH = Path.home() / ".dfinance" / "cache.duckdb"

# Intervals eligible for caching (daily and above)
CACHEABLE_INTERVALS = frozenset({"1d", "5d", "1wk", "1mo", "3mo"})


class CacheEngine:
    """Manages DuckDB-backed OHLCV cache."""

    _default_instance: CacheEngine | None = None

    def __init__(self, db_path: str | Path | None = None):
        self._db_path = str(db_path or os.environ.get("DFINANCE_DB_PATH", _DEFAULT_DB_PATH))
        Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._con = duckdb.connect(self._db_path)
        self._init_schema()

    @classmethod
    def default(cls) -> CacheEngine:
        if cls._default_instance is None:
            cls._default_instance = cls()
        return cls._default_instance

    @classmethod
    def reset_default(cls, db_path: str | Path | None = None) -> CacheEngine:
        """Reset the default instance (useful for testing)."""
        if cls._default_instance is not None:
            cls._default_instance.close()
        cls._default_instance = cls(db_path)
        return cls._default_instance

    def _init_schema(self) -> None:
        self._con.execute(CREATE_SCHEMA_VERSION_TABLE)
        self._con.execute(CREATE_OHLCV_TABLE)
        self._con.execute(CREATE_CACHE_META_TABLE)
        result = self._con.execute("SELECT MAX(version) FROM schema_version").fetchone()
        if result is None or result[0] is None:
            self._con.execute("INSERT INTO schema_version (version) VALUES (?)", [SCHEMA_VERSION])

    def get_cached_ohlcv(
        self,
        ticker: str,
        interval: str,
        start: pd.Timestamp,
        end: pd.Timestamp,
    ) -> tuple[pd.DataFrame, list[tuple[pd.Timestamp, pd.Timestamp]]]:
        """Return cached data and list of missing date ranges.

        Returns:
            (cached_df, missing_ranges) where missing_ranges is a list of
            (start, end) tuples for ranges not yet in the cache.
        """
        meta = self._con.execute(
            "SELECT cached_from, cached_to FROM cache_meta WHERE ticker = ? AND interval = ?",
            [ticker, interval],
        ).fetchone()

        if meta is None:
            return pd.DataFrame(), [(start, end)]

        cached_from = pd.Timestamp(meta[0]).tz_convert("UTC")
        cached_to = pd.Timestamp(meta[1]).tz_convert("UTC")

        missing: list[tuple[pd.Timestamp, pd.Timestamp]] = []
        query_start = start
        query_end = end

        if start < cached_from:
            missing.append((start, cached_from))
            query_start = cached_from
        if end > cached_to:
            missing.append((cached_to, end))
            query_end = cached_to

        if query_start >= query_end:
            return pd.DataFrame(), missing

        df = self._con.execute(
            """
            SELECT ts, open, high, low, close, adj_close, volume,
                   dividends, stock_splits, capital_gains
            FROM ohlcv
            WHERE ticker = ? AND interval = ? AND ts >= ? AND ts <= ?
            ORDER BY ts
            """,
            [ticker, interval, query_start.to_pydatetime(), query_end.to_pydatetime()],
        ).fetchdf()

        if not df.empty:
            df = self._df_from_duckdb(df)

        return df, missing

    def store_ohlcv(self, ticker: str, interval: str, df: pd.DataFrame) -> None:
        """Store an OHLCV DataFrame into the DuckDB cache."""
        if df.empty:
            return

        df = df.sort_index()
        insert_df = self._df_to_insert_df(ticker, interval, df)

        self._con.register("_insert_buf", insert_df)
        self._con.execute(
            """
            INSERT OR REPLACE INTO ohlcv
            SELECT ticker, interval, ts, open, high, low, close, adj_close,
                   volume, dividends, stock_splits, capital_gains
            FROM _insert_buf
            """,
        )
        self._con.unregister("_insert_buf")

        data_start = pd.Timestamp(df.index.min()).tz_convert("UTC")
        data_end = pd.Timestamp(df.index.max()).tz_convert("UTC")

        self._con.execute(
            """
            INSERT INTO cache_meta (ticker, interval, cached_from, cached_to)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (ticker, interval) DO UPDATE SET
                cached_from = LEAST(cache_meta.cached_from, excluded.cached_from),
                cached_to   = GREATEST(cache_meta.cached_to, excluded.cached_to),
                fetched_at  = now()
            """,
            [ticker, interval, data_start.to_pydatetime(), data_end.to_pydatetime()],
        )

    @staticmethod
    def _df_to_insert_df(ticker: str, interval: str, df: pd.DataFrame) -> pd.DataFrame:
        """Convert a yfinance-style DataFrame to a DuckDB-ready DataFrame for bulk insert."""
        tmp = pd.DataFrame({
            "ticker": ticker,
            "interval": interval,
            "ts": df.index.to_pydatetime(),
            "open": df.get("Open"),
            "high": df.get("High"),
            "low": df.get("Low"),
            "close": df.get("Close"),
            "adj_close": df.get(ADJ_CLOSE),
            "volume": df.get("Volume", pd.Series(0, index=df.index)).fillna(0).astype("int64"),
            "dividends": df.get(ACTION_COLUMNS[0], pd.Series(0.0, index=df.index)).fillna(0.0),
            "stock_splits": df.get(ACTION_COLUMNS[1], pd.Series(0.0, index=df.index)).fillna(0.0),
            "capital_gains": df.get(ACTION_COLUMNS[2], pd.Series(0.0, index=df.index)).fillna(0.0),
        })
        return tmp

    @staticmethod
    def _df_from_duckdb(df: pd.DataFrame) -> pd.DataFrame:
        """Convert DuckDB result back to yfinance-compatible DataFrame format."""
        df = df.rename(columns={
            "ts": "Date",
            "open": PRICE_COLUMNS[0],
            "high": PRICE_COLUMNS[1],
            "low": PRICE_COLUMNS[2],
            "close": PRICE_COLUMNS[3],
            "adj_close": ADJ_CLOSE,
            "volume": "Volume",
            "dividends": ACTION_COLUMNS[0],
            "stock_splits": ACTION_COLUMNS[1],
            "capital_gains": ACTION_COLUMNS[2],
        })
        df = df.set_index("Date")
        df.index = pd.DatetimeIndex(df.index, name="Date")
        if df.index.tz is None:
            df.index = df.index.tz_localize("UTC")
        df["Volume"] = df["Volume"].astype("int64")
        return df

    def close(self) -> None:
        self._con.close()
