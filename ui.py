#!/usr/bin/env python3
"""
ui.py – Lightweight web UI for the Binance Futures Testnet Trading Bot.

Uses only Flask (no JS framework). Serves a single-page form with live
validation feedback, order history table, and account panel.

Run:
    pip install flask
    python ui.py
    Open: http://localhost:5000
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from typing import Optional

from flask import Flask, render_template_string, request, redirect, url_for, flash

from bot.logging_config import setup_logging
from bot.client import BinanceFuturesClient, BinanceClientError
from bot.orders import place_order
from bot.validators import POPULAR_SYMBOLS, ORDER_TYPE_DESCRIPTIONS

logger = setup_logging(os.environ.get("LOG_LEVEL", "INFO"))

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "trading-bot-ui-secret")

# In-memory order history (resets on server restart)
ORDER_HISTORY: list[dict] = []

API_KEY    = os.environ.get("BINANCE_API_KEY", "")
API_SECRET = os.environ.get("BINANCE_API_SECRET", "")


def _get_client() -> Optional[BinanceFuturesClient]:
    if not API_KEY or not API_SECRET:
        return None
    return BinanceFuturesClient(api_key=API_KEY, api_secret=API_SECRET)


# ─── HTML template ────────────────────────────────────────────────────────────

TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Trading Bot — Testnet UI</title>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

    :root {
      --bg: #0d1117;
      --surface: #161b22;
      --surface2: #1e2631;
      --border: #30363d;
      --text: #e6edf3;
      --muted: #8b949e;
      --accent: #f0b90b;   /* Binance yellow */
      --green: #3fb950;
      --red: #f85149;
      --blue: #58a6ff;
      --radius: 8px;
    }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      padding: 0 0 60px;
      font-size: 14px;
    }

    /* ── Header ── */
    header {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 0 32px;
      display: flex;
      align-items: center;
      gap: 16px;
      height: 56px;
    }
    .logo { font-size: 20px; font-weight: 700; color: var(--accent); letter-spacing: -0.5px; }
    .badge {
      background: #1a2b1a; color: var(--green);
      border: 1px solid #2d4a2d;
      border-radius: 4px; padding: 2px 8px; font-size: 11px; font-weight: 600;
    }
    nav a {
      color: var(--muted); text-decoration: none; font-size: 13px;
      margin-left: 24px;
      transition: color .15s;
    }
    nav a:hover { color: var(--text); }

    /* ── Layout ── */
    .container { max-width: 1100px; margin: 0 auto; padding: 32px 24px; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; }
    @media (max-width: 820px) { .grid { grid-template-columns: 1fr; } }

    /* ── Card ── */
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      overflow: hidden;
    }
    .card-header {
      padding: 14px 20px;
      border-bottom: 1px solid var(--border);
      font-weight: 600;
      font-size: 13px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .card-body { padding: 20px; }

    /* ── Form ── */
    .form-row { margin-bottom: 16px; }
    label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 6px; font-weight: 500; }
    input[type=text], input[type=number], input[type=password], select {
      width: 100%;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 8px 12px;
      color: var(--text);
      font-size: 14px;
      outline: none;
      transition: border-color .15s;
    }
    input[type=text]:focus, input[type=number]:focus, input[type=password]:focus, select:focus {
      border-color: var(--accent);
    }
    select option { background: var(--surface); }
    .hint { font-size: 11px; color: var(--muted); margin-top: 4px; }

    .side-toggle { display: flex; gap: 8px; }
    .side-btn {
      flex: 1; padding: 10px;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: var(--bg);
      color: var(--muted);
      cursor: pointer;
      font-size: 14px; font-weight: 600;
      text-align: center;
      transition: all .15s;
    }
    .side-btn input { display: none; }
    .side-btn.buy  { border-color: var(--green); color: var(--green); }
    .side-btn.sell { border-color: var(--red);   color: var(--red);   }

    .submit-btn {
      width: 100%;
      padding: 12px;
      background: var(--accent);
      color: #000;
      border: none;
      border-radius: 6px;
      font-size: 15px; font-weight: 700;
      cursor: pointer;
      margin-top: 8px;
      transition: opacity .15s;
    }
    .submit-btn:hover { opacity: .9; }

    /* ── Alerts ── */
    .alert {
      padding: 12px 16px;
      border-radius: 6px;
      margin-bottom: 20px;
      font-size: 13px;
      display: flex;
      align-items: flex-start;
      gap: 8px;
    }
    .alert-success { background: #1a2b1a; border: 1px solid #2d4a2d; color: var(--green); }
    .alert-error   { background: #2b1a1a; border: 1px solid #4a2d2d; color: var(--red); }
    .alert-warn    { background: #2b2a1a; border: 1px solid #4a4a2d; color: var(--accent); }

    /* ── Order table ── */
    .full-width { grid-column: 1 / -1; }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th { color: var(--muted); font-weight: 500; font-size: 11px; text-transform: uppercase;
         letter-spacing: .05em; padding: 8px 12px; text-align: left;
         border-bottom: 1px solid var(--border); }
    td { padding: 10px 12px; border-bottom: 1px solid var(--border); }
    tr:last-child td { border-bottom: none; }
    tr:hover td { background: var(--surface2); }
    .tag {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 4px;
      font-size: 11px; font-weight: 600;
    }
    .tag-buy  { background: #1a2b1a; color: var(--green); }
    .tag-sell { background: #2b1a1a; color: var(--red); }
    .tag-filled { background: #1a2b2b; color: var(--blue); }
    .tag-new    { background: #2b2a1a; color: var(--accent); }

    /* ── Auth Status (Replaces form inputs) ── */
    .auth-status {
      display: flex; align-items: center; gap: 12px;
      padding: 12px 16px; margin-bottom: 16px;
      background: rgba(63, 185, 80, 0.05); 
      border: 1px solid rgba(63, 185, 80, 0.2); 
      border-radius: 6px;
    }
    .auth-icon { font-size: 18px; }
    .auth-info { display: flex; flex-direction: column; }
    .auth-info strong { color: var(--green); font-size: 13px; font-weight: 600; }
    .auth-info span { color: var(--muted); font-size: 11px; margin-top: 2px; }

    /* ── Stat row ── */
    .stats { display: flex; gap: 0; }
    .stat {
      flex: 1; padding: 16px 20px;
      border-right: 1px solid var(--border);
    }
    .stat:last-child { border-right: none; }
    .stat-label { font-size: 11px; color: var(--muted); margin-bottom: 4px; }
    .stat-value { font-size: 20px; font-weight: 700; }
    .stat-unit  { font-size: 11px; color: var(--muted); margin-left: 4px; }

    .empty { color: var(--muted); text-align: center; padding: 32px; font-size: 13px; }

    /* ── Symbols bar ── */
    .symbols { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
    .sym-chip {
      padding: 3px 10px;
      border: 1px solid var(--border);
      border-radius: 4px;
      font-size: 11px; font-weight: 600;
      cursor: pointer;
      transition: all .12s;
      color: var(--muted);
      user-select: none;
    }
    .sym-chip:hover { border-color: var(--accent); color: var(--accent); }
  </style>
</head>
<body>

<header>
  <span class="logo">⚡ TradingBot</span>
  <span class="badge">TESTNET</span>
  <nav style="margin-left: auto">
    <a href="/">Place Order</a>
    <a href="https://testnet.binancefuture.com" target="_blank">Testnet ↗</a>
  </nav>
</header>

<div class="container">

  {% with messages = get_flashed_messages(with_categories=True) %}
    {% for category, message in messages %}
      <div class="alert alert-{{ category }}">
        {% if category == 'success' %}✔{% elif category == 'error' %}✘{% else %}⚠{% endif %}
        {{ message }}
      </div>
    {% endfor %}
  {% endwith %}

  <div class="grid">

    <div class="card">
      <div class="card-header">
        <span>📋</span> New Futures Order
      </div>
      <div class="card-body">
        <form method="POST" action="/order" id="orderForm">

          <div class="auth-status">
            <div class="auth-icon">🔒</div>
            <div class="auth-info">
              {% if has_env_key and has_env_secret %}
                <strong>Environment Secured</strong>
                <span>API keys loaded automatically from server environment.</span>
              {% else %}
                <strong style="color: var(--red);">Warning: Keys Missing</strong>
                <span>Please configure your .env file with valid API credentials.</span>
              {% endif %}
            </div>
          </div>

          <hr style="border-color: var(--border); margin: 16px 0;">

          <div class="form-row">
            <label>Symbol</label>
            <input type="text" name="symbol" id="symbolInput"
                   value="{{ last.symbol or 'BTCUSDT' }}"
                   placeholder="e.g. BTCUSDT" required autocomplete="off">
            <div class="symbols">
              {% for s in symbols %}
                <span class="sym-chip" onclick="setSymbol('{{ s }}')">{{ s }}</span>
              {% endfor %}
            </div>
          </div>

          <div class="form-row">
            <label>Side</label>
            <div class="side-toggle">
              <label class="side-btn buy">
                <input type="radio" name="side" value="BUY"
                  {% if not last.side or last.side == 'BUY' %}checked{% endif %}>
                ▲ BUY / LONG
              </label>
              <label class="side-btn sell">
                <input type="radio" name="side" value="SELL"
                  {% if last.side == 'SELL' %}checked{% endif %}>
                ▼ SELL / SHORT
              </label>
            </div>
          </div>

          <div class="form-row">
            <label>Order Type</label>
            <select name="order_type" id="orderType" onchange="updateFields()">
              {% for t, desc in order_type_descs.items() %}
                <option value="{{ t }}" {% if last.order_type == t %}selected{% endif %}>
                  {{ t }} — {{ desc }}
                </option>
              {% endfor %}
            </select>
          </div>

          <div class="form-row">
            <label>Quantity</label>
            <input type="number" name="quantity" id="quantity"
                   value="{{ last.quantity or '' }}"
                   step="any" min="0.0001" placeholder="0.001" required>
            <p class="hint">Amount of the base asset (e.g. BTC)</p>
          </div>

          <div class="form-row" id="priceRow">
            <label>Limit Price (USDT)</label>
            <input type="number" name="price" id="price"
                   value="{{ last.price or '' }}"
                   step="any" min="0" placeholder="e.g. 65000">
            <p class="hint">Required for LIMIT and STOP_LIMIT orders</p>
          </div>

          <div class="form-row" id="stopPriceRow">
            <label>Stop (Trigger) Price (USDT)</label>
            <input type="number" name="stop_price" id="stop_price"
                   value="{{ last.stop_price or '' }}"
                   step="any" min="0" placeholder="e.g. 60000">
            <p class="hint">Required for STOP_MARKET and STOP_LIMIT orders</p>
          </div>

          <div class="form-row" id="tifRow">
            <label>Time in Force</label>
            <select name="time_in_force">
              <option value="GTC">GTC — Good Till Cancelled</option>
              <option value="IOC">IOC — Immediate or Cancel</option>
              <option value="FOK">FOK — Fill or Kill</option>
            </select>
          </div>

          <button type="submit" class="submit-btn" {% if not has_env_key or not has_env_secret %}disabled style="opacity: 0.5; cursor: not-allowed;"{% endif %}>Place Order →</button>
        </form>
      </div>
    </div>

    <div style="display: flex; flex-direction: column; gap: 24px;">

      {% if result %}
      <div class="card">
        <div class="card-header"><span>✅</span> Last Order Result</div>
        <div class="stats">
          <div class="stat">
            <div class="stat-label">Order ID</div>
            <div class="stat-value" style="font-size:16px">{{ result.orderId }}</div>
          </div>
          <div class="stat">
            <div class="stat-label">Status</div>
            <div class="stat-value" style="font-size:16px">
              <span class="tag {% if result.status == 'FILLED' %}tag-filled{% else %}tag-new{% endif %}">
                {{ result.status }}
              </span>
            </div>
          </div>
        </div>
        <div class="card-body" style="padding-top: 0;">
          <table>
            <tr><th>Field</th><th>Value</th></tr>
            <tr><td>Symbol</td><td>{{ result.symbol }}</td></tr>
            <tr><td>Side</td><td>
              <span class="tag {% if result.side == 'BUY' %}tag-buy{% else %}tag-sell{% endif %}">
                {{ result.side }}
              </span>
            </td></tr>
            <tr><td>Type</td><td>{{ result.type }}</td></tr>
            <tr><td>Orig Qty</td><td>{{ result.origQty }}</td></tr>
            <tr><td>Exec Qty</td><td>{{ result.executedQty }}</td></tr>
            <tr><td>Avg Price</td><td>{{ result.avgPrice }} USDT</td></tr>
            <tr><td>Client OID</td><td style="font-size:11px;color:var(--muted)">{{ result.clientOrderId }}</td></tr>
          </table>
        </div>
      </div>
      {% endif %}

      <div class="card">
        <div class="card-header"><span>📖</span> Order Type Guide</div>
        <div class="card-body" style="padding: 0;">
          <table>
            <tr>
              <th>Type</th>
              <th>Price?</th>
              <th>Stop?</th>
              <th>When to use</th>
            </tr>
            <tr>
              <td><strong>MARKET</strong></td>
              <td>—</td><td>—</td>
              <td>Instant fill at market</td>
            </tr>
            <tr>
              <td><strong>LIMIT</strong></td>
              <td>✔</td><td>—</td>
              <td>Fill at exact price</td>
            </tr>
            <tr>
              <td><strong>STOP_MARKET</strong></td>
              <td>—</td><td>✔</td>
              <td>Trigger market at stop</td>
            </tr>
            <tr>
              <td><strong>STOP_LIMIT</strong></td>
              <td>✔</td><td>✔</td>
              <td>Trigger limit at stop</td>
            </tr>
          </table>
        </div>
      </div>
    </div>

    <div class="card full-width">
      <div class="card-header">
        <span>🕐</span> Order History
        <span style="margin-left: auto; font-size: 11px; color: var(--muted);">
          {{ history|length }} order(s) this session
        </span>
      </div>
      {% if history %}
      <table>
        <tr>
          <th>Time</th>
          <th>Order ID</th>
          <th>Symbol</th>
          <th>Side</th>
          <th>Type</th>
          <th>Qty</th>
          <th>Price</th>
          <th>Status</th>
        </tr>
        {% for h in history | reverse %}
        <tr>
          <td style="color:var(--muted);font-size:11px">{{ h.time }}</td>
          <td style="font-family:monospace">{{ h.orderId }}</td>
          <td><strong>{{ h.symbol }}</strong></td>
          <td>
            <span class="tag {% if h.side == 'BUY' %}tag-buy{% else %}tag-sell{% endif %}">
              {{ h.side }}
            </span>
          </td>
          <td>{{ h.type }}</td>
          <td>{{ h.origQty }}</td>
          <td>{{ h.avgPrice or h.price or '—' }}</td>
          <td>
            <span class="tag {% if h.status == 'FILLED' %}tag-filled{% else %}tag-new{% endif %}">
              {{ h.status }}
            </span>
          </td>
        </tr>
        {% endfor %}
      </table>
      {% else %}
        <p class="empty">No orders placed yet. Use the form above to place your first order.</p>
      {% endif %}
    </div>

  </div></div><script>
function updateFields() {
  const t = document.getElementById('orderType').value;
  const pr = document.getElementById('priceRow');
  const sp = document.getElementById('stopPriceRow');
  const tif = document.getElementById('tifRow');

  pr.style.display  = (t === 'LIMIT' || t === 'STOP_LIMIT')  ? '' : 'none';
  sp.style.display  = (t === 'STOP_MARKET' || t === 'STOP_LIMIT') ? '' : 'none';
  tif.style.display = (t === 'LIMIT' || t === 'STOP_LIMIT')  ? '' : 'none';

  // required attrs
  document.getElementById('price').required      = (t === 'LIMIT' || t === 'STOP_LIMIT');
  document.getElementById('stop_price').required = (t === 'STOP_MARKET' || t === 'STOP_LIMIT');
}

function setSymbol(s) { document.getElementById('symbolInput').value = s; }

updateFields();
</script>
</body>
</html>
"""


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template_string(
        TEMPLATE,
        symbols=POPULAR_SYMBOLS,
        order_type_descs=ORDER_TYPE_DESCRIPTIONS,
        has_env_key=bool(API_KEY),
        has_env_secret=bool(API_SECRET),
        result=None,
        history=ORDER_HISTORY,
        last={},
    )


