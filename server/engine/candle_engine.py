import asyncio

import logging

logger = logging.getLogger(__name__)

from engine.timeframe_aggregator import TimeframeAggregator
from indicators.session import SessionIndicators
from models.candle import Candle
from models.event import Event
from models.tick import Tick
from utils.time import get_next_boundry, current, get_bucket

from config import (
    AVAILABLE_INTERVALS,
    AVAILABLE_SYMBOLS,
    DEFAULT_HISTORY_SIZE,
    HISTORY_SIZE,
)


class CandleEngine:
    """Handles tick to candle pipeline, the internal clock, and holds
    aggregators (symbol, interval)

    This is the heart of the architecture. Need one to run the system

    The constructor registers all symbols and intervals. These are defined in config.py

    Args:
        grace_period (float): Time, in seconds, to allow a lagging tick to enter a candle before it closes
    """

    def __init__(self, grace_period: float = 0.3):
        self.grace_period = grace_period

        # Available intervals
        self.aggregators = {}
        # Session levels (VWAP, opening range), one per symbol, shared by its intervals
        self.sessions = {}
        for symbol in AVAILABLE_SYMBOLS:
            self.register_symbol(symbol)

    def register_symbol(self, symbol: str):
        """Creates aggregators for all intervals for the provided symbol.

        Args:
            symbol (str): The stock ticker symbol to register
        """

        # If symbol is already registered, skip
        if symbol in self.aggregators:
            return

        logger.info(f"Registering {symbol} to CandleEngine")

        session = self.sessions[symbol] = SessionIndicators()

        # Create aggs for all intervals.
        self.aggregators[symbol] = {
            interval: TimeframeAggregator(
                interval, session, HISTORY_SIZE.get(interval, DEFAULT_HISTORY_SIZE)
            )
            for interval in AVAILABLE_INTERVALS
        }

    def process_tick(self, tick: Tick):
        """Given a tick object, process it, and return a list of events

        These events will be broadcast to the frontend. Takes
        the tick price and timestamp, appropriately buckets the new price into an existing candle,
        and returns a descriptive candle_update event. Calls upon each aggregator for
        the symbol to do the bulk of the processing.

        Args:
            tick (Tick): A tick object to process.

        Raises:
            ValueError: if a Tick's symbol is not initialized
        """

        symbol = tick.symbol

        # Check if symbol is registered
        if symbol not in self.aggregators:
            raise ValueError(f"{symbol} not initialized")

        self.sessions[symbol].add_trade(tick.timestamp, tick.price, tick.size)

        events = []
        for tf, agg in self.aggregators[symbol].items():
            # Update the candle based on tick
            agg.process_tick(tick)

            # Create an event for the updated candle
            if agg.current:
                events.append(Event("candle_update", symbol, tf, agg.current))

        return events

    def load_history(
        self, symbol: str, bars: list, earlier: list, recent: list, now: float
    ):
        """Loads history of a symbol, before any live ticks. All lists in time order.

        Intervals of a minute and up are built from the bars, shorter ones from the
        earlier trades. Recent trades complete both.

        Args:
            symbol (str): The stock ticker symbol
            bars (list): (Candle, vwap) of 1 minute bars over several days
            earlier (list): Ticks of today, up to the end of the last bar
            recent (list): Ticks since the end of the last bar
            now (float): Time up to which the history is complete
        """
        aggregators = self.aggregators[symbol].items()
        long = [agg for tf, agg in aggregators if tf >= 60]
        short = [agg for tf, agg in aggregators if tf < 60]

        session = self.sessions[symbol]
        for bar, vwap in bars:
            for agg in long:
                agg.load(bar, bar.time + 59.999, session)
            session.add_bar(bar, vwap)
        self._load_ticks(long, recent, session, now)

        # The session is at its latest state now, short candles need it as it was. So
        # replay the day in a separate one
        self._load_ticks(short, earlier + recent, SessionIndicators(), now)

    def _load_ticks(self, aggregators, ticks, session, now):
        for tick in ticks:
            trade = Candle(tick.timestamp, tick.price, tick.size)
            for agg in aggregators:
                agg.load(trade, tick.timestamp, session)
            session.add_trade(tick.timestamp, tick.price, tick.size)
        for agg in aggregators:
            agg.finish_loading(now, session)

    def get_history(self, symbol: str, interval: int):
        """Retrieves the candle series history stored within an aggregator

        Based on the symbol and interval, check the aggregator and retrieve
        the candle series history from it. Returns all historic candles plus
        the current to be sent to the frontend.

        Args:
            symbol (str): The stock ticker symbol
            interval(int): The interval, in seconds
        """
        agg = self.aggregators[symbol][interval]

        candles = list(agg.history)

        # Adding currently building candle
        if agg.current:
            candles.append(agg.current)

        return candles

    def check_heartbeat(self, timestamp: int):
        """Checks whether the heartbeat time has elapsed and a candle should be closed

        Iterates through all aggregators. If the timestamp passes the bucket close time,
        creates a candle_close event.

        Args:
            timestamp (int): the current system time (in seconds)
        """
        events = []
        for symbol, intervals in self.aggregators.items():
            for tf, agg in intervals.items():
                if not agg.current:
                    continue

                candle_end_time = agg.current.time + tf

                # If time is passed the end (allowing for grace period)
                if timestamp >= (candle_end_time + self.grace_period):
                    next_bucket_time = candle_end_time

                    # Call advance candle, which creates new candle and closes this one
                    closed_candle = agg.advance_candle(next_bucket_time)
                    if tf == 1 and symbol == "AAPL":
                        logger.info(f"Closing AAPL candle at {timestamp}")

                    if closed_candle:
                        events.append(Event("candle_closed", symbol, tf, closed_candle))
                        events.append(Event("candle_update", symbol, tf, agg.current))
        return events
