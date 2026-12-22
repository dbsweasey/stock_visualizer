from collections import deque

import logging

logger = logging.getLogger(__name__)

from indicators.series import SeriesIndicators
from indicators.session import SessionIndicators
from models.candle import Candle

from utils.time import get_bucket

# History without trades for longer than this ends there, instead of running up to now
MAX_QUIET_SECONDS = 300


class TimeframeAggregator:
    """Handles candle production for a specific interval. Stores candles
    for retrieval if the frontend changes views.

    Args:
        interval (int): The interval of the candles (1s, 5s, etc.)
        session (SessionIndicators): Session levels of the symbol, shared between intervals
        history_size (int): How long the candle history should be

    """

    def __init__(self, interval: int, session: SessionIndicators, history_size=1000):
        self.interval = interval
        self.session = session
        self.series = SeriesIndicators()

        self.current = None

        # Only used while loading history: time of the last loaded trade
        self.seen_until = 0.0

        # Ticks for a later candle, held until the current one closes
        self.pending = []

        self.history = deque(maxlen=history_size)

    def process_tick(self, tick):
        """Given a tick, updates the price of the current candle.
        If there is no current candle, creates one. The graph starts upon the first tick.
        """
        price = tick.price

        bucket = get_bucket(tick.timestamp, self.interval)

        if self.current is None:
            # Too late, this candle has already closed
            if self.history and bucket <= self.history[-1].time:
                return

            self.current = Candle(bucket, price, tick.size)
            self._refresh(tick.timestamp)

            return

        if bucket == self.current.time:
            self.current.update(price, tick.size)
            self._refresh(tick.timestamp)
        elif bucket > self.current.time:
            # The current candle is still open for its grace period, so this
            # tick belongs to a candle that doesn't exist yet
            self.pending.append(tick)

    def advance_candle(self, next_bucket_time: int):
        """Create a new candle, close the old candle

        Args:
            next_bucket_time (int): the start of the next candle
        """
        if self.current is None:
            return None

        closed_candle = self._close_current()

        self.current = Candle(next_bucket_time, closed_candle.close)
        self._refresh(next_bucket_time)

        # Replay held ticks. Any that are still early are simply held again
        pending, self.pending = self.pending, []
        for tick in pending:
            self.process_tick(tick)

        return closed_candle

    def load(self, bar: Candle, seen_until: float, session: SessionIndicators):
        """Adds a historical bar or trade no longer than this interval.

        Indicators of a candle are calculated once, when a later bar closes it. The bar
        must therefore be added to the session after this call, not before.

        Args:
            bar (Candle): The finer candle to fold in
            seen_until (float): Time of the last trade the bar covers
            session (SessionIndicators): Session levels up to, but without, this bar
        """
        bucket = get_bucket(bar.time, self.interval)

        if self.current is not None and bucket > self.current.time:
            # Quiet periods get flat candles, as they do live. Nights and weekends don't
            fill = session.same_day(self.current.time, bucket)
            self._close_loaded(bucket if fill else None, session)

        if self.current is None:
            self.current = Candle(bucket, bar.open)

        self.current.merge(bar.high, bar.low, bar.close, bar.volume)
        self.seen_until = seen_until

    def finish_loading(self, now: float, session: SessionIndicators):
        """Call after the last load(). Brings the candles up to now, unless trading
        stopped a while ago (market closed).
        """
        if self.current is None:
            return

        bucket = get_bucket(now, self.interval)
        if now - (self.current.time + self.interval) > MAX_QUIET_SECONDS:
            self._close_loaded(None, session)
        elif bucket > self.current.time:
            self._close_loaded(bucket, session)

        if self.current is not None:
            self._refresh(self.seen_until, session)

    def _close_loaded(self, next_bucket, session: SessionIndicators):
        """Closes the current candle, then adds flat candles up to and including
        next_bucket. Without a next_bucket, no candle is current afterwards.
        """
        self._refresh(self.seen_until, session)
        closed_candle = self._close_current()
        self.current = None
        if next_bucket is None:
            return

        # Flat candles that would drop out of history right away are not worth making
        time = max(
            closed_candle.time + self.interval,
            next_bucket - self.history.maxlen * self.interval,
        )
        while time <= next_bucket:
            if self.current is not None:
                self._close_current()
            self.current = Candle(time, closed_candle.close)
            self._refresh(time, session)
            self.seen_until = time
            time += self.interval

    def _close_current(self):
        """Moves the current candle to history. Its session levels stay as they were at
        its last trade.
        """
        closed_candle = self.current
        closed_candle.indicators.update(self.series.commit(closed_candle))
        self.history.append(closed_candle)
        return closed_candle

    def _refresh(self, timestamp: float, session: SessionIndicators = None):
        """Recalculates the current candle's indicators as of the timestamp"""
        self.current.indicators = {
            **self.series.preview(self.current),
            **(session or self.session).values(timestamp),
        }
