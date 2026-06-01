"""
Interactive TUI layer for the trading bot.

Provides a guided, menu-driven experience for placing Futures Testnet orders.
No external dependencies — uses only the Python standard library + bot internals.
"""

from __future__ import annotations

import os
import sys
import time
from decimal import Decimal
from typing import Optional

from bot.client import BinanceFuturesClient, BinanceClientError
from bot.orders import place_order, OrderResult
from bot.validators import (
    validate_symbol,
    validate_side,
    validate_order_type,
    validate_quantity,
    validate_price,
    validate_stop_price,
)

# ──────────────────────────────────────────────────────────────────────────────
# Terminal helpers
# ──────────────────────────────────────────────────────────────────────────────

def _supports_color() -> bool:
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None

_USE_COLOR = _supports_color()

def _c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text

def bold(t: str)    -> str: return _c(t, "1")
def dim(t: str)     -> str: return _c(t, "2")
def green(t: str)   -> str: return _c(t, "32")
def red(t: str)     -> str: return _c(t, "31")
def yellow(t: str)  -> str: return _c(t, "33")
def cyan(t: str)    -> str: return _c(t, "36")
def magenta(t: str) -> str: return _c(t, "35")
def blue(t: str)    -> str: return _c(t, "34")

DIV  = dim("─" * 62)
DIV2 = dim("═" * 62)


def clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def banner() -> None:
    """Print the welcome banner."""
    print()
    print(DIV2)
    print(bold(cyan("  Binance Futures Testnet  |  USDT-M Trading Bot")))
    print(dim("  MARKET  |  LIMIT  |  STOP-LIMIT  orders"))
    print(DIV2)
    print()


def _err(msg: str) -> None:
    print(f"  {red('[!]')} {msg}")


def _ok(msg: str) -> None:
    print(f"  {green('[+]')} {msg}")


def _info(msg: str) -> None:
    print(f"  {cyan('[i]')} {msg}")


def _section(title: str) -> None:
    print()
    print(f"  {bold(yellow(title))}")
    print(f"  {DIV}")


# ──────────────────────────────────────────────────────────────────────────────
# Input primitives
# ──────────────────────────────────────────────────────────────────────────────

def _prompt(label: str, hint: str = "") -> str:
    """Show a prompt and return stripped input. Ctrl-C exits gracefully."""
    hint_str = f" {dim('(' + hint + ')')}" if hint else ""
    try:
        value = input(f"  {bold(cyan('>>'))}{bold(' ' + label)}{hint_str}: ").strip()
        return value
    except (KeyboardInterrupt, EOFError):
        print(f"\n\n  {yellow('Cancelled.')} Returning to menu.\n")
        raise


def _prompt_validated(label: str, validator, hint: str = "", allow_empty: bool = False) -> Optional[str]:
    """
    Keep re-prompting until the validator passes.

    validator: callable that raises ValueError on bad input, returns cleaned value.
    Returns None if the user types 'q' or 'quit'.
    """
    while True:
        try:
            raw = _prompt(label, hint)
        except (KeyboardInterrupt, EOFError):
            return None

        if raw.lower() in ("q", "quit", "exit", "back"):
            return None

        if not raw and allow_empty:
            return None

        try:
            result = validator(raw)
            return str(result)
        except ValueError as exc:
            _err(str(exc))


def _menu(title: str, options: list[str], hint: str = "") -> Optional[int]:
    """
    Display a numbered menu and return the zero-based index of the choice.
    Returns None if the user cancels.
    """
    _section(title)
    for i, opt in enumerate(options, 1):
        print(f"    {bold(cyan(str(i)))}. {opt}")
    if hint:
        print(f"\n  {dim(hint)}")
    print()

    while True:
        try:
            raw = _prompt("Enter number", f"1-{len(options)}, q=back")
        except (KeyboardInterrupt, EOFError):
            return None

        if raw.lower() in ("q", "quit", "exit", "back"):
            return None

        if raw.isdigit():
            idx = int(raw) - 1
            if 0 <= idx < len(options):
                return idx

        _err(f"Please enter a number between 1 and {len(options)}.")


# ──────────────────────────────────────────────────────────────────────────────
# Order form
# ──────────────────────────────────────────────────────────────────────────────

