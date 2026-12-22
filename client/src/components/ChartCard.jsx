import { useState } from "react";
import PriceChart from "./PriceChart";
import Intervals from "./Intervals";
import Symbols from "./Symbols";
import Quote from "./Quote";
import IndicatorMenu from "./IndicatorMenu";
import { loadEnabled, saveEnabled } from "../indicators/definitions";


/**
 * ChartCard
 * 
 * Handles one chart slot with its own changeable symbol and interval.
 * When changed, PriceChart's useChartSubscription automatically unsubscribes to the 
 * old, the subscribes to the new pairing.
 * 
 * @param {string} initialSymbol
 * @param {number} initialInterval
 * @param {string[]} symbols
 * @param {object[]} intervals [{label, value}]
 * @param {()=>void} onRemove
 */
export default function ChartCard({
  initialSymbol = "AAPL",
  initialInterval = 5,
  symbols,
  intervals,
  onRemove,
}) {
  const [symbol, setSymbol] = useState(initialSymbol);
  const [interval, setInterval] = useState(initialInterval);
  const [indicators, setIndicators] = useState(loadEnabled);
  // Newest candle, with the symbol it belongs to
  const [latest, setLatest] = useState(null);

  // Also remembers the selection for new charts
  function toggleIndicator(id) {
    const next = indicators.includes(id)
      ? indicators.filter((i) => i !== id)
      : [...indicators, id];
    setIndicators(next);
    saveEnabled(next);
  }

  // Converts interval (seconds) to a long string for display (5 -> 5 seconds)
  function getIntervalLabel(seconds) {
    if (seconds >= 3600) {
      const h = seconds / 3600;
      return `${h} hour${h > 1 ? "s" : ""}`;
    }
    if (seconds >= 60) {
      const m = seconds / 60;
      return `${m} minute${m > 1 ? "s" : ""}`;
    }
    return `${seconds} second${seconds > 1 ? "s" : ""}`;
  }

  return (
    <div className="chart-card">
      <div className="chart-card__header">
        <span className="chart-card__title">
          <span>
            {symbol}{" "}
            <span className="chart-card__interval">
              · {getIntervalLabel(interval)}
            </span>
          </span>
          {/* Never show the previous symbol's price while the new one loads */}
          {latest?.symbol === symbol && <Quote candle={latest.candle} />}
        </span>
        <button className="chart-card__remove" onClick={onRemove} title="Remove chart">
          ✕
        </button>
      </div>

      <IndicatorMenu enabled={indicators} onToggle={toggleIndicator} />

      <PriceChart
        symbol={symbol}
        interval={interval}
        indicators={indicators}
        onLatest={setLatest}
      />

      <div className="chart-card__controls">
        <Intervals intervals={intervals} control={setInterval} selected={interval} />
        <Symbols symbols={symbols} changeSymbol={setSymbol} initial={initialSymbol} />
      </div>
    </div>
  );
}