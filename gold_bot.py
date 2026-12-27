import requests
import time
import io
import os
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
    {"symbol": "XAUTUSD", "name": "GOLD", "target": 10.0, "sl": 5.0},
    {"symbol": "PAXGUSD", "name": "GOLD", "target": 10.0, "sl": 5.0},
    {"symbol": "ETHUSD", "name": "ETHEREUM", "target": 20.0, "sl": 10.0},
]

seen_touch_candles = set()
touch_counts = {}
last_closed_candle_times = {}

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
def generate_chart_image(candles, title, pdh, pdl, entry, target=None, sl=None):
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
    ax.axhline(entry, color='#facc15', linestyle=':', linewidth=1.4, label=f'ALERT PRICE: {entry}')
    if target is not None:
        ax.axhline(target, color='#00e676', linestyle='-.', linewidth=1.4, label=f'TARGET: {target}')
    if sl is not None:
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

def get_level_touch_signal(level, previous_candle, candle):
    previous_close = float(previous_candle["close"])
    candle_open = float(candle["open"])
    candle_high = float(candle["high"])
    candle_low = float(candle["low"])
    candle_close = float(candle["close"])

    if candle_low > level or candle_high < level:
        return None

    body = abs(candle_close - candle_open)
    if previous_close > level:
        if candle_close < level:
            return "BREAKDOWN SELL"
        lower_wick = min(candle_open, candle_close) - candle_low
        if candle_close >= level and (candle_close > candle_open or lower_wick > body):
            return "BOUNCE BUY"
        return "SUPPORT TOUCH"

    if previous_close < level:
        if candle_close > level:
            return "BREAKOUT BUY"
        upper_wick = candle_high - max(candle_open, candle_close)
        if candle_close <= level and (candle_close < candle_open or upper_wick > body):
            return "REJECTION SELL"
        return "RESISTANCE TOUCH"

    return None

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
    status_lines = ["PDH/PDL touch alerts are monitored on 5m and 15m candles.\n"]

    for cfg in PAIRS:
        symbol = cfg["symbol"]
        name = cfg["name"]

        try:
            daily = get_candles(symbol, "1d", count=18)
            m15 = get_candles(symbol, "15m", count=45)
            m5 = get_candles(symbol, "5m", count=45)
        except (requests.RequestException, RuntimeError, ValueError) as e:
            print(f"Market data unavailable for {symbol}:", e)
            status_lines.append(f"⚠️ {name} ({symbol}): market data could not be fetched.\n")
            continue
        if len(daily) < 2 or len(m15) < 3 or len(m5) < 3:
            status_lines.append(f"⚠️ {name} ({symbol}): candle history is insufficient for touch alerts.\n")
            continue

        yesterday = daily[-2]
        pdh = float(yesterday["high"])
        pdl = float(yesterday["low"])

        for timeframe, candles in (("5m", m5), ("15m", m15)):
            cursor_key = (symbol, timeframe)
            last_time = last_closed_candle_times.get(cursor_key)
            if last_time is None:
                candle_indexes = [len(candles) - 2]
            else:
                candle_indexes = [
                    index for index in range(1, len(candles) - 1)
                    if int(candles[index]["time"]) > last_time
                ]

            for index in candle_indexes:
                previous_candle, candle = candles[index - 1], candles[index]
                for level_name, level in (("PDH", pdh), ("PDL", pdl)):
                    signal = get_level_touch_signal(level, previous_candle, candle)
                    if signal is None:
                        continue

                    candle_key = (symbol, timeframe, level_name, candle["time"])
                    if candle_key in seen_touch_candles:
                        continue
                    seen_touch_candles.add(candle_key)

                    count_key = (symbol, timeframe, level_name)
                    touch_counts[count_key] = touch_counts.get(count_key, 0) + 1
                    touch_number = touch_counts[count_key]
                    touch_label = "FIRST TOUCH" if touch_number == 1 else f"RETEST #{touch_number}"
                    candle_open = float(candle["open"])
                    candle_high = float(candle["high"])
                    candle_low = float(candle["low"])
                    candle_close = float(candle["close"])
                    is_buy = signal.endswith("BUY")
                    is_sell = signal.endswith("SELL")
                    target = round(candle_close + cfg["target"], 2) if is_buy else (
                        round(candle_close - cfg["target"], 2) if is_sell else None
                    )
                    sl = round(candle_low - cfg["sl"], 2) if is_buy else (
                        round(candle_high + cfg["sl"], 2) if is_sell else None
                    )
                    caption = (
                        f"{signal} — {touch_label} ({timeframe})\n"
                        f"{name} ({symbol}) | {level_name}: {level}\n"
                        f"Previous close: {float(previous_candle['close'])} | "
                        f"O {candle_open} / H {candle_high} / L {candle_low} / C {candle_close}"
                    )
                    if target is not None:
                        caption += f"\nTarget: {target} | Stop: {sl}"
                    image = generate_chart_image(
                        candles,
                        f"{name} ({symbol}) {timeframe} - {signal}",
                        pdh,
                        pdl,
                        level,
                        target,
                        sl,
                    )
                    send_chart_all(image, caption)

            last_closed_candle_times[cursor_key] = max(
                last_time or int(candles[-2]["time"]),
                int(candles[-2]["time"]),
            )

        status_lines.append(f"🔹 {name} ({symbol}) | PDH: {pdh} | PDL: {pdl}\n")

    handle_user_questions("\n".join(status_lines))


if __name__ == "__main__":
    for iteration in range(55):
        try:
            run_bot()
        except requests.RequestException as e:
            print(f"Network error during bot run {iteration + 1}/5:", e)
        time.sleep(60)
