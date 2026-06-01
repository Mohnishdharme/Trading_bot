"""
Trading Bot — CLI entry point.

Usage examples
--------------
# Market buy
python cli.py place --symbol BTCUSDT --side BUY --type MARKET --qty 0.01

# Limit sell
python cli.py place --symbol ETHUSDT --side SELL --type LIMIT --qty 0.1 --price 3500

# Stop-limit buy  (trigger at 62000, limit at 62100)
python cli.py place --symbol BTCUSDT --side BUY --type STOP_LIMIT \\
    --qty 0.01 --price 62100 --stop-price 62000

# Override credentials inline (not recommended; use env vars instead)
python cli.py place --symbol BTCUSDT --side BUY --type MARKET --qty 0.01 \\
    --api-key YOUR_KEY --api-secret YOUR_SECRET
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from typing import Optional

from bot.client import BinanceFuturesClient, BinanceClientError
from bot.interactive import run_interactive
from bot.logging_config import setup_logging
from bot.orders import place_order, OrderResult
from bot.validators import validate_all


# ──────────────────────────────────────────────────────────────────────────────
# Display helpers
# ──────────────────────────────────────────────────────────────────────────────

# ANSI helpers (graceful fallback on non-TTY)
def _ansi(code: str) -> str:
    return code if sys.stdout.isatty() else ""


BOLD    = _ansi("\033[1m")
DIM     = _ansi("\033[2m")
GREEN   = _ansi("\033[32m")
RED     = _ansi("\033[31m")
YELLOW  = _ansi("\033[33m")
CYAN    = _ansi("\033[36m")
MAGENTA = _ansi("\033[35m")
RESET   = _ansi("\033[0m")

DIVIDER = f"{DIM}{'─' * 60}{RESET}"


def _header(title: str) -> None:
    print(f"\n{BOLD}{CYAN}{title}{RESET}")
    print(DIVIDER)


def _kv(key: str, value: str, color: str = "") -> None:
    print(f"  {BOLD}{key:<20}{RESET}{color}{value}{RESET}")


def print_request_summary(params: dict) -> None:
    """Print a table summarizing the order request."""
    _header(">>  ORDER REQUEST SUMMARY")
    _kv("Symbol",     params["symbol"],     CYAN)
    _kv("Side",       params["side"],       GREEN if params["side"] == "BUY" else RED)
    _kv("Order Type", params["order_type"], YELLOW)
    _kv("Quantity",   str(params["quantity"]))
    if params.get("price"):
        _kv("Limit Price", str(params["price"]))
    if params.get("stop_price"):
        _kv("Stop Price", str(params["stop_price"]))
    print(DIVIDER)


def print_order_result(result: OrderResult) -> None:
    """Print the Binance order response in a readable format."""
    if result.success:
        _header("OK  ORDER RESPONSE")
        _kv("Order ID",     str(result.order_id))
        _kv("Status",       result.status,       GREEN)
        _kv("Executed Qty", result.executed_qty)
        avg = result.avg_price
        _kv("Avg Price",    avg if avg and avg != "0" else "—  (not yet filled)")
        print(DIVIDER)

        # Raw response (collapsed)
        print(f"\n{DIM}Full response:{RESET}")
        for k, v in result.raw.items():
            print(f"  {DIM}{k:<22}{RESET}{v}")
        print()
        print(f"{BOLD}{GREEN}[SUCCESS] Order placed successfully.{RESET}\n")
    else:
        _header("!!  ORDER FAILED")
        _kv("Reason", result.error or "Unknown error", RED)
        print(DIVIDER)
        print(f"\n{BOLD}{RED}[FAILED] Failed to place order.{RESET}\n")


# ──────────────────────────────────────────────────────────────────────────────
# Argument parser
# ──────────────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description=textwrap.dedent("""\
            Binance Futures Testnet (USDT-M) trading bot.
            Supports MARKET, LIMIT, and STOP_LIMIT orders.

            Run with no arguments to launch the interactive menu.
        """),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Environment variables (preferred over inline flags):
              BINANCE_TESTNET_API_KEY      Your Binance Futures Testnet API key
              BINANCE_TESTNET_API_SECRET   Your Binance Futures Testnet API secret

            Examples:
              Interactive mode (default when no args given):
                python cli.py

              Market buy:
                python cli.py place --symbol BTCUSDT --side BUY --type MARKET --qty 0.01

              Limit sell:
                python cli.py place --symbol ETHUSDT --side SELL --type LIMIT --qty 0.1 --price 3500

              Stop-limit buy:
                python cli.py place --symbol BTCUSDT --side BUY --type STOP_LIMIT \\
                    --qty 0.01 --price 62100 --stop-price 62000
        """),
    )

    # required=False so running with no args falls through to interactive mode
    subparsers = parser.add_subparsers(dest="command")

    # ── interactive sub-command ──────────────────────────────────────────────
    subparsers.add_parser(
        "interactive",
        help="Launch the interactive guided menu (default when no args given).",
    )

    # ── place sub-command ────────────────────────────────────────────────────
    place = subparsers.add_parser(
        "place",
        help="Place a new futures order.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    place.add_argument(
        "--symbol", "-s",
        required=True,
        metavar="SYMBOL",
        help="Trading pair, e.g. BTCUSDT.",
    )
    place.add_argument(
        "--side",
        required=True,
        choices=["BUY", "SELL"],
        metavar="SIDE",
        help="Order side: BUY or SELL.",
    )
    place.add_argument(
        "--type", "-t",
        dest="order_type",
        required=True,
        choices=["MARKET", "LIMIT", "STOP_LIMIT"],
        metavar="TYPE",
        help="Order type: MARKET, LIMIT, or STOP_LIMIT.",
    )
    place.add_argument(
        "--qty", "-q",
        required=True,
        metavar="QTY",
        help="Order quantity (e.g. 0.01).",
    )
    place.add_argument(
        "--price", "-p",
        default=None,
        metavar="PRICE",
        help="Limit price. Required for LIMIT and STOP_LIMIT.",
    )
    place.add_argument(
        "--stop-price",
        default=None,
        metavar="STOP_PRICE",
        help="Trigger (stop) price. Required for STOP_LIMIT.",
    )
    place.add_argument(
        "--tif",
        default="GTC",
        choices=["GTC", "IOC", "FOK"],
        metavar="TIF",
        help="Time-in-force for LIMIT / STOP_LIMIT (default: GTC).",
    )
    place.add_argument(
        "--api-key",
        default=None,
        metavar="KEY",
        help="Binance Testnet API key (overrides env var).",
    )
    place.add_argument(
        "--api-secret",
        default=None,
        metavar="SECRET",
        help="Binance Testnet API secret (overrides env var).",
    )
    place.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: INFO).",
    )

    return parser