@app.route("/order", methods=["POST"])
def submit_order():
    form = request.form

    symbol     = form.get("symbol", "").strip().upper()
    side       = form.get("side", "BUY").strip().upper()
    order_type = form.get("order_type", "MARKET").strip().upper()
    quantity   = form.get("quantity", "").strip()
    price      = form.get("price", "").strip() or None
    stop_price = form.get("stop_price", "").strip() or None
    tif        = form.get("time_in_force", "GTC")

    last = {
        "symbol": symbol, "side": side, "order_type": order_type,
        "quantity": quantity, "price": price, "stop_price": stop_price,
    }

    if not API_KEY or not API_SECRET:
        flash("Server is missing API credentials. Please configure your .env file.", "error")
        return render_template_string(
            TEMPLATE,
            symbols=POPULAR_SYMBOLS,
            order_type_descs=ORDER_TYPE_DESCRIPTIONS,
            has_env_key=bool(API_KEY), has_env_secret=bool(API_SECRET),
            result=None, history=ORDER_HISTORY, last=last,
        )

    client = BinanceFuturesClient(api_key=API_KEY, api_secret=API_SECRET)

    try:
        response = place_order(
            client=client,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
            time_in_force=tif,
        )
    except ValueError as exc:
        flash(f"Validation error: {exc}", "error")
        return render_template_string(
            TEMPLATE,
            symbols=POPULAR_SYMBOLS,
            order_type_descs=ORDER_TYPE_DESCRIPTIONS,
            has_env_key=bool(API_KEY), has_env_secret=bool(API_SECRET),
            result=None, history=ORDER_HISTORY, last=last,
        )
    except BinanceClientError as exc:
        flash(f"API error {exc.code}: {exc.message}", "error")
        return render_template_string(
            TEMPLATE,
            symbols=POPULAR_SYMBOLS,
            order_type_descs=ORDER_TYPE_DESCRIPTIONS,
            has_env_key=bool(API_KEY), has_env_secret=bool(API_SECRET),
            result=None, history=ORDER_HISTORY, last=last,
        )
    except Exception as exc:
        flash(f"Unexpected error: {exc}", "error")
        return render_template_string(
            TEMPLATE,
            symbols=POPULAR_SYMBOLS,
            order_type_descs=ORDER_TYPE_DESCRIPTIONS,
            has_env_key=bool(API_KEY), has_env_secret=bool(API_SECRET),
            result=None, history=ORDER_HISTORY, last=last,
        )

    flash(f"Order placed! ID={response.get('orderId')} Status={response.get('status')}", "success")

    # Record in session history
    ORDER_HISTORY.append({
        "time":      datetime.now().strftime("%H:%M:%S"),
        "orderId":   response.get("orderId"),
        "symbol":    response.get("symbol"),
        "side":      response.get("side"),
        "type":      response.get("type"),
        "origQty":   response.get("origQty"),
        "avgPrice":  response.get("avgPrice"),
        "price":     response.get("price"),
        "status":    response.get("status"),
    })

    return render_template_string(
        TEMPLATE,
        symbols=POPULAR_SYMBOLS,
        order_type_descs=ORDER_TYPE_DESCRIPTIONS,
        has_env_key=bool(API_KEY), has_env_secret=bool(API_SECRET),
        result=response,
        history=ORDER_HISTORY,
        last=last,
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"\n  Trading Bot Web UI")
    print(f"  Open: http://localhost:{port}\n")
    app.run(host="0.0.0.0", port=port, debug=False)