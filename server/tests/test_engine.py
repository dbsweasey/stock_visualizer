import asyncio
import json
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

from engine.candle_engine import CandleEngine
from models.tick import Tick
from services import backfill, candle_consumer
from tests.test_session import et


def alpaca_bar(timestamp, open, high, low, close, volume=100, vwap=None):
    return SimpleNamespace(
        timestamp=datetime.fromtimestamp(timestamp, timezone.utc),
        open=open,
        high=high,
        low=low,
        close=close,
        volume=volume,
        vwap=vwap or close,
    )


def alpaca_trade(timestamp, price, size, id):
    return SimpleNamespace(
        timestamp=datetime.fromtimestamp(timestamp, timezone.utc),
        price=price,
        size=size,
        id=id,
    )


OPEN = et("2026-12-22", "09:30:00")


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.engine = CandleEngine(0.3)
        self.addCleanup(setattr, backfill, "_fetch_earlier", backfill._fetch_earlier)

    def history(self, interval):
        return self.engine.get_history("AAPL", interval)

    def test_live_volume(self):
        self.engine.process_tick(Tick(10, "AAPL", OPEN, 5))
        self.engine.process_tick(Tick(12, "AAPL", OPEN + 0.5, 7))
        # Early tick for the next candle, held until the heartbeat closes this one
        self.engine.process_tick(Tick(11, "AAPL", OPEN + 1.1, 3))
        self.engine.check_heartbeat(OPEN + 1.3)
        self.engine.check_heartbeat(OPEN + 2.3)
        self.assertEqual([c.volume for c in self.history(1)], [12, 3, 0])
        self.assertEqual(self.history(3600)[0].volume, 15)
        # Every interval shows the same VWAP
        vwaps = {self.history(i)[-1].indicators["vwap"] for i in (1, 5, 60, 3600)}
        self.assertEqual(vwaps, {round((50 + 84 + 33) / 15, 4)})
        json.dumps([c.to_dict() for c in self.history(1)])

    def test_roll_up(self):
        bars = [
            alpaca_bar(OPEN + 60 * i, 10 + i, 12 + i, 9 + i, 11 + i) for i in range(7)
        ]
        backfill.load(self.engine, {"AAPL": bars}, {}, {}, OPEN + 7 * 60 - 1)
        first, second = self.history(300)
        self.assertEqual(
            (first.time, first.open, first.high, first.low, first.close, first.volume),
            (OPEN, 10, 16, 9, 15, 500),
        )
        self.assertEqual((second.open, second.close, second.volume), (15, 17, 200))
        self.assertEqual(len(self.history(60)), 7)
        self.assertEqual(self.history(1), [])  # No trades given
        # A closed candle keeps the VWAP of its own time, not a later one
        self.assertEqual(first.indicators["vwap"], 13)
        self.assertEqual(second.indicators["vwap"], 14)

    def test_weekend_is_not_filled(self):
        friday = et("2026-12-18", "15:59:00")
        bars = [alpaca_bar(friday, 10, 10, 10, 10)]
        monday = et("2026-12-21", "08:00:00")
        backfill.load(self.engine, {"AAPL": bars}, {}, {}, monday)
        for i in range(50):
            self.assertEqual(self.engine.check_heartbeat(monday + i), [])
        for interval in (60, 300, 900, 3600):
            self.assertEqual(len(self.history(interval)), 1)

        self.engine.process_tick(Tick(20, "AAPL", monday, 1))
        self.assertEqual([c.open for c in self.history(60)], [10, 20])

    def test_quiet_gaps_are_filled_within_a_day(self):
        trades = [
            alpaca_trade(OPEN + s, price, 10, i)
            for i, (s, price) in enumerate([(0.5, 10), (4.2, 12), (4.9, 11)])
        ]
        # Loaded in one go, or live: the candles have to be the same
        backfill.load(self.engine, {}, {"AAPL": trades}, {}, OPEN + 7.5)
        live = CandleEngine(0)
        for i, t in enumerate(trades):
            live.process_tick(
                Tick(t.price, "AAPL", t.timestamp.timestamp(), t.size, t.id)
            )
            for s in range(8):
                if i == 2 or s <= 4:
                    live.check_heartbeat(OPEN + s)
        loaded = [c.to_dict() for c in self.history(1)]
        self.assertEqual(loaded, [c.to_dict() for c in live.get_history("AAPL", 1)])
        self.assertEqual([c["volume"] for c in loaded], [10, 0, 0, 0, 20, 0, 0, 0])
        self.assertEqual([c["time"] - OPEN for c in loaded], list(range(8)))

    def test_long_gap_keeps_history_within_limit(self):
        trades = [alpaca_trade(OPEN, 10, 1, 1), alpaca_trade(OPEN + 9000, 11, 1, 2)]
        backfill.load(self.engine, {}, {"AAPL": trades}, {}, OPEN + 9000)
        times = [c.time - OPEN for c in self.history(1)]
        self.assertEqual(times, list(range(5400, 9001)))

    def test_failed_trades_still_load_bars(self):
        def fail(cutoff):
            raise ConnectionError("no network")

        original = backfill._fetch, backfill.stream_is_live
        bars = {"AAPL": [alpaca_bar(OPEN, 10, 10, 10, 10)]}
        backfill._fetch = lambda cutoff: (bars, {})
        backfill._fetch_earlier = fail
        backfill.stream_is_live = lambda: True
        try:
            with self.assertLogs("services.backfill", "ERROR"):
                asyncio.run(backfill.backfill(self.engine))
        finally:
            backfill._fetch, backfill.stream_is_live = original
        self.assertEqual(len(self.history(60)), 1)
        self.assertEqual(self.history(1), [])

    def test_late_tick_does_not_reopen_closed_candle(self):
        bars = [alpaca_bar(OPEN, 10, 10, 10, 10)]
        backfill.load(self.engine, {"AAPL": bars}, {}, {}, OPEN + 3600 * 5)
        self.engine.process_tick(Tick(20, "AAPL", OPEN + 30, 1))
        self.assertEqual(len(self.history(60)), 1)

    def test_handover_counts_each_trade_once(self):
        bars = {"AAPL": [alpaca_bar(OPEN, 10, 10, 10, 10, 100)]}
        trades = {
            "AAPL": [
                alpaca_trade(OPEN + 60, 11, 1, 1),
                alpaca_trade(OPEN + 65, 12, 2, 2),
            ]
        }
        original = backfill._fetch, backfill.stream_is_live
        backfill._fetch = lambda cutoff: (bars, trades)
        backfill._fetch_earlier = lambda cutoff: {}
        backfill.stream_is_live = lambda: True

        async def run():
            seen = await backfill.backfill(self.engine)
            queue = asyncio.Queue()
            candle_consumer.TICK_QUEUE = queue
            # The stream repeats trade 2, then continues with trade 3
            queue.put_nowait(Tick(12, "AAPL", OPEN + 65, 2, 2))
            queue.put_nowait(Tick(13, "AAPL", OPEN + 70, 4, 3))

            async def broadcast(event):
                pass

            manager = SimpleNamespace(broadcast=broadcast)
            task = asyncio.create_task(
                candle_consumer.candle_consumer(self.engine, manager, seen)
            )
            await asyncio.sleep(0.05)
            task.cancel()

        clock = SimpleNamespace(time=lambda: OPEN + 66, monotonic=lambda: 0)
        real_time, backfill.time = backfill.time, clock
        queue = candle_consumer.TICK_QUEUE
        try:
            asyncio.run(run())
        finally:
            backfill.time = real_time
            backfill._fetch, backfill.stream_is_live = original
            candle_consumer.TICK_QUEUE = queue

        minute = self.history(60)[-1]
        self.assertEqual((minute.volume, minute.high), (7, 13))
        self.assertEqual(self.history(3600)[-1].volume, 107)

    def test_failed_backfill_leaves_app_running(self):
        def fail(cutoff):
            raise ConnectionError("no network")

        original = backfill._fetch, backfill.stream_is_live
        backfill._fetch, backfill.stream_is_live = fail, lambda: True
        backfill._fetch_earlier = lambda cutoff: {}
        try:
            with self.assertLogs("services.backfill", "ERROR"):
                self.assertEqual(asyncio.run(backfill.backfill(self.engine)), set())
        finally:
            backfill._fetch, backfill.stream_is_live = original
        self.assertEqual(self.history(60), [])


if __name__ == "__main__":
    unittest.main()
