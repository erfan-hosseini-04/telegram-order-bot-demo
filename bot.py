"""Demo Telegram order bot (portfolio sample).

Features:
- /start: welcome message
- /order نام محصول | تعداد | شماره تماس: save an order in SQLite
- /myorders: list the sender's latest orders
- /report: admin-only summary (set ADMIN_CHAT_ID)

Only the Python standard library is used, so the demo runs anywhere.
Set TELEGRAM_BOT_TOKEN in the environment before running.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
import urllib.request
from pathlib import Path

DB_PATH = Path(__file__).with_name("orders.db")
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
ADMIN_CHAT_ID = os.environ.get("ADMIN_CHAT_ID", "")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            product TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            phone TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    return conn


def parse_order(text: str) -> tuple[str, int, str]:
    """Parse 'product | quantity | phone' and raise ValueError if invalid."""
    parts = [part.strip() for part in text.split("|")]
    if len(parts) != 3 or not parts[0]:
        raise ValueError("قالب درست: /order نام محصول | تعداد | شماره تماس")
    try:
        quantity = int(parts[1])
    except ValueError as exc:
        raise ValueError("تعداد باید عدد باشد.") from exc
    if quantity <= 0:
        raise ValueError("تعداد باید بزرگ‌تر از صفر باشد.")
    phone = parts[2].replace(" ", "").replace("-", "")
    if not (phone.startswith("09") and len(phone) == 11 and phone.isdigit()):
        raise ValueError("شماره تماس باید ۱۱ رقم و با 09 شروع شود.")
    return parts[0], quantity, phone


def save_order(chat_id: int, product: str, quantity: int, phone: str) -> int:
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO orders (chat_id, product, quantity, phone) VALUES (?, ?, ?, ?)",
            (chat_id, product, quantity, phone),
        )
        return int(cursor.lastrowid)


def latest_orders(chat_id: int, limit: int = 5) -> list[tuple]:
    with connect() as conn:
        return conn.execute(
            "SELECT id, product, quantity, created_at FROM orders "
            "WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()


def report() -> str:
    with connect() as conn:
        total, items = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(quantity), 0) FROM orders"
        ).fetchone()
    return f"مجموع سفارش‌ها: {total}\nمجموع اقلام: {items}"


def api(method: str, payload: dict) -> dict:
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{TOKEN}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=35) as response:
        return json.loads(response.read().decode("utf-8"))


def send(chat_id: int, text: str) -> None:
    api("sendMessage", {"chat_id": chat_id, "text": text})


def handle(chat_id: int, text: str) -> str:
    if text.startswith("/start"):
        return "سلام! برای ثبت سفارش بنویس:\n/order نام محصول | تعداد | شماره تماس"
    if text.startswith("/order"):
        try:
            product, quantity, phone = parse_order(text.removeprefix("/order").strip())
        except ValueError as exc:
            return str(exc)
        order_id = save_order(chat_id, product, quantity, phone)
        return f"سفارش شما با شماره {order_id} ثبت شد."
    if text.startswith("/myorders"):
        rows = latest_orders(chat_id)
        if not rows:
            return "هنوز سفارشی ثبت نکرده‌اید."
        return "\n".join(f"#{row[0]} {row[1]} × {row[2]} — {row[3]}" for row in rows)
    if text.startswith("/report"):
        if ADMIN_CHAT_ID and str(chat_id) == ADMIN_CHAT_ID:
            return report()
        return "این دستور فقط برای مدیر است."
    return "دستور شناخته نشد. /start را بزنید."


def main() -> None:
    if not TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN را در محیط اجرا تنظیم کنید.")
    offset = 0
    while True:
        updates = api("getUpdates", {"offset": offset, "timeout": 30}).get("result", [])
        for update in updates:
            offset = update["update_id"] + 1
            message = update.get("message") or {}
            chat_id = (message.get("chat") or {}).get("id")
            text = message.get("text", "")
            if chat_id and text:
                send(chat_id, handle(chat_id, text))
        time.sleep(1)


if __name__ == "__main__":
    main()
