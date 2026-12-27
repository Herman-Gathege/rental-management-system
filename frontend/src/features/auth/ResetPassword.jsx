//frontend/src/features/auth/ResetPassword.jsx
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import SEO from "../../components/SEO";
import AuthShell from "../../components/auth/AuthShell";
import { resetPassword } from "../../api/auth";

export default function ResetPassword() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token");

  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  if (!token) {
    return (
      <>
        <SEO
          title="Reset Password — AlphaOne Rental Property Management"
          description="Reset your AlphaOne account password using your reset token."
          canonical="https://alphaone.africa/reset-password"
          noindex
        />
        <AuthShell
          imageSrc="/password reset.jpeg"
          imageSide="left"
          heroTitle="Reset your password"
          heroSubtitle="Use the link sent to your email."
          activeTab="other"
        >
          <form className="auth-card card form-stack">
            <h2 className="text-center">Reset Password</h2>
            <div className="error-text">
              This reset link is invalid or incomplete.
            </div>
            <div style={{ marginTop: "1rem", textAlign: "center" }}>
              <Link to="/forgot-password" className="btn-link">
                Request a new reset link
              </Link>
            </div>
          </form>
        </AuthShell>
      </>
    );
  }

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    setSubmitting(true);

    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      setSubmitting(false);
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      setSubmitting(false);
      return;
    }

    try {
      await resetPassword(token, password);
      setSuccess(
        "Password updated. You can now sign in with your new password."
      );
    } catch (err) {
      if (err?.response?.status === 400) {
        setError("This reset link is invalid or has expired.");
      } else {
        setError(
          err?.response?.data?.detail || "Something went wrong. Please try again."
        );
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <SEO
        title="Reset Password — AlphaOne Rental Property Management"
        description="Reset your AlphaOne account password using your reset token."
        canonical="https://alphaone.africa/reset-password"
        noindex
      />
      <AuthShell
        imageSrc="/password reset.jpeg"
        imageSide="left"
        heroTitle="Reset your password"
        heroSubtitle="Use the link sent to your email."
        activeTab="other"
      >
        <form className="auth-card card form-stack" onSubmit={handleSubmit}>
          <h2 className="text-center">Reset Password</h2>

          {error && <div className="error-text">{error}</div>}
          {success && (
            <div style={{ marginTop: "1rem", textAlign: "center" }}>
              <div className="success-banner">{success}</div>
              <div style={{ marginTop: "1rem" }}>
                <Link to="/login" className="btn-link">
                  Back to login
                </Link>
              </div>
            </div>
          )}

          {!success && (
            <>
              <label htmlFor="reset-password">New password</label>
              <input
                id="reset-password"
                type={showPassword ? "text" : "password"}
                placeholder="New password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="input"
                autoComplete="new-password"
              />
              <button
                type="button"
                className="btn-link"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? "Hide" : "Show"}
              </button>

              <label htmlFor="reset-confirm">Confirm password</label>
              <input
                id="reset-confirm"
                type={showConfirmPassword ? "text" : "password"}
                placeholder="Confirm password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="input"
                autoComplete="new-password"
              />
              <button
                type="button"
                className="btn-link"
                onClick={() => setShowConfirmPassword((v) => !v)}
                aria-label={
                  showConfirmPassword ? "Hide password" : "Show password"
                }
              >
                {showConfirmPassword ? "Hide" : "Show"}
              </button>

              <button
                className="btn btn-primary"
                type="submit"
                disabled={submitting}
              >
                {submitting ? "Resetting…" : "Reset password"}
              </button>

              <div style={{ marginTop: "1rem", textAlign: "center" }}>
                <Link to="/login" className="btn-link">Back to login</Link>
              </div>
            </>
          )}
        </form>
      </AuthShell>
    </>
  );
}
