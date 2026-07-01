#!/usr/bin/env python3
"""CLI entry point. Run `python cli.py --help` for flags, or see README.md."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Optional

from bot.client import BinanceAPIError, BinanceFuturesClient, BinanceRequestError
from bot.logging_config import configure_logging, get_logger
from bot.orders import OrderManager, summarize_order_response
from bot.validators import ValidationError, validate_order

logger = get_logger("cli")


def load_dotenv(path: str = ".env") -> None:
    # didn't want to pull in python-dotenv for one file, this covers it
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


def get_credentials():
    return os.environ.get("BINANCE_API_KEY"), os.environ.get("BINANCE_API_SECRET")


def print_request_summary(symbol, side, order_type, quantity, price, stop_price):
    print("\n" + "=" * 52)
    print(" ORDER REQUEST SUMMARY")
    print("=" * 52)
    print(f"  Symbol      : {symbol}")
    print(f"  Side        : {side}")
    print(f"  Type        : {order_type}")
    print(f"  Quantity    : {quantity}")
    if price is not None:
        print(f"  Price       : {price}")
    if stop_price is not None:
        print(f"  Stop Price  : {stop_price}")
    print("=" * 52)


def print_order_response(summary: dict) -> None:
    print("\n" + "-" * 52)
    print(" ORDER RESPONSE")
    print("-" * 52)
    print(f"  Order ID    : {summary.get('orderId')}")
    print(f"  Symbol      : {summary.get('symbol')}")
    print(f"  Status      : {summary.get('status')}")
    print(f"  Orig Qty    : {summary.get('origQty')}")
    print(f"  Executed Qty: {summary.get('executedQty')}")
    print(f"  Avg Price   : {summary.get('avgPrice')}")
    print("-" * 52)


def run_order(args) -> int:
    """Validates, optionally submits the order, prints the result. Returns an exit code."""
    symbol = args.symbol
    side = args.side
    order_type = args.type
    quantity = args.quantity
    price = args.price
    stop_price = args.stop_price

    # fail fast on obviously bad input before printing anything or touching the API
    try:
        validate_order(symbol, side, order_type, quantity, price, stop_price)
    except ValidationError as exc:
        logger.warning("Validation failed: %s", exc)
        print(f"\n[INPUT ERROR] {exc}\n")
        return 2

    print_request_summary(symbol, side, order_type, quantity, price, stop_price)

    if args.dry_run:
        # build_params doesn't actually touch self, so skip constructing a
        # real OrderManager (which would need a client) just for this
        from bot.orders import OrderManager as _OM
        params = _OM.build_params(
            _OM.__new__(_OM), symbol, side, order_type, quantity, price, stop_price
        )
        logger.info("DRY RUN — would submit: %s", params)
        print("\n[DRY RUN] Validated and built request; API was not called.")
        print(f"[DRY RUN] Prepared params: {params}\n")
        return 0

    api_key, api_secret = get_credentials()
    if not api_key or not api_secret:
        msg = ("Missing API credentials. Set BINANCE_API_KEY and "
               "BINANCE_API_SECRET (see README / .env.example).")
        logger.error(msg)
        print(f"\n[CONFIG ERROR] {msg}\n")
        return 3

    try:
        client = BinanceFuturesClient(api_key, api_secret, base_url=args.base_url)
        manager = OrderManager(client)
        result = manager.place_order(
            symbol, side, order_type, quantity, price, stop_price
        )
    except ValidationError as exc:
        logger.warning("Validation failed: %s", exc)
        print(f"\n[INPUT ERROR] {exc}\n")
        return 2
    except BinanceAPIError as exc:
        logger.error("Order rejected by Binance: %s", exc)
        print(f"\n[API ERROR] {exc}")
        print("[FAILURE] Order was NOT placed.\n")
        return 4
    except BinanceRequestError as exc:
        logger.error("Network failure: %s", exc)
        print(f"\n[NETWORK ERROR] {exc}")
        print("[FAILURE] Order was NOT placed.\n")
        return 5
    except Exception as exc:  # noqa: BLE001 - catch-all so the CLI never dumps a raw traceback
        logger.exception("Unexpected error placing order")
        print(f"\n[UNEXPECTED ERROR] {exc}")
        print("[FAILURE] Order was NOT placed.\n")
        return 1

    print_order_response(result["summary"])
    print(f"\n[SUCCESS] Order placed. Order ID: {result['summary'].get('orderId')}\n")
    return 0


def _prompt(label: str, allowed=None, optional=False) -> Optional[str]:
    while True:
        raw = input(f"  {label}: ").strip()
        if not raw and optional:
            return None
        if not raw:
            print("    -> value required, try again.")
            continue
        if allowed and raw.upper() not in allowed:
            print(f"    -> choose one of {', '.join(allowed)}")
            continue
        return raw


def run_interactive(args) -> int:
    print("\n=== Binance Futures Testnet — Interactive Order ===")
    symbol = _prompt("Symbol (e.g. BTCUSDT)")
    side = _prompt("Side (BUY/SELL)", allowed=("BUY", "SELL"))
    order_type = _prompt(
        "Type (MARKET/LIMIT/STOP_LIMIT)",
        allowed=("MARKET", "LIMIT", "STOP_LIMIT"),
    ).upper()
    quantity = _prompt("Quantity")

    price = None
    stop_price = None
    if order_type in ("LIMIT", "STOP_LIMIT"):
        price = _prompt("Limit price")
    if order_type == "STOP_LIMIT":
        stop_price = _prompt("Stop (trigger) price")

    # stuff the answers back into args and reuse run_order() so both paths
    # behave identically
    args.symbol = symbol
    args.side = side.upper()
    args.type = order_type
    args.quantity = quantity
    args.price = price
    args.stop_price = stop_price
    return run_order(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading-bot",
        description="Place MARKET / LIMIT / STOP_LIMIT orders on Binance "
                    "Futures Testnet (USDT-M).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--symbol", help="Trading pair, e.g. BTCUSDT")
    parser.add_argument("--side", help="BUY or SELL")
    parser.add_argument("--type", dest="type",
                        help="MARKET, LIMIT or STOP_LIMIT")
    parser.add_argument("--quantity", help="Order quantity (base asset)")
    parser.add_argument("--price", help="Limit price (required for LIMIT/STOP_LIMIT)")
    parser.add_argument("--stop-price", dest="stop_price",
                        help="Trigger price (required for STOP_LIMIT)")
    parser.add_argument("--base-url", dest="base_url",
                        default="https://testnet.binancefuture.com",
                        help="API base URL (default: testnet)")
    parser.add_argument("--interactive", "-i", action="store_true",
                        help="Launch guided interactive prompt")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate and log without calling the API")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Verbose console logging (DEBUG)")
    return parser


def main(argv=None) -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)

    import logging
    configure_logging(level=logging.DEBUG if args.verbose else logging.INFO)

    if args.interactive:
        return run_interactive(args)

    # not --interactive, so these have to come from flags
    required = {"symbol": args.symbol, "side": args.side,
                "type": args.type, "quantity": args.quantity}
    missing = [name for name, val in required.items() if not val]
    if missing:
        parser.print_help()
        print(f"\n[INPUT ERROR] Missing required argument(s): "
              f"{', '.join('--' + m for m in missing)}")
        print("Or run with --interactive for a guided prompt.\n")
        return 2

    return run_order(args)


if __name__ == "__main__":
    sys.exit(main())
