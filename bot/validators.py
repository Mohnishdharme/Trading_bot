"""
Input validation for CLI parameters.

All public functions raise ValueError with a human-readable message on failure
so the CLI layer can catch them and print a clean error without a traceback.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

# ──────────────────────────────────────────────────────────────────────────────
# Constants
# ──────────────────────────────────────────────────────────────────────────────

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_LIMIT"}


# ──────────────────────────────────────────────────────────────────────────────
# Public validators
# ──────────────────────────────────────────────────────────────────────────────


def validate_symbol(symbol: str) -> str:
    """
    Normalize and basic-validate a trading symbol.

    Rules:
    - Must be a non-empty alphanumeric string.
    - Converted to upper-case.

    Returns the normalized symbol.
    """
    if not symbol:
        raise ValueError("Symbol cannot be empty.")
    cleaned = symbol.strip().upper()
    if not cleaned.isalnum():
        raise ValueError(
            f"Invalid symbol '{cleaned}'. Only letters and digits are allowed "
            "(e.g. BTCUSDT)."
        )
    return cleaned


def validate_side(side: str) -> str:
    """
    Validate order side.

    Returns the upper-cased side string ('BUY' or 'SELL').
    """
    normalized = side.strip().upper()
    if normalized not in VALID_SIDES:
        raise ValueError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(VALID_SIDES))}."
        )
    return normalized


def validate_order_type(order_type: str) -> str:
    """
    Validate order type.

    Returns the upper-cased order type string.
    """
    normalized = order_type.strip().upper()
    if normalized not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Invalid order type '{order_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )
    return normalized


def validate_quantity(quantity: str | float) -> Decimal:
    """
    Validate and convert quantity.

    Returns a positive Decimal.
    """
    try:
        qty = Decimal(str(quantity))
    except InvalidOperation:
        raise ValueError(f"Invalid quantity '{quantity}'. Must be a numeric value.")
    if qty <= 0:
        raise ValueError(f"Quantity must be greater than zero, got {qty}.")
    return qty


def validate_price(price: Optional[str | float], *, required: bool = False) -> Optional[Decimal]:
    """
    Validate and convert a price value.

    Args:
        price:    The price to validate (may be None).
        required: If True, raises ValueError when price is None or empty.

    Returns a positive Decimal or None if price is not provided and not required.
    """
    if price is None or str(price).strip() == "":
        if required:
            raise ValueError("Price is required for this order type.")
        return None
    try:
        p = Decimal(str(price))
    except InvalidOperation:
        raise ValueError(f"Invalid price '{price}'. Must be a numeric value.")
    if p <= 0:
        raise ValueError(f"Price must be greater than zero, got {p}.")
    return p


def validate_stop_price(
    stop_price: Optional[str | float],
    side: str,
    limit_price: Decimal,
    *,
    required: bool = False,
) -> Optional[Decimal]:
    """
    Validate the stop (trigger) price for a STOP_LIMIT order.

    Rules:
    - BUY  stop-limit: stop_price < limit_price  (trigger is below the limit)
    - SELL stop-limit: stop_price > limit_price  (trigger is above the limit)

    Returns a positive Decimal or None.
    """
    sp = validate_price(stop_price, required=required)
    if sp is None:
        return None

    if side == "BUY" and sp >= limit_price:
        raise ValueError(
            f"For a BUY stop-limit order, stop price ({sp}) must be less than "
            f"the limit price ({limit_price})."
        )
    if side == "SELL" and sp <= limit_price:
        raise ValueError(
            f"For a SELL stop-limit order, stop price ({sp}) must be greater than "
            f"the limit price ({limit_price})."
        )
    return sp


def validate_all(
    *,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: Optional[str | float] = None,
    stop_price: Optional[str | float] = None,
) -> dict:
    """
    Run all validators and return a clean params dict.

    Raises ValueError with a descriptive message on any validation failure.

    Returns:
        {
            "symbol":     str,
            "side":       str,
            "order_type": str,
            "quantity":   Decimal,
            "price":      Decimal | None,
            "stop_price": Decimal | None,
        }
    """
    v_symbol     = validate_symbol(symbol)
    v_side       = validate_side(side)
    v_order_type = validate_order_type(order_type)
    v_quantity   = validate_quantity(quantity)

    price_required     = v_order_type in ("LIMIT", "STOP_LIMIT")
    stop_price_required = v_order_type == "STOP_LIMIT"

    v_price = validate_price(price, required=price_required)

    v_stop_price = None
    if v_order_type == "STOP_LIMIT":
        v_stop_price = validate_stop_price(
            stop_price, v_side, v_price, required=stop_price_required  # type: ignore[arg-type]
        )

    return {
        "symbol":     v_symbol,
        "side":       v_side,
        "order_type": v_order_type,
        "quantity":   v_quantity,
        "price":      v_price,
        "stop_price": v_stop_price,
    }
