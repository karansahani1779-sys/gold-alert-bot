import io
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import requests


BASE_URLS = [
    "https://" + "api.delta.exchange/v2/history/candles",
    "https://" + "api.india.delta.exchange/v2/history/candles",
]
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")


def get_configured_chat_ids():
    return (
        os.environ.get("PERSONAL_CHAT_ID") or "8417082908",
        os.environ.get("GROUP_CHAT_ID") or "-5600531740",
    )


PERSONAL_CHAT_ID, GROUP_CHAT_ID = get_configured_chat_ids()
ALL_CHATS = [chat_id for chat_id in (PERSONAL_CHAT_ID, GROUP_CHAT_ID) if chat_id]

PAIRS = [
    {"symbol": "XAUTUSD", "name": "GOLD"},
    {"symbol": "ETHUSD", "name": "ETHEREUM"},
]
COOLDOWN_SECONDS = 15 * 60
POLL_INTERVAL_SECONDS = 60
RUN_DURATION_SECONDS = 58 * 60
TELEGRAM_POLL_TIMEOUT_SECONDS = 5
COOLDOWN_FILE = os.environ.get(
    "ALERT_COOLDOWN_FILE",
    os.path.join(os.path.dirname(__file__), ".alert_cooldowns.json"),
)
cooldown_map = {}


def format_price(price):
    return f"{float(price):.8f}".rstrip("0").rstrip(".")


def extract_daily_levels(daily_candles):
    """Return the previous two completed daily candles' high and low levels."""
    levels = []
    if len(daily_candles) < 2:
        return levels
    for label, candle in (("2D", daily_candles[-2]), ("1D", daily_candles[-1])):
        levels.extend((
            {"name": f"{label} High", "price": float(candle["high"])},
            {"name": f"{label} Low", "price": float(candle["low"])},
        ))
    return levels


def load_cooldowns():
    cooldown_map.clear()
    if not os.path.exists(COOLDOWN_FILE):
        return
    try:
        with open(COOLDOWN_FILE, encoding="utf-8") as cooldown_file:
            saved = json.load(cooldown_file)
    except (OSError, ValueError) as error:
        raise RuntimeError(f"Unable to load alert cooldowns from {COOLDOWN_FILE}") from error
    if not isinstance(saved, dict) or any(
        not isinstance(key, str) or not isinstance(value, (int, float))
        for key, value in saved.items()
    ):
        raise RuntimeError(f"Invalid alert cooldown data in {COOLDOWN_FILE}")
    cooldown_map.update(saved)


def save_cooldowns():
    try:
        with open(COOLDOWN_FILE, "w", encoding="utf-8") as cooldown_file:
            json.dump(cooldown_map, cooldown_file)
    except OSError as error:
        raise RuntimeError(f"Unable to save alert cooldowns to {COOLDOWN_FILE}") from error


def get_candles(symbol, resolution, count=45):
    now = int(time.time())
    seconds_per_candle = {"1d": 86400, "1m": 60}[resolution]
    params = {
        "resolution": resolution,
        "symbol": symbol,
        "start": now - count * seconds_per_candle * 2,
        "end": now,
    }
    last_error = None
    got_response = False
    for base_url in BASE_URLS:
        try:
            response = requests.get(base_url, params=params, timeout=12)
            response.raise_for_status()
            candles = response.json().get("result", [])
            got_response = True
            if candles:
                candles.sort(key=lambda candle: candle["time"])
                return candles
        except (requests.RequestException, ValueError) as error:
            last_error = error
            print(f"Candle request failed for {symbol} at {base_url}:", error)
    if got_response:
        return []
    raise RuntimeError(f"Unable to fetch candles for {symbol} from either Delta Exchange API") from last_error


def get_live_price(symbol):
    last_error = None
    for base_url in BASE_URLS:
        ticker_url = base_url.replace("/history/candles", f"/tickers/{symbol}")
        try:
            response = requests.get(ticker_url, timeout=12)
            response.raise_for_status()
            return float(response.json()["result"]["close"])
        except (requests.RequestException, ValueError, KeyError, TypeError) as error:
            last_error = error
            print(f"Ticker request failed for {symbol} at {ticker_url}:", error)
    raise RuntimeError(f"Unable to fetch live price for {symbol} from either Delta Exchange API") from last_error


