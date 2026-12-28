import unittest
from datetime import datetime, timezone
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


class LevelTouchSignalTests(unittest.TestCase):
    def test_support_approach_bounces_on_green_close_or_rejection_wick(self):
        previous = candle(1, 103, 104, 102, 103)
        green = candle(2, 101, 103, 99, 102)
        wick = candle(2, 102, 103, 98, 101)
        self.assertEqual(gold_bot.get_level_touch_signal(100, previous, green), "BOUNCE BUY")
        self.assertEqual(gold_bot.get_level_touch_signal(100, previous, wick), "BOUNCE BUY")

    def test_support_approach_breaks_down_when_candle_closes_below(self):
        previous = candle(1, 103, 104, 102, 103)
        touching = candle(2, 101, 102, 98, 99)
        self.assertEqual(
            gold_bot.get_level_touch_signal(100, previous, touching),
            "BREAKDOWN SELL",
        )

    def test_resistance_approach_rejects_on_red_close_or_rejection_wick(self):
        previous = candle(1, 97, 98, 96, 97)
        red = candle(2, 99, 101, 97, 98)
        wick = candle(2, 98, 102, 97, 99)
        self.assertEqual(gold_bot.get_level_touch_signal(100, previous, red), "REJECTION SELL")
        self.assertEqual(gold_bot.get_level_touch_signal(100, previous, wick), "REJECTION SELL")

    def test_resistance_approach_breaks_out_when_candle_closes_above(self):
        previous = candle(1, 97, 98, 96, 97)
        touching = candle(2, 99, 102, 98, 101)
        self.assertEqual(
            gold_bot.get_level_touch_signal(100, previous, touching),
            "BREAKOUT BUY",
        )

    def test_only_a_candle_that_reaches_the_level_is_a_touch(self):
        previous = candle(1, 103, 104, 102, 103)
        untouched = candle(2, 102, 104, 101, 103)
        self.assertIsNone(gold_bot.get_level_touch_signal(100, previous, untouched))


