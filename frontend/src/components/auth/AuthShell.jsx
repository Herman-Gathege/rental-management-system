//frontend\src\components\auth\AuthShell.jsx
import { useNavigate, Link } from "react-router-dom";
import { FiArrowLeft, FiHome } from "react-icons/fi";

export default function AuthShell({
  imageSrc,
  imageSide = "left",
  heroTitle = "AlphaOne",
  heroSubtitle = "",
  activeTab = "other",
  children,
}) {
  const navigate = useNavigate();
  const back = () => {
    if (window.history.length > 1) navigate(-1);
    else navigate("/");
  };

  const heroBg = imageSrc ? `url(${encodeURI(imageSrc)})` : undefined;

  return (
    <div className={`auth-shell auth-shell--hero-${imageSide}`}>
      <div className="auth-topbar">
        <button
          type="button"
          className="auth-back"
          onClick={back}
          aria-label="Go back"
        >
          <FiArrowLeft />
        </button>
        <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
          <Link to="/" className="auth-home-link">
            <FiHome size={14} aria-hidden="true" /> Home
          </Link>
          <div className="auth-tabs">
            <Link
              to="/register"
              className={`auth-tab ${activeTab === "register" ? "active" : ""}`}
            >
              Register
            </Link>
            <Link
              to="/login"
              className={`auth-tab ${activeTab === "login" ? "active" : ""}`}
            >
              Login
            </Link>
          </div>
        </div>
      </div>

      <div className="auth-hero" style={{ backgroundImage: heroBg }}>
        <div className="auth-hero-overlay">
          <h1 className="auth-hero-title">{heroTitle}</h1>
          {heroSubtitle && <p className="auth-hero-subtitle">{heroSubtitle}</p>}
        </div>
      </div>

      <div className="auth-form-col">{children}</div>
    </div>
  );
}
