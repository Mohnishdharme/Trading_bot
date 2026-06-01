# Binance Futures Testnet Trading Bot

A structured Python CLI tool to place **MARKET**, **LIMIT**, and **STOP_LIMIT** orders on the [Binance Futures Testnet (USDT-M)](https://testnet.binancefuture.com).

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py        # Package public API
│   ├── client.py          # Binance Futures Testnet API wrapper
│   ├── orders.py          # Order orchestration + OrderResult dataclass
│   ├── validators.py      # CLI input validation
│   └── logging_config.py  # Colored console + rotating file logging
├── cli.py                 # CLI entry point (argparse)
├── logs/                  # Auto-created; contains trading_bot.log
├── requirements.txt
└── README.md
```

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Get Testnet API credentials

1. Go to [https://testnet.binancefuture.com](https://testnet.binancefuture.com) and log in with GitHub.
2. Generate an API key/secret from the dashboard.

### 3. Set environment variables

**Windows (PowerShell)**
```powershell
$env:BINANCE_TESTNET_API_KEY    = "your_key_here"
$env:BINANCE_TESTNET_API_SECRET = "your_secret_here"
```

**Linux / macOS**
```bash
export BINANCE_TESTNET_API_KEY="your_key_here"
export BINANCE_TESTNET_API_SECRET="your_secret_here"
```

---

## Usage

Run from the `trading_bot/` directory:

```bash
python cli.py place [OPTIONS]
```

### Required flags

| Flag | Description |
|------|-------------|
| `--symbol` / `-s` | Trading pair (e.g. `BTCUSDT`) |
| `--side` | `BUY` or `SELL` |
| `--type` / `-t` | `MARKET`, `LIMIT`, or `STOP_LIMIT` |
| `--qty` / `-q` | Order quantity (e.g. `0.01`) |

### Optional flags

| Flag | Default | Description |
|------|---------|-------------|
| `--price` / `-p` | — | Limit price (required for `LIMIT` and `STOP_LIMIT`) |
| `--stop-price` | — | Trigger price (required for `STOP_LIMIT`) |
| `--tif` | `GTC` | Time-in-force: `GTC`, `IOC`, `FOK` |
| `--api-key` | env var | Testnet API key (overrides env var) |
| `--api-secret` | env var | Testnet API secret (overrides env var) |
| `--log-level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

---

## Examples

### Market buy
```bash
python cli.py place --symbol BTCUSDT --side BUY --type MARKET --qty 0.01
```

### Limit sell
```bash
python cli.py place --symbol ETHUSDT --side SELL --type LIMIT --qty 0.1 --price 3500
```

### Stop-limit buy (trigger at 62000, execute at 62100)
```bash
python cli.py place --symbol BTCUSDT --side BUY --type STOP_LIMIT \
    --qty 0.01 --price 62100 --stop-price 62000
```

### Stop-limit sell (trigger at 60000, execute at 59900)
```bash
python cli.py place --symbol BTCUSDT --side SELL --type STOP_LIMIT \
    --qty 0.01 --price 59900 --stop-price 60000
```

---

## Order Types

| Type | Description |
|------|-------------|
| `MARKET` | Executes immediately at the best available price |
| `LIMIT` | Executes only at the specified price or better |
| `STOP_LIMIT` | Triggers a limit order when the market reaches the stop price |

### Stop-Limit Rules

| Side | Stop Price vs Limit Price |
|------|--------------------------|
| BUY  | `stop_price` **<** `limit_price` |
| SELL | `stop_price` **>** `limit_price` |

---

## Output

Every command prints:
1. **Order Request Summary** — symbol, side, type, quantity, prices
2. **Order Response Details** — `orderId`, `status`, `executedQty`, `avgPrice`
3. **Success / Failure message**

Logs are also written to `logs/trading_bot.log` (rotating, max 5 MB × 3 backups).

---

## Architecture

```
cli.py  ──validates──▶  bot/validators.py
        ──constructs──▶  bot/client.py  (BinanceFuturesClient)
        ──calls──▶       bot/orders.py  (place_order)
                              │
                              └──▶  BinanceFuturesClient.place_*_order()
                                         │
                                         └──▶  Binance Futures Testnet API
```

The **client layer** (`client.py`) owns all raw API calls.  
The **order layer** (`orders.py`) orchestrates, converts Decimals to strings, and returns `OrderResult`.  
The **CLI layer** (`cli.py`) handles user I/O only.
