"""Turns a validated order request into Binance API params and places it.

Handles MARKET, LIMIT and STOP_LIMIT (bonus).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Optional

from .client import BinanceFuturesClient
from .logging_config import get_logger
from .validators import validate_order

logger = get_logger("orders")


def _fmt(value: Decimal) -> str:
    # Decimal("0.0100").normalize() -> "1E-2", so use format() instead to
    # keep plain decimal notation
    return format(value.normalize(), "f")


class OrderManager:
    def __init__(self, client: BinanceFuturesClient):
        self.client = client

    def build_params(self, symbol: str, side: str, order_type: str, quantity,
                     price: Optional[object] = None,
                     stop_price: Optional[object] = None,
                     time_in_force: str = "GTC") -> Dict[str, Any]:
        clean = validate_order(symbol, side, order_type, quantity, price, stop_price)

        params: Dict[str, Any] = {
            "symbol": clean["symbol"],
            "side": clean["side"],
            "quantity": _fmt(clean["quantity"]),
        }

        otype = clean["type"]
        if otype == "MARKET":
            params["type"] = "MARKET"
        elif otype == "LIMIT":
            params["type"] = "LIMIT"
            params["price"] = _fmt(clean["price"])
            params["timeInForce"] = time_in_force
        elif otype == "STOP_LIMIT":
            # Binance has no "STOP_LIMIT" type - it's STOP with both a limit
            # price and a stopPrice trigger
            params["type"] = "STOP"
            params["price"] = _fmt(clean["price"])
            params["stopPrice"] = _fmt(clean["stop_price"])
            params["timeInForce"] = time_in_force

        return params

    def place_order(self, symbol: str, side: str, order_type: str, quantity,
                    price: Optional[object] = None,
                    stop_price: Optional[object] = None,
                    time_in_force: str = "GTC") -> Dict[str, Any]:
        params = self.build_params(
            symbol, side, order_type, quantity, price, stop_price, time_in_force
        )
        logger.info("Placing order: %s", params)
        raw = self.client.new_order(params)

        # MARKET orders sometimes come back from the POST as NEW with no
        # avgPrice yet - the fill hasn't settled server-side. Re-query once so
        # we report what actually got filled instead of an empty price.
        if params["type"] == "MARKET" and raw.get("orderId") is not None:
            try:
                raw = self.client.get_order(params["symbol"], raw["orderId"])
            except Exception as exc:  # noqa: BLE001 - this is best-effort, don't fail the order over it
                logger.warning("Could not re-query market order fill: %s", exc)

        summary = summarize_order_response(raw)
        logger.info(
            "Order accepted: id=%s status=%s executedQty=%s avgPrice=%s",
            summary["orderId"], summary["status"],
            summary["executedQty"], summary["avgPrice"],
        )
        return {"request": params, "response": raw, "summary": summary}


def summarize_order_response(raw: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "orderId": raw.get("orderId"),
        "symbol": raw.get("symbol"),
        "side": raw.get("side"),
        "type": raw.get("type"),
        "status": raw.get("status"),
        "origQty": raw.get("origQty"),
        "executedQty": raw.get("executedQty"),
        "avgPrice": raw.get("avgPrice"),
        "price": raw.get("price"),
        "stopPrice": raw.get("stopPrice"),
    }
