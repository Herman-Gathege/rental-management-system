// frontend/src/features/units/UnitDetail.jsx
//
// Unit detail page.
// Reached from the Units list "View" button, which passes the row's data via
// router state for an instant render, and also loaded directly by URL — e.g.
// the redirect after a tenant transfer. getUnit(id) returns occupancy, current
// tenant and property name, so a direct load shows the same details.
//
// Bundle 2 (Dec 2026): Lease history. Every lease ever held on this unit —
// current, ended, terminated, transferred — newest first, each linking to its
// lease page. After a transfer, the old unit shows the transferred lease here
// and the new unit shows the new one.
//
// Dec 2026 (Item A): breadcrumb + title via <PageHeader>; the crumb back to
// the list replaces the old back link.
// Dec 2026 (Item 7): "Delete" (landlord only). The server refuses a unit
// with lease history and says why.
// Dec 2026 (Item 9): shows the unit status (available / blocked / under
// repair) and whether it's frozen (left out of monthly billing).
// Dec 2026: shows the block reason, and that a blocked unit can't take a tenant.

import { useEffect, useState } from "react";
import { useParams, useLocation, useNavigate, Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { getUnit, deleteUnit } from "../../api/units";
import { getLeases } from "../../api/leases";
import PageHeader from "../../components/PageHeader";

const fmtDate = (v) => (v ? new Date(v).toLocaleDateString() : null);

const STATUS_LABEL = {
  active: "Active",
  ended: "Ended",
  terminated: "Terminated",
  transferred: "Transferred",
  pending_inspection: "Pending inspection",
};

export default function UnitDetail() {
  const { unitId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const isLandlord = user?.role === "LANDLORD";
  const passed = location.state?.unit || null;
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  const [unit, setUnit] = useState(passed);
  const [loading, setLoading] = useState(!passed);
  const [error, setError] = useState("");

  const [leases, setLeases] = useState([]);
  const [leasesLoading, setLeasesLoading] = useState(true);
  const [leasesError, setLeasesError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const data = await getUnit(unitId);
        if (!active) return;
        // Layer the canonical API fields over anything the list passed.
        setUnit((prev) => ({ ...(prev || {}), ...data }));
      } catch (err) {
        if (!active) return;
        if (!passed) setError(err.response?.data?.detail || "Failed to load unit");
      } finally {
        if (active) setLoading(false);
      }
    };
    const loadLeases = async () => {
      try {
        const data = await getLeases({ unit_id: unitId });
        if (!active) return;
        const sorted = [...data].sort((a, b) =>
          String(b.start_date || "").localeCompare(String(a.start_date || "")),
        );
        setLeases(sorted);
      } catch (err) {
        if (!active) return;
        setLeasesError(err.response?.data?.detail || "Failed to load lease history");
      } finally {
        if (active) setLeasesLoading(false);
      }
    };
    setLoading(!passed);
    setLeasesLoading(true);
    load();
    loadLeases();
    return () => {
      active = false;
    };
  }, [unitId]);

  const handleDelete = async () => {
    if (!window.confirm(`Delete unit ${unit.name}? This cannot be undone.`)) return;
    setDeleteError("");
    setDeleting(true);
    try {
      await deleteUnit(unitId);
      navigate("/owner/units");
    } catch (err) {
      setDeleteError(err.response?.data?.detail || "Failed to delete unit");
      setDeleting(false);
    }
  };

  if (loading) return <p>Loading unit...</p>;
  if (error) return <p className="error-text">{error}</p>;
  if (!unit) return <p className="text-muted">Unit not found.</p>;

  const rent =
    unit.rent_amount != null ? Number(unit.rent_amount).toLocaleString() : "—";
  const statusPill =
    unit.occupancy_status === "occupied" ? "status-ok" : "status-owed";

  return (
    <section className="properties-page">
      <PageHeader
        crumbs={[{ label: "Units", to: "/owner/units" }, { label: `Unit ${unit.name}` }]}
        title={`Unit ${unit.name}`}
        subtitle={unit.property_name || undefined}
        actions={
          <div className="flex gap-sm">
            <Link to={`/owner/units/${unitId}/edit`} className="btn btn-primary btn-sm">
              Edit
            </Link>
            {isLandlord && (
              <button className="btn btn-danger btn-sm" onClick={handleDelete} disabled={deleting}>
                {deleting ? "Deleting…" : "Delete"}
              </button>
            )}
          </div>
        }
      />

      {deleteError && <div className="error-text">{deleteError}</div>}

      <div className="card">
        <div className="property-info-grid">
          <div className="info-item">
            <label>Property</label>
            <span>{unit.property_name || "—"}</span>
          </div>
          <div className="info-item">
            <label>Rent (KES)</label>
            <span>{rent}</span>
          </div>
          <div className="info-item">
            <label>Status</label>
            <span>
              {unit.occupancy_status ? (
                <span className={`status-pill ${statusPill}`}>
                  {unit.occupancy_status}
                </span>
              ) : (
                "—"
              )}
            </span>
          </div>
          <div className="info-item">
            <label>Current Tenant</label>
            <span>{unit.tenant_name || "—"}</span>
          </div>
          <div className="info-item">
            <label>Unit Status</label>
            <span>
              {{ blocked: "Blocked", under_repair: "Under repair" }[unit.status] || "Available"}
              {unit.status_note && unit.status !== "available" ? ` — ${unit.status_note}` : ""}
              {(unit.status === "blocked" || unit.status === "under_repair") && (
                <div className="text-sm text-muted">Can't take a new tenant</div>
              )}
            </span>
          </div>
          <div className="info-item">
            <label>Billing</label>
            <span>
              {unit.is_frozen || unit.status === "blocked" || unit.status === "under_repair"
                ? "Not billed (blocked, under repair or frozen)"
                : "Billed monthly"}
            </span>
          </div>
        </div>
      </div>

      {/* ─── Lease history (Bundle 2) ─── */}
      <div className="card detail-card mt-md">
        <h3>Lease History</h3>
        {leasesLoading ? (
          <p className="text-sm text-muted">Loading lease history…</p>
        ) : leasesError ? (
          <p className="error-text">{leasesError}</p>
        ) : leases.length === 0 ? (
          <p className="text-sm text-muted">No leases on this unit yet.</p>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="staff-table">
              <thead>
                <tr>
                  <th>Tenant</th>
                  <th>Period</th>
                  <th>Rent (KES)</th>
                  <th>Status</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {leases.map((l) => (
                  <tr key={l.id}>
                    <td>
                      {l.tenant_name || "—"}
                      {l.transferred_from_lease_id && (
                        <div className="text-xs text-muted">Moved in by transfer</div>
                      )}
                      {l.status === "transferred" && (
                        <div className="text-xs text-muted">Moved to another unit</div>
                      )}
                    </td>
                    <td>
                      {fmtDate(l.start_date) || "—"} →{" "}
                      {fmtDate(l.end_date) || (l.status === "active" ? "present" : "—")}
                    </td>
                    <td>{Number(l.rent_amount || 0).toLocaleString()}</td>
                    <td>
                      <span className={`role-badge status-${l.status}`}>
                        {STATUS_LABEL[l.status] || l.status}
                      </span>
                    </td>
                    <td>
                      <Link to={`/owner/leases/${l.id}`} className="btn btn-secondary btn-sm">
                        View
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