def _collect_order_params() -> Optional[dict]:
    """
    Walk the user through all order parameters interactively.
    Returns a dict of validated params, or None if the user cancels.
    """

    # ── Symbol ────────────────────────────────────────────────────────────────
    _section("Step 1/5  — Trading Symbol")
    _info("Enter the futures trading pair (e.g. BTCUSDT, ETHUSDT, SOLUSDT)")
    symbol = _prompt_validated("Symbol", validate_symbol, hint="e.g. BTCUSDT, q=back")
    if symbol is None:
        return None

    # ── Side ──────────────────────────────────────────────────────────────────
    side_idx = _menu(
        "Step 2/5  — Order Side",
        [green("BUY   (open long / close short)"), red("SELL  (open short / close long)")],
        hint="Select the direction of your trade",
    )
    if side_idx is None:
        return None
    side = ["BUY", "SELL"][side_idx]

    # ── Order Type ────────────────────────────────────────────────────────────
    type_idx = _menu(
        "Step 3/5  — Order Type",
        [
            "MARKET     — Execute immediately at best market price",
            "LIMIT      — Execute only at your specified price or better",
            "STOP_LIMIT — Trigger a limit order when stop price is hit",
        ],
        hint="Select the order type",
    )
    if type_idx is None:
        return None
    order_type = ["MARKET", "LIMIT", "STOP_LIMIT"][type_idx]

    # ── Quantity ──────────────────────────────────────────────────────────────
    _section("Step 4/5  — Quantity")
    _info(f"Enter the quantity of {symbol[:3]} to {side.lower()}")
    quantity = _prompt_validated(
        "Quantity",
        validate_quantity,
        hint="e.g. 0.01 for BTC, 0.1 for ETH, q=back",
    )
    if quantity is None:
        return None

    # ── Price(s) ──────────────────────────────────────────────────────────────
    price: Optional[str] = None
    stop_price: Optional[str] = None

    if order_type in ("LIMIT", "STOP_LIMIT"):
        _section("Step 5/5  — Prices")

        if order_type == "STOP_LIMIT":
            # Stop price direction hint
            if side == "BUY":
                sp_hint = "must be LESS than limit price (e.g. stop=62000, limit=62100)"
            else:
                sp_hint = "must be GREATER than limit price (e.g. stop=60000, limit=59900)"

            _info(f"Stop price: {sp_hint}")

            # Get limit price first
            price = _prompt_validated(
                "Limit Price (executed when triggered)",
                validate_price,
                hint="e.g. 62100, q=back",
            )
            if price is None:
                return None

            # Then validate stop price against limit
            def _stop_validator(raw: str) -> Decimal:
                return validate_stop_price(
                    raw,
                    side,
                    Decimal(price),  # type: ignore[arg-type]
                    required=True,
                )

            stop_price = _prompt_validated(
                "Stop Price (trigger price)",
                _stop_validator,
                hint="triggers the limit order when market hits this price",
            )
            if stop_price is None:
                return None

        else:  # LIMIT
            price = _prompt_validated(
                "Limit Price",
                validate_price,
                hint="e.g. 65000 for BTCUSDT, q=back",
            )
            if price is None:
                return None

    return {
        "symbol":     symbol,
        "side":       side,
        "order_type": order_type,
        "quantity":   Decimal(quantity),
        "price":      Decimal(price) if price else None,
        "stop_price": Decimal(stop_price) if stop_price else None,
    }


# ──────────────────────────────────────────────────────────────────────────────
# Confirmation & result
# ──────────────────────────────────────────────────────────────────────────────

def _confirm_order(params: dict) -> bool:
    """Show a summary and ask the user to confirm before placing."""
    print()
    print(DIV2)
    print(bold(yellow("  ORDER CONFIRMATION")))
    print(DIV2)

    def row(k: str, v: str, color=None) -> None:
        val = color(v) if color else v
        print(f"  {bold(k):<28}{val}")

    row("Symbol:",     params["symbol"],     cyan)
    row("Side:",       params["side"],       green if params["side"] == "BUY" else red)
    row("Order Type:", params["order_type"], yellow)
    row("Quantity:",   str(params["quantity"]))
    if params.get("price"):
        row("Limit Price:",  str(params["price"]))
    if params.get("stop_price"):
        row("Stop Price:",   str(params["stop_price"]))

    print()
    print(DIV2)
    print()

    while True:
        try:
            confirm = _prompt(
                f"Place this {params['order_type']} {params['side']} order?",
                hint="yes / no",
            )
        except (KeyboardInterrupt, EOFError):
            return False

        if confirm.lower() in ("y", "yes"):
            return True
        if confirm.lower() in ("n", "no", "q", "quit", "back"):
            return False
        _err("Please type 'yes' or 'no'.")


