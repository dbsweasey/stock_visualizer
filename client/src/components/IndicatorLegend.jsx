import { INDICATORS, getValue } from "../indicators/definitions";
import "./Indicators.css";

function formatValue(value, digits = 2, suffix = "") {
  if (value === null) return "–";
  return (
    value.toLocaleString("en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }) + suffix
  );
}

/**
 * IndicatorLegend
 *
 * Current values of the enabled indicators. A dash means there is not enough data yet,
 * or that the market is closed (VWAP, opening range).
 *
 * @param {object|null} candle the candle to show values of
 * @param {string[]} enabled indicator ids
 */
export default function IndicatorLegend({ candle, enabled }) {
  const shown = INDICATORS.filter((i) => enabled.includes(i.id));

  return (
    <div className="indicator-legend">
      {shown.map(({ id, label, legend }) => (
        <span key={id} className="indicator-legend__item">
          <span className="indicator-legend__label">{label}</span>
          {legend.map(({ key, name, color, digits, suffix }) => (
            <span key={key} className="indicator-legend__value">
              {color && (
                <span className="indicator-legend__swatch" style={{ background: color }} />
              )}
              {name && <span className="indicator-legend__label">{name}</span>}
              {formatValue(candle && getValue(candle, key), digits, suffix)}
            </span>
          ))}
        </span>
      ))}
    </div>
  );
}
