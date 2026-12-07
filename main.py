import os
import requests
from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.data.historical import StockHistoricalDataClient, CryptoHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, CryptoBarsRequest
from alpaca.data.timeframe import TimeFrame

app = FastAPI()

API_KEY = os.getenv("ALPACA_API_KEY", "")
SECRET_KEY = os.getenv("ALPACA_SECRET_KEY", "")

trading_client = TradingClient(API_KEY, SECRET_KEY, paper=True)
stock_client = StockHistoricalDataClient(API_KEY, SECRET_KEY)
crypto_client = CryptoHistoricalDataClient()

STOCKS_ETFS = ["NVDA", "AAPL", "TSLA", "MSFT", "SPY", "QQQ", "SOXL", "ARKK"]
CRYPTOS = ["BTC/USD", "ETH/USD", "SOL/USD", "AVAX/USD", "LINK/USD"]

def compute_rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(d, 0) for d in deltas[-period:]]
    losses = [abs(min(d, 0)) for d in deltas[-period:]]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 1)

def scan_market():
    results = []
    # Scan Stocks & ETFs
    s_bars = stock_client.get_stock_bars(
        StockBarsRequest(symbol_or_symbols=STOCKS_ETFS, timeframe=TimeFrame.Day, limit=25)
    ).data
    for sym, bars in s_bars.items():
        closes = [b.close for b in bars]
        if len(closes) >= 7:
            chg_7d = round(((closes[-1] - closes[-7]) / closes[-7]) * 100, 2)
            rsi = compute_rsi(closes)
            results.append({"symbol": sym, "type": "Stock/ETF", "price": round(closes[-1], 2), "chg_7d": chg_7d, "rsi": rsi})

    # Scan Crypto
    c_bars = crypto_client.get_crypto_bars(
        CryptoBarsRequest(symbol_or_symbols=CRYPTOS, timeframe=TimeFrame.Day, limit=25)
    ).data
    for sym, bars in c_bars.items():
        closes = [b.close for b in bars]
        if len(closes) >= 7:
            chg_7d = round(((closes[-1] - closes[-7]) / closes[-7]) * 100, 2)
            rsi = compute_rsi(closes)
            results.append({"symbol": sym, "type": "Crypto", "price": round(closes[-1], 2), "chg_7d": chg_7d, "rsi": rsi})

    # Sort by lowest RSI (most oversold first)
    return sorted(results, key=lambda x: x["rsi"])

@app.get("/", response_class=HTMLResponse)
def dashboard(msg: str = ""):
    assets = scan_market()
    rows = ""
    for a in assets:
        badge = "#16a34a" if a["rsi"] < 35 else "#64748b"
        rows += f"""
        <div style="background:#1e293b;padding:14px;border-radius:12px;margin-bottom:10px;display:flex;justify-content:space-between;align-items:center;">
          <div>
            <div style="font-size:18px;font-weight:bold;">{a['symbol']} <span style="font-size:12px;color:#94a3b8;">({a['type']})</span></div>
            <div style="font-size:14px;color:#cbd5e1;">${a['price']} &bull; 7d: <span style="color:{'#f87171' if a['chg_7d'] < 0 else '#4ade80'};">{a['chg_7d']}%</span> &bull; <span style="background:{badge};padding:2px 6px;border-radius:6px;font-size:12px;">RSI {a['rsi']}</span></div>
          </div>
          <form method="post" action="/buy" style="margin:0;">
            <input type="hidden" name="symbol" value="{a['symbol']}" />
            <button type="submit" style="background:#2563eb;color:white;border:none;padding:10px 14px;border-radius:8px;font-weight:bold;">Buy $50</button>
          </form>
        </div>
        """
    banner = f"<div style='background:#065f46;padding:10px;border-radius:8px;margin-bottom:12px;'>{msg}</div>" if msg else ""
    return f"""
    <html>
      <head><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
      <body style="background:#0f172a;color:white;font-family:-apple-system,sans-serif;padding:16px;max-width:480px;margin:auto;">
        <h2>Dip & Rebound Scanner</h2>
        {banner}
        {rows}
      </body>
    </html>
    """

@app.post("/buy")
def buy_asset(symbol: str = Form(...)):
    tif = TimeInForce.GTC if "/" in symbol else TimeInForce.DAY
    order = trading_client.submit_order(
        MarketOrderRequest(symbol=symbol, notional=50.0, side=OrderSide.BUY, time_in_force=tif)
    )
    return RedirectResponse(url=f"/?msg=Order+submitted+for+{symbol}+(ID:+{str(order.id)[:8]})", status_code=303)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)