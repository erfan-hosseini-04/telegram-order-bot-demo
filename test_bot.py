import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import bot

ORDER = "/order Book | 2 | +14155550123"


def update(uid, text, chat_id=1, kind="private"):
    return {"update_id": uid,
            "message": {"chat": {"id": chat_id, "type": kind}, "text": text}}


class OrderBotTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {
            "DB_PATH": str(Path(tmp.name) / "o.db"), "ADMIN_CHAT_ID": "99"})
        env.start()
        self.addCleanup(env.stop)

    def test_valid_order_notifies_admin(self):
        reply, notice = bot.handle(1, ORDER, 1)
        self.assertIn("Order #1", reply)
        self.assertIn("+14155550123", notice)

    def test_invalid_orders_are_rejected(self):
        for args in ("", "Book | 0 | 12345678", "Book | -1 | 12345678",
                     "Book | 99999999999999999999 | 12345678",
                     "A" * 101 + " | 1 | 12345678", "Book | 1 | abc",
                     " | 1 | 12345678"):
            with self.subTest(args=args[:30]), self.assertRaises(ValueError):
                bot.parse_order(args)

    def test_command_parsing(self):
        self.assertEqual(bot.parse_command("/order@MyBot x")[0:2], ("/order", "x"))
        self.assertIn("Unknown", bot.handle(1, "/orderBook | 1 | 12345678")[0])

    def test_redelivered_update_is_saved_once(self):
        bot.handle(1, ORDER, 5)
        _, notice = bot.handle(1, ORDER, 5)
        self.assertIsNone(notice)
        self.assertIn("Total orders: 1", bot.report())

    def test_users_see_only_their_orders(self):
        bot.handle(1, ORDER, 1)
        self.assertIn("no orders", bot.handle(2, "/myorders")[0])

    def test_report_is_admin_only(self):
        self.assertIn("admin only", bot.handle(1, "/report")[0])
        self.assertIn("Total orders", bot.handle(99, "/report")[0])

    def test_rate_limit(self):
        for uid in range(bot.MAX_ORDERS_PER_HOUR):
            bot.handle(1, ORDER, uid)
        self.assertIn("limit", bot.handle(1, ORDER, 100)[0])

    def test_csv_blocks_formulas(self):
        bot.handle(1, '/order =HYPERLINK("x") | 1 | 12345678', 1)
        self.assertIn("'=HYPERLINK", bot.export_csv().decode("utf-8-sig"))

    def test_export_is_admin_only(self):
        with mock.patch.object(bot, "send_document") as doc, \
                mock.patch.object(bot, "send"):
            bot.process(update(1, "/export", chat_id=1))
            doc.assert_not_called()
            bot.process(update(2, "/export", chat_id=99))
            doc.assert_called_once()

    def test_groups_are_ignored(self):
        with mock.patch.object(bot, "send") as send:
            bot.process(update(1, ORDER, kind="group"))
            send.assert_not_called()

    def test_failed_send_does_not_stop_polling(self):
        batch = {"result": [update(1, ORDER), update(2, "/help", chat_id=2)]}
        with mock.patch.object(bot, "api", return_value=batch), \
                mock.patch.object(bot, "send", side_effect=OSError("403")) as send:
            self.assertEqual(bot.poll_once(0), 3)
            self.assertEqual(send.call_count, 3)  # admin, user 1, user 2


if __name__ == "__main__":
    unittest.main()
