"""
Binance Futures Testnet REST client - signing, HTTP calls, error handling.

Docs: https://binance-docs.github.io/apidocs/futures/en/
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests

from .logging_config import get_logger

logger = get_logger("client")

DEFAULT_BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_RECV_WINDOW = 5000
DEFAULT_TIMEOUT = 10  # seconds

# Keys whose values must never appear in logs.
_REDACT_KEYS = {"signature", "apiKey", "api_key", "secret"}


class BinanceAPIError(Exception):
    """Binance responded but rejected the request (bad symbol, insufficient balance, etc)."""

    def __init__(self, message: str, status_code: Optional[int] = None,
                 code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code  # Binance's own error code, e.g. -2019


class BinanceRequestError(Exception):
    """Couldn't reach Binance at all - timeout, DNS, connection reset."""


def _redact(params: Dict[str, Any]) -> Dict[str, Any]:
    # so we can log the full params dict without leaking the signature/key
    return {k: ("***" if k in _REDACT_KEYS else v) for k, v in params.items()}


class BinanceFuturesClient:
    """Minimal signed REST client for Binance Futures Testnet (USDT-M)."""

    def __init__(self, api_key: str, api_secret: str,
                 base_url: str = DEFAULT_BASE_URL,
                 recv_window: int = DEFAULT_RECV_WINDOW,
                 timeout: int = DEFAULT_TIMEOUT):
        if not api_key or not api_secret:
            raise ValueError(
                "api_key and api_secret are required. Set BINANCE_API_KEY and "
                "BINANCE_API_SECRET (see README)."
            )
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")
        self.recv_window = recv_window
        self.timeout = timeout

        self.session = requests.Session()
        self.session.headers.update({"X-MBX-APIKEY": self.api_key})

    def _sign(self, query_string: str) -> str:
        return hmac.new(
            self.api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _signed_request(self, method: str, path: str,
                        params: Optional[Dict[str, Any]] = None) -> Any:
        params = dict(params or {})
        params.setdefault("recvWindow", self.recv_window)
        params["timestamp"] = int(time.time() * 1000)

        query_string = urlencode(params)
        params["signature"] = self._sign(query_string)

        url = f"{self.base_url}{path}"
        logger.info("REQUEST %s %s params=%s", method, path, _redact(params))

        try:
            response = self.session.request(
                method, url, params=params, timeout=self.timeout
            )
        except requests.exceptions.Timeout as exc:
            logger.error("Network timeout calling %s %s: %s", method, path, exc)
            raise BinanceRequestError(f"Request to {path} timed out") from exc
        except requests.exceptions.RequestException as exc:
            logger.error("Network error calling %s %s: %s", method, path, exc)
            raise BinanceRequestError(f"Network error calling {path}: {exc}") from exc

        return self._handle_response(response, method, path)

    def _public_request(self, method: str, path: str,
                        params: Optional[Dict[str, Any]] = None) -> Any:
        # no signature needed for public endpoints (ping, server time, etc)
        url = f"{self.base_url}{path}"
        logger.info("REQUEST %s %s params=%s", method, path, params or {})
        try:
            response = self.session.request(
                method, url, params=params, timeout=self.timeout
            )
        except requests.exceptions.RequestException as exc:
            logger.error("Network error calling %s %s: %s", method, path, exc)
            raise BinanceRequestError(f"Network error calling {path}: {exc}") from exc
        return self._handle_response(response, method, path)

    def _handle_response(self, response: "requests.Response", method: str,
                         path: str) -> Any:
        try:
            body = response.json()
        except ValueError:
            body = response.text

        logger.info(
            "RESPONSE %s %s status=%s body=%s",
            method, path, response.status_code, body,
        )

        if not response.ok:
            code = body.get("code") if isinstance(body, dict) else None
            msg = body.get("msg") if isinstance(body, dict) else str(body)
            logger.error(
                "API error on %s %s status=%s code=%s msg=%s",
                method, path, response.status_code, code, msg,
            )
            raise BinanceAPIError(
                f"Binance API error ({response.status_code}): {msg} [code={code}]",
                status_code=response.status_code,
                code=code,
            )

        return body

    # public endpoints
    def ping(self) -> Dict[str, Any]:
        return self._public_request("GET", "/fapi/v1/ping")

    def get_server_time(self) -> Dict[str, Any]:
        return self._public_request("GET", "/fapi/v1/time")

    def get_mark_price(self, symbol: str) -> Dict[str, Any]:
        return self._public_request(
            "GET", "/fapi/v1/premiumIndex", {"symbol": symbol}
        )

    # signed endpoints
    def get_account_balance(self) -> Any:
        return self._signed_request("GET", "/fapi/v2/balance")

    def new_order(self, params: Dict[str, Any]) -> Dict[str, Any]:
        # params must already be built (see orders.OrderManager.build_params)
        return self._signed_request("POST", "/fapi/v1/order", params)

    def get_order(self, symbol: str, order_id) -> Dict[str, Any]:
        return self._signed_request(
            "GET", "/fapi/v1/order", {"symbol": symbol, "orderId": order_id}
        )
