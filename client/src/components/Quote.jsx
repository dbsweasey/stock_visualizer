import "./Quote.css";

const format = (value) =>
  value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/**
 * Quote
 *
 * Current price, and how far it is above (green) or below (red) today's 9:30 ET open.
 * Before the open there is nothing to compare to, so only the price is shown.
 *
 * @param {object} candle the newest candle
 */
export default function Quote({ candle }) {
  if (!candle) return null;

  const price = candle.close;
  const open = candle.indicators?.day_open ?? null;

  return (
    <span className="quote">
      <span>{format(price)}</span>
      {open !== null && <Change price={price} open={open} />}
    </span>
  );
}

function Change({ price, open }) {
  // Rounded first, so that 0.00% is never shown as a gain or loss
  const percent = Number((((price - open) / open) * 100).toFixed(2));

  let sign = "";
  let direction = "flat";
  if (percent > 0) [sign, direction] = ["+", "up"];
  if (percent < 0) [sign, direction] = ["−", "down"];

  return (
    <span
      className={`quote__change quote__change--${direction}`}
      title={`Since today's open at ${format(open)} (first IEX trade from 9:30 ET)`}
    >
      {sign}
      {format(Math.abs(percent))}%
    </span>
  );
}
