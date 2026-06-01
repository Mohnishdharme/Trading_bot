"""
Binance Futures Testnet (USDT-M) client wrapper.

Wraps the python-binance `Client` to target the Futures Testnet endpoints.
All raw Binance API calls live here; the rest of the codebase must NOT
import `binance` directly.
"""

from __future__ import annotations

import logging
import os
from typing import Any

try:
    from dotenv import load_dotenv
    load_dotenv()  # loads .env from the project root (or any parent directory)
except ImportError:
    pass  # python-dotenv not installed; fall back to plain env vars

from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException

logger = logging.getLogger(__name__)

# Binance Futures Testnet base URLs
_FUTURES_TESTNET_BASE_URL = "https://testnet.binancefuture.com"


class BinanceClientError(Exception):
    """Raised when the Binance API returns an error we want to surface."""


class BinanceFuturesClient:
    """
    Thin wrapper around python-binance's Client, pre-configured for the
    USDT-M Futures Testnet.

    Credentials are read from environment variables:
        BINANCE_TESTNET_API_KEY    – your testnet API key
        BINANCE_TESTNET_API_SECRET – your testnet API secret

    Alternatively pass them explicitly to the constructor.
    """

    def __init__(
        self,
        api_key: str | None = None,
        api_secret: str | None = None,
    ) -> None:
        resolved_key = api_key or os.environ.get("BINANCE_TESTNET_API_KEY", "")
        resolved_secret = api_secret or os.environ.get("BINANCE_TESTNET_API_SECRET", "")

        if not resolved_key or not resolved_secret:
            raise BinanceClientError(
                "API credentials are missing.\n"
                "Set BINANCE_TESTNET_API_KEY and BINANCE_TESTNET_API_SECRET "
                "environment variables, or pass them explicitly."
            )

        self._client = Client(
            api_key=resolved_key,
            api_secret=resolved_secret,
            testnet=True,
        )
        # Override futures testnet URL explicitly to be safe
        self._client.FUTURES_URL = f"{_FUTURES_TESTNET_BASE_URL}/fapi"
        logger.debug("BinanceFuturesClient initialised (testnet=True).")

    # ──────────────────────────────────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _call(self, method_name: str, **kwargs: Any) -> dict:
        """
        Delegate a call to the underlying python-binance client method and
        translate Binance exceptions into BinanceClientError.
        """
        method = getattr(self._client, method_name)
        try:
            response: dict = method(**kwargs)
            logger.debug("API call '%s' succeeded: %s", method_name, response)
            return response
        except BinanceAPIException as exc:
            msg = f"Binance API error [{exc.status_code}] {exc.code}: {exc.message}"
            logger.error(msg)
            raise BinanceClientError(msg) from exc
        except BinanceRequestException as exc:
            msg = f"Binance request error: {exc.message}"
            logger.error(msg)
            raise BinanceClientError(msg) from exc

    # ──────────────────────────────────────────────────────────────────────────
    # Public API surface
    # ──────────────────────────────────────────────────────────────────────────

    def place_market_order(
        self,
        *,
        symbol: str,
        side: str,
        quantity: str,
    ) -> dict:
        """
        Place a MARKET order on Futures Testnet.

        Args:
            symbol:   Trading pair, e.g. 'BTCUSDT'.
            side:     'BUY' or 'SELL'.
            quantity: Order quantity as a string (Decimal-safe).

        Returns:
            Raw Binance order response dict.
        """
        logger.info(
            "Placing MARKET %s order: symbol=%s qty=%s", side, symbol, quantity
        )
        return self._call(
            "futures_create_order",
            symbol=symbol,
            side=side,
            type="MARKET",
            quantity=quantity,
        )

    def place_limit_order(
        self,
        *,
        symbol: str,
        side: str,
        quantity: str,
        price: str,
        time_in_force: str = "GTC",
    ) -> dict:
        """
        Place a LIMIT order on Futures Testnet.

        Args:
            symbol:        Trading pair.
            side:          'BUY' or 'SELL'.
            quantity:      Order quantity.
            price:         Limit price.
            time_in_force: 'GTC' (default), 'IOC', or 'FOK'.

        Returns:
            Raw Binance order response dict.
        """
        logger.info(
            "Placing LIMIT %s order: symbol=%s qty=%s price=%s tif=%s",
            side, symbol, quantity, price, time_in_force,
        )
        return self._call(
            "futures_create_order",
            symbol=symbol,
            side=side,
            type="LIMIT",
            quantity=quantity,
            price=price,
            timeInForce=time_in_force,
        )

    def place_stop_limit_order(
        self,
        *,
        symbol: str,
        side: str,
        quantity: str,
        price: str,
        stop_price: str,
        time_in_force: str = "GTC",
    ) -> dict:
        """
        Place a STOP / Stop-Limit order on Futures Testnet.

        The order is triggered when the market price crosses `stop_price`,
        then placed as a limit order at `price`.

        Args:
            symbol:        Trading pair.
            side:          'BUY' or 'SELL'.
            quantity:      Order quantity.
            price:         Limit price (executed price when triggered).
            stop_price:    Trigger price.
            time_in_force: 'GTC' (default), 'IOC', or 'FOK'.

        Returns:
            Raw Binance order response dict.
        """
        logger.info(
            "Placing STOP_LIMIT %s order: symbol=%s qty=%s price=%s stopPrice=%s",
            side, symbol, quantity, price, stop_price,
        )
        return self._call(
            "futures_create_order",
            symbol=symbol,
            side=side,
            type="STOP",           # Binance Futures uses "STOP" for stop-limit
            quantity=quantity,
            price=price,
            stopPrice=stop_price,
            timeInForce=time_in_force,
        )

    def get_open_orders(self, symbol: str | None = None) -> list[dict]:
        """Return all open futures orders, optionally filtered by symbol."""
        kwargs: dict = {}
        if symbol:
            kwargs["symbol"] = symbol
        return self._call("futures_get_open_orders", **kwargs)

    def cancel_order(self, *, symbol: str, order_id: int) -> dict:
        """Cancel a futures order by its orderId."""
        return self._call(
            "futures_cancel_order", symbol=symbol, orderId=order_id
        )