def _show_result(result: OrderResult) -> None:
    """Display the order result in a formatted block."""
    print()
    if result.success:
        print(DIV2)
        print(bold(green("  [SUCCESS] ORDER PLACED")))
        print(DIV2)

        def row(k: str, v: str) -> None:
            print(f"  {bold(k):<28}{v}")

        row("Order ID:",     str(result.order_id))
        row("Status:",       green(result.status))
        row("Executed Qty:", result.executed_qty)
        avg = result.avg_price
        row("Avg Price:",    avg if avg and avg != "0" and avg != "0.00" else dim("-- pending fill --"))

        print()
        print(dim("  Full response:"))
        for k, v in result.raw.items():
            print(f"  {dim(k):<28}{v}")

        print()
        print(DIV2)
        print()
    else:
        print(DIV2)
        print(bold(red("  [FAILED] ORDER NOT PLACED")))
        print(DIV2)
        print(f"  {red('Reason:')} {result.error}")
        print(DIV2)
        print()


# ──────────────────────────────────────────────────────────────────────────────
# Client factory with interactive error handling
# ──────────────────────────────────────────────────────────────────────────────

def _build_client() -> Optional[BinanceFuturesClient]:
    """Build the Binance client; print a friendly error if credentials are missing."""
    try:
        return BinanceFuturesClient()
    except BinanceClientError as exc:
        print()
        _err("Could not connect to Binance Futures Testnet:")
        for line in str(exc).splitlines():
            print(f"      {line}")
        print()
        _info("Edit the .env file in your project root and add:")
        print(f"    {cyan('BINANCE_TESTNET_API_KEY=<your key>')}")
        print(f"    {cyan('BINANCE_TESTNET_API_SECRET=<your secret>')}")
        print()
        return None


# ──────────────────────────────────────────────────────────────────────────────
# Main interactive loop
# ──────────────────────────────────────────────────────────────────────────────

MAIN_MENU_OPTIONS = [
    "Place an order",
    "Show credentials status",
    "Exit",
]


def run_interactive() -> None:
    """Entry point for the interactive TUI."""
    clear()
    banner()

    while True:
        choice = _menu("Main Menu", MAIN_MENU_OPTIONS)

        # ── Place an order ─────────────────────────────────────────────────
        if choice == 0:
            params = _collect_order_params()
            if params is None:
                _info("Order cancelled. Back to main menu.")
                time.sleep(0.8)
                continue

            if not _confirm_order(params):
                _info("Order not sent. Back to main menu.")
                time.sleep(0.8)
                continue

            # Build client and place
            client = _build_client()
            if client is None:
                input(f"\n  {dim('Press Enter to return to menu...')}")
                continue

            print()
            _info("Submitting order to Binance Futures Testnet...")
            result = place_order(
                client,
                symbol=params["symbol"],
                side=params["side"],
                order_type=params["order_type"],
                quantity=params["quantity"],
                price=params.get("price"),
                stop_price=params.get("stop_price"),
            )

            _show_result(result)
            input(f"  {dim('Press Enter to return to menu...')}")

        # ── Credentials status ─────────────────────────────────────────────
        elif choice == 1:
            _section("Credentials Status")
            api_key    = os.environ.get("BINANCE_TESTNET_API_KEY", "")
            api_secret = os.environ.get("BINANCE_TESTNET_API_SECRET", "")

            def _mask(val: str) -> str:
                if not val or val.startswith("paste_"):
                    return red("NOT SET")
                return green(val[:6] + "*" * max(0, len(val) - 10) + val[-4:])

            print(f"  {'BINANCE_TESTNET_API_KEY':<32}{_mask(api_key)}")
            print(f"  {'BINANCE_TESTNET_API_SECRET':<32}{_mask(api_secret)}")
            print()
            _info("Edit c:\\trading_bot\\.env to update credentials.")
            print()
            input(f"  {dim('Press Enter to return to menu...')}")

        # ── Exit ───────────────────────────────────────────────────────────
        elif choice == 2 or choice is None:
            print()
            _ok("Goodbye!")
            print()
            sys.exit(0)
