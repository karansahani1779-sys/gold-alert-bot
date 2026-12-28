# gold-alert-bot

## Trading alerts

The bot monitors XAUTUSD (GOLD) and ETHUSD (ETHEREUM), sending chart-backed limit-order setup alerts when price is 1.5–5.0 points from daily highs/lows. Setups use a 10-point target and a 5-point stop beyond the level, with IST London/NY session tags and a two-confirmed-setup daily cap. On closed 5m and 15m candles, breakouts/breakdowns change a level's live role and later retests can alert as the new support or resistance. Pattern detection includes Hammer/Pin Bar, Shooting Star, Engulfing, Breakout Close, and strong Marubozu with a short market-psychology explanation. Alerts and `/update` replies end with rotating two-line Hinglish/English discipline quotes.

These are rule-based technical alerts, not guaranteed predictions or financial advice.

## GitHub Actions setup

Create these repository secrets before running the bot:

- `TELEGRAM_BOT_TOKEN`: bot token from BotFather
- `PERSONAL_CHAT_ID`: personal Telegram chat ID
- `GROUP_CHAT_ID`: Telegram group chat ID