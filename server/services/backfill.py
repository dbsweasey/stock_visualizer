import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from alpaca.data.enums import DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockTradesRequest
from alpaca.data.timeframe import TimeFrame

from config import ALPACA_API_KEY, ALPACA_SECRET, AVAILABLE_SYMBOLS, BACKFILL_DAYS
from indicators.session import MARKET_TIMEZONE
from models.candle import Candle
from models.tick import Tick
from services.ingest import stream_is_live

logger = logging.getLogger(__name__)

STREAM_TIMEOUT = 10
FETCH_TIMEOUT = 30


async def backfill(engine):
    """Loads recent history into the engine, so indicators work right after startup.

    The live stream must be connected first. Trades it delivers from then on are waiting in
    the tick queue, so nothing is missed. Some of them are also in the fetched history,
    which is why the ids of all loaded trades are returned.

    Never raises on failure. The app then starts with live data only.

    Args:
        engine (CandleEngine): The engine to load into. Must not have processed any ticks

    Returns:
        set: (symbol, trade id) pairs the consumer has to skip
    """
    try:
        await _wait_for_stream()
        # Minute at which bars end and individual trades take over. The newest complete
        # minute is taken from trades too, as its bar may not be out yet
        now = time.time()
        cutoff = datetime.fromtimestamp(now // 60 * 60 - 60, timezone.utc)
        (bars, recent), earlier = await asyncio.gather(
            asyncio.wait_for(asyncio.to_thread(_fetch, cutoff), FETCH_TIMEOUT),
            _fetch_earlier_or_nothing(cutoff),
        )
    except Exception as e:
        logger.error(f"Backfill failed, starting with live data only: {e!r}")
        return set()

    load(engine, bars, earlier, recent, now)
    logger.info(
        f"Backfilled {_count(bars)} bars and {_count(earlier) + _count(recent)} trades"
    )
    return {(symbol, t.id) for symbol, ts in recent.items() for t in ts if t.id is not None}


async def _fetch_earlier_or_nothing(cutoff):
    """Only the charts below 1 minute need these, so failing is not a reason to give up"""
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(_fetch_earlier, cutoff), FETCH_TIMEOUT
        )
    except Exception as e:
        logger.error(f"No trades of today, charts below 1 minute start empty: {e!r}")
        return {}


def _count(by_symbol: dict):
    return sum(map(len, by_symbol.values()))


async def _wait_for_stream():
    deadline = time.monotonic() + STREAM_TIMEOUT
    while not stream_is_live():
        if time.monotonic() > deadline:
            logger.warning("Stream not connected yet, history may have a short gap")
            return
        await asyncio.sleep(0.05)


def _client():
    return StockHistoricalDataClient(ALPACA_API_KEY, ALPACA_SECRET)


def _trades(symbols, start, end=None):
    request = StockTradesRequest(
        symbol_or_symbols=symbols, start=start, end=end, feed=DataFeed.IEX
    )
    return _client().get_stock_trades(request).data


def _fetch(cutoff: datetime):
    """Fetches 1 minute bars up to the cutoff, and all trades since"""
    bars = (
        _client()
        .get_stock_bars(
            StockBarsRequest(
                symbol_or_symbols=AVAILABLE_SYMBOLS,
                timeframe=TimeFrame.Minute,
                start=cutoff - timedelta(days=BACKFILL_DAYS),
                end=cutoff - timedelta(seconds=1),
                feed=DataFeed.IEX,
            )
        )
        .data
    )
    return bars, _trades(AVAILABLE_SYMBOLS, cutoff)


def _fetch_earlier(cutoff: datetime):
    """Fetches the trades of the current day (ET) up to the cutoff"""
    midnight = cutoff.astimezone(MARKET_TIMEZONE).replace(hour=0, minute=0)
    end = cutoff - timedelta(microseconds=1)

    with ThreadPoolExecutor(4) as pool:
        results = pool.map(lambda s: _trades(s, midnight, end), AVAILABLE_SYMBOLS)
        return {symbol: ts for result in results for symbol, ts in result.items()}


def load(engine, bars: dict, earlier: dict, recent: dict, now: float):
    """Feeds fetched Alpaca bars and trades, keyed by symbol, into the engine"""

    def to_candle(bar):
        candle = Candle(int(bar.timestamp.timestamp()), bar.open)
        candle.merge(bar.high, bar.low, bar.close, bar.volume)
        return candle, bar.vwap or bar.close

    def to_ticks(symbol, trades):
        return [
            Tick(t.price, symbol, t.timestamp.timestamp(), t.size, t.id)
            for t in trades.get(symbol, [])
        ]

    for symbol in {**bars, **earlier, **recent}:
        engine.load_history(
            symbol,
            [to_candle(bar) for bar in bars.get(symbol, [])],
            to_ticks(symbol, earlier),
            to_ticks(symbol, recent),
            now,
        )
