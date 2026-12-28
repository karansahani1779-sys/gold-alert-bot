import os
import time
import io
import random
from datetime import datetime
import requests
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

BASE_URL = "https://" + "api.india.delta.exchange/v2/history/candles"
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
PERSONAL_CHAT_ID = os.environ.get("PERSONAL_CHAT_ID", "8417082908").strip()
GROUP_CHAT_ID = os.environ.get("GROUP_CHAT_ID", "-5600531740").strip()
CHATS = [c for c in [PERSONAL_CHAT_ID, GROUP_CHAT_ID] if c]

ASSETS = [
    {"symbol": "XAUTUSD", "name": "GOLD",     "pre_alert": 5.0, "touch": 1.5, "target": 10.0, "sl": 5.0},
    {"symbol": "ETHUSD",  "name": "ETHEREUM", "pre_alert": 5.0, "touch": 2.0, "target": 10.0, "sl": 5.0}
]

QUOTES = [
    "लेवल से 5 पॉइंट पहले तैयार रहो, पर एंट्री कन्फर्मेशन के बाद ही लो।\nPrepare 5 points early, but enter only after candle confirmation.",
    "दिन में सिर्फ 1 या 2 सटीक 10-पॉइंट ट्रेड ही काफी हैं।\nOne or two clean 10-point setups a day beat ten emotional trades.",
    "जल्दबाज़ी में ट्रेड लेने से अच्छा है 5 मिनट इंतज़ार करना।\nPatience at key 1D levels protects capital and pays 10 points cleanly.",
    "सपोर्ट पर बाउंस और रेजिस्टेंस पर रिजेक्शन—यही असली कला है।\nRespect the 1D High and Low; let the market show its hand first."
]

cooldown_map = {}

def allowed(key, sec=900):
    now = time.time()
    if now - cooldown_map.get(key, 0) > sec:
        cooldown_map[key] = now
        return True
    return False

def send_text(msg):
    if not TELEGRAM_TOKEN:
        return
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    for cid in CHATS:
        try:
            requests.post(url, data={"chat_id": cid, "text": msg}, timeout=12)
        except Exception as e:
            print("Text err:", e)

def send_photo(buf, caption):
    if not TELEGRAM_TOKEN:
        return
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    for cid in CHATS:
        try:
            buf.seek(0)
            requests.post(url, data={"chat_id": cid, "caption": caption}, files={"photo": ("chart.png", buf, "image/png")}, timeout=20)
        except Exception as e:
            print("Photo err:", e)

