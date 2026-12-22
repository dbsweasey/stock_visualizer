import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from indicators.session import SessionIndicators
from models.candle import Candle


def et(day, clock):
    """'2026-12-22', '09:30:00' in New York -> timestamp"""
    return (
        datetime.fromisoformat(f"{day}T{clock}")
        .replace(tzinfo=ZoneInfo("America/New_York"))
        .timestamp()
    )


DAY = "2026-12-22"


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.session = SessionIndicators()

    def test_vwap_and_bands(self):
        self.session.add_trade(et(DAY, "10:00:00"), 10, 100)
        self.session.add_trade(et(DAY, "10:00:01"), 20, 300)
        values = self.session.values(et(DAY, "10:00:02"))
        # Mean 17.5, variance (100 * 7.5^2 + 300 * 2.5^2) / 400 = 18.75
        self.assertEqual(values["vwap"], 17.5)
        self.assertAlmostEqual(values["vwap_upper1"], 17.5 + 18.75**0.5, 4)
        self.assertAlmostEqual(values["vwap_lower2"], 17.5 - 2 * 18.75**0.5, 4)

    def test_ignores_extended_hours(self):
        for clock in ("09:29:59", "16:00:00", "18:00:00"):
            self.session.add_trade(et(DAY, clock), 999, 100)
        self.assertIsNone(self.session.values(et(DAY, "10:00:00"))["vwap"])

        self.session.add_trade(et(DAY, "09:30:00"), 10, 1)
        self.session.add_trade(et(DAY, "15:59:59"), 10, 1)
        self.session.add_trade(et(DAY, "16:00:00"), 999, 1)
        self.assertEqual(self.session.values(et(DAY, "15:59:59"))["vwap"], 10)
        self.assertIsNone(self.session.values(et(DAY, "16:00:00"))["vwap"])

    def test_opening_range(self):
        for clock, price in (
            ("09:29:00", 1),
            ("09:30:00", 50),
            ("09:44:59", 60),
            ("09:45:00", 99),
        ):
            self.session.add_trade(et(DAY, clock), price, 1)
        values = self.session.values(et(DAY, "12:00:00"))
        self.assertEqual((values["or_high"], values["or_low"]), (60, 50))

    def test_no_opening_range_when_started_late(self):
        self.session.add_trade(et(DAY, "11:00:00"), 50, 1)
        self.assertIsNone(self.session.values(et(DAY, "11:00:00"))["or_high"])

    def test_bars_use_their_own_vwap_and_extremes(self):
        bar = Candle(et(DAY, "09:30:00"), 10)
        bar.merge(15, 9, 11, 200)
        self.session.add_bar(bar, 12)
        values = self.session.values(bar.time)
        self.assertEqual(
            (values["vwap"], values["or_high"], values["or_low"]), (12, 15, 9)
        )

    def test_opening_price(self):
        def day_open(day, clock):
            return self.session.values(et(day, clock))["day_open"]

        for clock, price in (("09:00:00", 1), ("09:30:02", 50), ("09:31:00", 60)):
            self.session.add_trade(et(DAY, clock), price, 1)
        self.assertIsNone(day_open(DAY, "09:29:00"))
        self.assertEqual(day_open(DAY, "12:00:00"), 50)
        self.assertEqual(day_open(DAY, "17:00:00"), 50)
        self.assertIsNone(day_open("2026-12-23", "08:00:00"))

        bar = Candle(et("2026-12-23", "09:30:00"), 70)
        bar.merge(75, 69, 71, 200)
        self.session.add_bar(bar, 72)
        self.assertEqual(day_open("2026-12-23", "10:00:00"), 70)

    def test_no_opening_price_when_started_late(self):
        self.session.add_trade(et(DAY, "11:00:00"), 50, 1)
        self.assertIsNone(self.session.values(et(DAY, "11:00:00"))["day_open"])

    def test_daily_reset(self):
        self.session.add_trade(et("2026-12-21", "10:00:00"), 10, 100)
        # Before the first trade of the new day there is nothing to show
        self.assertIsNone(self.session.values(et(DAY, "09:31:00"))["vwap"])
        self.session.add_trade(et(DAY, "10:00:00"), 20, 1)
        self.assertEqual(self.session.values(et(DAY, "10:00:00"))["vwap"], 20)
        # A straggler from yesterday must not count
        self.session.add_trade(et("2026-12-21", "15:00:00"), 10, 100)
        self.assertEqual(self.session.values(et(DAY, "10:00:00"))["vwap"], 20)

    def test_daylight_saving(self):
        # US clocks went forward on 2026-03-08: 9:30 ET is 14:30 UTC before, 13:30 after
        for utc in ("2026-03-06T14:30:00+00:00", "2026-03-09T13:30:00+00:00"):
            open_time = datetime.fromisoformat(utc).timestamp()
            session = SessionIndicators()
            session.add_trade(open_time - 1, 10, 1)
            self.assertIsNone(session.values(open_time)["vwap"])
            session.add_trade(open_time, 10, 1)
            self.assertEqual(session.values(open_time)["vwap"], 10)


if __name__ == "__main__":
    unittest.main()
