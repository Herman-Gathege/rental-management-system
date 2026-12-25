import { FiCalendar } from "react-icons/fi";

export default function DateInput({ value, onChange, ariaLabel, min, max }) {
  return (
    <div className="date-input-wrap">
      <FiCalendar className="date-input-icon" aria-hidden="true" />
      <input type="date" className="input date-input" value={value} onChange={onChange} aria-label={ariaLabel} min={min} max={max} />
    </div>
  );
}
