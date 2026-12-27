//frontend/src/features/auth/Login.jsx
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import SEO from "../../components/SEO";
import PublicNavbar from "../../components/public/PublicNavbar";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const sessionExpired = searchParams.get("session") === "expired";

  const [form, setForm] = useState({
    email: "",
    password: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(form.email, form.password);
      navigate("/dashboard");
    } catch (err) {
      setError(err?.response?.data?.detail || "Login failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <SEO
        title="Login — AlphaOne Rental Property Management"
        description="Sign in to your AlphaOne account to manage rental properties, track rent, and streamline tenant operations across Kenya and East Africa."
        canonical="https://alphaone.africa/login"
        noindex
      />
      <PublicNavbar />
      <div className="auth-page">
      <form className="auth-card card form-stack" onSubmit={handleSubmit}>
        <h2 className="text-center">Login</h2>
        {sessionExpired && (
          <p className="text-center" style={{ color: "#b91c1c" }}>
            Your session expired. Please sign in again.
          </p>
        )}

        {error && <div className="error-text">{error}</div>}

        <label htmlFor="login-email">Email</label>
        <input
          id="login-email"
          type="email"
          placeholder="Email"
          required
          value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
          className="input"
          autoComplete="email"
        />

        <label htmlFor="login-password">Password</label>
        <input
          id="login-password"
          type={showPassword ? "text" : "password"}
          placeholder="Password"
          required
          value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
          className="input"
          autoComplete="current-password"
        />
        <button
          type="button"
          className="btn-link"
          onClick={() => setShowPassword(v => !v)}
          aria-label={showPassword ? "Hide password" : "Show password"}
        >
          {showPassword ? "Hide" : "Show"}
        </button>

        <button className="btn btn-primary" type="submit" disabled={submitting}>
          {submitting ? "Signing in…" : "Login"}
        </button>
        <div style={{ marginTop: "1rem", textAlign: "center" }}>
          <Link to="/forgot-password" className="btn-link">Forgot password?</Link>
          <span className="text-muted" style={{ margin: "0 0.5rem" }}> · </span>
          <Link to="/register" className="btn-link">Don't have an account? Register</Link>
        </div>
      </form>
    </div>
    </>
  );
}