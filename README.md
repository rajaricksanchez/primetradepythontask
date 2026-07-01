# Simplified Trading Bot — Binance Futures Testnet (USDT-M)

A CLI that places MARKET, LIMIT, and STOP-LIMIT (bonus) orders on the
[Binance Futures Testnet](https://testnet.binancefuture.com). Validates
input, logs every request/response, and doesn't crash with a raw traceback
when something goes wrong.

```
bot/
  client.py          - REST client (signing, HTTP, error mapping)
  orders.py          - builds order params, calls the client
  validators.py       - input validation
  logging_config.py  - rotating file + console logging
cli.py                - argparse CLI, flags or --interactive
scripts/generate_sample_logs.py  - regenerates sample_logs/ (mocked, no keys needed)
sample_logs/          - committed example logs
```

`client.py` and `cli.py` are kept separate on purpose — `orders.py` and
`validators.py` sit in between so neither layer has to know about the other.

## Setup

1. Register at https://testnet.binancefuture.com and generate an API key/secret
   under the API Key tab. The testnet funds your account with fake USDT
   automatically.
2. ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. ```bash
   cp .env.example .env
   # edit .env, paste in your testnet key + secret
   ```
   `.env` is git-ignored. You can also just export the two vars instead:
   ```bash
   export BINANCE_API_KEY=xxxx
   export BINANCE_API_SECRET=yyyy
   ```

## Usage

```bash
# market order
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

# limit order
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000

# stop-limit (bonus) - stop_price triggers, price is the limit once triggered
python cli.py --symbol BTCUSDT --side BUY --type STOP_LIMIT \
    --quantity 0.01 --price 66000 --stop-price 65800

# guided prompts instead of flags
python cli.py --interactive

# validate + log without actually calling the API
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --dry-run
```

`--verbose` bumps console logging to DEBUG. `python cli.py --help` for the
full flag list.

Sample output:
```
====================================================
 ORDER REQUEST SUMMARY
====================================================
  Symbol      : BTCUSDT
  Side        : BUY
  Type        : MARKET
  Quantity    : 0.01
====================================================
----------------------------------------------------
 ORDER RESPONSE
----------------------------------------------------
  Order ID    : 4038021
  Symbol      : BTCUSDT
  Status      : FILLED
  Executed Qty: 0.010
  Avg Price   : 64950.20
----------------------------------------------------
[SUCCESS] Order placed. Order ID: 4038021
```

## Logging

Everything goes to `logs/trading_bot.log` (rotates at 1MB, keeps 5 backups)
and to the console. Requests, responses and errors are all logged; API key
and signature are redacted (see `client._redact`).

Two example logs are committed under `sample_logs/` — one MARKET order, one
LIMIT order. Regenerate them with:
```bash
python scripts/generate_sample_logs.py
```
(no real keys needed, the HTTP layer is mocked)

## Error handling / exit codes

| situation                  | prefix                | exit code |
|-----------------------------|------------------------|-----------|
| success                     | `[SUCCESS]`            | 0         |
| bad input                   | `[INPUT ERROR]`        | 2         |
| missing API keys            | `[CONFIG ERROR]`       | 3         |
| Binance rejected the order  | `[API ERROR]`          | 4         |
| network/timeout             | `[NETWORK ERROR]`      | 5         |
| anything else                | `[UNEXPECTED ERROR]`   | 1         |

## Notes / assumptions

- Testnet only (`https://testnet.binancefuture.com`), never live trading.
- Assumes one-way position mode, so `positionSide` is never sent. If your
  testnet account is in hedge mode you'll need to switch it back or add that
  param yourself.
- LIMIT and STOP_LIMIT always use `timeInForce=GTC`.
- "Stop-Limit" isn't a real Binance order type — it's implemented as
  `type=STOP` with both a limit `price` and a `stopPrice` trigger.
- Quantity/price are only checked for "positive number" here; Binance still
  enforces the exchange's actual lot size / tick size / min notional and
  will reject anything that doesn't fit those.

## Bonus stuff included

- Third order type (STOP_LIMIT)
- `--interactive` mode with per-field re-prompting
- `--dry-run`
