import requests
import time
import io
import os
from datetime import datetime
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE_URLS = [
    "https://" + "api.delta.exchange/v2/history/candles",
    "https://" + "api.india.delta.exchange/v2/history/candles",
]
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
PERSONAL_CHAT_ID = os.environ.get("PERSONAL_CHAT_ID", "")
GROUP_CHAT_ID = os.environ.get("GROUP_CHAT_ID", "")

ALL_CHATS = [chat_id for chat_id in (PERSONAL_CHAT_ID, GROUP_CHAT_ID) if chat_id]

PAIRS = [
    {"symbol": "XAUTUSD", "name": "GOLD",     "early_min": 2.5, "early_max": 6.5,  "touch_buf": 2.2, "target": 10.0, "sl": 5.0,  "min_candle": 5.0, "sweep_pts": 1.5, "breakout_pts": 4.0},
    {"symbol": "PAXGUSD", "name": "GOLD",     "early_min": 2.5, "early_max": 6.5,  "touch_buf": 2.2, "target": 10.0, "sl": 5.0,  "min_candle": 5.0, "sweep_pts": 1.5, "breakout_pts": 4.0},
    {"symbol": "ETHUSD",  "name": "ETHEREUM", "early_min": 5.0, "early_max": 15.0, "touch_buf": 4.0, "target": 20.0, "sl": 10.0, "min_candle": 8.0, "sweep_pts": 3.0, "breakout_pts": 8.0}
]

ALERT_COOLDOWN_SECONDS = 15 * 60
last_alert_times = {}

def send_text_all(message, target_chat=None):
    if not TELEGRAM_TOKEN:
        print("Telegram bot token is not configured")
        return
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    chats = [target_chat] if target_chat else ALL_CHATS
    for cid in chats:
        try:
            response = requests.post(url, data={"chat_id": cid, "text": message}, timeout=12)
            if not response.ok:
                print(f"Send error for {cid}: {response.status_code} {response.text}")
        except Exception as e:
            print("Send error:", e)

def send_chart_all(image_buf, caption):
    if not TELEGRAM_TOKEN:
        print("Telegram bot token is not configured")
        return
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    for cid in ALL_CHATS:
        try:
            image_buf.seek(0)
            files = {"photo": ("chart.png", image_buf, "image/png")}
            response = requests.post(url, data={"chat_id": cid, "caption": caption}, files=files, timeout=20)
            if not response.ok:
                print(f"Photo error for {cid}: {response.status_code} {response.text}")
        except Exception as e:
            print("Photo error:", e)
    time.sleep(2)
    send_text_all("🔔🔔 HIGH-IQ ALARM: चार्ट स्क्रीनशॉट और सटीक एंट्री लेवल आ गए हैं!")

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

def analyze_historical_iq(daily_candles, target_pts):
    wins, total = 0, 0
    for i in range(1, len(daily_candles) - 1):
        prev_h = float(daily_candles[i - 1]["high"])
        prev_l = float(daily_candles[i - 1]["low"])
        curr_h = float(daily_candles[i]["high"])
        curr_l = float(daily_candles[i]["low"])
        curr_c = float(daily_candles[i]["close"])
        
        if curr_h >= prev_h:
            total += 1
            if (curr_h - curr_c) >= target_pts or (curr_c - prev_h) >= target_pts:
                wins += 1
        if curr_l <= prev_l:
            total += 1
            if (curr_c - curr_l) >= target_pts or (prev_l - curr_c) >= target_pts:
                wins += 1
    if total == 0:
        return 80.0
    return round((wins / total) * 100, 1)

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

def claim_alert_slot(symbol, level_name, alert_kind, now=None):
    now = time.time() if now is None else now
    key = (symbol, level_name, alert_kind)
    if now - last_alert_times.get(key, float("-inf")) < ALERT_COOLDOWN_SECONDS:
        return False
    last_alert_times[key] = now
    return True

def get_live_level_alerts(level_name, level, candle, sweep_points, breakout_points):
    candle_open = float(candle["open"])
    candle_high = float(candle["high"])
    candle_low = float(candle["low"])
    candle_close = float(candle["close"])
    alerts = []

    if level_name == "PDH" and candle_open <= level and candle_high > level:
        if candle_close <= level - sweep_points:
            alerts.append("liquidity-sweep")
        if candle_high >= level + breakout_points:
            alerts.append("momentum-breakout")
    elif level_name == "PDL" and candle_open >= level and candle_low < level:
        if candle_close >= level + sweep_points:
            alerts.append("liquidity-sweep")
        if candle_low <= level - breakout_points:
            alerts.append("momentum-breakdown")
    return alerts

