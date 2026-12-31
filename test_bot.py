import time
import unittest

import bot


def cand(**kw):
    base = {"ask": 0.68, "bid": 0.675, "fair": 0.71, "depth_ask": 1000,
            "ends_at": time.time() + 6 * 3600, "quote_age": 1, "qty": 70}
    base.update(kw)
    return base


class TestRules(unittest.TestCase):
    def test_good_candidate(self):
        # ends_at harus juga <= SETTLE_LATEST; pakai waktu sebelum cutoff
        now = bot.ENTRY_CUTOFF - 12 * 3600
        c = cand(ends_at=now + 6 * 3600)
        self.assertTrue(bot.candidate_ok(c, now))

    def test_band(self):
        now = bot.ENTRY_CUTOFF - 12 * 3600
        self.assertFalse(bot.candidate_ok(
            cand(ask=0.80, bid=0.795, fair=0.85, ends_at=now + 6 * 3600), now))
        self.assertFalse(bot.candidate_ok(
            cand(ask=0.60, bid=0.595, fair=0.65, ends_at=now + 6 * 3600), now))

    def test_spread(self):
        now = bot.ENTRY_CUTOFF - 12 * 3600
        self.assertFalse(bot.candidate_ok(
            cand(bid=0.66, ends_at=now + 6 * 3600), now))

    def test_edge(self):
        self.assertTrue(bot.edge_ok(0.68, 0.71))
        self.assertFalse(bot.edge_ok(0.68, 0.695))

    def test_fair_complement(self):
        self.assertAlmostEqual(bot.fair_value(0.68, 0.30), 0.69)

    def test_depth_and_freshness(self):
        now = bot.ENTRY_CUTOFF - 12 * 3600
        self.assertFalse(bot.candidate_ok(
            cand(depth_ask=100, ends_at=now + 6 * 3600), now))
        self.assertFalse(bot.candidate_ok(
            cand(quote_age=9, ends_at=now + 6 * 3600), now))

    def test_resolution_window(self):
        now = bot.ENTRY_CUTOFF - 30 * 3600
        self.assertFalse(bot.candidate_ok(
            cand(ends_at=now + 30 * 60), now))
        self.assertFalse(bot.candidate_ok(
            cand(ends_at=now + 20 * 3600), now))

    def test_cutoff(self):
        now = bot.ENTRY_CUTOFF + 60
        self.assertFalse(bot.candidate_ok(
            cand(ends_at=now + 6 * 3600), now))

    def test_qty_risk(self):
        qty, risk = bot.qty_for(100000, 0.68)
        self.assertLessEqual(risk, 50)
        qty2, risk2 = bot.qty_for(100000, 0.68, recovery=True)
        self.assertLessEqual(risk2, 25)
        self.assertLess(qty2, qty)

    def test_symbol(self):
        s = bot.contract_symbol("will-it-rain-tomorrow", "YES", "123")
        self.assertTrue(s.endswith("_YES.POLYMARKET"))
        self.assertLessEqual(len(s), 64)


if __name__ == "__main__":
    unittest.main()
