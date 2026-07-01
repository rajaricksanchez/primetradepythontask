#!/usr/bin/env python3
"""Regenerates sample_logs/. Mocks the HTTP call so no real keys are needed -
everything else (signing, logging, response parsing) runs for real.

Run:  python scripts/generate_sample_logs.py
"""

from __future__ import annotations

import logging
import os
import sys
from contextlib import contextmanager

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)  # so `bot` is importable when run from scripts/

from bot.client import BinanceFuturesClient  # noqa: E402
from bot.logging_config import configure_logging, get_logger  # noqa: E402
from bot.orders import OrderManager  # noqa: E402

SAMPLE_DIR = os.path.join(ROOT, "sample_logs")
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


class _FakeResponse:
    """Stands in for requests.Response - just needs .json() and .ok."""

    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.ok = 200 <= status_code < 300

    def json(self):
        return self._payload


def _mock_order_response(params):
    # roughly what Binance actually returns for these two order types
    is_market = params["type"] == "MARKET"
    qty = params["quantity"]
    return {
        "orderId": 4038021 if is_market else 4038044,
        "symbol": params["symbol"],
        "status": "FILLED" if is_market else "NEW",
        "clientOrderId": "sampleClientId",
        "price": params.get("price", "0"),
        "avgPrice": "64950.20000" if is_market else "0.00000",
        "origQty": qty,
        "executedQty": qty if is_market else "0",
        "cumQuote": "649.50200" if is_market else "0",
        "timeInForce": params.get("timeInForce", "GTC"),
        "type": params["type"],
        "side": params["side"],
        "stopPrice": params.get("stopPrice", "0"),
        "updateTime": 1700000000000,
    }


def _build_manager():
    client = BinanceFuturesClient("SAMPLE_KEY", "SAMPLE_SECRET")

    def fake_request(method, url, params=None, timeout=None):
        return _FakeResponse(_mock_order_response(params))

    client.session.request = fake_request  # type: ignore[assignment]
    return OrderManager(client)


@contextmanager
def _capture_to(sample_path):
    # point the trading_bot logger at a throwaway file for the duration of one order
    logger = logging.getLogger("trading_bot")
    handler = logging.FileHandler(sample_path, mode="w", encoding="utf-8")
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
    logger.addHandler(handler)
    try:
        yield
    finally:
        handler.close()
        logger.removeHandler(handler)


def main() -> int:
    os.makedirs(SAMPLE_DIR, exist_ok=True)
    configure_logging(level=logging.INFO)

    with _capture_to(os.path.join(SAMPLE_DIR, "market_order.log")):
        manager = _build_manager()
        manager.place_order("BTCUSDT", "BUY", "MARKET", "0.010")

    with _capture_to(os.path.join(SAMPLE_DIR, "limit_order.log")):
        manager = _build_manager()
        manager.place_order("BTCUSDT", "SELL", "LIMIT", "0.010", price="65000")

    print("Sample logs written to:", SAMPLE_DIR)
    for name in ("market_order.log", "limit_order.log"):
        print("  -", os.path.join("sample_logs", name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