# ──────────────────────────────────────────────────────────────────────────────
# Command handlers
# ──────────────────────────────────────────────────────────────────────────────

def handle_place(args: argparse.Namespace) -> int:
    """Handle the `place` sub-command. Returns an exit code."""

    # 1. Validate all inputs
    try:
        params = validate_all(
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.qty,
            price=args.price,
            stop_price=args.stop_price,
        )
    except ValueError as exc:
        print(f"\n{RED}{BOLD}Validation error:{RESET} {exc}\n", file=sys.stderr)
        return 1

    # 2. Show the user what we're about to send
    print_request_summary(params)

    # 3. Build the client
    try:
        client = BinanceFuturesClient(
            api_key=args.api_key,
            api_secret=args.api_secret,
        )
    except BinanceClientError as exc:
        print(f"\n{RED}{BOLD}Client error:{RESET} {exc}\n", file=sys.stderr)
        return 1

    # 4. Place the order
    result = place_order(
        client,
        symbol=params["symbol"],
        side=params["side"],
        order_type=params["order_type"],
        quantity=params["quantity"],
        price=params.get("price"),
        stop_price=params.get("stop_price"),
        time_in_force=args.tif,
    )

    # 5. Display the result
    print_order_result(result)

    return 0 if result.success else 1


# ──────────────────────────────────────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    # Initialise logging before anything else
    log_level = getattr(args, "log_level", "INFO")
    setup_logging(level=log_level)

    # Default to interactive mode when no subcommand is given
    if not args.command or args.command == "interactive":
        run_interactive()
    elif args.command == "place":
        sys.exit(handle_place(args))
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
