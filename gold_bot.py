import requests
import time
from datetime import datetime

BASE_URL = "https://" + "api.india.delta.exchange/v2/history/candles"
TELEGRAM_TOKEN = "9098815488:AAH4yvFXIbgiYdhZNXrwHuO9p200KyRiu9o"
TELEGRAM_CHAT_ID = "8417082908"

PAIRS = [
    {"symbol": "XAUTUSD", "name": "GOLD",     "early_min": 2.5, "early_max": 7.0,  "touch_buf": 2.0, "target": 10.0, "sl": 5.0,  "min_candle": 15.0},
    {"symbol": "ETHUSD",  "name": "ETHEREUM", "early_min": 8.0, "early_max": 22.0, "touch_buf": 5.0, "target": 20.0, "sl": 10.0, "min_candle": 40.0}
]

def send_alarm(message):
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": message}, timeout=10)
    time.sleep(2)
    requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": "🔔🔔 अलार्म: चार्ट तुरंत देखें!"}, timeout=10)

def get_day_strategy(day_name, asset_name):
    strategies = {
        "Monday":    "सोमवार पैटर्न: शुरुआती उछाल के बाद PDH (High) से SELL रिवर्सल ज़्यादा सटीक रहता है।",
        "Tuesday":   "मंगलवार पैटर्न: अक्सर Weekly Low बनता है—PDL (Low) स्वीप के बाद BUY रिवर्सल देखें।",
        "Wednesday": "बुधवार पैटर्न: हफ्ते का सबसे मज़बूत ट्रेंड दिन—PDH ब्रेकआउट या रीटेस्ट पर BUY मौका!",
        "Thursday":  "गुरुवार पैटर्न: तेज़ उतार-चढ़ाव (News Day)—सिर्फ First Touch पर तेज़ 10-Pt ट्रेड लें।",
        "Friday":    "शुक्रवार पैटर्न: 60%+ ग्रीन क्लोज़िंग रिकॉर्ड—शाम के सेशन में PDL बाउंस पर ध्यान दें।",
        "Saturday":  f"शनिवार (Weekend): {'Gold शांत रेंज (Inside Bar) में रहता है, संभलकर रहें।' if asset_name=='GOLD' else 'Crypto 24/7 एक्टिव है—रिवर्सल सेटअप देखें।'}",
        "Sunday":    f"रविवार (Weekend): {'Gold में लो वॉल्यूम—कल सोमवार के लिए लेवल्स नोट करें।' if asset_name=='GOLD' else 'Crypto में शाम को तेज़ मूव आता है—लेवल्स पर नज़र रखें।'}"
    }
    return strategies.get(day_name, "")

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

def get_candles(symbol, resolution, count=30):
    now = int(time.time())
    sec = 86400 if resolution == "1d" else 900
    start = now - (count * sec * 2)
    params = {"resolution": resolution, "symbol": symbol, "start": start, "end": now}
    res = requests.get(BASE_URL, params=params, timeout=10).json()
    candles = res.get("result", [])
    candles.sort(key=lambda x: x["time"])
    return candles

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

    m15 = get_candles(symbol, "15m", count=25)
    if len(m15) < 16:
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
    day_clue = get_day_strategy(day_name, name)

    dist_to_high = round(pdh - live_price, 2)
    dist_to_low = round(live_price - pdl, 2)

    print(f"[{name} | {day_name}] Live: {live_price} | RSI: {rsi} | PDH: {pdh} | PDL: {pdl}")

    # 1. 10-मिनट पहले का अर्ली अलार्म (Early Warning)
    if cfg["early_min"] <= dist_to_high <= cfg["early_max"] and rsi >= 60:
        msg = (f"⚠️ 10-MIN EARLY ALARM ({name} HIGH के करीब)\n"
               f"Live: {live_price} | PDH: {pdh} (दूर: {dist_to_high}) | RSI: {rsi}\n"
               f"🧠 {day_clue}")
        send_alarm(msg)

    elif cfg["early_min"] <= dist_to_low <= cfg["early_max"] and rsi <= 40:
        msg = (f"⚠️ 10-MIN EARLY ALARM ({name} LOW के करीब)\n"
               f"Live: {live_price} | PDL: {pdl} (दूर: {dist_to_low}) | RSI: {rsi}\n"
               f"🧠 {day_clue}")
        send_alarm(msg)

    # 2. रिवर्सल एंट्री सिग्नल (PDH से Sell या PDL से Buy)
    if c_high >= (pdh - cfg["touch_buf"]) and c_close < pdh and c_close < c_open and rsi >= 65:
        msg = (f"🔴 REVERSAL SELL ENTRY - {name} ({symbol})\n"
               f"Entry: {c_close} | PDH: {pdh} | RSI: {rsi}\n"
               f"🎯 Target: {round(c_close - cfg['target'], 2)} | 🛑 SL: {round(c_high + cfg['sl'], 2)}\n"
               f"🧠 {day_clue}")
        send_alarm(msg)

    elif c_low <= (pdl + cfg["touch_buf"]) and c_close > pdl and c_close > c_open and rsi <= 35:
        msg = (f"🟢 REVERSAL BUY ENTRY - {name} ({symbol})\n"
               f"Entry: {c_close} | PDL: {pdl} | RSI: {rsi}\n"
               f"🎯 Target: {round(c_close + cfg['target'], 2)} | 🛑 SL: {round(c_low - cfg['sl'], 2)}\n"
               f"🧠 {day_clue}")
        send_alarm(msg)

    # 3. बुधवार या मज़बूत ट्रेंड में असली ब्रेकआउट सिग्नल (Breakout Confirmation)
    elif day_name in ["Wednesday", "Thursday"] and c_close > pdh and c_open <= pdh and 55 <= rsi <= 72:
        msg = (f"🚀 BREAKOUT BUY SIGNAL - {name} ({symbol})\n"
               f"15m कैंडल ने PDH ({pdh}) के ऊपर मज़बूत क्लोजिंग दी है!\n"
               f"Entry: {c_close} | RSI: {rsi}\n"
               f"🎯 Target: {round(c_close + cfg['target'], 2)} | 🛑 SL: {round(pdh - cfg['sl'], 2)}\n"
               f"🧠 {day_clue}")
        send_alarm(msg)

if __name__ == "__main__":
    for pair in PAIRS:
        try:
            check_pair(pair)
        except Exception as e:
            print(f"Error in {pair['name']}:", e)
            
