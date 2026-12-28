import io
import json
import os
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import requests


BASE_URLS = [
    "https://" + "api.delta.exchange/v2/history/candles",
    "https://" + "api.india.delta.exchange/v2/history/candles",
]
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
PERSONAL_CHAT_ID = os.environ.get("PERSONAL_CHAT_ID", "")
GROUP_CHAT_ID = os.environ.get("GROUP_CHAT_ID", "")
ALL_CHATS = [chat_id for chat_id in (PERSONAL_CHAT_ID, GROUP_CHAT_ID) if chat_id]

PAIRS = [
    {"symbol": "XAUTUSD", "name": "GOLD"},
    {"symbol": "ETHUSD", "name": "ETHEREUM"},
]
COOLDOWN_SECONDS = 15 * 60
POLL_INTERVAL_SECONDS = 60
RUN_DURATION_SECONDS = 58 * 60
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
    while time.monotonic() < end_time:
        cycle_start = time.monotonic()
        for pair in PAIRS:
            check_pair(pair)
        remaining = end_time - time.monotonic()
        if remaining <= 0:
            break
        cycle_duration = time.monotonic() - cycle_start
        time.sleep(min(max(0, POLL_INTERVAL_SECONDS - cycle_duration), remaining))


if __name__ == "__main__":
    run_bot()
