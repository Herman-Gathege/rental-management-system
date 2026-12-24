//frontend/src/routes/ProtectedRoute.jsx
import { Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import SEO from "../components/SEO";

// `skipPhoneGate` is set on the /verify-phone route itself so the gate doesn't
// redirect it back onto itself (infinite loop). Everywhere else, an
// authenticated-but-unverified LANDLORD is sent to /verify-phone.
export default function ProtectedRoute({ children, allowedRoles, skipPhoneGate = false }) {
  const { user, loading } = useAuth();

  if (loading) return <p>Loading...</p>;

  if (!user) return <Navigate to="/login" />;

  // ⭐ D15B: email-verification gate. LANDLORD only — that's the role that
  // goes through the /auth/register flow. Access requires email_verified OR
  // phone_verified (legacy phone users stay unlocked). Non-landlords are
  // INVITED by a landlord (their user row has no phone/email verification
  // flow), so gating them here would trap them — skip them like before.
  if (
    !skipPhoneGate &&
    user.role === "LANDLORD" &&
    user.email_verified !== true &&
    user.phone_verified !== true
  ) {
    return <Navigate to="/verify-phone" />;
  }

  // ⭐ role-based protection
  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to="/dashboard" />; // redirect to decision layer
  }

  return (
    <>
      <SEO noindex />
      {children}
    </>
  );
}
