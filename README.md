# gold-alert-bot

## Trading alerts

The bot derives 1D swing highs/lows and 14-day extremes from the latest 14 completed daily candles, then monitors those levels on closed 5m and 15m candles. Breakouts/breakdowns change a level's live role; a later retest can alert as the new support or resistance. Level-touch alerts include Hammer/Pin Bar, Shooting Star, Engulfing, and strong Marubozu recognition with a short market-psychology explanation. Chart alerts and `/update` replies end with rotating two-line Hinglish/English discipline quotes.

These are rule-based technical alerts, not guaranteed predictions or financial advice.

## GitHub Actions setup

Create these repository secrets before running the bot:

- `TELEGRAM_BOT_TOKEN`: bot token from BotFather
- `PERSONAL_CHAT_ID`: personal Telegram chat ID
- `GROUP_CHAT_ID`: Telegram group chat ID