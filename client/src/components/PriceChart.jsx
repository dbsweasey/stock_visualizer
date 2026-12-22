import { useEffect, useRef, useCallback } from "react";
import { createChart, CandlestickSeries } from "lightweight-charts";
import { useChartSubscription } from "../hooks/useChartSubscription";
import { useIndicatorSeries } from "../hooks/useIndicatorSeries";
import { countSubPanes } from "../indicators/definitions";
import { formatAxisTime, formatCrosshairTime } from "../indicators/easternTime";
import IndicatorLegend from "./IndicatorLegend";

const PRICE_HEIGHT = 400;
const SUB_PANE_HEIGHT = 120;

/**
 * 
 * PriceChart
 * 
 * Responsible for rendering chart. Separate from communication channels.
 * Data is ingested from useChartSubscription
 * 
 * @param {string} symbol
 * @param {number} interval (seconds)
 * @param {string[]} indicators ids of the enabled indicators
 * @param {({symbol, candle})=>void} onLatest called with the newest candle on every change
 */
export default function PriceChart({ symbol, interval, indicators, onLatest }) {
  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const seriesRef = useRef(null);

  const height = PRICE_HEIGHT + SUB_PANE_HEIGHT * countSubPanes(indicators);

  // ── Chart init and cleanup ───────────────────────────────────────────────
  useEffect(() => {
    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height: PRICE_HEIGHT,
      layout: { background: { color: "#0f1117" }, textColor: "#c9d1d9", panes: { separatorColor: "#30363d" } },
      grid: {
        vertLines: { color: "#1e2330" },
        horzLines: { color: "#1e2330" },
      },
      timeScale: { timeVisible: true, secondsVisible: true, tickMarkFormatter: formatAxisTime },
      localization: { timeFormatter: formatCrosshairTime },
    });

    const series = chart.addSeries(CandlestickSeries);
    chartRef.current = chart;
    seriesRef.current = series;

    // Resize handler
    const ro = new ResizeObserver(() => {
      chart.applyOptions({ width: containerRef.current.clientWidth });
    });
    ro.observe(containerRef.current);

    // Cleanup
    return () => {
      ro.disconnect();
      chartRef.current = null;
      chart.remove();
    };
  }, []);

  // Grow to fit the panes below the price
  useEffect(() => {
    chartRef.current.applyOptions({ height });
  }, [height]);

  const { setCandles, updateCandle, legendCandle } = useIndicatorSeries(
    chartRef,
    indicators,
    // Seconds charts move by cents. Making room for VWAP would flatten the candles
    interval >= 60
  );

  // ── Subscription handlers ────────────────────────────────────────────────
  const onSnapshot = useCallback((candles) => {
    seriesRef.current?.setData(candles);
    setCandles(candles);
    onLatest({ symbol, candle: candles.at(-1) });
  }, [setCandles, onLatest, symbol]);

  const onUpdate = useCallback((candle) => {
    seriesRef.current?.update(candle);
    updateCandle(candle);
    onLatest({ symbol, candle });
  }, [updateCandle, onLatest, symbol]);

  useChartSubscription(symbol, interval, { onSnapshot, onUpdate });

  return (
    <>
      <IndicatorLegend candle={legendCandle} enabled={indicators} />
      <div ref={containerRef} style={{ width: "100%", height }} />
    </>
  );
}
