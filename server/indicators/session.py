"""Levels tied to the regular trading session, shared by all intervals of a symbol."""

import math
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from config import OPENING_RANGE_MINUTES
from models.candle import Candle

MARKET_TIMEZONE = ZoneInfo("America/New_York")
# Early closes (1pm, a few days a year) are not modelled
MARKET_OPEN = time(9, 30)
MARKET_CLOSE = time(16, 0)

KEYS = (
    "vwap",
    "vwap_upper1",
    "vwap_lower1",
    "vwap_upper2",
    "vwap_lower2",
    "or_high",
    "or_low",
)


class SessionIndicators:
    """VWAP with standard deviation bands, the opening range, and the opening price.

    Resets on the first trade of each session. Trades outside 9:30-16:00 ET are ignored.
    """

    def __init__(self):
        # Start and end of the session being tracked, as timestamps
        self.open = self.close = 0.0
        self._reset()

        # Bounds of the day looked up last. Timezone maths on every tick is slow
        self._day_start = self._day_end = 0.0
        self._day_session = (0.0, 0.0)

    def _reset(self):
        self.volume = 0.0
        self.vwap = 0.0
        # Volume weighted sum of squared distances from the VWAP
        self.spread = 0.0
        self.range_high = self.range_low = None
        # First price of the session. Stays None if tracking started later in the day
        self.day_open = None

    def _session_of(self, timestamp: float):
        """Open and close timestamps of the calendar day (ET) the timestamp falls on"""
        if not self._day_start <= timestamp < self._day_end:
            day = datetime.fromtimestamp(timestamp, MARKET_TIMEZONE).date()

            def at(date, clock):
                return datetime.combine(date, clock, MARKET_TIMEZONE).timestamp()

            self._day_start = at(day, time())
            self._day_end = at(day + timedelta(days=1), time())
            self._day_session = (at(day, MARKET_OPEN), at(day, MARKET_CLOSE))
        return self._day_session

    def same_day(self, a: float, b: float):
        """Whether two timestamps fall on the same calendar day (ET)"""
        return self._session_of(a) == self._session_of(b)

    def add_trade(self, timestamp: float, price: float, size: float):
        self._add(timestamp, price, price, price, price, size)

    def add_bar(self, bar: Candle, vwap: float):
        """Adds a 1 minute bar. The bands ignore price movement within the minute"""
        self._add(bar.time, vwap, bar.open, bar.high, bar.low, bar.volume)

    def _add(self, timestamp, price, first, high, low, volume):
        start, end = self._session_of(timestamp)
        if volume <= 0 or not start <= timestamp < end or start < self.open:
            return

        if start > self.open:
            self.open, self.close = start, end
            self._reset()

        # Running weighted mean and variance (West's algorithm)
        self.volume += volume
        distance = price - self.vwap
        self.vwap += distance * volume / self.volume
        self.spread += volume * distance * (price - self.vwap)

        if timestamp < start + OPENING_RANGE_MINUTES * 60:
            if self.range_high is None:
                self.range_high, self.range_low = high, low
                self.day_open = first
            else:
                self.range_high = max(self.range_high, high)
                self.range_low = min(self.range_low, low)

    def values(self, timestamp: float):
        """Levels as of the timestamp, None outside the tracked session. Only the opening
        price stays available for the rest of the day.
        """
        if (
            not self.volume
            or timestamp < self.open
            or not self.same_day(self.open, timestamp)
        ):
            return dict.fromkeys((*KEYS, "day_open"))
        if timestamp >= self.close:
            return {**dict.fromkeys(KEYS), "day_open": self.day_open}

        deviation = math.sqrt(max(self.spread, 0.0) / self.volume)
        values = (
            self.vwap,
            self.vwap + deviation,
            self.vwap - deviation,
            self.vwap + 2 * deviation,
            self.vwap - 2 * deviation,
            self.range_high,
            self.range_low,
        )
        levels = {k: None if v is None else round(v, 4) for k, v in zip(KEYS, values)}
        return {**levels, "day_open": self.day_open}