def get_candles(symbol, resolution, count=45):
    now = int(time.time())
    sec = 86400 if resolution == "1d" else 300 if resolution == "5m" else 900
    start = now - (count * sec * 2)
    params = {"resolution": resolution, "symbol": symbol, "start": start, "end": now}
    last_error = None
    got_response = False
    for base_url in BASE_URLS:
        try:
            response = requests.get(base_url, params=params, timeout=12)
            response.raise_for_status()
            candles = response.json().get("result", [])
            got_response = True
            if candles:
                candles.sort(key=lambda x: x["time"])
                return candles
        except (requests.RequestException, ValueError) as e:
            last_error = e
            print(f"Candle request failed for {symbol} at {base_url}:", e)
    if got_response:
        return []
    raise RuntimeError(f"Unable to fetch candles for {symbol} from either Delta Exchange API") from last_error

def is_strong_reversal_candle(c_open, c_high, c_low, c_close, direction):
    body = abs(c_close - c_open)
    total_range = max(c_high - c_low, 0.01)
    if direction == "BUY":
        lower_wick = min(c_open, c_close) - c_low
        return c_close > c_open and (lower_wick >= body * 0.65 or body >= total_range * 0.52)
    else:
        upper_wick = c_high - max(c_open, c_close)
        return c_close < c_open and (upper_wick >= body * 0.65 or body >= total_range * 0.52)

def handle_user_questions(status_summary):
    if not TELEGRAM_TOKEN:
        print("Telegram bot token is not configured")
        return
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    send_url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        res = requests.get(url, params={"timeout": 5}, timeout=10).json()
        updates = res.get("result", [])
        if not updates:
            return
        last_update_id = updates[-1]["update_id"]
        for u in updates:
            msg = u.get("message") or u.get("edited_message") or {}
            text = msg.get("text", "").lower()
            chat_id = str(msg.get("chat", {}).get("id", ""))
            if chat_id and (
                text.strip().startswith("/update")
                or any(word in text for word in ("update", "status"))
                or any(word in text for word in ("kya", "price", "hal", "hello", "hi", "start"))
            ):
                try:
                    response = requests.post(
                        send_url,
                        data={"chat_id": chat_id, "text": status_summary},
                        timeout=12,
                    )
                    print(f"Status response for {chat_id}: {response.status_code} {response.text}")
                    response.raise_for_status()
                except Exception as e:
                    print(f"Status send error for {chat_id}:", e)
        requests.get(url, params={"offset": last_update_id + 1, "timeout": 5}, timeout=10)
    except Exception as e:
        print("Update check error:", e)

