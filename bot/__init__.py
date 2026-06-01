"""
Trading Bot package.

Public surface re-exported for convenience:
    from bot import BinanceFuturesClient, place_order, OrderResult, validate_all
"""

from bot.client import BinanceFuturesClient, BinanceClientError
from bot.orders import place_order, OrderResult
from bot.validators import validate_all

__all__ = [
    "BinanceFuturesClient",
    "BinanceClientError",
    "place_order",
    "OrderResult",
    "validate_all",
]
