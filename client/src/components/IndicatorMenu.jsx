import { INDICATORS } from "../indicators/definitions";
import "./Indicators.css";

/**
 * IndicatorMenu
 *
 * Row of toggles, one per indicator.
 *
 * @param {string[]} enabled indicator ids
 * @param {(id: string)=>void} onToggle
 */
export default function IndicatorMenu({ enabled, onToggle }) {
  return (
    <div className="indicator-menu" role="group" aria-label="Indicators">
      {INDICATORS.map(({ id, label, title }) => (
        <button
          key={id}
          className="indicator-menu__chip"
          aria-pressed={enabled.includes(id)}
          title={title}
          onClick={() => onToggle(id)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
