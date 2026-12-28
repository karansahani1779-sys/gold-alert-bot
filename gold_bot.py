import requests
import time
import io
import os
from datetime import datetime, timedelta, timezone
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
    {"symbol": "ETHUSD", "name": "ETHEREUM", "target": 10.0, "sl": 5.0},
]

seen_touch_candles = set()
touch_counts = {}
last_closed_candle_times = {}
level_states = {}
mentor_quote_index = 0
cooldown_map = {}
IST = timezone(timedelta(hours=5, minutes=30))
daily_setup_date = None
daily_setup_count = 0
daily_setup_numbers = {}


def allowed(key, sec=900):
    now = time.time()
    if now - cooldown_map.get(key, 0) > sec:
        cooldown_map[key] = now
        return True
    return False

MENTOR_QUOTES = (
    ("Sabr ko strategy banao, har candle par react mat karo.", "Patience protects both your capital and your clarity."),
    ("Risk pehle tay karo, trade baad mein lo.", "A disciplined loss is smaller than an undisciplined hope."),
    ("Support aur resistance raaste hain, guarantees nahi.", "Wait for the close; let price confirm the story."),
    ("Har setup zaroori nahi, sahi setup zaroori hai.", "Selective traders preserve the energy to trade another day."),
    ("Chhota risk, lambi race.", "Protecting capital is the first step toward consistency."),
    ("Level tootne par chase nahi, retest ka intezar karo.", "The best entries often reward patience, not urgency."),
    ("Market ko suno, apni prediction ko nahi.", "Stay flexible when price gives you new information."),
    ("Loss ko accept karna bhi ek skill hai.", "A planned exit is a sign of strength, not failure."),
    ("Ek achha trade process se banta hai, luck se nahi.", "Repeat your rules; let outcomes take care of themselves."),
    ("Jab level hold kare, buyers ya sellers ka sabr dekho.", "Price action speaks loudest when you give it room."),
    ("FOMO se door, apne plan ke paas raho.", "Missing a move is cheaper than forcing a bad trade."),
    ("Har breakout sachcha nahi hota; close ka saboot dekho.", "Confirmation helps separate conviction from a brief spike."),
    ("Profit ko respect karo, risk ko control mein rakho.", "Consistency is built one well-managed decision at a time."),
    ("Aaj ka goal perfect hona nahi, disciplined rehna hai.", "A repeatable process beats a perfect prediction."),
    ("Retest par dhairya, entry mein behtar clarity.", "Let the level prove its new role before you commit."),
    ("Market kisi ka qarz nahi rakhta; apna risk sambhalo.", "No single trade deserves more than your risk limit."),
    ("Kam trades, behtar focus, mazboot decisions.", "Quality setups deserve attention; noise does not."),
    ("Stop-loss plan ka hissa hai, dushman nahi.", "A stop keeps one idea from becoming a costly attachment."),
    ("S/R ko map samjho, manzil nahi.", "Use levels to frame decisions, never to promise outcomes."),
    ("Jaldi ka faisla aksar mehnga hota hai.", "Pause, check the candle close, then choose with intention."),
    ("Nuksan ke baad size mat badhao; plan par wapas aao.", "Recovery starts with discipline, not revenge trading."),
    ("Market mein pehle capital bachao, phir mauka pakdo.", "Survival gives your edge time to work."),
    ("Ek candle signal de sakti hai, confirmation confidence deti hai.", "Trade evidence, not the excitement of a single wick."),
    ("Apni jeet ko humility aur loss ko learning se lo.", "Stay grounded in both outcomes; keep improving the process."),
    ("Sahi level par sahi sabr, wahi asli edge hai.", "Mastery is often the courage to wait."),
    ("Har din naya mauka hai; kal ka trade aaj mat uthao.", "Reset your mindset and evaluate the current chart alone."),
    ("Risk/reward samjhe bina entry mat lo.", "Know what you can lose before thinking about what you can gain."),
    ("Price level ke paar band ho, tabhi breakout ko maan do.", "A candle close is stronger evidence than an intrabar touch."),
    ("Apne rules likho, aur mushkil waqt mein bhi nibhao.", "Discipline matters most when emotions ask you to improvise."),
    ("Trading marathon hai; ek setup se kahani nahi banti.", "Keep your pace steady and your risk deliberately small."),
)


