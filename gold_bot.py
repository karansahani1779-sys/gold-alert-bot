import requests
import time
import io
from datetime import datetime
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE_URL = "https://" + "api.india.delta.exchange/v2/history/candles"
TELEGRAM_TOKEN = "9098815488:AAH4yvFXIbgiYdhZNXrwHuO9p200KyRiu9o"
TELEGRAM_CHAT_ID = "8417082908"

PAIRS = [
    {"symbol": "XAUTUSD", "name": "GOLD",     "early_min": 2.5, "early_max": 6.5,  "touch_buf": 2.2, "target": 10.0, "sl": 5.0,  "min_candle": 15.0},
    {"symbol": "ETHUSD",  "name": "ETHEREUM", "early_min": 8.0, "early_max": 20.0, "touch_buf": 5.5, "target": 20.0, "sl": 10.0, "min_candle": 40.0}
]

def send_telegram_text(message):
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": message}, timeout=12)

def send_telegram_chart(image_buf, caption):
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    files = {"photo": ("chart.png", image_buf, "image/png")}
    requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption}, files=files, timeout=20)
    time.sleep(2)
    send_telegram_text("🔔🔔 अलार्म: चार्ट स्क्रीनशॉट और एंट्री लेवल आ गए हैं!")

def generate_chart_image(candles, title, pdh, pdl, entry, target, sl):
    recent = candles[-35:]
    fig, ax = plt.subplots(figsize=(9, 5), dpi=130)
    fig.patch.set_facecolor('#0d1117')
    ax.set_facecolor('#131820')

    for i, c in enumerate(recent):
        o, h, l, cl = float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"])
        color = '#00e676' if cl >= o else '#ff5252'
        ax.plot([i, i], [l, h], color=color, linewidth=1.2)
        body_bottom = min(o, cl)
        body_height = max(abs(cl - o), 0.15)
        ax.bar(i, body_height, bottom=body_bottom, width=0.6, color=color, edgecolor=color)

    ax.axhline(pdh, color='#38bdf8', linestyle='-', linewidth=1.5, label=f'1D PDH: {pdh}')
    ax.axhline(pdl, color='#38bdf8', linestyle='--', linewidth=1.5, label=f'1D PDL: {pdl}')
    ax.axhline(entry, color='#facc15', linestyle=':', linewidth=1.4, label=f'ENTRY: {entry}')
    ax.axhline(target, color='#00e676', linestyle='-.', linewidth=1.4, label=f'TARGET: {target}')
    ax.axhline(sl, color='#ff5252', linestyle='-.', linewidth=1.4, label=f'STOP LOSS: {sl}')

    ax.set_title(title, color='#f3c64f', fontsize=12, fontweight='bold', pad=10)
    ax.tick_params(colors='#94a3b8', labelsize=8)
    ax.grid(True, color='#1e293b', linestyle='--', linewidth=0.5)
    for spine in ax.spines.values():
        spine.set_color('#334155')
    ax.legend(loc='upper left', facecolor='#1e293b', edgecolor='#475569', labelcolor='white', fontsize=8)

    buf = io.BytesIO()
    plt.tight_layout()
    plt.savefig(buf, format='png', facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return buf

def get_day_iq(day_name, asset_name):
    iq = {
        "Monday":    "सोमवार IQ: शुरुआती उछाल के बाद PDH से SELL रिवर्सल सबसे सटीक रहता है।",
        "Tuesday":   "मंगलवार IQ: Weekly Low बनने का दिन—PDL स्वीप/रीटेस्ट पर BUY मौका।",
        "Wednesday": "बुधवार IQ: सबसे मज़बूत ट्रेंड दिन—ब्रेकआउट या S/R Flip सपोर्ट पर BUY सटीक।",
        "Thursday":  "गुरुवार IQ: हाई वोलैटिलिटी—First Touch और S/R Flip दोनों पर तेज़ मूव।",
        "Friday":    "शुक्रवार IQ: 60%+ ग्रीन क्लोज़—शाम को सपोर्ट बाउंस पर ध्यान दें।",
        "Saturday":  f"शनिवार IQ: {'Gold शांत रेंज में रहता है।' if asset_name=='GOLD' else 'Crypto 24/7 एक्टिव—S/R Flip रिवर्सल देखें।'}",
        "Sunday":    f"रविवार IQ: {'Gold में लो वॉल्यूम।' if asset_name=='GOLD' else 'Crypto में शाम को तेज़ मूव आता है।'}"
    }
    return iq.get(day_name, "")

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

def get_candles(symbol, resolution, count=45):
    now = int(time.time())
    sec = 86400 if resolution == "1d" else 900
    start = now - (count * sec * 2)
    params = {"resolution": resolution, "symbol": symbol, "start": start, "end": now}
    res = requests.get(BASE_URL, params=params, timeout=12).json()
    candles = res.get("result", [])
    candles.sort(key=lambda x: x["time"])
    return candles

def is_strong_reversal_candle(c_open, c_high, c_low, c_close, direction):
    body = abs(c_close - c_open)
    total_range = max(c_high - c_low, 0.01)
    if direction == "BUY":
        lower_wick = min(c_open, c_close) - c_low
        return c_close > c_open and (lower_wick >= body * 0.6 or body >= total_range * 0.5)
    else:
        upper_wick = c_high - max(c_open, c_close)
        return c_close < c_open and (upper_wick >= body * 0.6 or body >= total_range * 0.5)

def check_pair(cfg):
    symbol = cfg["symbol"]
    name = cfg["name"]
    
    daily = get_candles(symbol, "1d", count=5)
    if len(daily) < 3:
        return
    
    yesterday = daily[-2]
    pdh = float(yesterday["high"])
    pdl = float(yesterday["low"])
    if (pdh - pdl) < cfg["min_candle"]:
        pdh = max(pdh, float(daily[-3]["high"]))
        pdl = min(pdl, float(daily[-3]["low"]))

    m15 = get_candles(symbol, "15m", count=45)
    if len(m15) < 20:
        return
    
    closes = [float(c["close"]) for c in m15[:-1]]
    rsi = calculate_rsi(closes)
    
    live_price = float(m15[-1]["close"])
    last_closed = m15[-2]
    c_open = float(last_closed["open"])
    c_high = float(last_closed["high"])
    c_low = float(last_closed["low"])
    c_close = float(last_closed["close"])
    
    day_name = datetime.now().strftime("%A")
    day_iq = get_day_iq(day_name, name)
    buf = cfg["touch_buf"]

    for level_name, level in [("PDH", pdh), ("PDL", pdl)]:
        dist = round(abs(level - live_price), 2)

        # 1. 10-मिनट पहले का अर्ली अलार्म
        if cfg["early_min"] <= dist <= cfg["early_max"]:
            side = "Resistance टेस्ट (नीचे से)" if live_price < level else "Support टेस्ट (ऊपर से)"
            msg = (f"⚠️ 10-MIN EARLY ALARM - {name} ({symbol})\n"
                   f"Live: {live_price} | {level_name}: {level} (दूर: {dist})\n"
                   f"स्थिति: {side} | RSI: {rsi}\n"
                   f"🧠 {day_iq}")
            send_telegram_text(msg)

        # 2. BUY सेटअप (PDL बाउंस या PDH का S/R Flip सपोर्ट रीटेस्ट)
        if c_open > level and c_low <= (level + buf) and c_close > level and rsi <= 62:
            if is_strong_reversal_candle(c_open, c_high, c_low, c_close, "BUY"):
                setup = "S/R FLIP SUPPORT BUY" if level_name == "PDH" else "PDL REVERSAL BUY"
                target = round(c_close + cfg["target"], 2)
                sl = round(c_low - cfg["sl"], 2)
                caption = (f"🟢 {setup} - {name} ({symbol})\n"
                           f"Day: {day_name} | Entry: {c_close} | RSI: {rsi}\n"
                           f"🎯 Target: {target} | 🛑 SL: {sl}\n"
                           f"🧠 {day_iq}")
                img = generate_chart_image(m15, f"{name} ({symbol}) - {setup}", pdh, pdl, c_close, target, sl)
                send_telegram_chart(img, caption)

        # 3. SELL सेटअप (PDH रिजेक्शन या PDL का S/R Flip रेजिस्टेंस रीटेस्ट)
        elif c_open < level and c_high >= (level - buf) and c_close < level and rsi >= 38:
            if is_strong_reversal_candle(c_open, c_high, c_low, c_close, "SELL"):
                setup = "PDH REVERSAL SELL" if level_name == "PDH" else "S/R FLIP RESISTANCE SELL"
                target = round(c_close - cfg["target"], 2)
                sl = round(c_high + cfg["sl"], 2)
                caption = (f"🔴 {setup} - {name} ({symbol})\n"
                           f"Day: {day_name} | Entry: {c_close} | RSI: {rsi}\n"
                           f"🎯 Target: {target} | 🛑 SL: {sl}\n"
                           f"🧠 {day_iq}")
                img = generate_chart_image(m15, f"{name} ({symbol}) - {setup}", pdh, pdl, c_close, target, sl)
                send_telegram_chart(img, caption)

if __name__ == "__main__":
    for pair in PAIRS:
        try:
            check_pair(pair)
        except Exception as e:
            print(f"Error in {pair['name']}:", e)
            
