"""Telegram order bot - demo project, not client work.

Commands:
  /start, /help                        how to order
  /order product | quantity | phone    save an order
  /myorders                            sender's latest orders
  /report                              admin: totals
  /export                              admin: all orders as CSV

Standard library only. Configure with environment variables:
  TELEGRAM_BOT_TOKEN (required), ADMIN_CHAT_ID (optional), DB_PATH (optional).
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import uuid
from contextlib import closing
from pathlib import Path

MAX_PRODUCT = 100
MAX_QUANTITY = 10_000
MAX_ORDERS_PER_HOUR = 10
USAGE = ("Send your order like this:\n"
         "/order product | quantity | phone\n"
         "Example: /order Coffee mug | 2 | +14155550123\n\n"
         "/myorders - your latest orders")


def db_path() -> Path:
    return Path(os.environ.get("DB_PATH") or Path(__file__).with_name("orders.db"))


def admin_id() -> str:
    return os.environ.get("ADMIN_CHAT_ID", "").strip()


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path())
    conn.execute(
        "CREATE TABLE IF NOT EXISTS orders ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "chat_id INTEGER NOT NULL, product TEXT NOT NULL, "
        "quantity INTEGER NOT NULL, phone TEXT NOT NULL, "
        "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
    # Added after the first release, so migrate existing databases.
    columns = [row[1] for row in conn.execute("PRAGMA table_info(orders)")]
    if "update_id" not in columns:
        conn.execute("ALTER TABLE orders ADD COLUMN update_id INTEGER")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS orders_update "
                 "ON orders(update_id)")
    return conn


def query(sql: str, args: tuple = ()) -> list[tuple]:
    with closing(connect()) as conn, conn:
        return conn.execute(sql, args).fetchall()


def parse_order(text: str) -> tuple[str, int, str]:
    """Parse 'product | quantity | phone'; raise ValueError if invalid."""
    parts = [part.strip() for part in text.split("|")]
    if len(parts) != 3 or not parts[0]:
        raise ValueError(USAGE)
    product = " ".join(parts[0].split())
    if len(product) > MAX_PRODUCT:
        raise ValueError(f"Product name is too long (max {MAX_PRODUCT} characters).")
    if not re.fullmatch(r"\d{1,6}", parts[1]) or not 1 <= int(parts[1]) <= MAX_QUANTITY:
        raise ValueError(f"Quantity must be a whole number from 1 to {MAX_QUANTITY}.")
    phone = re.sub(r"[ ()-]", "", parts[2])
    if not re.fullmatch(r"\+?[0-9]{8,15}", phone):
        raise ValueError("Phone must be 8-15 digits, for example +14155550123.")
    return product, int(parts[1]), phone


def save_order(chat_id: int, product: str, quantity: int, phone: str,
               update_id: int | None = None) -> tuple[int, bool]:
    """Return (order id, is_new). A redelivered update is not saved twice."""
    with closing(connect()) as conn, conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO orders (chat_id, product, quantity, phone, update_id) "
            "VALUES (?, ?, ?, ?, ?)", (chat_id, product, quantity, phone, update_id))
        if cursor.rowcount:
            return int(cursor.lastrowid), True
        row = conn.execute("SELECT id FROM orders WHERE update_id = ?",
                           (update_id,)).fetchone()
        return row[0], False


def report() -> str:
    total, items = query("SELECT COUNT(*), COALESCE(SUM(quantity), 0) FROM orders")[0]
    return f"Total orders: {total}\nTotal items: {items}"


def csv_safe(value: object) -> object:
    """Stop spreadsheet apps from running customer text as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_csv() -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["id", "created_at_utc", "chat_id", "product", "quantity", "phone"])
    for row in query("SELECT id, created_at, chat_id, product, quantity, phone "
                     "FROM orders ORDER BY id"):
        writer.writerow([csv_safe(v) for v in row])
    return out.getvalue().encode("utf-8-sig")


def parse_command(text: str) -> tuple[str, str]:
    """'/order@MyBot a | b' -> ('/order', 'a | b')."""
    parts = text.strip().split(maxsplit=1)
    if not parts or not parts[0].startswith("/"):
        return "", ""
    return parts[0].split("@")[0].lower(), parts[1] if len(parts) > 1 else ""


