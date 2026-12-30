// frontend/src/components/auth/PasswordField.jsx
//
// Password input with a show / hide eye button inside the field. Used on the
// landlord sign-up and the invite page (property managers, finance, tenants)
// so both behave the same. Any other props (id, placeholder, autoComplete,
// required…) go straight to the <input>.
import { useState } from "react";
import { FiEye, FiEyeOff } from "react-icons/fi";

export default function PasswordField({ value, onChange, className = "input", style, ...rest }) {
  const [visible, setVisible] = useState(false);

  return (
    <div style={{ position: "relative", width: "100%" }}>
      <input
        {...rest}
        className={className}
        type={visible ? "text" : "password"}
        value={value}
        onChange={onChange}
        style={{ ...style, paddingRight: 44 }}
      />
      <button
        type="button"
        onClick={() => setVisible((v) => !v)}
        aria-label={visible ? "Hide password" : "Show password"}
        aria-pressed={visible}
        title={visible ? "Hide password" : "Show password"}
        style={{
          position: "absolute",
          right: 8,
          top: "50%",
          transform: "translateY(-50%)",
          background: "none",
          border: "none",
          padding: 6,
          cursor: "pointer",
          color: "#6b7280",
          display: "flex",
          alignItems: "center",
        }}
      >
        {visible ? <FiEyeOff size={18} aria-hidden="true" /> : <FiEye size={18} aria-hidden="true" />}
      </button>
    </div>
  );
}
