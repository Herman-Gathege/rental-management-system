//frontend/src/features/auth/ForgotPassword.jsx
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import SEO from "../../components/SEO";
import PublicNavbar from "../../components/public/PublicNavbar";
import { forgotPassword } from "../../api/auth";

export default function ForgotPassword() {
  const { login } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    setSubmitting(true);
    try {
      await forgotPassword(email);
      setSuccess(
        "If an account exists for this email, a reset link has been sent."
      );
    } catch (err) {
      // Anti-enumeration: never leak whether the email exists
      if (err?.response?.status === 404) {
        setSuccess(
          "If an account exists for this email, a reset link has been sent."
        );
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
        title="Forgot Password — AlphaOne Rental Property Management"
        description="Reset your AlphaOne account password. A reset link will be sent to your email."
        canonical="https://alphaone.africa/forgot-password"
        noindex
      />
      <PublicNavbar />
      <div className="auth-page">
        <form className="auth-card card form-stack" onSubmit={handleSubmit}>
          <h2 className="text-center">Forgot Password</h2>

          {error && <div className="error-text">{error}</div>}
          {success && <div className="success-banner">{success}</div>}

          <label htmlFor="forgot-email">Email</label>
          <input
            id="forgot-email"
            type="email"
            placeholder="Email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="input"
            autoComplete="email"
          />

          <button
            className="btn btn-primary"
            type="submit"
            disabled={submitting}
          >
            {submitting ? "Sending…" : "Send reset link"}
          </button>

          <div style={{ marginTop: "1rem", textAlign: "center" }}>
            <Link to="/login" className="btn-link">Back to login</Link>
          </div>
        </form>
      </div>
    </>
  );
}
