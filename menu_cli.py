#!/usr/bin/env python3
"""
menu_cli.py – Interactive menu-driven CLI for the Binance Futures Trading Bot.

Run without arguments for a full guided experience:
    python menu_cli.py

Features (Bonus requirements):
  ✅  Third order type: STOP_LIMIT (in addition to MARKET, LIMIT, STOP_MARKET)
  ✅  Enhanced CLI UX: numbered menus, inline prompts, real-time validation feedback
  ✅  Colour-coded output, confirmation previews, retry loops on invalid input
"""

from __future__ import annotations

import os
import sys
import time
from typing import Optional

import requests

from bot.logging_config import setup_logging
from bot.client import BinanceFuturesClient, BinanceClientError
from bot.orders import place_order, format_order_summary, format_order_response
from bot.validators import (
    validate_symbol, validate_side, validate_order_type,
    validate_quantity, validate_price, validate_stop_price,
    POPULAR_SYMBOLS, ORDER_TYPE_DESCRIPTIONS,
)

logger = setup_logging(os.environ.get("LOG_LEVEL", "INFO"))

# ─── ANSI colour helpers ────────────────────────────────────────────────────

def _c(code: str, text: str) -> str:
    """Wrap text in an ANSI colour code."""
    return f"\033[{code}m{text}\033[0m"

GREEN   = lambda t: _c("92", t)
RED     = lambda t: _c("91", t)
YELLOW  = lambda t: _c("93", t)
CYAN    = lambda t: _c("96", t)
BOLD    = lambda t: _c("1",  t)
DIM     = lambda t: _c("2",  t)
MAGENTA = lambda t: _c("95", t)

def _hr(char: str = "─", width: int = 58) -> str:
    return char * width

def _header(title: str) -> None:
    print()
    print(CYAN(_hr("═")))
    print(CYAN("  ") + BOLD(title))
    print(CYAN(_hr("═")))

def _section(title: str) -> None:
    print()
    print(DIM(_hr()))
    print(BOLD(f"  {title}"))
    print(DIM(_hr()))

def _ok(msg: str)   -> None: print(GREEN(f"  ✔  {msg}"))
def _err(msg: str)  -> None: print(RED(f"  ✘  {msg}"))
def _warn(msg: str) -> None: print(YELLOW(f"  ⚠  {msg}"))
def _info(msg: str) -> None: print(CYAN(f"  ℹ  {msg}"))

# ─── Prompt helpers with inline validation ───────────────────────────────────

