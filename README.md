# gold-alert-bot

## Price alerts

The bot checks XAUTUSD (GOLD) and ETHUSD (ETHEREUM) every minute. It sends a
Telegram chart screenshot and live price when price touches or comes within
1.5 points of the previous day's or the day before's high or low. Each level has
a 15-minute cooldown shared across queued workflow runs.

Each workflow run monitors prices for 58 minutes. The scheduled workflow starts
every five minutes and keeps its non-cancelling concurrency queue.

## Telegram price update

Send `#update` or `/update` in the configured personal chat or group to receive
the current GOLD (XAUTUSD) and ETHEREUM (ETHUSD) prices, the latest completed
1D/2D highs and lows, each price's nearest level and distance, and a short
mentor quote. Update commands are polled independently from the once-per-minute
chart alerts. For `#update` to work in groups, disable the bot's group privacy
in BotFather so Telegram delivers regular group messages to the bot.

## GitHub Actions setup

Create these repository secrets before running the bot:

- `TELEGRAM_BOT_TOKEN`: bot token from BotFather
- `PERSONAL_CHAT_ID`: personal Telegram chat ID
- `GROUP_CHAT_ID`: Telegram group chat ID
