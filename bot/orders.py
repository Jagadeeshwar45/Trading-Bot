"""
Order placement logic and response formatting.

This module sits between the CLI and the raw API client,
providing a clean interface with input validation baked in.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Optional

from .client import BinanceFuturesClient, BinanceClientError
from .validators import validate_order_inputs

logger = logging.getLogger("trading_bot.orders")


def _fmt_decimal(value: Optional[str | Decimal]) -> str:
    """Return a human-readable decimal string, or 'N/A'."""
    if value is None or value == "":
        return "N/A"
    try:
        d = Decimal(str(value))
        return f"{d:.8f}".rstrip("0").rstrip(".")
    except Exception:
        return str(value)


def place_order(
    client: BinanceFuturesClient,
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: Optional[str | float] = None,
    stop_price: Optional[str | float] = None,
    time_in_force: str = "GTC",
) -> dict:
    """
    Validate inputs then place an order via the client.

    Returns:
        Parsed API response dict.

    Raises:
        ValueError: on invalid inputs (before any API call is made).
        BinanceClientError: on API-level rejections.
        requests.RequestException: on network failures.
    """
    # 1. Validate — raises ValueError on bad input
    cleaned = validate_order_inputs(
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        stop_price=stop_price,
    )

    # 2. Convert Decimals to strings for the API
    qty_str = str(cleaned["quantity"])
    price_str = str(cleaned["price"]) if cleaned["price"] else None
    stop_price_str = str(cleaned["stop_price"]) if cleaned["stop_price"] else None

    # 3. Delegate to client
    response = client.place_order(
        symbol=cleaned["symbol"],
        side=cleaned["side"],
        order_type=cleaned["order_type"],
        quantity=qty_str,
        price=price_str,
        stop_price=stop_price_str,
        time_in_force=time_in_force,
    )

    return response


def format_order_summary(params: dict) -> str:
    """Return a human-readable order request summary string."""
    lines = [
        "┌─────────────────── ORDER REQUEST ───────────────────┐",
        f"  Symbol     : {params.get('symbol', 'N/A')}",
        f"  Side       : {params.get('side', 'N/A')}",
        f"  Type       : {params.get('order_type', 'N/A')}",
        f"  Quantity   : {_fmt_decimal(params.get('quantity'))}",
    ]
    if params.get("price"):
        lines.append(f"  Price      : {_fmt_decimal(params.get('price'))}")
    if params.get("stop_price"):
        lines.append(f"  Stop Price : {_fmt_decimal(params.get('stop_price'))}")
    lines.append("└─────────────────────────────────────────────────────┘")
    return "\n".join(lines)


def format_order_response(response: dict) -> str:
    """Return a human-readable order response summary string."""
    lines = [
        "┌─────────────────── ORDER RESPONSE ──────────────────┐",
        f"  Order ID   : {response.get('orderId', 'N/A')}",
        f"  Symbol     : {response.get('symbol', 'N/A')}",
        f"  Side       : {response.get('side', 'N/A')}",
        f"  Type       : {response.get('type', 'N/A')}",
        f"  Status     : {response.get('status', 'N/A')}",
        f"  Quantity   : {_fmt_decimal(response.get('origQty'))}",
        f"  Exec. Qty  : {_fmt_decimal(response.get('executedQty'))}",
        f"  Avg Price  : {_fmt_decimal(response.get('avgPrice'))}",
        f"  Time inFrc : {response.get('timeInForce', 'N/A')}",
        f"  Client OID : {response.get('clientOrderId', 'N/A')}",
        "└─────────────────────────────────────────────────────┘",
    ]
    return "\n".join(lines)
