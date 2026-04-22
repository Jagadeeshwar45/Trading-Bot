# 🤖 Binance Futures Testnet Trading Bot

A clean, production-ready Python CLI application that places orders on the **Binance Futures Testnet (USDT-M)**. Built with structured code separation, structured logging, and robust error handling.

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py          # Package marker
│   ├── client.py            # Binance REST API client (signing, HTTP, logging)
│   ├── orders.py            # Order placement logic + response formatting
│   ├── validators.py        # Input validation (raises ValueError on bad input)
│   └── logging_config.py   # Rotating file + console logging setup
├── cli.py                   # CLI entry point (argparse sub-commands)
├── logs/
│   └── trading_bot.log      # Auto-created; sample logs included
├── requirements.txt
└── README.md
```

---

## Setup

### 1 — Get Testnet Credentials

1. Visit [https://testnet.binancefuture.com](https://testnet.binancefuture.com)
2. Sign up / log in with your GitHub account
3. Go to **API Management** → generate a new key pair
4. Copy your **API Key** and **Secret Key**

### 2 — Clone & Install

```bash
git clone https://github.com/Jagadeeshwar45/Trading-Bot.git
cd trading-bot

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 3 — Create .env File

Create a `.env` file in the project root directory:

```bash
# Create .env file
touch .env
```

Add your testnet credentials to the `.env` file:

```env
BINANCE_API_KEY=your_testnet_api_key
BINANCE_API_SECRET=your_testnet_api_secret
```

>  Never hard-code credentials in source files. Always use environment variables stored in `.env` file. Make sure to add `.env` to your `.gitignore` file.

---

## How to Run

### Place a Market Order

```bash
# BUY 0.001 BTC at market price
python cli.py place-order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

# SELL 0.01 ETH at market price
python cli.py place-order --symbol ETHUSDT --side SELL --type MARKET --quantity 0.01
```

### Place a Limit Order

```bash
# SELL 0.001 BTC at $59,000 (GTC)
python cli.py place-order --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.001 --price 59000

# BUY 0.01 ETH at $3,200 (IOC)
python cli.py place-order --symbol ETHUSDT --side BUY --type LIMIT --quantity 0.01 --price 3200 --time-in-force IOC
```

### Place a Stop-Market Order

```bash
# SELL 0.001 BTC when price drops below $56,000
python cli.py place-order --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.001 --stop-price 56000
```

### Place a Stop-Limit Order *(Bonus 1 — 4th order type)*

```bash
# BUY 0.001 BTC: trigger at $60,000, execute limit at $60,100
python cli.py place-order --symbol BTCUSDT --side BUY --type STOP_LIMIT --quantity 0.001 --stop-price 60000 --price 60100
```

### Interactive Menu CLI *(Bonus 2 — enhanced UX)*

```bash
python menu_cli.py
```

Guides you through every field with numbered menus, real-time validation, colour output, and a confirmation preview before submitting.

### Web UI *(Bonus 3 — lightweight UI)*

```bash
python ui.py
# Open http://localhost:5000
```

### View Open Orders

```bash
python cli.py open-orders                   # all symbols
python cli.py open-orders --symbol BTCUSDT  # filtered
```

### View Account Balance

```bash
python cli.py account
```

### Verbose Debug Logging

```bash
python cli.py --log-level DEBUG place-order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

---

## Sample Output

```
┌─────────────────── ORDER REQUEST ───────────────────┐
  Symbol     : BTCUSDT
  Side       : BUY
  Type       : MARKET
  Quantity   : 0.001
└─────────────────────────────────────────────────────┘

┌─────────────────── ORDER RESPONSE ──────────────────┐
  Order ID   : 4609939958
  Symbol     : BTCUSDT
  Side       : BUY
  Type       : MARKET
  Status     : FILLED
  Quantity   : 0.001
  Exec. Qty  : 0.001
  Avg Price  : 57832.1
  Time inFrc : GTC
  Client OID : x-Ee1OE7pKHUVRPGKqCm5
└─────────────────────────────────────────────────────┘

✅  Order placed successfully!
```

---

## Logging

All API requests, responses, and errors are written to **`logs/trading_bot.log`** (rotating, max 5 MB, 3 backups).

Console output respects the `--log-level` flag (default `INFO`). The file always captures `DEBUG` level for complete audit trails.

Log format:
```
YYYY-MM-DD HH:MM:SS | LEVEL    | logger_name | message
```

---

## Error Handling

| Scenario | Behaviour |
|---|---|
| Missing API keys | Prints clear instructions, exits with code 1 |
| Invalid input (bad symbol, missing price) | Validation error before any API call, exits 2 |
| Binance API rejection (e.g. bad qty) | Prints API error code + message, exits 3 |
| Network failure / timeout | Prints network error, exits 4 |

---

## Assumptions

- Only **USDT-M perpetual futures** on the testnet are targeted
- Quantity precision must match the symbol's `stepSize` (testnet is lenient); production use should fetch `exchangeInfo` to enforce filter rules
- Four order types supported: MARKET, LIMIT, STOP_MARKET, STOP_LIMIT
- Credentials are loaded from `.env` file using python-dotenv
- Python 3.9+ required
- Flask is only required if using the web UI (`ui.py`)

---

## Bonus Features

| Bonus | Implementation |
|---|---|
| Third+ order type | STOP_LIMIT added (4th type) — requires both `--stop-price` and `--price` |
| Enhanced CLI UX | `menu_cli.py` — numbered menus, inline validation, colour output, confirmation |
| Lightweight UI | `ui.py` — Flask web form, dynamic fields, order history table |

---

## Dependencies

| Package | Purpose |
|---|---|
| `requests` | HTTP client for Binance REST API |
| `python-dotenv` | Load environment variables from `.env` file |
| `flask` | Web UI only — `pip install flask` before running `ui.py` |
