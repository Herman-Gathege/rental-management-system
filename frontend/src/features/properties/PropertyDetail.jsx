// frontend/src/features/properties/PropertyDetail.jsx
// Dec 2026 (Item A): breadcrumb + title via <PageHeader>; the crumb back to
// the list replaces the old back link.
// Dec 2026 (Item 7): "Delete property" (landlord only). The server refuses a
// property that still has units and says why.
// Dec 2026: "Edit property" (landlord only) opens the existing edit page, and
// an "Optional deposits" card shows which deposits this property offers.

import { useEffect, useState } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import {
  getProperty,
  deleteProperty,
  assignManager,
  removeManager,
  assignFinance,
  removeFinance,
} from "../../api/properties";
import { getMyOrganization } from "../../api/organizations";
import PageHeader from "../../components/PageHeader";
// import "./Properties.css";

const DEPOSIT_SWITCHES = [
  { key: "offers_water_deposit", label: "Water deposit" },
  { key: "offers_garbage_deposit", label: "Garbage deposit" },
  { key: "offers_electricity_deposit", label: "Electricity deposit" },
  { key: "offers_service_charge_deposit", label: "Service charge deposit" },
];

export default function PropertyDetail() {
  const { propertyId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const isLandlord = user?.role === "LANDLORD";
  const [deleting, setDeleting] = useState(false);

  const [property, setProperty] = useState(null);
  const [orgMembers, setOrgMembers] = useState([]);
  const [financeMembers, setFinanceMembers] = useState([]);
  const [selectedUserId, setSelectedUserId] = useState("");
  const [selectedFinanceId, setSelectedFinanceId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const fetchData = async () => {
    try {
      setLoading(true);
      const [propData, orgData] = await Promise.all([
        getProperty(propertyId),
        getMyOrganization(),
      ]);

      setProperty(propData);

      // Property managers not already assigned.
      const assignedPmIds = (propData.managers || []).map((m) => m.user_id);
      setOrgMembers(
        orgData.members.filter(
          (m) =>
            m.role === "PROPERTY_MANAGER" && !assignedPmIds.includes(m.user_id)
        )
      );

      // Finance members not already assigned.
      const assignedFinIds = (propData.finance_managers || []).map(
        (m) => m.user_id
      );
      setFinanceMembers(
        orgData.members.filter(
          (m) => m.role === "FINANCE" && !assignedFinIds.includes(m.user_id)
        )
      );
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load property");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [propertyId]);

  const handleAssign = async () => {
    if (!selectedUserId) return;
    setError("");
    try {
      await assignManager(propertyId, selectedUserId);
      setSuccess("Manager assigned!");
      setSelectedUserId("");
      await fetchData();
      setTimeout(() => setSuccess(""), 3000);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to assign manager");
    }
  };

  const handleRemove = async (userId) => {
    setError("");
    try {
      await removeManager(propertyId, userId);
      setSuccess("Manager removed");
      await fetchData();
      setTimeout(() => setSuccess(""), 3000);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to remove manager");
    }
  };

  const handleAssignFinance = async () => {
    if (!selectedFinanceId) return;
    setError("");
    try {
      await assignFinance(propertyId, selectedFinanceId);
      setSuccess("Finance manager assigned!");
      setSelectedFinanceId("");
      await fetchData();
      setTimeout(() => setSuccess(""), 3000);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to assign finance manager");
    }
  };

  const handleRemoveFinance = async (userId) => {
    setError("");
    try {
      await removeFinance(propertyId, userId);
      setSuccess("Finance manager removed");
      await fetchData();
      setTimeout(() => setSuccess(""), 3000);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to remove finance manager");
    }
  };

  const handleDeleteProperty = async () => {
    if (!window.confirm(`Delete ${property.name}? This cannot be undone.`)) return;
    setError("");
    setDeleting(true);
    try {
      await deleteProperty(propertyId);
      navigate("/owner/properties");
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to delete property");
      setDeleting(false);
    }
  };

  if (loading) return <p>Loading...</p>;
  if (error && !property) return <p className="error-text">{error}</p>;

  return (
    <section className="property-detail">
      <PageHeader
        crumbs={[{ label: "Properties", to: "/owner/properties" }, { label: property.name }]}
        title={property.name}
        actions={
          isLandlord ? (
            <div className="flex gap-sm">
              <Link
                to={`/owner/properties/${propertyId}/edit`}
                className="btn btn-primary btn-sm"
              >
                Edit property
              </Link>
              <button
                className="btn btn-danger btn-sm"
                onClick={handleDeleteProperty}
                disabled={deleting}
              >
                {deleting ? "Deleting…" : "Delete property"}
              </button>
            </div>
          ) : undefined
        }
      />

      {success && <div className="success-banner">{success}</div>}
      {error && <div className="error-text">{error}</div>}

      {/* Property Info */}
      <div className="card">
        <div className="property-info-grid">
          <div className="info-item">
            <label>Address</label>
            <span>{property.address}</span>
          </div>
          <div className="info-item">
            <label>City</label>
            <span>{property.city}</span>
          </div>
          <div className="info-item">
            <label>Country</label>
            <span>{property.country}</span>
          </div>
          <div className="info-item">
            <label>Created</label>
            <span>{new Date(property.created_at).toLocaleDateString()}</span>
          </div>
        </div>
      </div>

      {/* Optional deposits (Bundle 3 switches, edited on the edit page) */}
      <div className="card mt-md">
        <div className="flex items-center justify-between">
          <h3>Optional Deposits</h3>
          {isLandlord && (
            <Link to={`/owner/properties/${propertyId}/edit`} className="btn-link">
              Change
            </Link>
          )}
        </div>
        <p className="text-sm text-muted">
          The base deposit is always charged. These extra deposits appear on
          new leases at this property when switched on.
        </p>
        <div className="flex gap-sm flex-wrap mt-sm">
          {DEPOSIT_SWITCHES.map((d) => (
            <span
              key={d.key}
              className={`status-pill ${property[d.key] ? "status-ok" : "status-paid"}`}
            >
              {d.label}: {property[d.key] ? "On" : "Off"}
            </span>
          ))}
        </div>
      </div>

      {/* Managers */}
      <div className="card managers-section">
        <h3>Assigned Managers</h3>

        {(property.managers || []).length === 0 ? (
          <p className="text-muted">No managers assigned yet.</p>
        ) : (
          property.managers.map((mgr) => (
            <div key={mgr.user_id} className="manager-row">
              <span>{mgr.email}</span>
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => handleRemove(mgr.user_id)}
              >
                Remove
              </button>
            </div>
          ))
        )}

        {/* Assign new manager */}
        {orgMembers.length > 0 && (
          <div className="assign-form">
            <select
              value={selectedUserId}
              onChange={(e) => setSelectedUserId(e.target.value)}
            >
              <option value="">Select a manager...</option>
              {orgMembers.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.email}
                </option>
              ))}
            </select>
            <button
              className="btn btn-primary btn-sm"
              onClick={handleAssign}
              disabled={!selectedUserId}
            >
              Assign
            </button>
          </div>
        )}

        {orgMembers.length === 0 && (property.managers || []).length === 0 && (
          <p className="text-sm text-muted">
            Invite a property manager to your organization first, then assign
            them here.
          </p>
        )}
      </div>

      {/* Finance Managers */}
      <div className="card managers-section">
        <h3>Assigned Finance Managers</h3>

        {(property.finance_managers || []).length === 0 ? (
          <p className="text-muted">No finance managers assigned yet.</p>
        ) : (
          property.finance_managers.map((fm) => (
            <div key={fm.user_id} className="manager-row">
              <span>{fm.email}</span>
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => handleRemoveFinance(fm.user_id)}
              >
                Remove
              </button>
            </div>
          ))
        )}

        {/* Assign new finance manager */}
        {financeMembers.length > 0 && (
          <div className="assign-form">
            <select
              value={selectedFinanceId}
              onChange={(e) => setSelectedFinanceId(e.target.value)}
            >
              <option value="">Select a finance manager...</option>
              {financeMembers.map((m) => (
                <option key={m.user_id} value={m.user_id}>
                  {m.email}
                </option>
              ))}
            </select>
            <button
              className="btn btn-primary btn-sm"
              onClick={handleAssignFinance}
              disabled={!selectedFinanceId}
            >
              Assign
            </button>
          </div>
        )}

        {financeMembers.length === 0 &&
          (property.finance_managers || []).length === 0 && (
            <p className="text-sm text-muted">
              Invite a finance manager (FINANCE role) to your organization
              first, then assign them here.
            </p>
          )}
      </div>
    </section>
  );
}
