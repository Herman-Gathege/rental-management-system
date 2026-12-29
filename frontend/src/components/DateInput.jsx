// frontend/src/components/DateInput.jsx
//
// Date input with a calendar icon (Item E).
// Dec 2026: any other props (disabled, id, name, required…) are passed
// through to the <input>, so pages can keep their existing behaviour.
import { FiCalendar } from "react-icons/fi";

export default function DateInput({ value, onChange, ariaLabel, min, max, ...rest }) {
  return (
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
}