def next_mentor_quote():
    global mentor_quote_index
    quote = MENTOR_QUOTES[mentor_quote_index % len(MENTOR_QUOTES)]
    mentor_quote_index += 1
    return "\n".join(quote)


def with_mentor_quote(message):
    return f"{message.rstrip()}\n\n{next_mentor_quote()}"


def ist_datetime(now=None):
    if now is None:
        return datetime.now(IST)
    if now.tzinfo is None:
        return now.replace(tzinfo=IST)
    return now.astimezone(IST)


def session_context(now=None):
    local_now = ist_datetime(now)
    minutes = local_now.hour * 60 + local_now.minute
    tags = []
    if 13 * 60 + 30 <= minutes <= 16 * 60 + 30 or 18 * 60 + 30 <= minutes <= 21 * 60 + 30:
        tags.append("🌟 GOLDEN KILLZONE (High-Probability 10-Pt Window)")
    if 19 * 60 <= minutes < 19 * 60 + 15:
        tags.append("⚠️ 7:00 PM NY Data Spike Window — wait for the 7:15 PM candle close before executing!")
    return "\n".join(tags)


def with_alert_context(message, now=None):
    context = session_context(now)
    if context:
        message = f"{message.rstrip()}\n{context}"
    return with_mentor_quote(message)


def record_confirmed_setup(setup_key, now=None):
    global daily_setup_date, daily_setup_count, daily_setup_numbers
    today = ist_datetime(now).date()
    if daily_setup_date != today:
        daily_setup_date = today
        daily_setup_count = 0
        daily_setup_numbers = {}

    if setup_key in daily_setup_numbers:
        return f"🎯 Daily Setup #{daily_setup_numbers[setup_key]} of 2"
    if daily_setup_count >= 2:
        return None

    daily_setup_count += 1
    daily_setup_numbers[setup_key] = daily_setup_count
    return f"🎯 Daily Setup #{daily_setup_count} of 2"


def daily_setup_available(now=None):
    return daily_setup_date != ist_datetime(now).date() or daily_setup_count < 2


def format_price(price):
    return f"{float(price):.8f}".rstrip("0").rstrip(".")


def extract_daily_levels(daily_candles, current_price=None, lookback=10):
    """Return levels from the latest ten completed daily candles."""
    candles = daily_candles[-lookback:]
    if not candles:
        return []

    levels = {}

    def add_level(price, kind):
        price = float(price)
        levels.setdefault(price, set()).add(kind)

    yesterday = candles[-1]
    add_level(yesterday["high"], "PDH / Yesterday 1D high")
    add_level(yesterday["low"], "PDL / Yesterday 1D low")
    if len(candles) >= 2:
        second_previous = candles[-2]
        add_level(second_previous["high"], "2nd previous 1D swing high")
        add_level(second_previous["low"], "2nd previous 1D swing low")

    for index, candle in enumerate(candles):
        high = float(candle["high"])
        low = float(candle["low"])
        if index == 0 or index == len(candles) - 1:
            continue
        previous = candles[index - 1]
        following = candles[index + 1]
        if high >= float(previous["high"]) and high >= float(following["high"]):
            add_level(high, "1D swing high")
        if low <= float(previous["low"]) and low <= float(following["low"]):
            add_level(low, "1D swing low")

    add_level(max(float(candle["high"]) for candle in candles), "10D high")
    add_level(min(float(candle["low"]) for candle in candles), "10D low")

    if current_price is not None:
        highs = sorted({float(candle["high"]) for candle in candles})
        lows = sorted({float(candle["low"]) for candle in candles})
        if not any(price > current_price for price in levels):
            above = [price for price in highs if price > current_price]
            if above:
                add_level(min(above), "nearest 1D high")
        if not any(price < current_price for price in levels):
            below = [price for price in lows if price < current_price]
            if below:
                add_level(max(below), "nearest 1D low")

    return [
        {"price": price, "name": " / ".join(sorted(kinds))}
        for price, kinds in sorted(levels.items())
    ]


