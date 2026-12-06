import unittest
from dataclasses import replace
from datetime import date, timedelta

from research import Session, performance, rebalance, simulate, synthetic_market


class ResearchTest(unittest.TestCase):
    def test_signal_uses_previous_close_and_execution_uses_next_open(self):
        start = date(2022, 3, 7)
        sessions = [
            Session(start, (100.0, 100.0), (100.0, 100.0)),
            Session(start + timedelta(days=1), (100.0, 100.0), (110.0, 120.0)),
            Session(start + timedelta(days=2), (100.0, 240.0), (400.0, 264.0)),
            Session(start + timedelta(days=3), (500.0, 330.0), (600.0, 396.0)),
        ]
        settings = dict(lookback=1, holding_count=1, frequency=2, cost_bps=0)
        trade, hold = simulate(("A", "B"), sessions, **settings)
        self.assertEqual(trade.signal_day, sessions[1].day)
        self.assertEqual(trade.day, sessions[2].day)
        self.assertEqual(trade.selected, ("B",))
        self.assertAlmostEqual(trade.net_nav, 264 / 240)
        self.assertEqual(hold.selected, trade.selected)
        self.assertIsNone(hold.signal_day)
        self.assertEqual(hold.net_turnover, 0)
        self.assertAlmostEqual(hold.net_nav, 396 / 240)

        # If the execution day's close were visible, this change would reverse the ranking.
        altered = [*sessions[:2], replace(sessions[2], closes=(100.0, 900.0)), sessions[3]]
        changed_trade = simulate(("A", "B"), altered, **settings)[0]
        self.assertEqual(changed_trade.selected, trade.selected)
        self.assertAlmostEqual(changed_trade.net_nav, 900 / 240)

    def test_cost_includes_both_buys_and_sells_and_is_self_financing(self):
        values, notional, fee = rebalance((0.5, 0.5), 1.0, (1.0, 0.0), 0.01)
        self.assertAlmostEqual(values[0], 1 / 1.01)
        self.assertEqual(values[1], 0)
        self.assertAlmostEqual(notional, abs(values[0] - 0.5) + 0.5)
        self.assertAlmostEqual(fee, notional * 0.01)
        self.assertAlmostEqual(sum(values) + fee, 1.0)

    def test_zero_cost_matches_gross_and_positive_cost_lowers_net_nav(self):
        symbols, sessions = synthetic_market(seed=42, session_count=45)
        no_fees = simulate(symbols, sessions, cost_bps=0)
        self.assertTrue(all(row.gross_nav == row.net_nav for row in no_fees))
        with_fees = simulate(symbols, sessions, cost_bps=10)
        self.assertTrue(all(row.net_nav < row.gross_nav for row in with_fees))
        self.assertAlmostEqual(with_fees[0].net_turnover, 1 / 1.001)

    def test_drawdown_includes_initial_cash_equity(self):
        stats = performance([0.9, 1.0, 1.1, 1.05])
        self.assertAlmostEqual(stats.maximum_drawdown, -0.1)
        self.assertAlmostEqual(stats.cumulative_return, 0.05)


if __name__ == "__main__":
    unittest.main()
