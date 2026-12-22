"""Indicators calculated from the candles of one symbol and interval.

Everything here updates in constant time. Each class offers:
    peek(x): the value if x were the next input, without changing state
    commit(x): the same value, but x becomes part of the state

Values are None until there is enough data.
"""

from collections import deque

from config import (
    ATR_PERIOD,
    EMA_FAST,
    EMA_SLOW,
    MACD_FAST,
    MACD_SIGNAL,
    MACD_SLOW,
    RSI_PERIOD,
    RVOL_PERIOD,
)
from models.candle import Candle


class MovingAverage:
    """Exponential average, seeded with the simple average of the first `period` inputs"""

    def __init__(self, period: int, alpha: float):
        self.period = period
        self.alpha = alpha
        self.count = 0
        self.average = 0.0

    @classmethod
    def ema(cls, period: int):
        return cls(period, 2 / (period + 1))

    @classmethod
    def wilder(cls, period: int):
        """The slower smoothing that RSI and ATR are defined with"""
        return cls(period, 1 / period)

    def _next(self, x: float):
        weight = 1 / (self.count + 1) if self.count < self.period else self.alpha
        return self.average + weight * (x - self.average)

    def peek(self, x: float):
        return self._next(x) if self.count + 1 >= self.period else None

    def commit(self, x: float):
        value = self.peek(x)
        self.average = self._next(x)
        self.count += 1
        return value


class RSI:
    def __init__(self, period: int):
        self.gain = MovingAverage.wilder(period)
        self.loss = MovingAverage.wilder(period)

    def _step(self, change: float, method: str):
        gain = getattr(self.gain, method)(max(change, 0.0))
        loss = getattr(self.loss, method)(max(-change, 0.0))
        if gain is None:
            return None
        if gain + loss == 0:
            return 50.0
        return 100 * gain / (gain + loss)

    def peek(self, change: float):
        return self._step(change, "peek")

    def commit(self, change: float):
        return self._step(change, "commit")


class MACD:
    def __init__(self, fast: int, slow: int, signal: int):
        self.fast = MovingAverage.ema(fast)
        self.slow = MovingAverage.ema(slow)
        self.signal = MovingAverage.ema(signal)

    def _step(self, price: float, method: str):
        fast = getattr(self.fast, method)(price)
        slow = getattr(self.slow, method)(price)
        if fast is None or slow is None:
            return None, None
        macd = fast - slow
        return macd, getattr(self.signal, method)(macd)

    def peek(self, price: float):
        return self._step(price, "peek")

    def commit(self, price: float):
        return self._step(price, "commit")


class SeriesIndicators:
    """The full set of indicators for one symbol and interval.

    Candles without trades (volume 0) repeat the previous values. They carry no
    information, and counting them would drag RSI to 50 and ATR to 0 in quiet periods.
    """

    def __init__(self):
        self.ema_fast = MovingAverage.ema(EMA_FAST)
        self.ema_slow = MovingAverage.ema(EMA_SLOW)
        self.rsi = RSI(RSI_PERIOD)
        self.macd = MACD(MACD_FAST, MACD_SLOW, MACD_SIGNAL)
        self.atr = MovingAverage.wilder(ATR_PERIOD)

        # The last closed candle plus the ones it is compared to
        self.volumes = deque(maxlen=RVOL_PERIOD + 1)
        self.previous_close = None
        self.last = self._calculate_empty()

    def preview(self, candle: Candle):
        """Values for a candle that is still forming. Does not change state"""
        if candle.volume <= 0:
            return dict(self.last)
        return self._calculate(candle, "peek")

    def commit(self, candle: Candle):
        """Values for a closed candle, which becomes part of the state"""
        if candle.volume <= 0:
            return dict(self.last)

        self.volumes.append(candle.volume)
        self.last = self._calculate(candle, "commit")
        self.previous_close = candle.close
        return dict(self.last)

    def _calculate_empty(self):
        keys = "ema_fast ema_slow rsi macd macd_signal macd_hist atr rvol"
        return dict.fromkeys(keys.split())

    def _calculate(self, candle: Candle, method: str):
        close, previous = candle.close, self.previous_close

        rsi = atr = None
        if previous is not None:
            true_range = max(candle.high, previous) - min(candle.low, previous)
            rsi = getattr(self.rsi, method)(close - previous)
            atr = getattr(self.atr, method)(true_range)

        macd, signal = getattr(self.macd, method)(close)

        values = {
            "ema_fast": getattr(self.ema_fast, method)(close),
            "ema_slow": getattr(self.ema_slow, method)(close),
            "rsi": rsi,
            "macd": macd,
            "macd_signal": signal,
            "macd_hist": None if signal is None else macd - signal,
            "atr": atr,
            "rvol": self._relative_volume(),
        }
        return {k: None if v is None else round(v, 4) for k, v in values.items()}

    def _relative_volume(self):
        """Always about the last closed candle, a forming one would read too low"""
        if len(self.volumes) < self.volumes.maxlen:
            return None
        *earlier, latest = self.volumes
        return latest / (sum(earlier) / len(earlier))
