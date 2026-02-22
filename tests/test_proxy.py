"""Tests for transparent delegation and fallback to yfinance."""

import pytest


class TestModuleLevelFallback:
    def test_module_has_ticker(self):
        import dfinance

        assert hasattr(dfinance, "Ticker")

    def test_module_has_tickers(self):
        import dfinance

        assert hasattr(dfinance, "Tickers")

    def test_module_has_download(self):
        import dfinance

        assert hasattr(dfinance, "download")

    def test_module_has_version(self):
        import dfinance

        assert hasattr(dfinance, "__version__")
        assert isinstance(dfinance.__version__, str)

    def test_module_fallback_search(self):
        """Search class should be accessible via __getattr__ fallback."""
        import dfinance
        import yfinance

        assert dfinance.Search is yfinance.Search

    def test_module_fallback_equity_query(self):
        import dfinance
        import yfinance

        assert dfinance.EquityQuery is yfinance.EquityQuery

    def test_module_fallback_enable_debug_mode(self):
        import dfinance

        assert callable(dfinance.enable_debug_mode)

    def test_module_fallback_nonexistent_raises(self):
        import dfinance

        with pytest.raises(AttributeError, match="no attribute"):
            _ = dfinance.this_does_not_exist_at_all

    def test_all_yfinance_all_accessible(self):
        """Every name in yfinance.__all__ should be accessible through dfinance."""
        import dfinance
        import yfinance

        for name in yfinance.__all__:
            assert hasattr(dfinance, name), f"dfinance missing yfinance.__all__ member: {name}"


class TestTickerProxy:
    def test_ticker_repr(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert "dfinance" in repr(t)
        assert "AAPL" in repr(t)

    def test_ticker_has_history_method(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "history")
        assert callable(t.history)

    def test_ticker_delegates_ticker_property(self):
        """The .ticker property should be delegated to yfinance Ticker."""
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert t.ticker == "AAPL"

    def test_ticker_delegates_info(self):
        """info attribute should be accessible (lazy, no network call at access time)."""
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "info")

    def test_ticker_delegates_dividends(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "dividends")

    def test_ticker_delegates_splits(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "splits")

    def test_ticker_delegates_actions_attr(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "actions")

    def test_ticker_delegates_income_stmt(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "income_stmt")

    def test_ticker_delegates_balance_sheet(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "balance_sheet")

    def test_ticker_delegates_cash_flow(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "cash_flow")

    def test_ticker_delegates_options(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "options")

    def test_ticker_delegates_option_chain(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "option_chain")
        assert callable(t.option_chain)

    def test_ticker_delegates_recommendations(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "recommendations")

    def test_ticker_delegates_calendar(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "calendar")

    def test_ticker_delegates_fast_info(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "fast_info")

    def test_ticker_delegates_news(self):
        import dfinance

        t = dfinance.Ticker("AAPL")
        assert hasattr(t, "news")


class TestTickersProxy:
    def test_tickers_repr(self):
        import dfinance

        t = dfinance.Tickers("AAPL MSFT")
        assert "dfinance" in repr(t)

    def test_tickers_symbols(self):
        import dfinance

        t = dfinance.Tickers("AAPL MSFT")
        assert set(t.symbols) == {"AAPL", "MSFT"}

    def test_tickers_has_individual_tickers(self):
        import dfinance

        t = dfinance.Tickers("AAPL MSFT")
        assert "AAPL" in t.tickers
        assert "MSFT" in t.tickers
        # Individual tickers should be dfinance.Ticker instances
        from dfinance._ticker import Ticker

        assert isinstance(t.tickers["AAPL"], Ticker)

    def test_tickers_has_history_method(self):
        import dfinance

        t = dfinance.Tickers("AAPL MSFT")
        assert hasattr(t, "history")
        assert callable(t.history)

    def test_tickers_has_download_method(self):
        import dfinance

        t = dfinance.Tickers("AAPL MSFT")
        assert hasattr(t, "download")
        assert callable(t.download)
