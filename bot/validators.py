"""Input validation - shared by the CLI and the order layer so error messages
stay consistent instead of failing deep inside a request somewhere.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

VALID_SIDES = ("BUY", "SELL")
VALID_ORDER_TYPES = ("MARKET", "LIMIT", "STOP_LIMIT")


class ValidationError(ValueError):
    pass


def validate_symbol(symbol: str) -> str:
    if not symbol or not symbol.strip():
        raise ValidationError("symbol is required (e.g. BTCUSDT)")
    normalized = symbol.strip().upper()
    if not normalized.isalnum():
        raise ValidationError(
            f"symbol '{symbol}' is invalid: use letters/digits only (e.g. BTCUSDT)"
        )
    if len(normalized) < 5:
        raise ValidationError(
            f"symbol '{symbol}' looks too short; expected something like BTCUSDT"
        )
    return normalized


def validate_side(side: str) -> str:
    if not side:
        raise ValidationError("side is required (BUY or SELL)")
    normalized = side.strip().upper()
    if normalized not in VALID_SIDES:
        raise ValidationError(
            f"side '{side}' is invalid: choose one of {', '.join(VALID_SIDES)}"
        )
    return normalized


def validate_order_type(order_type: str) -> str:
    if not order_type:
        raise ValidationError("order type is required (MARKET, LIMIT or STOP_LIMIT)")
    normalized = order_type.strip().upper().replace("-", "_")
    if normalized not in VALID_ORDER_TYPES:
        raise ValidationError(
            f"order type '{order_type}' is invalid: choose one of "
            f"{', '.join(VALID_ORDER_TYPES)}"
        )
    return normalized


def validate_positive_decimal(value, field_name: str) -> Decimal:
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValidationError(f"{field_name} is required and must be a positive number")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValidationError(f"{field_name} '{value}' is not a valid number")
    if parsed <= 0:
        raise ValidationError(f"{field_name} must be greater than 0 (got {value})")
    if not parsed.is_finite():
        raise ValidationError(f"{field_name} must be a finite number (got {value})")
    return parsed


def validate_order(symbol: str, side: str, order_type: str, quantity,
                   price: Optional[object] = None,
                   stop_price: Optional[object] = None) -> dict:
    # raises ValidationError on the first thing that's wrong
    normalized = {
        "symbol": validate_symbol(symbol),
        "side": validate_side(side),
        "type": validate_order_type(order_type),
        "quantity": validate_positive_decimal(quantity, "quantity"),
    }

    order_type_norm = normalized["type"]

    if order_type_norm in ("LIMIT", "STOP_LIMIT"):
        if price is None:
            raise ValidationError(f"price is required for {order_type_norm} orders")
        normalized["price"] = validate_positive_decimal(price, "price")

    if order_type_norm == "STOP_LIMIT":
        if stop_price is None:
            raise ValidationError("stop_price is required for STOP_LIMIT orders")
        normalized["stop_price"] = validate_positive_decimal(stop_price, "stop_price")

    return normalized