def prompt(label: str, hint: str = "", required: bool = True) -> str:
    """Show a labelled prompt, return stripped input. Loops until non-empty if required."""
    suffix = f" {DIM(f'({hint})')}" if hint else ""
    while True:
        try:
            value = input(f"  {BOLD(label)}{suffix}: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise
        if value or not required:
            return value
        _err("This field is required. Please enter a value.")


def prompt_validated(label: str, validator, hint: str = "") -> str:
    """
    Prompt until the validator returns without raising ValueError.
    Shows inline ✘ messages on each failure and re-prompts.
    Returns the raw user string (the validator's return value is discarded
    because the caller passes the raw string to the API layer).
    """
    while True:
        raw = prompt(label, hint=hint)
        try:
            validator(raw)
            return raw
        except ValueError as exc:
            _err(str(exc))
            _info("Please try again.")


def prompt_optional(label: str, validator=None, hint: str = "") -> Optional[str]:
    """Prompt for an optional field. Returns None if the user hits Enter."""
    suffix = f" {DIM(f'({hint}, or Enter to skip)')}" if hint else f" {DIM('(Enter to skip)')}"
    while True:
        try:
            value = input(f"  {BOLD(label)}{suffix}: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise
        if not value:
            return None
        if validator:
            try:
                validator(value)
                return value
            except ValueError as exc:
                _err(str(exc))
                _info("Please try again or press Enter to skip.")
        else:
            return value


def choose_menu(title: str, options: list[str], descriptions: list[str] = None) -> int:
    """
    Display a numbered menu, return 0-based index of chosen option.
    Shows descriptions alongside options if provided.
    """
    _section(title)
    for i, opt in enumerate(options, 1):
        desc = f"  {DIM(descriptions[i-1])}" if descriptions and i <= len(descriptions) else ""
        print(f"  {CYAN(str(i))}.  {BOLD(opt)}{desc}")
    print()
    while True:
        try:
            raw = input(f"  {BOLD('Choose')} [1–{len(options)}]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            choice = int(raw) - 1
            _ok(f"Selected: {options[choice]}")
            return choice
        _err(f"Enter a number between 1 and {len(options)}.")


def confirm(preview: str) -> bool:
    """Show a preview block and ask for y/n confirmation."""
    print()
    print(preview)
    print()
    while True:
        try:
            ans = input(f"  {BOLD('Confirm order?')} {DIM('[y/n]')}: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        if ans in ("y", "yes"):
            return True
        if ans in ("n", "no"):
            return False
        _err("Please enter y or n.")

# ─── Credential helpers ───────────────────────────────────────────────────────

def _get_credentials() -> tuple[str, str]:
    api_key    = os.environ.get("BINANCE_API_KEY", "")
    api_secret = os.environ.get("BINANCE_API_SECRET", "")

    if not api_key or not api_secret:
        _warn("API credentials not found in environment variables.")
        print()
        print(DIM("  Set them with:"))
        print(DIM("    export BINANCE_API_KEY=your_key"))
        print(DIM("    export BINANCE_API_SECRET=your_secret"))
        print()
        print("  Or enter them now (they stay in memory for this session only):")
        api_key    = prompt("API Key")
        api_secret = prompt("API Secret")

    return api_key, api_secret


def _get_client() -> BinanceFuturesClient:
    api_key, api_secret = _get_credentials()
    return BinanceFuturesClient(api_key=api_key, api_secret=api_secret)

# ─── Screens ─────────────────────────────────────────────────────────────────

def screen_place_order(client: BinanceFuturesClient) -> None:
    """Full guided order placement flow."""
    _header("Place New Order")

    # ── Symbol ──────────────────────────────────────────────────────────────
    _section("Symbol")
    print(f"  {DIM('Popular symbols:')} " + "  ".join(CYAN(s) for s in POPULAR_SYMBOLS))
    print()
    symbol = prompt_validated(
        "Symbol",
        validate_symbol,
        hint="e.g. BTCUSDT",
    ).upper()

    # ── Side ────────────────────────────────────────────────────────────────
    side_idx = choose_menu(
        "Order Side",
        ["BUY", "SELL"],
        ["Open a long / buy position", "Open a short / sell position"],
    )
    side = ["BUY", "SELL"][side_idx]

    # ── Order Type ──────────────────────────────────────────────────────────
    types        = ["MARKET", "LIMIT", "STOP_MARKET", "STOP_LIMIT"]
    type_descs   = [ORDER_TYPE_DESCRIPTIONS[t] for t in types]
    type_idx     = choose_menu("Order Type", types, type_descs)
    order_type   = types[type_idx]

    # ── Quantity ────────────────────────────────────────────────────────────
    _section("Quantity")
    quantity = prompt_validated(
        "Quantity",
        validate_quantity,
        hint="e.g. 0.001 for BTC",
    )

    # ── Conditional fields ───────────────────────────────────────────────────
    price      : Optional[str] = None
    stop_price : Optional[str] = None

    if order_type in ("LIMIT", "STOP_LIMIT"):
        _section("Limit Price")
        price = prompt_validated(
            "Limit price",
            validate_price,
            hint="execution price",
        )

    if order_type in ("STOP_MARKET", "STOP_LIMIT"):
        _section("Stop (Trigger) Price")
        if order_type == "STOP_LIMIT":
            _info("Stop price = trigger level. Limit price = execution target after trigger.")
        stop_price = prompt_validated(
            "Stop price",
            validate_stop_price,
            hint="trigger level",
        )

    # ── Time in Force (LIMIT / STOP_LIMIT only) ───────────────────────────
    tif = "GTC"
    if order_type in ("LIMIT", "STOP_LIMIT"):
        tif_idx = choose_menu(
            "Time in Force",
            ["GTC", "IOC", "FOK"],
            [
                "Good Till Cancelled (stays open until filled or cancelled)",
                "Immediate or Cancel   (fill what you can right now, cancel rest)",
                "Fill or Kill          (fill entire qty immediately or cancel all)",
            ],
        )
        tif = ["GTC", "IOC", "FOK"][tif_idx]

    # ── Confirmation preview ─────────────────────────────────────────────────
    preview = format_order_summary({
        "symbol":     symbol,
        "side":       side,
        "order_type": order_type,
        "quantity":   quantity,
        "price":      price,
        "stop_price": stop_price,
    })

    if not confirm(preview):
        _warn("Order cancelled.")
        return

    # ── Submit ────────────────────────────────────────────────────────────────
    print()
    print(DIM("  Submitting order…"))
    try:
        response = place_order(
            client=client,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
            time_in_force=tif,
        )
    except ValueError as exc:
        _err(f"Validation error: {exc}")
        return
    except BinanceClientError as exc:
        _err(f"API error {exc.code}: {exc.message}")
        return
    except requests.RequestException as exc:
        _err(f"Network error: {exc}")
        return

    print()
    print(format_order_response(response))
    print()
    _ok("Order placed successfully!")


def screen_open_orders(client: BinanceFuturesClient) -> None:
    """View open orders with optional symbol filter."""
    _header("Open Orders")

    symbol = prompt_optional("Filter by symbol", hint="e.g. BTCUSDT — or Enter for all")

    print()
    print(DIM("  Fetching…"))
    try:
        orders = client.get_open_orders(symbol=symbol.upper() if symbol else None)
    except (BinanceClientError, requests.RequestException) as exc:
        _err(str(exc))
        return

    if not orders:
        _info("No open orders found.")
        return

    _section(f"Open Orders — {len(orders)} found")
    for o in orders:
        side_col = GREEN(o.get("side", "")) if o.get("side") == "BUY" else RED(o.get("side", ""))
        print(
            f"  {DIM('[')}{BOLD(str(o.get('orderId','')))}{DIM(']')}  "
            f"{CYAN(o.get('symbol',''))}  {side_col}  {MAGENTA(o.get('type',''))}  "
            f"qty={o.get('origQty','')}  price={o.get('price','')}  "
            f"status={YELLOW(o.get('status',''))}"
        )


def screen_account(client: BinanceFuturesClient) -> None:
    """Show account balance and open positions."""
    _header("Account Summary")
    print(DIM("  Fetching…"))
    try:
        data = client.get_account()
    except (BinanceClientError, requests.RequestException) as exc:
        _err(str(exc))
        return

    _section("Balances")
    print(f"  Total Wallet Balance  :  {BOLD(data.get('totalWalletBalance','N/A'))} USDT")
    print(f"  Available Balance     :  {GREEN(data.get('availableBalance','N/A'))} USDT")
    pnl = data.get('totalUnrealizedProfit', '0')
    pnl_fmt = GREEN(pnl) if float(pnl or 0) >= 0 else RED(pnl)
    print(f"  Unrealised PnL        :  {pnl_fmt} USDT")

    positions = [p for p in data.get("positions", []) if float(p.get("positionAmt", 0)) != 0]
    if positions:
        _section(f"Open Positions — {len(positions)}")
        for pos in positions:
            upnl = float(pos.get("unrealizedProfit", 0))
            upnl_col = GREEN(str(upnl)) if upnl >= 0 else RED(str(upnl))
            print(
                f"  {CYAN(pos['symbol'])}  "
                f"amt={BOLD(pos['positionAmt'])}  "
                f"entry={pos['entryPrice']}  "
                f"uPnL={upnl_col}"
            )
    else:
        _info("No open positions.")


def screen_help() -> None:
    """Print quick-start usage guide."""
    _header("Help & Usage Guide")
    print(f"""
  {BOLD('Interactive mode')} (this menu):
    python menu_cli.py

  {BOLD('Direct command mode')} (scriptable):
    python cli.py place-order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
    python cli.py place-order --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.001 --price 70000
    python cli.py place-order --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.001 --stop-price 55000
    python cli.py place-order --symbol BTCUSDT --side BUY --type STOP_LIMIT --quantity 0.001 --stop-price 60000 --price 60100
    python cli.py open-orders --symbol BTCUSDT
    python cli.py account

  {BOLD('Lightweight web UI')}:
    python ui.py
    Then open: {CYAN('http://localhost:5000')} in your browser

  {BOLD('Credentials')} (environment variables):
    export BINANCE_API_KEY=your_testnet_key
    export BINANCE_API_SECRET=your_testnet_secret

  {BOLD('Log file')}: logs/trading_bot.log
    """)

# ─── Main menu loop ──────────────────────────────────────────────────────────

MENU_OPTIONS = [
    "Place Order",
    "View Open Orders",
    "Account Summary",
    "Help & Usage",
    "Exit",
]
MENU_DESCS = [
    "MARKET, LIMIT, STOP_MARKET, STOP_LIMIT",
    "List your current open futures orders",
    "Wallet balance + open positions",
    "Commands, setup, and tips",
    "",
]


def main() -> None:
    _header("Binance Futures Testnet — Trading Bot")
    print(f"  {DIM('Testnet URL:')} https://testnet.binancefuture.com")
    print(f"  {DIM('Order types:')} MARKET | LIMIT | STOP_MARKET | STOP_LIMIT")
    print()

    # Eagerly check credentials once so subsequent screens work smoothly
    try:
        client = _get_client()
    except (KeyboardInterrupt, EOFError):
        print()
        sys.exit(0)

    while True:
        try:
            choice = choose_menu("Main Menu", MENU_OPTIONS, MENU_DESCS)
        except (KeyboardInterrupt, EOFError):
            print()
            print(DIM("\n  Goodbye!\n"))
            sys.exit(0)

        try:
            if   choice == 0: screen_place_order(client)
            elif choice == 1: screen_open_orders(client)
            elif choice == 2: screen_account(client)
            elif choice == 3: screen_help()
            elif choice == 4:
                print(DIM("\n  Goodbye!\n"))
                sys.exit(0)
        except (KeyboardInterrupt, EOFError):
            print()
            _warn("Action interrupted. Returning to main menu.")

        print()
        input(DIM("  Press Enter to return to the main menu… "))


if __name__ == "__main__":
    main()