def nearest_level(levels, states, symbol, current_price, role):
    candidates = [
        level["price"]
        for level in levels
        if states[(symbol, round(level["price"], 8))]["role"] == role
        and (
            level["price"] > current_price
            if role == "RESISTANCE"
            else level["price"] < current_price
        )
    ]
    if not candidates:
        return None
    return min(candidates) if role == "RESISTANCE" else max(candidates)


def get_candlestick_patterns(previous_candle, candle):
    """Identify common reversal and momentum candles with their market psychology."""
    open_price = float(candle["open"])
    high = float(candle["high"])
    low = float(candle["low"])
    close = float(candle["close"])
    previous_open = float(previous_candle["open"])
    previous_close = float(previous_candle["close"])
    body = abs(close - open_price)
    candle_range = high - low
    if candle_range <= 0:
        return []

    upper_wick = high - max(open_price, close)
    lower_wick = min(open_price, close) - low
    patterns = []

    if lower_wick >= max(body * 2, candle_range * 0.45) and upper_wick <= candle_range * 0.2:
        patterns.append((
            "Hammer / Bullish Pin Bar",
            "Buyers rejected lower prices and defended demand at this level.",
        ))
    if upper_wick >= max(body * 2, candle_range * 0.45) and lower_wick <= candle_range * 0.2:
        patterns.append((
            "Shooting Star / Bearish Pin Bar",
            "Sellers rejected higher prices and defended supply at this level.",
        ))
    if (
        close > open_price
        and previous_close < previous_open
        and open_price <= previous_close
        and close >= previous_open
    ):
        patterns.append((
            "Bullish Engulfing",
            "Buyers overwhelmed the previous candle's selling pressure.",
        ))
    if (
        close < open_price
        and previous_close > previous_open
        and open_price >= previous_close
        and close <= previous_open
    ):
        patterns.append((
            "Bearish Engulfing",
            "Sellers overwhelmed the previous candle's buying pressure.",
        ))
    if body / candle_range >= 0.85 and upper_wick <= candle_range * 0.1 and lower_wick <= candle_range * 0.1:
        if close > open_price:
            patterns.append((
                "Strong Bullish Marubozu",
                "Persistent buying conviction carried price near the candle high.",
            ))
        elif close < open_price:
            patterns.append((
                "Strong Bearish Marubozu",
                "Persistent selling conviction carried price near the candle low.",
            ))
    return patterns


def is_strong_breakout_close(candle, direction):
    open_price = float(candle["open"])
    high = float(candle["high"])
    low = float(candle["low"])
    close = float(candle["close"])
    candle_range = high - low
    if candle_range <= 0:
        return False
    body_ratio = abs(close - open_price) / candle_range
    if direction == "BUY":
        return close > open_price and body_ratio >= 0.6 and high - close <= candle_range * 0.2
    return close < open_price and body_ratio >= 0.6 and close - low <= candle_range * 0.2


def get_role_level_signal(level, previous_candle, candle, state):
    """Apply close-based role reversal and return (alert, updated state)."""
    previous_close = float(previous_candle["close"])
    close = float(candle["close"])
    high = float(candle["high"])
    low = float(candle["low"])
    role = state["role"]

    if role == "RESISTANCE":
        if previous_close <= level and close > level:
            state.update(role="SUPPORT", awaiting_retest=True)
            return "BREAKOUT BUY", state
        if state["awaiting_retest"] and previous_close < level and high >= level and close <= level:
            state["awaiting_retest"] = False
            return "S/R FLIP RESISTANCE SELL", state
    else:
        if previous_close >= level and close < level:
            state.update(role="RESISTANCE", awaiting_retest=True)
            return "BREAKDOWN SELL", state
        if state["awaiting_retest"] and previous_close > level and low <= level and close >= level:
            state["awaiting_retest"] = False
            return "S/R FLIP SUPPORT BUY", state
    return None, state