def fetch_market_summary(pair, daily_future, price_future):
    daily = daily_future.result()
    current_price = price_future.result()
    if len(daily) < 3:
        raise RuntimeError(f"Insufficient daily candle history for {pair['symbol']}")

    levels = extract_daily_levels(daily[:-1])
    if not levels:
        raise RuntimeError(f"Daily high/low levels unavailable for {pair['symbol']}")

    levels_by_name = {level["name"]: level["price"] for level in levels}
    nearest = min(levels, key=lambda level: abs(current_price - level["price"]))
    distance = abs(current_price - nearest["price"])
    return (
        f"{pair['name']} ({pair['symbol']})\n"
        f"Live price: {format_price(current_price)}\n"
        f"1D High: {format_price(levels_by_name['1D High'])}"
        f" | 1D Low: {format_price(levels_by_name['1D Low'])}\n"
        f"2D High: {format_price(levels_by_name['2D High'])}"
        f" | 2D Low: {format_price(levels_by_name['2D Low'])}\n"
        f"Nearest: {nearest['name']} {format_price(nearest['price'])} "
        f"({format_price(distance)} points away)"
    )


def build_update_reply():
    summaries = {}
    with ThreadPoolExecutor(max_workers=len(PAIRS) * 2) as executor:
        futures = {
            pair["symbol"]: (
                pair,
                executor.submit(get_candles, pair["symbol"], "1d", count=4),
                executor.submit(get_live_price, pair["symbol"]),
            )
            for pair in PAIRS
        }
        for symbol, (pair, daily_future, price_future) in futures.items():
            try:
                summaries[symbol] = fetch_market_summary(pair, daily_future, price_future)
            except (requests.RequestException, RuntimeError, ValueError, KeyError, TypeError) as error:
                print(f"Unable to build update for {symbol}:", error)
                summaries[symbol] = f"{pair['name']} ({symbol}): market data unavailable."

    return (
        "\n\n".join(summaries[pair["symbol"]] for pair in PAIRS)
        + "\n\nYaad rakho: Sabr aur discipline se hi trading mein consistency aati hai.\n"
        + "Stay patient, manage risk, and let your plan guide every decision."
    )


def is_update_command(message):
    if not isinstance(message, dict):
        return False
    text = message.get("text")
    if not isinstance(text, str):
        return False
    command = text.strip().split(maxsplit=1)[0] if text.strip() else ""
    return command.lower() == "#update" or bool(
        re.fullmatch(r"/update(?:@[a-z0-9_]+)?", command, re.IGNORECASE)
    )


def send_telegram_message(chat_id, text):
    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    try:
        response = requests.post(
            url,
            data={"chat_id": chat_id, "text": text},
            timeout=20,
        )
        if not response.ok:
            print(f"Message error for {chat_id}: {response.status_code} {response.text}")
            return False
        return True
    except requests.RequestException as error:
        print(f"Message error for {chat_id}:", error)
        return False


def handle_telegram_message(message):
    if not is_update_command(message):
        return
    chat = message.get("chat")
    if not isinstance(chat, dict) or chat.get("id") is None:
        return
    chat_id = str(chat["id"])
    if chat_id not in ALL_CHATS:
        return
    send_telegram_message(chat_id, build_update_reply())


def poll_telegram_updates(stop_event):
    if not TELEGRAM_TOKEN:
        print("Telegram bot token is not configured; command polling is disabled")
        return
    if not ALL_CHATS:
        print("No Telegram chat IDs are configured; command polling is disabled")
        return

    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    offset = None
    while not stop_event.is_set():
        params = {"timeout": TELEGRAM_POLL_TIMEOUT_SECONDS, "allowed_updates": '["message"]'}
        if offset is not None:
            params["offset"] = offset
        try:
            response = requests.get(url, params=params, timeout=TELEGRAM_POLL_TIMEOUT_SECONDS + 3)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict) or not payload.get("ok"):
                print("Telegram update polling returned an invalid response:", payload)
                stop_event.wait(1)
                continue
        except (requests.RequestException, ValueError) as error:
            print("Telegram update polling failed:", error)
            stop_event.wait(1)
            continue

        updates = payload.get("result", [])
        if not isinstance(updates, list):
            print("Telegram update polling returned an invalid result:", updates)
            stop_event.wait(1)
            continue
        for update in updates:
            if not isinstance(update, dict):
                continue
            update_id = update.get("update_id")
            if isinstance(update_id, int):
                offset = update_id + 1
            try:
                handle_telegram_message(update.get("message"))
            except (requests.RequestException, RuntimeError, ValueError, KeyError, TypeError) as error:
                print("Unable to process Telegram update:", error)


def start_telegram_polling(stop_event):
    thread = threading.Thread(
        target=poll_telegram_updates,
        args=(stop_event,),
        daemon=True,
        name="telegram-update-poller",
    )
    thread.start()
    return thread


