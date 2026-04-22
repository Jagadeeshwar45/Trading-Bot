#!/usr/bin/env python3
"""
cli.py – Command-line entry point for the Binance Futures Trading Bot.

Usage examples:
  # Market BUY
  python cli.py place-order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

  # Limit SELL
  python cli.py place-order --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.01 --price 3500

  # Stop-Market (bonus order type)
  python cli.py place-order --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.001 --stop-price 58000

  # List open orders
  python cli.py open-orders --symbol BTCUSDT

  # Account balance
  python cli.py account
"""

from __future__ import annotations

import argparse
import os
import sys

import requests


# ---------------------------------------------------------------------------
# Bootstrap logging BEFORE any bot imports so handlers are ready
# ---------------------------------------------------------------------------
from bot.logging_config import setup_logging

logger = setup_logging(os.environ.get("LOG_LEVEL", "INFO"))

from bot.client import BinanceFuturesClient, BinanceClientError
from bot.orders import place_order, format_order_summary, format_order_response

# ---------------------------------------------------------------------------
# Read credentials from environment variables
# ---------------------------------------------------------------------------
API_KEY = os.environ.get("BINANCE_API_KEY", "")
API_SECRET = os.environ.get("BINANCE_API_SECRET", "")


def _get_client() -> BinanceFuturesClient:
    """Instantiate the API client, abort with a clear message if keys missing."""
    if not API_KEY or not API_SECRET:
        print(
            "\n[ERROR] API credentials not found.\n"
            "Export them before running:\n"
            "  export BINANCE_API_KEY=your_key\n"
            "  export BINANCE_API_SECRET=your_secret\n",
            file=sys.stderr,
        )
        sys.exit(1)
    return BinanceFuturesClient(api_key=API_KEY, api_secret=API_SECRET)


# ---------------------------------------------------------------------------
# Sub-command handlers
# ---------------------------------------------------------------------------

def cmd_place_order(args: argparse.Namespace) -> None:
    """Handle the 'place-order' sub-command."""
    client = _get_client()

    request_params = {
        "symbol": args.symbol,
        "side": args.side,
        "order_type": args.type,
        "quantity": args.quantity,
        "price": args.price,
        "stop_price": args.stop_price,
    }

    print("\n" + format_order_summary(
        {
            "symbol": args.symbol.upper(),
            "side": args.side.upper(),
            "order_type": args.type.upper(),
            "quantity": args.quantity,
            "price": args.price,
            "stop_price": args.stop_price,
        }
    ))

    try:
        response = place_order(
            client=client,
            symbol=args.symbol,
            side=args.side,
            order_type=args.type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
            time_in_force=args.time_in_force,
        )
    except ValueError as exc:
        logger.error("Validation error: %s", exc)
        print(f"\n[VALIDATION ERROR] {exc}", file=sys.stderr)
        sys.exit(2)
    except BinanceClientError as exc:
        logger.error("API error: %s", exc)
        print(f"\n[API ERROR] {exc}", file=sys.stderr)
        sys.exit(3)
    except requests.RequestException as exc:
        logger.error("Network error: %s", exc)
        print(f"\n[NETWORK ERROR] {exc}", file=sys.stderr)
        sys.exit(4)

    print("\n" + format_order_response(response))
    print("\n✅  Order placed successfully!\n")


def cmd_open_orders(args: argparse.Namespace) -> None:
    """Handle the 'open-orders' sub-command."""
    client = _get_client()
    try:
        orders = client.get_open_orders(symbol=args.symbol)
    except (BinanceClientError, requests.RequestException) as exc:
        logger.error("Failed to fetch open orders: %s", exc)
        print(f"\n[ERROR] {exc}", file=sys.stderr)
        sys.exit(3)

    if not orders:
        print("\nNo open orders found.\n")
        return

    print(f"\n{'─'*60}")
    print(f"  Open Orders ({len(orders)} found)")
    print(f"{'─'*60}")
    for o in orders:
        print(
            f"  [{o.get('orderId')}] {o.get('symbol')} | "
            f"{o.get('side')} {o.get('type')} | "
            f"qty={o.get('origQty')} price={o.get('price')} | "
            f"status={o.get('status')}"
        )
    print(f"{'─'*60}\n")


def cmd_account(args: argparse.Namespace) -> None:
    """Handle the 'account' sub-command."""
    client = _get_client()
    try:
        data = client.get_account()
    except (BinanceClientError, requests.RequestException) as exc:
        logger.error("Failed to fetch account info: %s", exc)
        print(f"\n[ERROR] {exc}", file=sys.stderr)
        sys.exit(3)

    print(f"\n{'─'*60}")
    print("  Account Summary")
    print(f"{'─'*60}")
    print(f"  Total Wallet Balance  : {data.get('totalWalletBalance', 'N/A')} USDT")
    print(f"  Available Balance     : {data.get('availableBalance', 'N/A')} USDT")
    print(f"  Total Unrealised PnL  : {data.get('totalUnrealizedProfit', 'N/A')} USDT")

    positions = [p for p in data.get("positions", []) if float(p.get("positionAmt", 0)) != 0]
    if positions:
        print(f"\n  Open Positions ({len(positions)}):")
        for pos in positions:
            print(
                f"    {pos['symbol']} | amt={pos['positionAmt']} "
                f"entry={pos['entryPrice']} upnl={pos['unrealizedProfit']}"
            )
    else:
        print("  No open positions.")
    print(f"{'─'*60}\n")


# ---------------------------------------------------------------------------
# Argument parser setup
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description="Binance Futures Testnet Trading Bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Set logging verbosity (default: INFO)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # ── place-order ──────────────────────────────────────────────────────────
    po = subparsers.add_parser("place-order", help="Place a new futures order")
    po.add_argument("--symbol", required=True, help="Trading pair, e.g. BTCUSDT")
    po.add_argument(
        "--side",
        required=True,
        choices=["BUY", "SELL", "buy", "sell"],
        help="Order side",
    )
    po.add_argument(
        "--type",
        required=True,
        dest="type",
        choices=["MARKET", "LIMIT", "STOP_MARKET", "market", "limit", "stop_market"],
        help="Order type",
    )
    po.add_argument("--quantity", required=True, type=float, help="Order quantity")
    po.add_argument("--price", type=float, default=None, help="Limit price (LIMIT only)")
    po.add_argument(
        "--stop-price", dest="stop_price", type=float, default=None,
        help="Stop trigger price (STOP_MARKET only)"
    )
    po.add_argument(
        "--time-in-force", dest="time_in_force", default="GTC",
        choices=["GTC", "IOC", "FOK"],
        help="Time in force for LIMIT orders (default: GTC)",
    )
    po.set_defaults(func=cmd_place_order)

    # ── open-orders ───────────────────────────────────────────────────────────
    oo = subparsers.add_parser("open-orders", help="List open orders")
    oo.add_argument("--symbol", default=None, help="Filter by symbol (optional)")
    oo.set_defaults(func=cmd_open_orders)

    # ── account ───────────────────────────────────────────────────────────────
    ac = subparsers.add_parser("account", help="Show account balance and positions")
    ac.set_defaults(func=cmd_account)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    # Re-init logging with CLI-supplied level
    setup_logging(args.log_level)

    logger.debug("CLI args: %s", vars(args))
    args.func(args)


if __name__ == "__main__":
    main()
