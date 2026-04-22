"""
Binance Futures Testnet REST client.

Handles HMAC-SHA256 request signing, timestamp nonce, and HTTP
communication. All raw request/response pairs are logged at DEBUG level.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Any, Optional
from urllib.parse import urlencode

import requests

import os
from dotenv import load_dotenv
load_dotenv()

from .logging_config import setup_logging

BASE_URL = "https://testnet.binancefuture.com"

logger = logging.getLogger("trading_bot.client")


class BinanceClientError(Exception):
    """Raised for Binance API-level errors (non-2xx or error payload)."""

    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"Binance API error {code}: {message}")


class BinanceFuturesClient:
    """
    Thin wrapper around the Binance Futures Testnet REST API.

    Args:
        api_key: Your testnet API key.
        api_secret: Your testnet API secret.
        recv_window: Milliseconds the request is valid (default 5000).
        timeout: HTTP request timeout in seconds (default 10).
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        recv_window: int = 5000,
        timeout: int = 10,
    ) -> None:
        if not api_key or not api_secret:
            raise ValueError("api_key and api_secret must not be empty.")
        self._api_key = api_key
        self._api_secret = api_secret.encode()
        self._recv_window = recv_window
        self._timeout = timeout
        self._session = requests.Session()
        self._session.headers.update(
            {
                "X-MBX-APIKEY": api_key,
                "Content-Type": "application/x-www-form-urlencoded",
            }
        )
        logger.info("BinanceFuturesClient initialised (base_url=%s)", BASE_URL)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _sign(self, params: dict) -> str:
        """Return HMAC-SHA256 hex signature for the given params dict."""
        query = urlencode(params)
        return hmac.new(self._api_secret, query.encode(), hashlib.sha256).hexdigest()

    def _timestamp(self) -> int:
        return int(time.time() * 1000)

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[dict] = None,
        signed: bool = False,
    ) -> Any:
        """
        Execute an HTTP request and return the parsed JSON response.

        Args:
            method: HTTP verb (GET, POST, DELETE).
            path: API path, e.g. '/fapi/v1/order'.
            params: Query / body parameters.
            signed: Whether to add timestamp + signature.

        Returns:
            Parsed JSON (dict or list).

        Raises:
            BinanceClientError: on API-level errors.
            requests.RequestException: on network failures.
        """
        params = params or {}
        if signed:
            params["timestamp"] = self._timestamp()
            params["recvWindow"] = self._recv_window
            params["signature"] = self._sign(params)

        url = BASE_URL + path

        logger.debug("REQUEST  %s %s  params=%s", method, url, params)

        try:
            if method.upper() == "GET":
                resp = self._session.get(url, params=params, timeout=self._timeout)
            elif method.upper() == "POST":
                resp = self._session.post(url, data=params, timeout=self._timeout)
            elif method.upper() == "DELETE":
                resp = self._session.delete(url, params=params, timeout=self._timeout)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network error reaching %s: %s", url, exc)
            raise
        except requests.exceptions.Timeout as exc:
            logger.error("Request timed out for %s: %s", url, exc)
            raise

        logger.debug(
            "RESPONSE %s %s  status=%s  body=%s",
            method,
            url,
            resp.status_code,
            resp.text[:1000],  # truncate huge responses
        )

        try:
            data = resp.json()
        except ValueError:
            resp.raise_for_status()
            raise

        if isinstance(data, dict) and "code" in data and data["code"] != 200:
            raise BinanceClientError(code=data["code"], message=data.get("msg", ""))

        resp.raise_for_status()
        return data

    # ------------------------------------------------------------------
    # Public API methods
    # ------------------------------------------------------------------

    def get_exchange_info(self) -> dict:
        """Fetch exchange trading rules and symbol info."""
        return self._request("GET", "/fapi/v1/exchangeInfo")

    def get_account(self) -> dict:
        """Fetch futures account details (balances, positions)."""
        return self._request("GET", "/fapi/v2/account", signed=True)

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: str,
        price: Optional[str] = None,
        stop_price: Optional[str] = None,
        time_in_force: str = "GTC",
    ) -> dict:
        """
        Place a new futures order.

        Args:
            symbol: Trading pair, e.g. 'BTCUSDT'.
            side: 'BUY' or 'SELL'.
            order_type: 'MARKET', 'LIMIT', or 'STOP_MARKET'.
            quantity: Order quantity as string.
            price: Required for LIMIT orders.
            stop_price: Required for STOP_MARKET orders.
            time_in_force: 'GTC', 'IOC', 'FOK' (LIMIT only).

        Returns:
            Raw API response dict.
        """
        params: dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": quantity,
        }

        if order_type == "LIMIT":
            if not price:
                raise ValueError("price is required for LIMIT orders")
            params["price"] = price
            params["timeInForce"] = time_in_force

        if order_type == "STOP_MARKET":
            if not stop_price:
                raise ValueError("stop_price is required for STOP_MARKET orders")
            params["stopPrice"] = stop_price

        if order_type == "STOP_LIMIT":
            if not stop_price:
                raise ValueError("stop_price is required for STOP_LIMIT orders")
            if not price:
                raise ValueError("price is required for STOP_LIMIT orders")
            params["stopPrice"] = stop_price
            params["price"] = price
            params["timeInForce"] = time_in_force

        logger.info(
            "Placing %s %s order | symbol=%s qty=%s price=%s stop_price=%s",
            side,
            order_type,
            symbol,
            quantity,
            price,
            stop_price,
        )

        response = self._request("POST", "/fapi/v1/order", params=params, signed=True)

        logger.info(
            "Order placed | orderId=%s status=%s executedQty=%s avgPrice=%s",
            response.get("orderId"),
            response.get("status"),
            response.get("executedQty"),
            response.get("avgPrice"),
        )

        return response

    def cancel_order(self, symbol: str, order_id: int) -> dict:
        """Cancel an open order by ID."""
        params = {"symbol": symbol, "orderId": order_id}
        return self._request("DELETE", "/fapi/v1/order", params=params, signed=True)

    def get_open_orders(self, symbol: Optional[str] = None) -> list:
        """List open orders, optionally filtered by symbol."""
        params = {}
        if symbol:
            params["symbol"] = symbol
        return self._request("GET", "/fapi/v1/openOrders", params=params, signed=True)