def run_bot():
    day_name = datetime.now().strftime("%A")
    status_lines = [f"🧠 KARAN TRADER HIGH-IQ REPORT ({day_name})\n"]

    for cfg in PAIRS:
        symbol = cfg["symbol"]
        name = cfg["name"]
        
        try:
            daily = get_candles(symbol, "1d", count=18)
            m15 = get_candles(symbol, "15m", count=45)
            m5 = get_candles(symbol, "5m", count=45)
        except (requests.RequestException, RuntimeError, ValueError) as e:
            print(f"Market data unavailable for {symbol}:", e)
            status_lines.append(f"⚠️ {name} ({symbol}) live candle/setup unavailable: market data could not be fetched.\n")
            continue
        if len(daily) < 5 or len(m15) < 20:
            status_lines.append(f"⚠️ {name} ({symbol}) live candle/setup unavailable: market is closed or candle history is insufficient.\n")
            continue
        
        hist_win_rate = analyze_historical_iq(daily, cfg["target"])
        
        yesterday = daily[-2]
        pdh = float(yesterday["high"])
        pdl = float(yesterday["low"])
        if (pdh - pdl) < cfg["min_candle"]:
            pdh = max(pdh, float(daily[-3]["high"]))
            pdl = min(pdl, float(daily[-3]["low"]))

        closes = [float(c["close"]) for c in m15[:-1]]
        rsi = calculate_rsi(closes)
        
        live_price = float(m15[-1]["close"])
        live_candle = m15[-1]
        last_closed = m15[-2]
        live_high = float(live_candle["high"])
        live_low = float(live_candle["low"])
        reversal_candles = [("15m", m15, last_closed)]
        if len(m5) >= 2:
            reversal_candles.insert(0, ("5m", m5, m5[-2]))
        
        day_iq = get_day_iq(day_name, name)
        buf = cfg["touch_buf"]

        dist_h = round(abs(pdh - live_price), 2)
        dist_l = round(abs(live_price - pdl), 2)
        nearest_dist = min(dist_h, dist_l)
        nearest_lvl = f"PDH ({pdh})" if dist_h < dist_l else f"PDL ({pdl})"
        
        status_lines.append(
            f"🔹 {name} ({symbol}) | 15-Day Level IQ: {hist_win_rate}%\n"
            f"   • Live Price: {live_price} | RSI: {rsi}\n"
            f"   • Live 15m Candle: O {float(live_candle['open'])} / H {float(live_candle['high'])} / L {float(live_candle['low'])} / C {live_price}\n"
            f"   • 1D High: {pdh} | 1D Low: {pdl}\n"
            f"   • Setup: Monitoring {nearest_lvl}; {nearest_dist} points away. Waiting for a confirmed reversal candle.\n"
        )

        for level_name, level in [("PDH", pdh), ("PDL", pdl)]:
            dist = round(abs(level - live_price), 2)

            if cfg["early_min"] <= dist <= cfg["early_max"]:
                msg = (f"⚠️ 10-MIN EARLY ALARM - {name} ({symbol})\n"
                       f"Live: {live_price} | {level_name}: {level} (दूर: {dist}) | RSI: {rsi}\n"
                       f"📊 15-Day Level Reaction IQ: {hist_win_rate}%\n"
                       f"🧠 {day_iq}")
                if claim_alert_slot(symbol, level_name, "early"):
                    send_text_all(msg)

            for alert_kind in get_live_level_alerts(
                level_name, level, live_candle, cfg["sweep_pts"], cfg["breakout_pts"]
            ):
                if not claim_alert_slot(symbol, level_name, alert_kind):
                    continue
                if alert_kind == "liquidity-sweep" and level_name == "PDH":
                    msg = (f"⚠️ LIVE LIQUIDITY SWEEP — {name} ({symbol})\n"
                           f"Price broke above PDH {level} and fell back to {live_price} "
                           f"({round(level - live_price, 2)} points below).\n"
                           f"🧠 {day_iq}")
                elif alert_kind == "liquidity-sweep":
                    msg = (f"⚠️ LIVE LIQUIDITY SWEEP — {name} ({symbol})\n"
                           f"Price broke below PDL {level} and bounced to {live_price} "
                           f"({round(live_price - level, 2)} points above).\n"
                           f"🧠 {day_iq}")
                elif alert_kind == "momentum-breakout":
                    msg = (f"🚀 LIVE MOMENTUM BREAKOUT — {name} ({symbol})\n"
                           f"Current 15m candle reached {live_high}, "
                           f"{round(live_high - level, 2)} points above PDH {level}.\n"
                           f"🧠 {day_iq}")
                else:
                    msg = (f"🔻 LIVE MOMENTUM BREAKDOWN — {name} ({symbol})\n"
                           f"Current 15m candle reached {live_low}, "
                           f"{round(level - live_low, 2)} points below PDL {level}.\n"
                           f"🧠 {day_iq}")
                send_text_all(msg)

            for timeframe, candles, candle in reversal_candles:
                c_open = float(candle["open"])
                c_high = float(candle["high"])
                c_low = float(candle["low"])
                c_close = float(candle["close"])

                if c_open > level and c_low <= (level + buf) and c_close > level and rsi <= 60:
                    if is_strong_reversal_candle(c_open, c_high, c_low, c_close, "BUY"):
                        setup = "S/R FLIP SUPPORT BUY" if level_name == "PDH" else "PDL REVERSAL BUY"
                        target = round(c_close + cfg["target"], 2)
                        sl = round(c_low - cfg["sl"], 2)
                        caption = (f"🟢 {setup} ({timeframe} close) - {name} ({symbol})\n"
                                   f"Entry: {c_close} | RSI: {rsi} | Level IQ: {hist_win_rate}%\n"
                                   f"🎯 Target: {target} | 🛑 SL: {sl}\n"
                                   f"🧠 {day_iq}")
                        if claim_alert_slot(symbol, level_name, "reversal"):
                            img = generate_chart_image(candles, f"{name} ({symbol}) - {setup}", pdh, pdl, c_close, target, sl)
                            send_chart_all(img, caption)

                elif c_open < level and c_high >= (level - buf) and c_close < level and rsi >= 40:
                    if is_strong_reversal_candle(c_open, c_high, c_low, c_close, "SELL"):
                        setup = "PDH REVERSAL SELL" if level_name == "PDH" else "S/R FLIP RESISTANCE SELL"
                        target = round(c_close - cfg["target"], 2)
                        sl = round(c_high + cfg["sl"], 2)
                        caption = (f"🔴 {setup} ({timeframe} close) - {name} ({symbol})\n"
                                   f"Entry: {c_close} | RSI: {rsi} | Level IQ: {hist_win_rate}%\n"
                                   f"🎯 Target: {target} | 🛑 SL: {sl}\n"
                                   f"🧠 {day_iq}")
                        if claim_alert_slot(symbol, level_name, "reversal"):
                            img = generate_chart_image(candles, f"{name} ({symbol}) - {setup}", pdh, pdl, c_close, target, sl)
                            send_chart_all(img, caption)

    status_lines.append("🤖 बॉट 24/7 लाइव है—सही कैंडल कन्फर्मेशन मिलते ही चार्ट स्क्रीनशॉट के साथ अलार्म बजेगा!")
    handle_user_questions("\n".join(status_lines))


if __name__ == "__main__":
    for iteration in range(55):
        try:
            run_bot()
        except requests.RequestException as e:
            print(f"Network error during bot run {iteration + 1}/5:", e)
        time.sleep(60)
