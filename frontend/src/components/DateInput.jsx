import { DatePicker } from "@mui/x-date-pickers";
import dayjs from "dayjs";

export default function DateInput({ value, onChange, ariaLabel, min, max, label, ...rest }) {
  return (
    <DatePicker
      label={label}
      value={value ? dayjs(value) : null}
      onChange={(v) =>
        onChange({ target: { value: v ? v.format("YYYY-MM-DD") : "" } })
      }
      minDate={min ? dayjs(min) : undefined}
      maxDate={max ? dayjs(max) : undefined}
      format="MM/DD/YYYY"
      slotProps={{
        textField: {
          size: "small",
          inputProps: ariaLabel ? { "aria-label": ariaLabel } : {},
          ...rest,
        },
      }}
    />
  );
}
