import unittest

import gold_bot


class LiveLevelAlertTests(unittest.TestCase):
    def test_eth_pdh_sweep_uses_three_point_retrace(self):
        candle = {"open": 99.0, "high": 101.0, "low": 96.0, "close": 97.0}
        alerts = gold_bot.get_live_level_alerts("PDH", 100.0, candle, 3.0, 8.0)
        self.assertEqual(alerts, ["liquidity-sweep"])

    def test_gold_pdl_sweep_uses_one_and_a_half_point_rebound(self):
        candle = {"open": 101.0, "high": 104.0, "low": 99.0, "close": 101.5}
        alerts = gold_bot.get_live_level_alerts("PDL", 100.0, candle, 1.5, 4.0)
        self.assertEqual(alerts, ["liquidity-sweep"])

    def test_eth_pdh_breakout_uses_eight_point_extension(self):
        candle = {"open": 99.0, "high": 108.0, "low": 98.0, "close": 107.0}
        alerts = gold_bot.get_live_level_alerts("PDH", 100.0, candle, 3.0, 8.0)
        self.assertEqual(alerts, ["momentum-breakout"])

    def test_gold_pdl_breakdown_uses_four_point_extension(self):
        candle = {"open": 101.0, "high": 102.0, "low": 96.0, "close": 98.0}
        alerts = gold_bot.get_live_level_alerts("PDL", 100.0, candle, 1.5, 4.0)
        self.assertEqual(alerts, ["momentum-breakdown"])

    def test_live_candle_must_cross_from_the_other_side(self):
        candle = {"open": 101.0, "high": 109.0, "low": 100.0, "close": 108.0}
        alerts = gold_bot.get_live_level_alerts("PDH", 100.0, candle, 3.0, 8.0)
        self.assertEqual(alerts, [])

    def test_alert_cooldown_is_scoped_to_symbol_level_and_signal(self):
        gold_bot.last_alert_times.clear()
        self.assertTrue(gold_bot.claim_alert_slot("ETHUSD", "PDH", "live-momentum", now=1000))
        self.assertFalse(gold_bot.claim_alert_slot("ETHUSD", "PDH", "live-momentum", now=1001))
        self.assertTrue(gold_bot.claim_alert_slot("ETHUSD", "PDL", "live-momentum", now=1001))
        self.assertTrue(
            gold_bot.claim_alert_slot(
                "ETHUSD", "PDH", "live-momentum",
                now=1000 + gold_bot.ALERT_COOLDOWN_SECONDS,
            )
        )


if __name__ == "__main__":
    unittest.main()
