# dfinance

Drop-in replacement for [yfinance](https://github.com/ranaroussi/yfinance) with DuckDB OHLCV caching.

```python
# Change just this one line
import dfinance as yf

ticker = yf.Ticker("AAPL")
df = ticker.history(period="1mo")  # cached transparently
```

## Features

- **100% yfinance-compatible** -- same API signatures, defaults, and output structures
- **Transparent DuckDB caching** -- daily+ OHLCV data is cached locally; redundant fetches are eliminated
- **Full fallback** -- any attribute or method not overridden by dfinance is delegated to yfinance
- **Spot-check validation** -- stale cache is automatically verified against fresh data and corrected if needed

## Installation

```bash
pip install dfinance
```

Requires Python >= 3.12.

## Quick Start

```python
import dfinance as yf

# Single ticker
aapl = yf.Ticker("AAPL")
hist = aapl.history(period="6mo")           # first call fetches, subsequent calls use cache
info = aapl.info                            # delegated to yfinance

# Multiple tickers
data = yf.download(["AAPL", "MSFT"], period="1mo")

# All yfinance features work as-is
aapl.dividends
aapl.financials
aapl.options
```

## Cached Intervals

| Cached (DuckDB)                    | Passthrough (yfinance direct)                 |
|------------------------------------|-----------------------------------------------|
| `1d`, `5d`, `1wk`, `1mo`, `3mo`   | `1m`, `2m`, `5m`, `15m`, `30m`, `60m`, `90m`, `1h` |

## Configuration

| Environment Variable       | Default                        | Description                   |
|----------------------------|--------------------------------|-------------------------------|
| `DFINANCE_DB_PATH`         | `~/.dfinance/cache.duckdb`     | Cache database file path      |
| `DFINANCE_STALE_HOURS`     | `6`                            | Hours before spot-check fires |

## Cache Management

```python
import dfinance as yf

# Clear cache for a specific ticker
yf.Ticker("AAPL").clear_cache()        # all intervals
yf.Ticker("AAPL").clear_cache("1d")    # daily only
```

## Development

```bash
pip install -e ".[dev]"

make test        # offline tests
make test-live   # live yfinance comparison tests (network required)
make lint        # ruff check
make typecheck   # mypy strict
make clean       # remove caches and build artifacts
```

## License

Apache-2.0
