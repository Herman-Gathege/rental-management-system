// frontend/src/components/DateInput.jsx
//
// Date input with a calendar icon (Item E).
// Dec 2026: any other props (disabled, id, name, required…) are passed
// through to the <input>, so pages can keep their existing behaviour.
import { FiCalendar } from "react-icons/fi";

export default function DateInput({ value, onChange, ariaLabel, min, max, label, ...rest }) {
  const inner = (
    <div className="date-input-wrap">
      <FiCalendar className="date-input-icon" aria-hidden="true" />
      <input
        type="date"
        className="input date-input"
        value={value}
        onChange={onChange}
        aria-label={ariaLabel}
        min={min}
        max={max}
        {...rest}
      />
    </div>
  );
  if (!label) return inner;
  return (
    <label className="date-input-field">
      <span className="date-input-label">{label}</span>
      {inner}
    </label>
  );
}