def draw_chart(candles, title, pdh, pdl, entry, target, sl):
    recent = candles[-30:]
    fig, ax = plt.subplots(figsize=(9, 5), dpi=130)
    fig.patch.set_facecolor('#0d1117')
    ax.set_facecolor('#131820')

    for i, c in enumerate(recent):
        o, h, l, cl = float(c["open"]), float(c["high"]), float(c["low"]), float(c["close"])
        col = '#00e676' if cl >= o else '#ff5252'
        ax.plot([i, i], [l, h], color=col, linewidth=1.2)
        ax.bar(i, max(abs(cl - o), 0.15), bottom=min(o, cl), width=0.6, color=col, edgecolor=col)

    ax.axhline(pdh, color='#38bdf8', linestyle='-', linewidth=1.4, label=f'1D High: {pdh}')
    ax.axhline(pdl, color='#38bdf8', linestyle='--', linewidth=1.4, label=f'1D Low: {pdl}')
    ax.axhline(entry, color='#facc15', linestyle=':', linewidth=1.4, label=f'Entry: {entry}')
    ax.axhline(target, color='#00e676', linestyle='-.', linewidth=1.4, label=f'Target (+10): {target}')
    ax.axhline(sl, color='#ff5252', linestyle='-.', linewidth=1.4, label=f'SL: {sl}')

    ax.set_title(title, color='#f3c64f', fontsize=11, fontweight='bold')
    ax.tick_params(colors='#94a3b8', labelsize=8)
    ax.grid(True, color='#1e293b', linestyle='--', linewidth=0.5)
    ax.legend(loc='upper left', facecolor='#1e293b', edgecolor='#475569', labelcolor='white', fontsize=7)

    buf = io.BytesIO()
    plt.tight_layout()
    plt.savefig(buf, format='png', facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return buf

def get_candles(symbol, res, count=30):
    now = int(time.time())
    step = 86400 if res == "1d" else 900
    params = {"resolution": res, "symbol": symbol, "start": now - (count * step * 3), "end": now}
    try:
        r = requests.get(BASE_URL, params=params, timeout=12).json()
        data = r.get("result", [])
        data.sort(key=lambda x: x["time"])
        return data
    except Exception:
        return []

def check_update_cmd():
    if not TELEGRAM_TOKEN:
        return False
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    try:
        r = requests.get(url, timeout=10).json()
        ups = r.get("result", [])
        if not ups:
            return False
        last_id = ups[-1]["update_id"]
        asked = any(any(k in str(u).lower() for k in ["update", "status", "price", "hal"]) for u in ups)
        requests.get(url, params={"offset": last_id + 1}, timeout=10)
        return asked
    except Exception:
        return False

def run_bot():
    now_str = datetime.now().strftime("%H:%M:%S")
    asked = check_update_cmd()
    lines = [f"⚡ KARAN 10-POINT LIVE REPORT ({now_str})\n"]

    for cfg in ASSETS:
        sym, name = cfg["symbol"], cfg["name"]
        daily = get_candles(sym, "1d", 6)
        m15 = get_candles(sym, "15m", 35)
        if len(daily) < 2 or len(m15) < 5:
            continue

        pdh = round(float(daily[-2]["high"]), 2)
        pdl = round(float(daily[-2]["low"]), 2)
        live = round(float(m15[-1]["close"]), 2)
        c_open = round(float(m15[-1]["open"]), 2)
        c_high = round(float(m15[-1]["high"]), 2)
        c_low = round(float(m15[-1]["low"]), 2)

        d_high = round(abs(pdh - live), 2)
        d_low = round(abs(live - pdl), 2)
        near_name = "1D High" if d_high < d_low else "1D Low"
        near_val = pdh if d_high < d_low else pdl
        near_dist = min(d_high, d_low)

        lines.append(
            f"🔹 {name} ({sym}):\n"
            f"  • Live: {live} | 1D High: {pdh} | 1D Low: {pdl}\n"
            f"  • दूरी: {near_name} ({near_val}) से {near_dist} पॉइंट दूर\n"
        )

        for lbl, lvl in [("1D High", pdh), ("1D Low", pdl)]:
            dist = round(abs(lvl - live), 2)
            from_above = c_open >= lvl

            if cfg["touch"] < dist <= cfg["pre_alert"]:
                if allowed(f"pre_{sym}_{lbl}", 1200):
                    role = "SUPPORT (नीचे आने पर बाउंस का इंतज़ार)" if from_above else "RESISTANCE (ऊपर जाने पर रिजेक्शन का इंतज़ार)"
                    wait_reason = (
                        "अभी लेवल से 5 पॉइंट पहले अलर्ट है। सीधे एंट्री न लें—पहले कीमत को लाइन छूने दें और 5m/15m पर पक्की रिजेक्शन या बाउंस कैंडल बनने का इंतज़ार करें!"
                    )
                    send_text(
                        f"⚠️ 5-POINT PRE-ALERT: {name} ({sym})\n"
                        f"Live: {live} | {lbl}: {lvl} (सिर्फ {dist} पॉइंट दूर)\n"
                        f"📌 रोल: {role}\n"
                        f"⏳ किस लिए इंतज़ार करें: {wait_reason}\n\n"
                        f"💡 {random.choice(QUOTES)}"
                    )

            if dist <= cfg["touch"] or (c_low <= lvl <= c_high):
                if from_above and live >= lvl:
                    if allowed(f"buy_{sym}_{lbl}", 900):
                        tgt = round(live + cfg["target"], 2)
                        sl = round(lvl - cfg["sl"], 2)
                        cap = (
                            f"🟢 10-POINT SUPPORT BUY - {name} ({sym})\n"
                            f"Level: {lbl} ({lvl}) | Entry: {live}\n"
                            f"🎯 Target (+10): {tgt} | 🛑 SL: {sl}\n\n"
                            f"💡 {random.choice(QUOTES)}"
                        )
                        send_photo(draw_chart(m15, f"{name} - SUPPORT BUY ({lvl})", pdh, pdl, live, tgt, sl), cap)

                elif not from_above and live <= lvl:
                    if allowed(f"sell_{sym}_{lbl}", 900):
                        tgt = round(live - cfg["target"], 2)
                        sl = round(lvl + cfg["sl"], 2)
                        cap = (
                            f"🔴 10-POINT RESISTANCE SELL - {name} ({sym})\n"
                            f"Level: {lbl} ({lvl}) | Entry: {live}\n"
                            f"🎯 Target (-10): {tgt} | 🛑 SL: {sl}\n\n"
                            f"💡 {random.choice(QUOTES)}"
                        )
                        send_photo(draw_chart(m15, f"{name} - RESISTANCE SELL ({lvl})", pdh, pdl, live, tgt, sl), cap)

    if asked:
        lines.append(f"💡 {random.choice(QUOTES)}")
        send_text("\n".join(lines))

    print(f"[{now_str}] Done.")

if __name__ == "__main__":
    for i in range(55):
        try:
            run_bot()
        except Exception as e:
            print("Err:", e)
        if i < 54:
            time.sleep(60)
            
