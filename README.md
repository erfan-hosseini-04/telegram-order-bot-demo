# Telegram Order Bot Demo

![Telegram Order Bot Demo cover](cover-square.png)


A clearly labeled demo project built with Python and SQLite. It shows a small, testable Telegram order flow for online businesses. This is a practice/demo project, not client work.

## Features

- Create an order with `/order product | quantity | phone`
- Validate quantity and phone input
- View recent orders with `/myorders`
- Admin summary report with `/report`
- No third-party Python packages required

## Run locally

1. Create a bot with BotFather and copy its token.
2. Set `TELEGRAM_BOT_TOKEN` in your environment.
3. Optionally set `ADMIN_CHAT_ID`.
4. Run `python bot.py`.

Never commit a bot token or other secret to Git.

## Custom builds

Starter FAQ/menu bots, support/order flows with admin notifications and reports, and API/AI integrations can be scoped in writing before work starts. Communication is text-only and asynchronous.


## License

MIT
