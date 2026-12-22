"""Series indicators, checked against separate pandas implementations"""

import copy
import random
import unittest

import pandas as pd

from indicators.series import SeriesIndicators
from models.candle import Candle


def make_candles(count, seed=1):
    rng = random.Random(seed)
    price, candles = 100.0, []
    for i in range(count):
        candle = Candle(i * 60, price)
        for _ in range(8):
            price += rng.uniform(-0.5, 0.5)
            candle.update(price, rng.randint(1, 500))
        candles.append(candle)
        price += rng.uniform(-0.3, 0.3)
    return candles


def smooth(values, period, alpha):
    """Seed with a simple average, then exponential smoothing"""
    values = values.dropna()
    seed = values.iloc[:period].mean()
    rest = values.iloc[period:]
    joined = pd.concat([pd.Series([seed], index=[values.index[period - 1]]), rest])
    return joined.ewm(alpha=alpha, adjust=False).mean()


class SeriesTest(unittest.TestCase):
    def setUp(self):
        self.candles = make_candles(300)
        indicators = SeriesIndicators()
        self.actual = pd.DataFrame([indicators.commit(c) for c in self.candles])
        self.frame = pd.DataFrame([c.to_dict() for c in self.candles])

    def check(self, key, expected):
        actual = self.actual[key].astype(float).dropna()
        expected = expected.dropna()
        self.assertEqual(list(actual.index), list(expected.index))
        self.assertLess((actual - expected).abs().max(), 1e-4)

    def test_ema(self):
        close = self.frame.close
        self.check("ema_fast", smooth(close, 9, 2 / 10))
        self.check("ema_slow", smooth(close, 20, 2 / 21))

    def test_rsi(self):
        change = self.frame.close.diff().dropna()
        gain = smooth(change.clip(lower=0), 14, 1 / 14)
        loss = smooth(-change.clip(upper=0), 14, 1 / 14)
        self.check("rsi", 100 - 100 / (1 + gain / loss))

    def test_macd(self):
        close = self.frame.close
        macd = (smooth(close, 12, 2 / 13) - smooth(close, 26, 2 / 27)).dropna()
        signal = smooth(macd, 9, 2 / 10)
        self.check("macd", macd)
        self.check("macd_signal", signal)
        self.check("macd_hist", macd - signal)

    def test_atr(self):
        f, previous = self.frame, self.frame.close.shift()
        ranges = [f.high - f.low, (f.high - previous).abs(), (f.low - previous).abs()]
        true_range = pd.concat(ranges, axis=1).max(axis=1)[1:]
        self.check("atr", smooth(true_range, 14, 1 / 14))

    def test_relative_volume(self):
        volume = self.frame.volume
        self.check("rvol", volume / volume.shift().rolling(20).mean())

    def test_rsi_extremes(self):
        for step, expected in ((1, 100), (-1, 0), (0, 50)):
            indicators = SeriesIndicators()
            for i in range(20):
                values = indicators.commit(Candle(i, 100 + i * step, 1))
            self.assertEqual(values["rsi"], expected)

    def test_preview_matches_commit_and_keeps_state(self):
        indicators = SeriesIndicators()
        for candle in self.candles:
            before = copy.deepcopy(indicators.__dict__)
            preview = indicators.preview(candle)
            for name in ("volumes", "previous_close", "last"):
                self.assertEqual(before[name], indicators.__dict__[name])
            self.assertEqual(preview, indicators.preview(candle))
            committed = indicators.commit(candle)
            # Relative volume only covers closed candles, so it moves on commit
            preview.pop("rvol"), committed.pop("rvol")
            self.assertEqual(preview, committed)

    def test_empty_candles_change_nothing(self):
        plain, gappy = SeriesIndicators(), SeriesIndicators()
        for candle in self.candles:
            expected = plain.commit(candle)
            gappy.commit(candle)
            for _ in range(3):
                empty = Candle(candle.time, candle.close)
                self.assertEqual(gappy.preview(empty), expected)
                self.assertEqual(gappy.commit(empty), expected)


if __name__ == "__main__":
    unittest.main()