def handle(chat_id: int, text: str, update_id: int | None = None) -> tuple[str, str | None]:
    """Return (reply to sender, notification for admin or None)."""
    command, args = parse_command(text)
    is_admin = bool(admin_id()) and str(chat_id) == admin_id()
    if command in ("/start", "/help"):
        return "Demo order bot (not a real shop).\n\n" + USAGE, None
    if command == "/order":
        try:
            product, quantity, phone = parse_order(args)
        except ValueError as exc:
            return str(exc), None
        recent = query("SELECT COUNT(*) FROM orders WHERE chat_id = ? "
                       "AND created_at > datetime('now', '-1 hour')", (chat_id,))[0][0]
        if recent >= MAX_ORDERS_PER_HOUR:
            return "Order limit reached. Please try again later.", None
        order_id, is_new = save_order(chat_id, product, quantity, phone, update_id)
        reply = f"Order #{order_id} saved: {product} x {quantity}"
        notice = (f"New order #{order_id}\n{product} x {quantity}\n"
                  f"Phone: {phone}\nChat: {chat_id}") if is_new else None
        return reply, notice
    if command == "/myorders":
        rows = query("SELECT id, product, quantity, created_at FROM orders "
                     "WHERE chat_id = ? ORDER BY id DESC LIMIT 5", (chat_id,))
        if not rows:
            return "You have no orders yet.", None
        return "\n".join(f"#{r[0]} {r[1]} x {r[2]} ({r[3]} UTC)" for r in rows), None
    if command == "/report":
        return (report() if is_admin else "This command is for the admin only."), None
    return "Unknown command. Send /help.", None


def api(method: str, payload: dict | None = None, *, body: bytes | None = None,
        content_type: str = "application/json") -> dict:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=body if body is not None else json.dumps(payload or {}).encode(),
        headers={"Content-Type": content_type})
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.loads(response.read().decode())


def send(chat_id: int | str, text: str) -> None:
    api("sendMessage", {"chat_id": chat_id, "text": text[:4000]})


def send_document(chat_id: int, filename: str, data: bytes) -> None:
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n"
            f"{chat_id}\r\n--{boundary}\r\nContent-Disposition: form-data; "
            f"name=\"document\"; filename=\"{filename}\"\r\n"
            "Content-Type: text/csv\r\n\r\n").encode() + data
    body += f"\r\n--{boundary}--\r\n".encode()
    api("sendDocument", body=body,
        content_type=f"multipart/form-data; boundary={boundary}")


def process(update: dict) -> None:
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    chat_id, text = chat.get("id"), message.get("text", "")
    # Private chats only: orders contain phone numbers.
    if not chat_id or not text or chat.get("type", "private") != "private":
        return
    if parse_command(text)[0] == "/export" and str(chat_id) == admin_id():
        send_document(chat_id, "orders.csv", export_csv())
        return
    reply, notice = handle(chat_id, text, update.get("update_id"))
    # Notify the admin first, so a customer who blocked the bot can't stop it.
    if notice and admin_id():
        try:
            send(admin_id(), notice)
        except (OSError, ValueError) as exc:
            print(f"Admin notification failed: {exc}", file=sys.stderr)
    send(chat_id, reply)


def poll_once(offset: int) -> int:
    updates = api("getUpdates", {"offset": offset, "timeout": 30}).get("result", [])
    for update in updates:
        offset = update["update_id"] + 1
        try:
            process(update)
        except Exception as exc:  # one bad update must not stop the bot
            print(f"Update {update['update_id']} failed: {exc!r}", file=sys.stderr)
    return offset


def main() -> None:
    if not os.environ.get("TELEGRAM_BOT_TOKEN", "").strip():
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in the environment first.")
    offset = 0
    print("Demo order bot running. Ctrl+C to stop.")
    while True:
        try:
            offset = poll_once(offset)
        except KeyboardInterrupt:
            return
        except (OSError, ValueError) as exc:  # network errors, bad JSON
            print(f"Polling error: {exc}", file=sys.stderr)
            time.sleep(3)


if __name__ == "__main__":
    main()
