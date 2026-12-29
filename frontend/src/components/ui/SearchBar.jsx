import { useRef } from "react";
import { FiSearch, FiX } from "react-icons/fi";
import { TextField, InputAdornment, IconButton } from "@mui/material";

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
    <TextField
      id={id}
      type="search"
      size="small"
      value={value}
      onChange={onChange}
      placeholder={placeholder}
      aria-label={ariaLabel || placeholder}
      className={className}
      style={style}
      inputRef={inputRef}
      onKeyDown={handleKeyDown}
      InputProps={{
        startAdornment: (
          <InputAdornment position="start">
            <FiSearch size={16} aria-hidden="true" />
          </InputAdornment>
        ),
        endAdornment: (
          <InputAdornment position="end">
            <IconButton
              size="small"
              onClick={handleClear}
              disabled={!hasValue}
              aria-label="Clear search"
              tabIndex={hasValue ? 0 : -1}
            >
              <FiX size={15} aria-hidden="true" />
            </IconButton>
          </InputAdornment>
        ),
        inputProps: { ...inputProps, "aria-label": ariaLabel || placeholder },
      }}
    />
  );
}
