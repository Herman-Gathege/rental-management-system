// frontend/src/features/settings/NotificationSettings.jsx
//
// Dec 2026: landlord email alerts.
//   - "Email me my alerts": every alert in the bell is also emailed to the
//     landlord's sign-up email (on by default).
//   - "Organization notification email" (optional): another inbox, e.g.
//     info@company.co.ke, that gets a copy of the same alerts.
// The bell keeps working either way.
import { useEffect, useState } from "react";
import PageHeader from "../../components/PageHeader";
import {
  getNotificationSettings,
  updateNotificationSettings,
} from "../../api/organizations";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export default function NotificationSettings() {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");

  const [landlordEmail, setLandlordEmail] = useState("");
  const [alertsOn, setAlertsOn] = useState(true);
  const [orgEmail, setOrgEmail] = useState("");

  const load = (data) => {
    setLandlordEmail(data.landlord_email || "");
    setAlertsOn(data.landlord_email_alerts !== false);
    setOrgEmail(data.notification_email || "");
  };

  useEffect(() => {
    (async () => {
      try {
        load(await getNotificationSettings());
      } catch (err) {
        setError(err.response?.data?.detail || "Failed to load notification settings");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const trimmed = orgEmail.trim();
  const emailInvalid = trimmed !== "" && !EMAIL_RE.test(trimmed);

  const handleSave = async (e) => {
    e.preventDefault();
    if (emailInvalid) return;
    setSaving(true);
    setError("");
    setSaved("");
    try {
      load(
        await updateNotificationSettings({
          landlord_email_alerts: alertsOn,
          notification_email: trimmed,
        })
      );
      setSaved("Notification settings saved.");
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to save notification settings");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="properties-page">
      <PageHeader
        crumbs={[{ label: "Settings", to: "/owner/settings" }, { label: "Notifications" }]}
        title="Notifications"
        subtitle="Get your alerts by email as well as in the bell."
      />

      {error && <div className="error-text">{error}</div>}

      {loading ? (
        <div className="card">
          <p className="text-muted">Loading…</p>
        </div>
      ) : (
        <form className="card checklist-add-card" onSubmit={handleSave}>
          <h3>Email alerts</h3>

          <div className="form-group">
            <label
              htmlFor="landlord_email_alerts"
              style={{ display: "flex", alignItems: "flex-start", gap: 10, cursor: "pointer" }}
            >
              <input
                id="landlord_email_alerts"
                type="checkbox"
                checked={alertsOn}
                onChange={(e) => setAlertsOn(e.target.checked)}
                style={{ width: 18, height: 18, marginTop: 2, flexShrink: 0 }}
              />
              <span>
                <strong>Email me my alerts</strong>
                <br />
                <span className="text-sm text-muted">
                  Every alert in your bell is also sent to{" "}
                  <strong>{landlordEmail || "your sign-up email"}</strong>.
                </span>
              </span>
            </label>
          </div>

          <div className="form-group">
            <label htmlFor="notification_email">
              Organization notification email (optional)
            </label>
            <input
              id="notification_email"
              type="email"
              className="input"
              placeholder="e.g. info@yourcompany.co.ke"
              maxLength={254}
              value={orgEmail}
              onChange={(e) => setOrgEmail(e.target.value)}
              aria-invalid={emailInvalid}
            />
            {emailInvalid ? (
              <p className="error-text text-sm">Enter a valid email address.</p>
            ) : (
              <p className="text-sm text-muted">
                This inbox gets a copy of the same alerts. Leave it empty if you don't need one.
              </p>
            )}
          </div>

          {saved && (
            <p className="text-sm" style={{ color: "#16a34a" }}>
              {saved}
            </p>
          )}

          <div>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={saving || emailInvalid}
              style={{ width: "auto" }}
            >
              {saving ? "Saving…" : "Save"}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