class DailyLevelAndPatternTests(unittest.TestCase):
    def test_daily_levels_use_only_the_latest_ten_candles(self):
        daily = [
            candle(index, 95, 999 if index == 0 else 100 + index, 80 + index, 95)
            for index in range(11)
        ]

        levels = gold_bot.extract_daily_levels(daily, current_price=107)
        prices = [level["price"] for level in levels]

        self.assertIn(110, prices)
        self.assertIn(89, prices)
        self.assertNotIn(999, prices)

    def test_role_reversal_alerts_breakout_then_support_retest(self):
        state = {"role": "RESISTANCE", "awaiting_retest": False}
        previous = candle(1, 98, 99, 97, 99)
        breakout = candle(2, 99, 103, 98, 102)
        retest = candle(3, 102, 103, 99, 101)

        signal, state = gold_bot.get_role_level_signal(100, previous, breakout, state)
        self.assertEqual(signal, "BREAKOUT BUY")
        self.assertEqual(state, {"role": "SUPPORT", "awaiting_retest": True})

        signal, state = gold_bot.get_role_level_signal(100, breakout, retest, state)
        self.assertEqual(signal, "S/R FLIP SUPPORT BUY")
        self.assertEqual(state, {"role": "SUPPORT", "awaiting_retest": False})

    def test_support_break_then_resistance_retest(self):
        state = {"role": "SUPPORT", "awaiting_retest": False}
        breakdown = candle(2, 101, 102, 97, 99)
        retest = candle(3, 99, 103, 98, 99)

        signal, state = gold_bot.get_role_level_signal(
            100, candle(1, 102, 103, 101, 102), breakdown, state
        )
        self.assertEqual(signal, "BREAKDOWN SELL")
        self.assertEqual(state, {"role": "RESISTANCE", "awaiting_retest": True})

        signal, state = gold_bot.get_role_level_signal(100, breakdown, retest, state)
        self.assertEqual(signal, "S/R FLIP RESISTANCE SELL")

    def test_recognizes_reversal_and_marubozu_patterns(self):
        previous_bearish = candle(1, 11, 12, 9, 10)
        previous_bullish = candle(1, 9, 12, 8, 11)
        hammer = candle(2, 10, 10.2, 7, 10.1)
        shooting_star = candle(2, 10, 13, 9.8, 9.9)
        bullish_engulfing = candle(2, 9.5, 11.2, 9.3, 11)
        bearish_engulfing = candle(2, 11.2, 11.3, 8.8, 8.9)
        bullish_marubozu = candle(2, 10, 12, 10, 11.9)
        bearish_marubozu = candle(2, 12, 12, 10, 10.1)

        self.assertIn("Hammer / Bullish Pin Bar", [
            name for name, _ in gold_bot.get_candlestick_patterns(previous_bearish, hammer)
        ])
        self.assertIn("Shooting Star / Bearish Pin Bar", [
            name for name, _ in gold_bot.get_candlestick_patterns(previous_bullish, shooting_star)
        ])
        self.assertIn("Bullish Engulfing", [
            name for name, _ in gold_bot.get_candlestick_patterns(previous_bearish, bullish_engulfing)
        ])
        self.assertIn("Bearish Engulfing", [
            name for name, _ in gold_bot.get_candlestick_patterns(previous_bullish, bearish_engulfing)
        ])
        self.assertIn("Strong Bullish Marubozu", [
            name for name, _ in gold_bot.get_candlestick_patterns(previous_bearish, bullish_marubozu)
        ])
        self.assertIn("Strong Bearish Marubozu", [
            name for name, _ in gold_bot.get_candlestick_patterns(previous_bullish, bearish_marubozu)
        ])

    def test_strong_breakout_close_requires_directional_body_and_close_near_extreme(self):
        strong_bull = candle(2, 100, 105, 99, 104.5)
        weak_bull = candle(3, 100, 105, 99, 102)
        strong_bear = candle(4, 104, 105, 99, 99.5)

        self.assertTrue(gold_bot.is_strong_breakout_close(strong_bull, "BUY"))
        self.assertFalse(gold_bot.is_strong_breakout_close(weak_bull, "BUY"))
        self.assertTrue(gold_bot.is_strong_breakout_close(strong_bear, "SELL"))

    def test_session_tags_and_spike_warning_use_ist(self):
        london_open = datetime(2026, 12, 28, 8, 0, tzinfo=timezone.utc)
        ny_spike = datetime(2026, 12, 28, 13, 30, tzinfo=timezone.utc)
        outside_sessions = datetime(2026, 12, 28, 17, 0, tzinfo=timezone.utc)

        self.assertIn("GOLDEN KILLZONE", gold_bot.session_context(london_open))
        spike_context = gold_bot.session_context(ny_spike)
        self.assertIn("GOLDEN KILLZONE", spike_context)
        self.assertIn("7:00 PM NY Data Spike Window", spike_context)
        self.assertEqual(gold_bot.session_context(outside_sessions), "")

    def test_daily_tracker_counts_two_unique_setups_and_resets_by_ist_date(self):
        gold_bot.daily_setup_date = None
        gold_bot.daily_setup_count = 0
        gold_bot.daily_setup_numbers = {}
        first = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
        next_day_ist = datetime(2026, 12, 28, 19, 0, tzinfo=timezone.utc)

        self.assertEqual(gold_bot.record_confirmed_setup("one", first), "🎯 Daily Setup #1 of 2")
        self.assertEqual(gold_bot.record_confirmed_setup("one", first), "🎯 Daily Setup #1 of 2")
        self.assertEqual(gold_bot.record_confirmed_setup("two", first), "🎯 Daily Setup #2 of 2")
        self.assertIsNone(gold_bot.record_confirmed_setup("three", first))
        self.assertFalse(gold_bot.daily_setup_available(first))
        self.assertTrue(gold_bot.daily_setup_available(next_day_ist))
        self.assertEqual(
            gold_bot.record_confirmed_setup("next-day", next_day_ist),
            "🎯 Daily Setup #1 of 2",
        )

    def test_mentor_quotes_are_unique_rotating_two_line_insights(self):
        self.assertGreaterEqual(len(gold_bot.MENTOR_QUOTES), 25)
        self.assertEqual(len(set(gold_bot.MENTOR_QUOTES)), len(gold_bot.MENTOR_QUOTES))
        for quote in gold_bot.MENTOR_QUOTES:
            self.assertEqual(len(quote), 2)

    def test_update_reply_ends_with_rotating_quote(self):
        update_response = Mock()
        update_response.json.return_value = {
            "result": [{
                "update_id": 1,
                "message": {"text": "/update", "chat": {"id": "-100123"}},
            }]
        }
        with (
            patch.object(gold_bot, "TELEGRAM_TOKEN", "test-token"),
            patch.object(gold_bot.requests, "get", return_value=update_response),
            patch.object(gold_bot.requests, "post") as send_message,
        ):
            gold_bot.handle_user_questions("Current market levels")

        reply = send_message.call_args.kwargs["data"]["text"]
        self.assertTrue(reply.startswith("Current market levels\n\n"))
        self.assertEqual(len(reply.splitlines()[-2:]), 2)