def get_role_level_touch_signal(level, previous_candle, candle, role):
    if float(candle["low"]) > level or float(candle["high"]) < level:
        return None

    previous_close = float(previous_candle["close"])
    candle_open = float(candle["open"])
    candle_close = float(candle["close"])
    body = abs(candle_close - candle_open)
    if role == "SUPPORT" and previous_close > level and candle_close >= level:
        lower_wick = min(candle_open, candle_close) - float(candle["low"])
        return "BOUNCE BUY" if candle_close > candle_open or lower_wick > body else "SUPPORT TOUCH"
    if role == "RESISTANCE" and previous_close < level and candle_close <= level:
        upper_wick = float(candle["high"]) - max(candle_open, candle_close)
        return "REJECTION SELL" if candle_close < candle_open or upper_wick > body else "RESISTANCE TOUCH"
    return None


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
def generate_chart_image(candles, title, resistance, support, entry, target=None, sl=None):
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

    if resistance is not None:
        ax.axhline(resistance, color='#38bdf8', linestyle='-', linewidth=1.5, label=f'1D Resistance: {resistance}')
    if support is not None:
        ax.axhline(support, color='#38bdf8', linestyle='--', linewidth=1.5, label=f'1D Support: {support}')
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
                        data={"chat_id": chat_id, "text": with_alert_context(status_summary)},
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
    status_lines = ["14-day 1D swing levels, role reversals, and candle patterns are monitored on 5m and 15m closes.\n"]

    for cfg in PAIRS:
        symbol = cfg["symbol"]
        name = cfg["name"]

        try:
            daily = get_candles(symbol, "1d", count=11)
            m15 = get_candles(symbol, "15m", count=45)
            m5 = get_candles(symbol, "5m", count=45)
        except (requests.RequestException, RuntimeError, ValueError) as e:
            print(f"Market data unavailable for {symbol}:", e)
            status_lines.append(f"⚠️ {name} ({symbol}): market data could not be fetched.\n")
            continue
        if len(daily) < 2 or len(m15) < 3 or len(m5) < 3:
            status_lines.append(f"⚠️ {name} ({symbol}): candle history is insufficient for touch alerts.\n")
            continue

        daily_closed = daily[:-1][-10:]
        current_price = float(m5[-1]["close"])
        levels = extract_daily_levels(daily_closed, current_price=current_price, lookback=10)
        if not levels:
            status_lines.append(f"⚠️ {name} ({symbol}): no 1D levels could be extracted.\n")
            continue
        initial_price = float(m5[-3]["close"])

        current_level_keys = {
            (symbol, round(level["price"], 8))
            for level in levels
        }
        for state_key in list(level_states):
            if state_key[0] == symbol and state_key not in current_level_keys:
                del level_states[state_key]
        for level in levels:
            state_key = (symbol, round(level["price"], 8))
            if state_key not in level_states:
                level_states[state_key] = {
                    "role": "SUPPORT" if level["price"] < initial_price else "RESISTANCE",
                    "awaiting_retest": False,
                }

        for level_info in levels:
            level = float(level_info["price"])
            distance = abs(current_price - level)
            dist = round(distance, 2)
            if 1.5 <= distance <= 5.0 and daily_setup_available():
                key = ("pre", symbol, round(level, 2))
                if allowed(key, 900):
                    level_name = level_info["name"]
                    prep_guidance = (
                        "BUY LIMIT pehle se sirf tab plan/place karo jab support hold ho aur stop-loss set ho; "
                        "agar 5m candle level ke neeche close ho, order avoid/cancel karo. Safer option: "
                        "5m candle ka bullish rejection/close confirm hone ka wait karo."
                        if current_price > level
                        else
                        "SELL LIMIT pehle se sirf tab plan/place karo jab resistance hold ho aur stop-loss set ho; "
                        "agar 5m candle level ke upar close ho, order avoid/cancel karo. Safer option: "
                        "5m candle ka bearish rejection/close confirm hone ka wait karo."
                    )
                    send_chart_all(
                        generate_chart_image(
                            m5,
                            f"{name} ({symbol}) 5m - LIMIT ORDER SETUP",
                            nearest_level(levels, level_states, symbol, current_price, "RESISTANCE"),
                            nearest_level(levels, level_states, symbol, current_price, "SUPPORT"),
                            level,
                            (
                                level + cfg["target"]
                                if current_price > level
                                else level - cfg["target"]
                            ),
                            (
                                level - cfg["sl"]
                                if current_price > level
                                else level + cfg["sl"]
                            ),
                        ),
                        with_alert_context(
                            (
                                f"5-MIN LIMIT ORDER SETUP ALERT: {name} ({symbol})\n"
                                f"Live price: {format_price(current_price)} | "
                                f"{level_name}: {format_price(level)}\n"
                                f"Distance: {format_price(dist)} points\n"
                                f"Order Action: {'BUY LIMIT' if current_price > level else 'SELL LIMIT'} "
                                f"— {'Support / S-R Flip' if current_price > level else 'Resistance / S-R Flip'}\n"
                                f"Exact Limit Entry Price: {format_price(level)}\n"
                                f"Exact Target Price: {format_price(level + cfg['target'] if current_price > level else level - cfg['target'])} "
                                f"({'+' if current_price > level else '-'}10.0 points)\n"
                                f"Exact Stop-Loss Price: {format_price(level - cfg['sl'] if current_price > level else level + cfg['sl'])} "
                                f"(5.0 points beyond the level)\n"
                                f"5-minute prep: Price level ke {dist} points paas hai. "
                                f"{prep_guidance}"
                            )
                        ),
                    )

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
                for level_info in levels:
                    level = level_info["price"]
                    level_name = level_info["name"]
                    state_key = (symbol, round(level, 8))
                    state = level_states[state_key]
                    role_signal, state = get_role_level_signal(
                        level, previous_candle, candle, state
                    )
                    touched = float(candle["low"]) <= level <= float(candle["high"])
                    touch_signal = (
                        get_role_level_touch_signal(
                            level, previous_candle, candle, state["role"]
                        )
                        if touched and role_signal is None
                        else None
                    )
                    patterns = (
                        get_candlestick_patterns(previous_candle, candle)
                        if touched
                        else []
                    )
                    if role_signal in ("BREAKOUT BUY", "BREAKDOWN SELL"):
                        direction = "BUY" if role_signal.endswith("BUY") else "SELL"
                        strong_close = is_strong_breakout_close(candle, direction)
                        direction_patterns = [
                            pattern for pattern in patterns
                            if (
                                "Bullish" in pattern[0] or "Hammer" in pattern[0]
                                if direction == "BUY"
                                else "Bearish" in pattern[0] or "Shooting Star" in pattern[0]
                            )
                        ]
                        if not strong_close and not direction_patterns:
                            role_signal = None
                        else:
                            patterns = direction_patterns
                            if strong_close:
                                patterns.append((
                                    "Bullish Breakout Close" if direction == "BUY" else "Bearish Breakout Close",
                                    "The candle closed decisively beyond the level, showing follow-through rather than an intrabar spike.",
                                ))
                    if role_signal is None:
                        role_patterns = (
                            ("Bullish", "Hammer") if state["role"] == "SUPPORT"
                            else ("Bearish", "Shooting Star")
                        )
                        matching_patterns = [
                            pattern for pattern in patterns
                            if any(name in pattern[0] for name in role_patterns)
                        ]
                        if not matching_patterns:
                            continue
                        patterns = matching_patterns
                        touch_signal = (
                            "BOUNCE BUY" if state["role"] == "SUPPORT"
                            else "REJECTION SELL"
                        )
                    signal = role_signal or touch_signal
                    if signal is None:
                        continue

                    candle_key = (symbol, timeframe, round(level, 8), candle["time"])
                    if candle_key in seen_touch_candles:
                        continue
                    seen_touch_candles.add(candle_key)

                    count_key = (symbol, timeframe, round(level, 8))
                    touch_counts[count_key] = touch_counts.get(count_key, 0) + 1
                    touch_number = touch_counts[count_key]
                    touch_label = "FIRST TOUCH" if touch_number == 1 else f"RETEST #{touch_number}"
                    pattern_lines = [
                        f"Pattern: {pattern_name} — {psychology}"
                        for pattern_name, psychology in patterns
                    ]
                    alert_title = signal or patterns[0][0]
                    candle_open = float(candle["open"])
                    candle_high = float(candle["high"])
                    candle_low = float(candle["low"])
                    candle_close = float(candle["close"])
                    is_buy = signal.endswith("BUY")
                    is_sell = signal.endswith("SELL")
                    entry = candle_close
                    target = round(entry + cfg["target"], 2) if is_buy else (
                        round(entry - cfg["target"], 2) if is_sell else None
                    )
                    sl = round(entry - cfg["sl"], 2) if is_buy else (
                        round(entry + cfg["sl"], 2) if is_sell else None
                    )
                    caption = (
                        f"{alert_title} — {touch_label} ({timeframe})\n"
                        f"{name} ({symbol}) | {level_name}: {level} | Role: {state['role']}\n"
                        f"Previous close: {float(previous_candle['close'])} | "
                        f"O {candle_open} / H {candle_high} / L {candle_low} / C {candle_close}"
                    )
                    if pattern_lines:
                        caption += "\n" + "\n".join(pattern_lines)
                    if target is not None:
                        caption += f"\nEntry: {entry} | Target: {target} | Stop Loss: {sl}"
                    if is_buy or is_sell:
                        setup_key = (
                            symbol,
                            round(level, 8),
                            "BUY" if is_buy else "SELL",
                            int(candle["time"]) // 900,
                        )
                        setup_label = record_confirmed_setup(setup_key)
                        if setup_label is None:
                            continue
                        caption += f"\n{setup_label}"
                    caption = with_alert_context(caption)
                    image = generate_chart_image(
                        candles,
                        f"{name} ({symbol}) {timeframe} - {alert_title}",
                        nearest_level(levels, level_states, symbol, current_price, "RESISTANCE"),
                        nearest_level(levels, level_states, symbol, current_price, "SUPPORT"),
                        level,
                        target,
                        sl,
                    )
                    signal_key = ("chart", symbol, timeframe, round(level, 8), signal or alert_title)
                    if allowed(signal_key, 900):
                        send_chart_all(image, caption)

            last_closed_candle_times[cursor_key] = max(
                last_time or int(candles[-2]["time"]),
                int(candles[-2]["time"]),
            )

        resistance = nearest_level(levels, level_states, symbol, current_price, "RESISTANCE")
        support = nearest_level(levels, level_states, symbol, current_price, "SUPPORT")
        status_lines.append(
            f"🔹 {name} ({symbol}) | Nearest 1D Resistance: {resistance} | "
            f"Nearest 1D Support: {support}\n"
        )

    handle_user_questions("\n".join(status_lines))


if __name__ == "__main__":
    for iteration in range(55):
        try:
            run_bot()
        except requests.RequestException as e:
            print(f"Network error during bot run {iteration + 1}/55:", e)
        time.sleep(60)
