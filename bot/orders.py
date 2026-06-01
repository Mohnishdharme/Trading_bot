"""
Order placement orchestration layer.

This module sits between the CLI and the Binance API client.
It accepts validated parameters, delegates to `BinanceFuturesClient`,
and returns a normalized `OrderResult` dataclass for the CLI to display.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Optional

from bot.client import BinanceFuturesClient, BinanceClientError

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────────────────────
# Result dataclass
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class OrderResult:
    """
    Normalized representation of a Binance order response.

    Attributes:
        success:      Whether the order was accepted by Binance.
        order_id:     Binance-assigned order ID (None on failure).
        symbol:       Trading pair.
        side:         'BUY' or 'SELL'.
        order_type:   'MARKET', 'LIMIT', or 'STOP_LIMIT'.
        status:       Binance order status string (e.g. 'NEW', 'FILLED').
        executed_qty: Quantity actually executed.
        avg_price:    Average fill price (may be '0' for unfilled orders).
        error:        Error message if success is False.
        raw:          Full raw Binance response dict.
    """

    success: bool
    order_id: Optional[int] = None
    symbol: str = ""
    side: str = ""
    order_type: str = ""
    status: str = ""
    executed_qty: str = "0"
    avg_price: str = "0"
    error: Optional[str] = None
    raw: dict = field(default_factory=dict)


# ──────────────────────────────────────────────────────────────────────────────
# Public helpers
# ──────────────────────────────────────────────────────────────────────────────


def _parse_response(response: dict, order_type: str) -> OrderResult:
    """Convert a raw Binance futures response dict into an OrderResult."""
    return OrderResult(
        success=True,
        order_id=response.get("orderId"),
        symbol=response.get("symbol", ""),
        side=response.get("side", ""),
        order_type=order_type,
        status=response.get("status", ""),
        executed_qty=response.get("executedQty", "0"),
        avg_price=response.get("avgPrice", response.get("price", "0")),
        raw=response,
    )


# ──────────────────────────────────────────────────────────────────────────────
# Order dispatchers
# ──────────────────────────────────────────────────────────────────────────────


def place_order(
    client: BinanceFuturesClient,
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: Decimal,
    price: Optional[Decimal] = None,
    stop_price: Optional[Decimal] = None,
    time_in_force: str = "GTC",
) -> OrderResult:
    """
    Place a futures order and return a normalized OrderResult.

    Args:
        client:        Authenticated BinanceFuturesClient instance.
        symbol:        Trading pair (e.g. 'BTCUSDT').
        side:          'BUY' or 'SELL'.
        order_type:    'MARKET', 'LIMIT', or 'STOP_LIMIT'.
        quantity:      Order quantity as Decimal.
        price:         Limit price (required for LIMIT / STOP_LIMIT).
        stop_price:    Trigger price (required for STOP_LIMIT).
        time_in_force: 'GTC', 'IOC', or 'FOK' (ignored for MARKET).

    Returns:
        OrderResult with success=True on success or success=False with an
        error message on failure.
    """
    qty_str = str(quantity)
    price_str = str(price) if price is not None else None
    stop_price_str = str(stop_price) if stop_price is not None else None

    try:
        if order_type == "MARKET":
            raw = client.place_market_order(
                symbol=symbol,
                side=side,
                quantity=qty_str,
            )

        elif order_type == "LIMIT":
            if price_str is None:
                raise ValueError("price is required for a LIMIT order.")
            raw = client.place_limit_order(
                symbol=symbol,
                side=side,
                quantity=qty_str,
                price=price_str,
                time_in_force=time_in_force,
            )

        elif order_type == "STOP_LIMIT":
            if price_str is None or stop_price_str is None:
                raise ValueError(
                    "Both price and stop_price are required for a STOP_LIMIT order."
                )
            raw = client.place_stop_limit_order(
                symbol=symbol,
                side=side,
                quantity=qty_str,
                price=price_str,
                stop_price=stop_price_str,
                time_in_force=time_in_force,
            )

        else:
            raise ValueError(f"Unsupported order type: '{order_type}'.")

        result = _parse_response(raw, order_type)
        logger.info(
            "Order placed successfully: id=%s status=%s",
            result.order_id,
            result.status,
        )
        return result

    except (BinanceClientError, ValueError) as exc:
        logger.error("Order placement failed: %s", exc)
        return OrderResult(
            success=False,
            symbol=symbol,
            side=side,
            order_type=order_type,
            error=str(exc),
        )
