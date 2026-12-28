import json
import os
import tempfile
import unittest
from io import BytesIO
from unittest.mock import Mock, patch

import gold_bot


def candle(time, open_, high, low, close):
    return {
        "time": time,
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
    }


class DailyLevelTests(unittest.TestCase):
    def test_extracts_only_the_latest_two_completed_daily_highs_and_lows(self):
        daily = [
            candle(1, 80, 90, 70, 85),
            candle(2, 85, 100, 75, 95),
            candle(3, 95, 110, 80, 105),
        ]

        self.assertEqual(
            gold_bot.extract_daily_levels(daily),
            [
                {"name": "2D High", "price": 100.0},
                {"name": "2D Low", "price": 75.0},
                {"name": "1D High", "price": 110.0},
                {"name": "1D Low", "price": 80.0},
            ],
        )

    def test_returns_no_levels_without_two_completed_days(self):
        self.assertEqual(gold_bot.extract_daily_levels([]), [])
        self.assertEqual(gold_bot.extract_daily_levels([candle(1, 1, 2, 0, 1)]), [])

    def test_chart_image_is_a_png(self):
        image = gold_bot.generate_chart_image(
            [candle(1, 108, 110, 107, 108.5)],
            "GOLD alert",
            110,
            "1D High",
            108.5,
        )

        self.assertTrue(image.getvalue().startswith(b"\x89PNG\r\n\x1a\n"))


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.cooldown_file = tempfile.NamedTemporaryFile(delete=False)
        self.cooldown_file.close()
        gold_bot.COOLDOWN_FILE = self.cooldown_file.name
        gold_bot.cooldown_map.clear()

    def tearDown(self):
        os.unlink(self.cooldown_file.name)

    def test_chat_ids_use_secret_names_and_fallbacks(self):
        with patch.dict(
            os.environ,
            {"PERSONAL_CHAT_ID": "", "GROUP_CHAT_ID": ""},
        ):
            self.assertEqual(
                gold_bot.get_configured_chat_ids(),
                ("8417082908", "-5600531740"),
            )

        with patch.dict(
            os.environ,
            {"PERSONAL_CHAT_ID": "personal-secret", "GROUP_CHAT_ID": "group-secret"},
        ):
            self.assertEqual(
                gold_bot.get_configured_chat_ids(),
                ("personal-secret", "group-secret"),
            )

    def test_chart_is_sent_to_both_configured_chats(self):
        response = Mock(ok=True)
        with (
            patch.object(gold_bot, "TELEGRAM_TOKEN", "test-token"),
            patch.object(gold_bot, "ALL_CHATS", ["personal", "group"]),
            patch.object(gold_bot.requests, "post", return_value=response) as post,
        ):
            self.assertTrue(gold_bot.send_chart_all(BytesIO(b"image"), "alert"))

        self.assertEqual(
            [call.kwargs["data"]["chat_id"] for call in post.call_args_list],
            ["personal", "group"],
        )

    def test_live_price_uses_exchange_ticker(self):
        response = Mock()
        response.json.return_value = {"result": {"close": "108.5"}}
        with patch.object(gold_bot.requests, "get", return_value=response) as get:
            self.assertEqual(gold_bot.get_live_price("XAUTUSD"), 108.5)

        self.assertIn("/tickers/XAUTUSD", get.call_args.args[0])

    def test_alerts_at_1_5_points_and_suppresses_level_for_cooldown(self):
        daily = [
            candle(1, 80, 90, 70, 85),
            candle(2, 85, 100, 75, 95),
            candle(3, 95, 110, 80, 105),
            candle(4, 105, 120, 100, 115),
        ]
        minute = [candle(10, 108, 109, 107, 108.5)]
        with (
            patch.object(gold_bot, "get_candles", side_effect=[daily, minute] * 3),
            patch.object(gold_bot, "get_live_price", return_value=108.5),
            patch.object(gold_bot, "generate_chart_image", return_value=object()),
            patch.object(gold_bot, "send_chart_all", return_value=True) as send_chart,
            patch.object(gold_bot.time, "time", return_value=1000),
        ):
            gold_bot.check_pair({"symbol": "XAUTUSD", "name": "GOLD"})
            self.assertEqual(send_chart.call_count, 1)
            self.assertIn("Current price: 108.5", send_chart.call_args.args[1])
            self.assertIn("1D High", send_chart.call_args.args[1])

            gold_bot.cooldown_map.clear()
            gold_bot.load_cooldowns()
            gold_bot.check_pair({"symbol": "XAUTUSD", "name": "GOLD"})
            self.assertEqual(send_chart.call_count, 1)
            with open(gold_bot.COOLDOWN_FILE, encoding="utf-8") as saved:
                self.assertEqual(len(json.load(saved)), 1)

            with patch.object(gold_bot.time, "time", return_value=1900):
                gold_bot.check_pair({"symbol": "XAUTUSD", "name": "GOLD"})
            self.assertEqual(send_chart.call_count, 2)

    def test_update_command_replies_in_the_originating_configured_chat(self):
        daily = [
            candle(1, 80, 90, 70, 85),
            candle(2, 85, 100, 75, 95),
            candle(3, 95, 110, 80, 105),
            candle(4, 105, 120, 100, 115),
        ]
        with (
            patch.object(gold_bot, "ALL_CHATS", ["personal", "-100group"]),
            patch.object(gold_bot, "get_candles", return_value=daily),
            patch.object(
                gold_bot,
                "get_live_price",
                side_effect={"XAUTUSD": 108.5, "ETHUSD": 82.0}.get,
            ),
            patch.object(gold_bot, "TELEGRAM_TOKEN", "test-token"),
            patch.object(gold_bot.requests, "post", return_value=Mock(ok=True)) as post,
        ):
            gold_bot.handle_telegram_message(
                {"text": "/update@GoldBot", "chat": {"id": "-100group"}}
            )

        self.assertEqual(post.call_args.kwargs["data"]["chat_id"], "-100group")
        text = post.call_args.kwargs["data"]["text"]
        self.assertIn("GOLD (XAUTUSD)\nLive price: 108.5", text)
        self.assertIn("1D High: 110 | 1D Low: 80", text)
        self.assertIn("2D High: 100 | 2D Low: 75", text)
        self.assertIn("Nearest: 1D High 110 (1.5 points away)", text)
        self.assertIn("ETHEREUM (ETHUSD)\nLive price: 82", text)
        self.assertIn("Yaad rakho:", text)
        self.assertIn("Stay patient,", text)

    def test_update_commands_reply_immediately_in_both_chats(self):
        commands = ("#update", "/update")
        chats = ("personal", "-5600531740")
        with (
            patch.object(gold_bot, "ALL_CHATS", list(chats)),
            patch.object(gold_bot, "build_update_reply", return_value="market update"),
            patch.object(gold_bot, "send_telegram_message") as send_message,
        ):
            for chat_id in chats:
                for command in commands:
                    gold_bot.handle_telegram_message(
                        {"text": command, "chat": {"id": chat_id}}
                    )

        self.assertEqual(
            send_message.call_args_list,
            [
                unittest.mock.call(chat_id, "market update")
                for chat_id in chats
                for _ in commands
            ],
        )

    def test_update_aliases_and_ignores_non_commands(self):
        self.assertTrue(gold_bot.is_update_command({"text": "#update"}))
        self.assertTrue(gold_bot.is_update_command({"text": "/update"}))
        self.assertTrue(gold_bot.is_update_command({"text": "/update@GoldBot"}))
        self.assertFalse(gold_bot.is_update_command({"text": "please update"}))
        self.assertFalse(gold_bot.is_update_command({"text": "/updater"}))

    def test_price_outside_threshold_does_not_alert(self):
        daily = [
            candle(1, 80, 90, 70, 85),
            candle(2, 85, 100, 75, 95),
            candle(3, 95, 110, 80, 105),
            candle(4, 105, 120, 100, 115),
        ]
        minute = [candle(10, 108, 109, 107, 108.49)]
        with (
            patch.object(gold_bot, "get_candles", side_effect=[daily, minute]),
            patch.object(gold_bot, "get_live_price", return_value=108.49),
            patch.object(gold_bot, "generate_chart_image") as make_chart,
            patch.object(gold_bot, "send_chart_all") as send_chart,
        ):
            gold_bot.check_pair({"symbol": "XAUTUSD", "name": "GOLD"})

        make_chart.assert_not_called()
        send_chart.assert_not_called()

    def test_workflow_run_is_bounded_and_polls_each_minute(self):
        clock = [0]
        run_calls = []

        def sleep(seconds):
            clock[0] += seconds

        with (
            patch.object(gold_bot, "RUN_DURATION_SECONDS", 125),
            patch.object(gold_bot, "load_cooldowns"),
            patch.object(gold_bot, "check_pair", side_effect=lambda pair: run_calls.append(pair)),
            patch.object(gold_bot, "start_telegram_polling", return_value=Mock()),
            patch.object(gold_bot.time, "monotonic", side_effect=lambda: clock[0]),
            patch.object(gold_bot.time, "sleep", side_effect=sleep) as sleep_mock,
        ):
            gold_bot.run_bot()

        self.assertEqual(len(run_calls), 3 * len(gold_bot.PAIRS))
        self.assertEqual([call.args[0] for call in sleep_mock.call_args_list], [60, 60, 5])


if __name__ == "__main__":
    unittest.main()
