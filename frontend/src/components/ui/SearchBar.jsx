import { useRef } from "react";
import { FiSearch, FiX } from "react-icons/fi";

/**
 * Standardized search bar used across all tables and lists.
 *
 * Layout uses a flex container (not absolute positioning) so the leading
 * search icon and trailing clear (×) button stay locked at the exact same
 * position across every screen size. The clear button is always rendered
 * in its fixed slot (muted/disabled when empty, active when typing) so it
 * never pops in unexpectedly or shifts layout.
 */
export default function SearchBar({
  id,
  value = "",
  onChange,
  onClear,
  placeholder = "Search…",
  ariaLabel,
  className = "",
  style,
  inputProps = {},
}) {
  const inputRef = useRef(null);
  const hasValue = String(value).length > 0;

  const handleClear = () => {
    if (!hasValue) return;
    if (onClear) {
      onClear();
    } else if (onChange) {
      onChange({ target: { value: "" } });
    }
    inputRef.current?.focus();
  };

  const handleKeyDown = (e) => {
    if (e.key === "Escape" && hasValue) {
      e.preventDefault();
      handleClear();
    }
    inputProps.onKeyDown?.(e);
  };

  return (
    <div
      className={`search-bar ${hasValue ? "has-value" : ""} ${className}`.trim()}
      style={style}
    >
      <FiSearch className="search-bar-icon" size={16} aria-hidden="true" />
      <input
        {...inputProps}
        ref={inputRef}
        id={id}
        type="search"
        className="search-bar-input"
        placeholder={placeholder}
        aria-label={ariaLabel || placeholder}
        value={value}
        onChange={onChange}
        onKeyDown={handleKeyDown}
      />
      <button
        type="button"
        className="search-bar-clear"
        onClick={handleClear}
        disabled={!hasValue}
        tabIndex={hasValue ? 0 : -1}
        aria-label="Clear search"
        title={hasValue ? "Clear search" : undefined}
      >
        <FiX size={15} aria-hidden="true" />
      </button>
    </div>
  );
}
