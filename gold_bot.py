import requests
import time
from datetime import datetime

SYMBOL = "XAUTUSD"
BASE_URL = "https://" + "api.india.delta.exchange/v2/history/candles"

TELEGRAM_TOKEN = "9098815488:AAH4yvFXIbgiYdhZNXrwHuO9p200KyRiu9o"
TELEGRAM_CHAT_ID = "8417082908"

def send_alarm(message, double_ring=True):
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": message}, timeout=10)
    if double_ring:
        time.sleep(2)
        requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": "🔔🔔 अलार्म: चार्ट तुरंत देखें!"}, timeout=10)

def calculate_rsi(closes, period=14):
    if len(closes) < period + 1:
        return 50.0
    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)

def get_candles(resolution, count=30):
    now = int(time.time())
    sec = 86400 if resolution == "1d" else 900
    start = now - (count * sec * 2)
    params = {"resolution": resolution, "symbol": SYMBOL, "start": start, "end": now}
    res = requests.get(BASE_URL, params=params, timeout=10).json()
    candles = res.get("result", [])
    candles.sort(key=lambda x: x["time"])
    return candles

def check_setup():
    daily = get_candles("1d", count=5)
    if len(daily) < 3:
        return
    
    yesterday = daily[-2]
    pdh = float(yesterday["high"])
    pdl = float(yesterday["low"])
    
    if (pdh - pdl) < 15:
        pdh = max(pdh, float(daily[-3]["high"]))
        pdl = min(pdl, float(daily[-3]["low"]))

    m15 = get_candles("15m", count=25)
    if len(m15) < 16:
        return
    
    closes = [float(c["close"]) for c in m15[:-1]]
    rsi = calculate_rsi(closes)
    
    live_candle = m15[-1]
    live_price = float(live_candle["close"])
    
    last_closed = m15[-2]
    c_open = float(last_closed["open"])
    c_high = float(last_closed["high"])
    c_low = float(last_closed["low"])
    c_close = float(last_closed["close"])
    day_name = datetime.now().strftime("%A")

    dist_to_high = round(pdh - live_price, 2)
    dist_to_low = round(live_price - pdl, 2)

    print(f"[{day_name}] Live: {live_price} | RSI: {rsi} | PDH: {pdh} (दूर: {dist_to_high}) | PDL: {pdl} (दूर: {dist_to_low})")

    if 2.5 <= dist_to_high <= 7.0 and rsi >= 60:
        msg = (f"⚠️ 10-MIN EARLY ALARM (HIGH के करीब) - {SYMBOL}\n"
               f"Live Price: {live_price} | PDH Level: {pdh}\n"
               f"सिर्फ {dist_to_high} पॉइंट दूर है! RSI: {rsi}\n"
               f"👉 Delta Exchange खोलें और SELL रिवर्सल के लिए तैयार रहें!")
        send_alarm(msg, double_ring=True)

    elif 2.5 <= dist_to_low <= 7.0 and rsi <= 40:
        msg = (f"⚠️ 10-MIN EARLY ALARM (LOW के करीब) - {SYMBOL}\n"
               f"Live Price: {live_price} | PDL Level: {pdl}\n"
               f"सिर्फ {dist_to_low} पॉइंट दूर है! RSI: {rsi}\n"
               f"👉 Delta Exchange खोलें और BUY रिवर्सल के लिए तैयार रहें!")
        send_alarm(msg, double_ring=True)

    if c_high >= (pdh - 2.0) and c_close < pdh and c_close < c_open and rsi >= 66:
        msg = (f"🔴 FINAL SELL ENTRY (10-Pt Setup) - {SYMBOL}\n"
               f"Day: {day_name} | Entry: {c_close} | PDH: {pdh}\n"
               f"🎯 Target: {round(c_close - 10, 2)} | 🛑 SL: {round(c_high + 4, 2)}")
        send_alarm(msg, double_ring=True)

    elif c_low <= (pdl + 2.0) and c_close > pdl and c_close > c_open and rsi <= 34:
        msg = (f"🟢 FINAL BUY ENTRY (10-Pt Setup) - {SYMBOL}\n"
               f"Day: {day_name} | Entry: {c_close} | PDL: {pdl}\n"
               f"🎯 Target: {round(c_close + 10, 2)} | 🛑 SL: {round(c_low - 4, 2)}")
        send_alarm(msg, double_ring=True)

if __name__ == "__main__":
    check_setup()
    
