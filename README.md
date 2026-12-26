# Telegram Order Bot (demo)

Customers place orders inside Telegram. The owner gets an instant notification, a totals report and a CSV export. Python + SQLite, no third-party packages.

**This is a demo project, not client work and not a real shop.**

![Telegram Order Bot Demo cover](cover-square.png)

## Try it

| Send | What happens |
| --- | --- |
| `/order Coffee mug \| 2 \| +14155550123` | Order saved, admin notified |
| `/order Coffee mug \| zero \| 123` | Clear validation message |
| `/myorders` | Your last 5 orders |
| `/report` (admin) | Order and item totals |
| `/export` (admin) | All orders as a CSV file |

## Built-in safeguards

- Private chats only, per-user hourly order limit, input length limits
- A redelivered Telegram update does not create a duplicate order
- CSV export neutralizes spreadsheet formulas
- A failed message is logged and does not stop the bot

Not included: payments, product catalog, order statuses. Phone numbers are stored unencrypted, so set a retention policy before real use.

## Run locally

Create a bot with BotFather, then:

```bash
export TELEGRAM_BOT_TOKEN="your-token-here"
export ADMIN_CHAT_ID="your-numeric-chat-id"   # optional
python3 bot.py
```

The admin must send /start to the bot once, or Telegram will not deliver notifications.

## Deploy on a small VPS

Needs Docker with the Compose plugin. The bot uses long polling, so it needs no domain, TLS certificate or open inbound port.

```bash
cp .env.example .env && chmod 600 .env   # then fill in the values
docker compose up -d --build
docker compose logs -f
```

Run only one instance per bot token. Data lives in the `data` volume; back it up if it matters. If a token leaks, revoke it in BotFather.

## Tests

```bash
python3 -m unittest -v
```

## Hire / custom builds

This is a demo, not client work. Custom bots are scoped in writing, including price in USDT/USDC and delivery time. Communication is text-only and asynchronous.

## License

MIT
