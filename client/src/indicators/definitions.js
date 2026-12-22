import { HistogramSeries, LineSeries, LineStyle } from "lightweight-charts";

/**
 * Every indicator the user can toggle. The backend sends the values with each candle
 * (server/indicators), this table only says how to draw them.
 *
 * To add one: calculate it on the backend, then add an entry here.
 *
 * id        saved in localStorage, do not rename
 * label     name on the toggle and in the legend. Periods are set in server/config.py
 * pane      "price" draws over the candles, any other name gets its own pane
 * series    what to draw. Leave empty for indicators only shown as a number
 *   key       field of candle.indicators (or "volume")
 *   session   true if the line should break between trading days
 *   color     (candle, value) => color, for bars that change color
 * legend    values to list: { key, name, color, digits }
 */

const BLUE = "#3987e5";
const AMBER = "#c98500";
const PINK = "#d55181";
const GRAY = "#8b949e";
const UP = "#26a69a";
const DOWN = "#ef5350";

const overlay = {
  lineWidth: 2,
  priceLineVisible: false,
  lastValueVisible: false,
  crosshairMarkerVisible: false,
};

const line = (key, options, session = false) => ({
  key,
  session,
  type: LineSeries,
  options: { ...overlay, ...options },
});

const band = (key, lineStyle) =>
  line(key, { color: BLUE, lineWidth: 1, lineStyle }, true);

export const INDICATORS = [
  {
    id: "vwap",
    label: "VWAP",
    title: "Session volume-weighted average price, from 9:30 ET",
    pane: "price",
    series: [line("vwap", { color: BLUE }, true)],
    legend: [{ key: "vwap", color: BLUE }],
  },
  {
    id: "vwapBands",
    label: "VWAP bands",
    title: "1 (dashed) and 2 (dotted) standard deviations around VWAP",
    pane: "price",
    series: [
      band("vwap_upper1", LineStyle.Dashed),
      band("vwap_lower1", LineStyle.Dashed),
      band("vwap_upper2", LineStyle.Dotted),
      band("vwap_lower2", LineStyle.Dotted),
    ],
    legend: [
      { key: "vwap_lower2", name: "−2σ" },
      { key: "vwap_lower1", name: "−1σ" },
      { key: "vwap_upper1", name: "+1σ" },
      { key: "vwap_upper2", name: "+2σ" },
    ],
  },
  {
    id: "ema",
    label: "EMA",
    title: "Exponential moving averages of the last 9 and 20 candles",
    pane: "price",
    series: [
      line("ema_fast", { color: AMBER }),
      line("ema_slow", { color: PINK }),
    ],
    legend: [
      { key: "ema_fast", name: "9", color: AMBER },
      { key: "ema_slow", name: "20", color: PINK },
    ],
  },
  {
    id: "openingRange",
    label: "Opening range",
    title: "High and low of the first 15 minutes, 9:30-9:45 ET",
    pane: "price",
    series: [
      line("or_high", { color: GRAY, lineStyle: LineStyle.LargeDashed }, true),
      line("or_low", { color: GRAY, lineStyle: LineStyle.LargeDashed }, true),
    ],
    legend: [
      { key: "or_high", name: "High", color: GRAY },
      { key: "or_low", name: "Low", color: GRAY },
    ],
  },
  {
    id: "volume",
    label: "Volume (IEX)",
    title: "Shares traded on the IEX exchange, a small part of the whole market",
    pane: "price",
    series: [
      {
        key: "volume",
        type: HistogramSeries,
        color: (candle) => (candle.close >= candle.open ? UP : DOWN) + "80",
        options: {
          priceScaleId: "volume",
          priceFormat: { type: "volume" },
          priceLineVisible: false,
          lastValueVisible: false,
        },
        // Keep to the bottom fifth of the price pane
        scaleMargins: { top: 0.8, bottom: 0 },
      },
    ],
    legend: [{ key: "volume", digits: 0 }],
  },
  {
    id: "rsi",
    label: "RSI",
    title: "Relative strength index, 14 candles",
    pane: "rsi",
    series: [
      {
        ...line("rsi", {
          color: BLUE,
          lastValueVisible: true,
          autoscaleInfoProvider: () => ({
            priceRange: { minValue: 0, maxValue: 100 },
          }),
        }),
        guides: [70, 30],
      },
    ],
    legend: [{ key: "rsi", color: BLUE, digits: 1 }],
  },
  {
    id: "macd",
    label: "MACD",
    title: "Moving average convergence divergence, 12/26/9",
    pane: "macd",
    series: [
      {
        key: "macd_hist",
        type: HistogramSeries,
        color: (candle, value) => (value >= 0 ? UP : DOWN) + "80",
        options: {
          priceFormat: { type: "price", precision: 3, minMove: 0.001 },
          priceLineVisible: false,
          lastValueVisible: false,
        },
      },
      line("macd", { color: BLUE }),
      line("macd_signal", { color: AMBER }),
    ],
    legend: [
      { key: "macd", color: BLUE, digits: 3 },
      { key: "macd_signal", name: "Signal", color: AMBER, digits: 3 },
      { key: "macd_hist", name: "Hist", digits: 3 },
    ],
  },
  {
    id: "atr",
    label: "ATR",
    title: "Average true range: typical candle size over 14 candles, in dollars",
    series: [],
    legend: [{ key: "atr", digits: 3 }],
  },
  {
    id: "rvol",
    label: "RVOL (IEX)",
    title: "Volume of the last closed candle compared to the 20 before it",
    series: [],
    legend: [{ key: "rvol", suffix: "×" }],
  },
];

const DEFAULT_ENABLED = ["vwap", "ema", "volume"];
const STORAGE_KEY = "stock-visualizer.indicators";

/** Number of extra panes the enabled indicators need */
export function countSubPanes(enabled) {
  const panes = INDICATORS.filter((i) => enabled.includes(i.id)).map((i) => i.pane);
  return new Set(panes.filter((p) => p && p !== "price")).size;
}

/** The last selection made on any chart, used for new charts */
export function loadEnabled() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
    if (Array.isArray(saved)) return saved;
  } catch {
    // Unreadable or blocked storage, use defaults
  }
  return DEFAULT_ENABLED;
}

export function saveEnabled(enabled) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(enabled));
  } catch {
    // Not being able to remember the selection is harmless
  }
}

export function getValue(candle, key) {
  return (key === "volume" ? candle.volume : candle.indicators?.[key]) ?? null;
}