class TouchRetestAlertTests(unittest.TestCase):
    def setUp(self):
        gold_bot.seen_touch_candles.clear()
        gold_bot.touch_counts.clear()
        gold_bot.last_closed_candle_times.clear()
        gold_bot.level_states.clear()
        gold_bot.cooldown_map.clear()
        gold_bot.mentor_quote_index = 0
        gold_bot.daily_setup_date = None
        gold_bot.daily_setup_count = 0
        gold_bot.daily_setup_numbers = {}

    def test_chart_alerts_cover_breakout_and_following_support_retest(self):
        current = {"1d": [], "5m": [], "15m": []}

        def fake_get_candles(symbol, resolution, count=45):
            return current[resolution]

        def add_daily():
            current["1d"] = [
                candle(9, 92, 95, 89, 94),
                candle(10, 95, 100, 90, 98),
                candle(11, 98, 97, 91, 96),
                candle(12, 96, 106, 92, 102),
            ]

        def add_breakout_candles():
            current["5m"] = [
                candle(19, 100, 101, 98, 99),
                candle(20, 98, 103, 97, 102),
                candle(21, 102, 103, 101, 102),
            ]
            current["15m"] = [
                candle(19, 109, 110, 108, 109),
                candle(20, 109, 110, 108, 109),
                candle(21, 109, 110, 108, 109),
            ]

        def add_retest_candles():
            current["5m"] = [
                candle(19, 100, 101, 98, 99),
                candle(20, 98, 103, 97, 102),
                candle(21, 102, 103, 101, 102),
                candle(22, 102, 103, 99, 101),
                candle(23, 101, 102, 100.5, 101.5),
            ]

        add_daily()
        add_breakout_candles()
        with (
            patch.object(gold_bot, "PAIRS", [{"symbol": "TEST", "name": "TEST", "target": 10, "sl": 5}]),
            patch.object(gold_bot, "get_candles", side_effect=fake_get_candles),
            patch.object(gold_bot, "generate_chart_image", return_value=object()),
            patch.object(gold_bot, "send_chart_all") as send_chart,
            patch.object(gold_bot, "handle_user_questions"),
        ):
            gold_bot.run_bot()
            captions = [call.args[1] for call in send_chart.call_args_list]
            breakout_caption = next(caption for caption in captions if "BREAKOUT BUY" in caption)
            setup_caption = next(
                caption for caption in captions
                if (
                    "5-MIN LIMIT ORDER SETUP ALERT" in caption
                    and "Exact Limit Entry Price: 100" in caption
                )
            )
            self.assertIn("Order Action: BUY LIMIT", setup_caption)
            self.assertIn("Exact Limit Entry Price: 100", setup_caption)
            self.assertIn("Exact Target Price: 110 (+10.0 points)", setup_caption)
            self.assertIn("Exact Stop-Loss Price: 95 (5.0 points beyond the level)", setup_caption)
            self.assertIn("BREAKOUT BUY", breakout_caption)
            self.assertRegex(breakout_caption, r"🎯 Daily Setup #[12] of 2")
            self.assertIn("Pattern: Bullish Engulfing", breakout_caption)
            self.assertIn("Pattern: Bullish Breakout Close", breakout_caption)
            self.assertIn("Buyers overwhelmed the previous candle's selling pressure.", breakout_caption)
            self.assertIn("Entry: 102.0 | Target: 112.0 | Stop Loss: 97.0", breakout_caption)
            self.assertTrue(any("BOUNCE BUY" in caption for caption in captions))
            self.assertEqual(len(breakout_caption.splitlines()[-2:]), 2)

            add_retest_candles()
            gold_bot.run_bot()
            captions = [call.args[1] for call in send_chart.call_args_list]
            self.assertGreaterEqual(send_chart.call_count, 3)
            self.assertEqual(sum("S/R FLIP SUPPORT BUY" in caption for caption in captions), 1)
            self.assertTrue(all(len(caption.splitlines()[-2:]) == 2 for caption in captions))


if __name__ == "__main__":
    unittest.main()
