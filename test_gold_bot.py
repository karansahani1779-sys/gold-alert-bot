import unittest
from unittest.mock import patch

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


class TouchRetestAlertTests(unittest.TestCase):
    def setUp(self):
        gold_bot.seen_touch_candles.clear()
        gold_bot.touch_counts.clear()
        gold_bot.last_closed_candle_times.clear()

    def test_first_touch_and_second_touch_send_chart_for_both_timeframes(self):
        current = {"1d": [], "5m": [], "15m": []}

        def fake_get_candles(symbol, resolution, count=45):
            return current[resolution]

        def add_daily():
            current["1d"] = [
                candle(10, 95, 100, 90, 95),
                candle(11, 100, 110, 90, 101),
            ]

        def add_touch_candles(candle_time):
            current["5m"] = [
                candle(candle_time - 1, 103, 104, 102, 103),
                candle(candle_time, 101, 102, 98, 99),
                candle(candle_time + 1, 100, 103, 99, 101),
            ]
            current["15m"] = [
                candle(candle_time - 1, 103, 104, 102, 103),
                candle(candle_time, 101, 102, 98, 99),
                candle(candle_time + 1, 100, 103, 99, 101),
            ]

        def add_two_retests():
            for timeframe in ("5m", "15m"):
                current[timeframe] = [
                    candle(29, 103, 104, 102, 103),
                    candle(30, 101, 102, 98, 99),
                    candle(34, 103, 104, 102, 103),
                    candle(35, 101, 102, 98, 99),
                    candle(36, 100, 103, 99, 101),
                ]

        add_daily()
        add_touch_candles(20)
        with (
            patch.object(gold_bot, "PAIRS", [{"symbol": "TEST", "name": "TEST", "target": 10, "sl": 5}]),
            patch.object(gold_bot, "get_candles", side_effect=fake_get_candles),
            patch.object(gold_bot, "generate_chart_image", return_value=object()),
            patch.object(gold_bot, "send_chart_all") as send_chart,
            patch.object(gold_bot, "handle_user_questions"),
        ):
            gold_bot.run_bot()
            self.assertEqual(send_chart.call_count, 2)
            self.assertTrue(all("FIRST TOUCH" in call.args[1] for call in send_chart.call_args_list))

            add_two_retests()
            gold_bot.run_bot()
            self.assertEqual(send_chart.call_count, 6)
            captions = [call.args[1] for call in send_chart.call_args_list[2:]]
            self.assertEqual(sum("RETEST #2" in caption for caption in captions), 2)
            self.assertEqual(sum("RETEST #3" in caption for caption in captions), 2)


if __name__ == "__main__":
    unittest.main()
