import { useCallback, useEffect, useRef, useState } from "react";
import { INDICATORS, getValue } from "../indicators/definitions";
import { easternDay } from "../indicators/easternTime";

const GUIDE = { color: "#6e7681", lineWidth: 1, lineStyle: 2, axisLabelVisible: false };

/** Session lines stop at the end of a day instead of running on to the next one */
function endsSession(definition, candle, next) {
  return (
    next != null &&
    (getValue(next, definition.key) === null ||
      easternDay(candle.time) !== easternDay(next.time))
  );
}

/** Chart point for one candle. Without a value, only the time (draws nothing) */
function toPoint(definition, candle, next) {
  const value = getValue(candle, definition.key);
  if (value === null) return { time: candle.time };

  const point = { time: candle.time, value };
  if (definition.color) {
    point.color = definition.color(candle, value);
  } else if (definition.session && endsSession(definition, candle, next)) {
    // The library connects lines across missing values. A point's color applies to
    // the segment that follows it, so this hides the connection
    point.color = "transparent";
  }
  return point;
}

/**
 * useIndicatorSeries
 *
 * Draws the enabled indicators on an existing chart, and keeps the candles they are
 * read from, so toggling one needs no new data from the backend.
 *
 * Must be called after the effect that creates the chart, which has to set
 * chartRef.current to null when it removes the chart.
 *
 * @param {object} chartRef ref to the lightweight-charts chart
 * @param {string[]} enabled indicator ids
 * @param {boolean} fitSessionLines whether the price scale makes room for session lines.
 * If not, they are only visible when the price is near
 * @returns {object} {setCandles, updateCandle, legendCandle}. legendCandle is the one
 * under the crosshair, or else the latest
 */
export function useIndicatorSeries(chartRef, enabled, fitSessionLines) {
  const candlesRef = useRef([]);
  // [{ definition, series }] of what is currently drawn
  const drawnRef = useRef([]);
  const hoveredTimeRef = useRef(null);
  const [legendCandle, setLegendCandle] = useState(null);

  const refreshLegend = useCallback(() => {
    const candles = candlesRef.current;
    const hovered =
      hoveredTimeRef.current !== null &&
      candles.findLast((c) => c.time === hoveredTimeRef.current);
    const candle = hovered || candles.at(-1);
    // Copied, as the last candle's object stays the same between some updates
    setLegendCandle(candle ? { ...candle } : null);
  }, []);

  // ── Draw enabled indicators ──────────────────────────────────────────────
  useEffect(() => {
    const chart = chartRef.current;
    const isAlive = () => chartRef.current === chart;
    const candles = candlesRef.current;
    const panes = { price: 0 };

    INDICATORS.filter((i) => enabled.includes(i.id)).forEach((indicator) => {
      indicator.series.forEach((definition) => {
        panes[indicator.pane] ??= chart.panes().length;
        const series = chart.addSeries(
          definition.type,
          definition.options,
          panes[indicator.pane]
        );
        if (definition.session && !fitSessionLines) {
          series.applyOptions({ autoscaleInfoProvider: () => null });
        }
        if (definition.scaleMargins) {
          series.priceScale().applyOptions({ scaleMargins: definition.scaleMargins });
        }
        definition.guides?.forEach((price) => series.createPriceLine({ ...GUIDE, price }));
        series.setData(candles.map((c, i) => toPoint(definition, c, candles[i + 1])));
        drawnRef.current.push({ definition, series });
      });
    });

    // Price pane gets most of the height
    chart.panes().forEach((pane, i) => pane.setStretchFactor(i === 0 ? 10 : 3));

    return () => {
      // Nothing to remove if the chart itself is already gone
      if (isAlive()) {
        drawnRef.current.forEach(({ series }) => chart.removeSeries(series));
      }
      drawnRef.current = [];
    };
  }, [chartRef, enabled, fitSessionLines]);

  // ── Crosshair ────────────────────────────────────────────────────────────
  useEffect(() => {
    const chart = chartRef.current;
    const isAlive = () => chartRef.current === chart;
    const onMove = ({ time }) => {
      if ((time ?? null) === hoveredTimeRef.current) return;
      hoveredTimeRef.current = time ?? null;
      refreshLegend();
    };
    chart.subscribeCrosshairMove(onMove);
    return () => {
      if (isAlive()) chart.unsubscribeCrosshairMove(onMove);
    };
  }, [chartRef, refreshLegend]);

  // ── Data ─────────────────────────────────────────────────────────────────
  const setCandles = useCallback(
    (candles) => {
      candlesRef.current = [...candles];
      drawnRef.current.forEach(({ definition, series }) =>
        series.setData(candles.map((c, i) => toPoint(definition, c, candles[i + 1])))
      );
      refreshLegend();
    },
    [refreshLegend]
  );

  const updateCandle = useCallback(
    (candle) => {
      const candles = candlesRef.current;
      const last = candles.at(-1);
      if (last && candle.time < last.time) return;

      const isNew = !last || candle.time > last.time;
      if (isNew) candles.push(candle);
      else candles[candles.length - 1] = candle;

      drawnRef.current.forEach(({ definition, series }) => {
        series.update(toPoint(definition, candle));
        // The previous point may turn out to be the last one of its session
        if (isNew && last && definition.session && endsSession(definition, last, candle)) {
          series.update(toPoint(definition, last, candle), true);
        }
      });
      refreshLegend();
    },
    [refreshLegend]
  );

  return { setCandles, updateCandle, legendCandle };
}