def send_chart_all(image_buf, caption):
    if not TELEGRAM_TOKEN:
        print("Telegram bot token is not configured")
        return False
    if not ALL_CHATS:
        print("No Telegram chat IDs are configured")
        return False

    url = "https://" + f"api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
    delivered = False
    for chat_id in ALL_CHATS:
        try:
            image_buf.seek(0)
            files = {"photo": ("chart.png", image_buf, "image/png")}
            response = requests.post(
                url,
                data={"chat_id": chat_id, "caption": caption},
                files=files,
                timeout=20,
            )
            if response.ok:
                delivered = True
            else:
                print(f"Photo error for {chat_id}: {response.status_code} {response.text}")
        except Exception as error:
            print("Photo error:", error)
    return delivered


def generate_chart_image(candles, title, level, level_name, current_price):
    recent = candles[-35:]
    fig, ax = plt.subplots(figsize=(9, 5), dpi=130)
    fig.patch.set_facecolor("#0d1117")
    ax.set_facecolor("#131820")

    for index, candle in enumerate(recent):
        open_price = float(candle["open"])
        high = float(candle["high"])
        low = float(candle["low"])
        close = float(candle["close"])
        color = "#00e676" if close >= open_price else "#ff5252"
        ax.plot([index, index], [low, high], color=color, linewidth=1.2)
        ax.bar(
            index,
            max(abs(close - open_price), 0.15),
            bottom=min(open_price, close),
            width=0.6,
            color=color,
            edgecolor=color,
        )

    ax.axhline(level, color="#38bdf8", linewidth=1.5, label=f"{level_name}: {level}")
    ax.axhline(
        current_price,
        color="#facc15",
        linestyle=":",
        linewidth=1.4,
        label=f"Current price: {current_price}",
    )
    ax.set_title(title, color="#f3c64f", fontsize=12, fontweight="bold", pad=10)
    ax.tick_params(colors="#94a3b8", labelsize=8)
    ax.grid(True, color="#1e293b", linestyle="--", linewidth=0.5)
    for spine in ax.spines.values():
        spine.set_color("#334155")
    ax.legend(loc="upper left", facecolor="#1e293b", edgecolor="#475569", labelcolor="white", fontsize=8)

    image = io.BytesIO()
    plt.tight_layout()
    plt.savefig(image, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)
    image.seek(0)
    return image


def check_pair(pair):
    symbol = pair["symbol"]
    name = pair["name"]
    try:
        daily = get_candles(symbol, "1d", count=4)
        minute = get_candles(symbol, "1m", count=40)
        current_price = get_live_price(symbol)
    except (requests.RequestException, RuntimeError, ValueError) as error:
        print(f"Market data unavailable for {symbol}:", error)
        return
    if len(daily) < 3 or not minute:
        print(f"Insufficient candle history for {name} ({symbol})")
        return

    levels = extract_daily_levels(daily[:-1])
    now = time.time()
    for level_info in levels:
        level = level_info["price"]
        distance = abs(current_price - level)
        if distance > 1.5 + 1e-8:
            continue

        key = f"{symbol}|{level_info['name']}|{level:.8f}"
        if now - cooldown_map.get(key, 0) < COOLDOWN_SECONDS:
            continue

        image = generate_chart_image(
            minute,
            f"{name} ({symbol}) - {level_info['name']} alert",
            level,
            level_info["name"],
            current_price,
        )
        caption = (
            f"{name} ({symbol}) is within 1.5 points of {level_info['name']}.\n"
            f"Current price: {format_price(current_price)} | "
            f"Level: {format_price(level)} | "
            f"Distance: {format_price(distance)} points"
        )
        if send_chart_all(image, caption):
            cooldown_map[key] = time.time()
            save_cooldowns()


def run_bot():
    load_cooldowns()
    end_time = time.monotonic() + RUN_DURATION_SECONDS
    stop_event = threading.Event()
    telegram_thread = start_telegram_polling(stop_event)
    try:
        while time.monotonic() < end_time:
            cycle_start = time.monotonic()
            for pair in PAIRS:
                check_pair(pair)
            remaining = end_time - time.monotonic()
            if remaining <= 0:
                break
            cycle_duration = time.monotonic() - cycle_start
            time.sleep(min(max(0, POLL_INTERVAL_SECONDS - cycle_duration), remaining))
    finally:
        stop_event.set()
        telegram_thread.join(timeout=TELEGRAM_POLL_TIMEOUT_SECONDS + 3)


if __name__ == "__main__":
    run_bot()
