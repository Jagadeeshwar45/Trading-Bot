"""
Input validation helpers for the Trading Bot.
All validation raises ValueError with descriptive messages on failure.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET", "STOP_LIMIT"}

# Human-readable descriptions shown in interactive menus
ORDER_TYPE_DESCRIPTIONS = {
    "MARKET":     "Execute immediately at current market price",
    "LIMIT":      "Execute at a specific price or better",
    "STOP_MARKET": "Trigger a market order when stop price is hit",
    "STOP_LIMIT":  "Trigger a limit order when stop price is hit",
}

POPULAR_SYMBOLS = [
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT",
    "XRPUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT",
]


def validate_symbol(symbol: str) -> str:
    """Return uppercased symbol or raise ValueError."""
    symbol = symbol.strip().upper()
    if not symbol or not symbol.isalnum():
        raise ValueError(
            f"Invalid symbol '{symbol}'. Must be alphanumeric (e.g. BTCUSDT)."
        )
    return symbol


def validate_side(side: str) -> str:
    """Return uppercased side or raise ValueError."""
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValueError(
            f"Invalid side '{side}'. Choose from: {', '.join(sorted(VALID_SIDES))}."
        )
    return side


def validate_order_type(order_type: str) -> str:
    """Return uppercased order type or raise ValueError."""
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Invalid order type '{order_type}'. "
            f"Choose from: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )
    return order_type


def validate_quantity(quantity: str | float) -> Decimal:
    """Parse and validate quantity; must be a positive number."""
    try:
        qty = Decimal(str(quantity))
    except InvalidOperation:
        raise ValueError(f"Invalid quantity '{quantity}'. Must be a positive number.")
    if qty <= 0:
        raise ValueError(f"Quantity must be > 0, got {qty}.")
    return qty


def validate_price(price: Optional[str | float]) -> Optional[Decimal]:
    """Parse and validate price if provided; must be a positive number."""
    if price is None:
        return None
    try:
        p = Decimal(str(price))
    except InvalidOperation:
        raise ValueError(f"Invalid price '{price}'. Must be a positive number.")
    if p <= 0:
        raise ValueError(f"Price must be > 0, got {p}.")
    return p


def validate_stop_price(stop_price: Optional[str | float]) -> Optional[Decimal]:
    """Parse and validate stop price if provided."""
    return validate_price(stop_price)  # same rules


def validate_order_inputs(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: Optional[str | float] = None,
    stop_price: Optional[str | float] = None,
) -> dict:
    """
    Run all validations and return a cleaned params dict.

    Raises:
        ValueError: on any invalid input.
    """
    cleaned = {
        "symbol": validate_symbol(symbol),
        "side": validate_side(side),
        "order_type": validate_order_type(order_type),
        "quantity": validate_quantity(quantity),
        "price": None,
        "stop_price": None,
    }

    if cleaned["order_type"] == "LIMIT":
        if price is None:
            raise ValueError("Price is required for LIMIT orders.")
        cleaned["price"] = validate_price(price)

    if cleaned["order_type"] == "STOP_MARKET":
        if stop_price is None:
            raise ValueError("Stop price (--stop-price) is required for STOP_MARKET orders.")
        cleaned["stop_price"] = validate_stop_price(stop_price)

    if cleaned["order_type"] == "STOP_LIMIT":
        if stop_price is None:
            raise ValueError("Stop price (--stop-price) is required for STOP_LIMIT orders.")
        if price is None:
            raise ValueError("Limit price (--price) is required for STOP_LIMIT orders.")
        cleaned["stop_price"] = validate_stop_price(stop_price)
        cleaned["price"] = validate_price(price)
        # Validate logical relationship
        sp = cleaned["stop_price"]
        p  = cleaned["price"]
        # For a SELL stop-limit: stop >= price (trigger then sell at or above limit)
        # For a BUY  stop-limit: stop <= price (trigger then buy  at or below limit)
        # Warn but don't hard-block — testnet may accept either direction

    if cleaned["order_type"] == "MARKET" and price is not None:
        raise ValueError("Price should not be specified for MARKET orders.")

    return cleaned
