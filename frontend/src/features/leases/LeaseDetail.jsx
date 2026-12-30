// frontend/src/features/leases/LeaseDetail.jsx
// Dec 2026: file links go through fileUrl() so links saved with localhost
// open on the live site.
// Dec 2026: in the transfer dialog, vacant units that are Blocked or Under
// repair are shown greyed out with the reason and can't be picked.
//
// Bundle 2 (Dec 2026) — transfer a tenant between units:
//   - "Transfer to another unit" card for Landlord + Property Manager on an
//     active lease. Opens a dialog listing vacant units in the same property,
//     with rent pre-filled from the chosen unit and a transfer date (today by
//     default, can be earlier, never later). The server does the whole move
//     in one transaction; on success the landlord lands on the new unit's
//     page, a property manager on the new lease.
//   - Banners linking a transferred lease to the lease that replaced it, and
//     a new lease back to the one it came from.
//
// Bundle 3 (Dec 2026) — optional deposits:
//   - "Deposits" card listing the base deposit and any optional water /
//     garbage / electricity / service-charge deposits on this lease.
//   - Landlord + Property Manager can change or clear the optional ones on an
//     active lease. The server refuses going below what's already been paid.
//
// Dec 2026 (Item A): breadcrumb + title via <PageHeader>; the crumb back to
// the list replaces the old back link.
import { useState, useEffect } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import Modal from "../../components/Modal";
import PageHeader from "../../components/PageHeader";
import {
  getLease,
  initiateMoveIn,
  initiateMoveOut,
  uploadSignedLease,
  transferLease,
  updateLease,
} from "../../api/leases";
import { getUnits } from "../../api/units";
import { fileUrl } from "../../utils/fileUrl";

// Today's date as YYYY-MM-DD in the user's own timezone (toISOString would
// give the UTC date, which is yesterday for Kenyan users before 3am).
const todayLocal = () => {
  const d = new Date();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
};

const money = (v) => `KES ${Number(v || 0).toLocaleString()}`;

/* ─── Deposits card (Bundle 3) ────────────────────────────────────── */

const OPTIONAL_DEPOSITS = [
  { kind: "water", field: "water_deposit", switch: "offers_water_deposit", label: "Water deposit" },
  { kind: "garbage", field: "garbage_deposit", switch: "offers_garbage_deposit", label: "Garbage deposit" },
  { kind: "electricity", field: "electricity_deposit", switch: "offers_electricity_deposit", label: "Electricity deposit" },
  { kind: "service_charge", field: "service_charge_deposit", switch: "offers_service_charge_deposit", label: "Service charge deposit" },
];

const blankIfNull = (v) => (v === null || v === undefined ? "" : String(v));
const numOrNull = (v) => (v === "" || v === null || v === undefined ? null : Number(v));

function DepositsCard({ lease, canEdit, onSaved }) {
  const settings = lease.deposit_settings || {};
  // Show a deposit if the property offers it, or if this lease already has it
  // (the switch may have been turned off after the lease was created).
  const visible = OPTIONAL_DEPOSITS.filter(
    (d) => settings[d.switch] || (lease[d.field] !== null && lease[d.field] !== undefined),
  );

  const initial = () => ({
    water_deposit_rate: blankIfNull(lease.water_deposit_rate),
    water_deposit_basis: blankIfNull(lease.water_deposit_basis),
    garbage_deposit: blankIfNull(lease.garbage_deposit),
    electricity_deposit: blankIfNull(lease.electricity_deposit),
    service_charge_deposit: blankIfNull(lease.service_charge_deposit),
  });

  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState(initial);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setForm(initial());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lease]);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const waterRate = numOrNull(form.water_deposit_rate);
  const waterBasis = numOrNull(form.water_deposit_basis);
  const waterAmount = waterRate > 0 && waterBasis > 0 ? waterRate * waterBasis : null;

  // Only send what changed, so untouched deposits are left alone.
  const buildPayload = () => {
    const p = {};
    if (
      numOrNull(form.water_deposit_rate) !== numOrNull(lease.water_deposit_rate) ||
      numOrNull(form.water_deposit_basis) !== numOrNull(lease.water_deposit_basis)
    ) {
      p.water_deposit_rate = numOrNull(form.water_deposit_rate);
      p.water_deposit_basis = numOrNull(form.water_deposit_basis);
    }
    ["garbage_deposit", "electricity_deposit", "service_charge_deposit"].forEach((k) => {
      if (numOrNull(form[k]) !== numOrNull(lease[k])) p[k] = numOrNull(form[k]);
    });
    return p;
  };

  const validate = () => {
    const vals = Object.values(form).map(numOrNull).filter((v) => v !== null);
    if (vals.some((v) => Number.isNaN(v))) return "Deposit amounts must be numbers.";
    if (vals.some((v) => v < 0)) return "Deposit amounts can't be negative.";
    if ((waterRate > 0) !== (waterBasis > 0) && (waterRate || waterBasis)) {
      return "Water deposit needs both a rate and a basis, or leave both blank.";
    }
    return "";
  };

  const handleSave = async () => {
    const msg = validate();
    if (msg) {
      setError(msg);
      return;
    }
    const payload = buildPayload();
    if (Object.keys(payload).length === 0) {
      setEditing(false);
      return;
    }
    setSaving(true);
    setError("");
    try {
      await updateLease(lease.id, payload);
      setEditing(false);
      onSaved && onSaved();
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to update deposits");
    } finally {
      setSaving(false);
    }
  };

  const canEditHere = canEdit && lease.status === "active" && visible.length > 0;

  return (
    <div className="card detail-card">
      <div className="flex items-center justify-between">
        <h3>Deposits</h3>
        {canEditHere && !editing && (
          <button className="btn btn-secondary btn-sm" onClick={() => setEditing(true)}>
            Edit optional deposits
          </button>
        )}
      </div>

      {error && <div className="error-text">{error}</div>}

      {!editing ? (
        <table className="properties-table mt-sm">
          <tbody>
            <tr>
              <td>Base deposit</td>
              <td className="text-bold">{money(lease.deposit_amount)}</td>
            </tr>
            {visible.map((d) => (
              <tr key={d.kind}>
                <td>
                  {d.label}
                  {d.kind === "water" && lease.water_deposit_rate != null && (
                    <div className="text-sm text-muted">
                      {money(lease.water_deposit_rate)} per unit × {Number(lease.water_deposit_basis).toLocaleString()}
                    </div>
                  )}
                </td>
                <td className="text-bold">
                  {lease[d.field] != null ? money(lease[d.field]) : <span className="text-muted">Not charged</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="mt-sm">
          {visible.some((d) => d.kind === "water") && (
            <div className="form-group">
              <label>Water deposit</label>
              <div className="two-col">
                <input
                  className="input"
                  type="number"
                  min="0"
                  placeholder="Rate per unit (KES)"
                  value={form.water_deposit_rate}
                  onChange={set("water_deposit_rate")}
                />
                <input
                  className="input"
                  type="number"
                  min="0"
                  placeholder="Basis (units)"
                  value={form.water_deposit_basis}
                  onChange={set("water_deposit_basis")}
                />
              </div>
              <p className="text-sm text-muted">
                {waterAmount ? `Water deposit: ${money(waterAmount)}` : "Leave both blank for no water deposit."}
              </p>
            </div>
          )}
          {visible
            .filter((d) => d.kind !== "water")
            .map((d) => (
              <div className="form-group" key={d.kind}>
                <label>{d.label} (KES)</label>
                <input
                  className="input"
                  type="number"
                  min="0"
                  placeholder="Blank = not charged"
                  value={form[d.field]}
                  onChange={set(d.field)}
                />
              </div>
            ))}
          <p className="text-sm text-muted">
            Clearing a deposit removes its charge only if nothing has been paid
            on it. A deposit can't be lowered below what has already been paid.
          </p>
          <div className="flex gap-sm mt-md">
            <button className="btn btn-primary" onClick={handleSave} disabled={saving}>
              {saving ? "Saving..." : "Save deposits"}
            </button>
            <button
              className="btn btn-secondary"
              type="button"
              onClick={() => {
                setForm(initial());
                setError("");
                setEditing(false);
              }}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

/* ─── Transfer dialog ─────────────────────────────────────────────── */

function TransferDialog({ lease, onClose, onDone }) {
  const [units, setUnits] = useState([]);
  const [loadingUnits, setLoadingUnits] = useState(true);
  const [targetUnitId, setTargetUnitId] = useState("");
  const [rent, setRent] = useState("");
  const [effectiveDate, setEffectiveDate] = useState(todayLocal());
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const load = async () => {
      try {
        const all = await getUnits(lease.property_id);
        // Vacant, active units in the same property, excluding the current one.
        setUnits(
          all.filter(
            (u) =>
              u.occupancy_status === "vacant" &&
              u.is_active !== false &&
              u.id !== lease.unit_id,
          ),
        );
      } catch (err) {
        setError(err.response?.data?.detail || "Could not load units");
      } finally {
        setLoadingUnits(false);
      }
    };
    load();
  }, [lease.property_id, lease.unit_id]);

  const target = units.find((u) => u.id === targetUnitId);

  const handleUnitChange = (e) => {
    const id = e.target.value;
    setTargetUnitId(id);
    setConfirmed(false);
    const u = units.find((x) => x.id === id);
    setRent(u ? String(u.rent_amount) : "");
  };

  const rentNumber = parseFloat(rent);
  const today = todayLocal();
  const dateOk =
    effectiveDate &&
    effectiveDate <= today &&
    (!lease.start_date || effectiveDate >= String(lease.start_date).slice(0, 10));
  const canSubmit =
    !!target && rentNumber > 0 && dateOk && confirmed && !submitting;

  const handleSubmit = async () => {
    if (!canSubmit) return;
    setSubmitting(true);
    setError("");
    try {
      const res = await transferLease(lease.id, {
        target_unit_id: targetUnitId,
        rent_amount: rentNumber,
        effective_date: effectiveDate,
      });
      onDone(res);
    } catch (err) {
      setError(err.response?.data?.detail || "Transfer failed. Nothing was changed.");
      setSubmitting(false);
    }
  };

  return (
    <Modal
      title={`Transfer ${lease.tenant_name} to another unit`}
      onClose={onClose}
      disabledClose={submitting}
    >
        <p className="text-sm text-muted">
          Currently in unit <strong>{lease.unit_name}</strong>, {lease.property_name}.
          The tenancy continues: balance and deposit carry over unchanged, and
          both units keep their lease history.
        </p>

        <div className="form-group mt-md">
          <label htmlFor="transfer-unit">New unit</label>
          {loadingUnits ? (
            <p className="text-sm text-muted">Loading vacant units…</p>
          ) : units.length === 0 ? (
            <p className="text-sm text-muted">
              No vacant units in {lease.property_name}. Free up a unit first.
            </p>
          ) : (
            <select
              id="transfer-unit"
              className="input"
              value={targetUnitId}
              onChange={handleUnitChange}
              disabled={submitting}
            >
              <option value="">Select a vacant unit…</option>
              {units.map((u) => {
                const block = { blocked: "Blocked", under_repair: "Under repair" }[u.status];
                return block ? (
                  <option key={u.id} value={u.id} disabled>
                    {u.name} — {block}
                    {u.status_note ? ` (${u.status_note})` : ""}
                  </option>
                ) : (
                  <option key={u.id} value={u.id}>
                    {u.name} — {money(u.rent_amount)}/mo
                  </option>
                );
              })}
            </select>
          )}
        </div>

        <div className="two-col">
          <div className="form-group">
            <label htmlFor="transfer-rent">Monthly rent on new unit (KES)</label>
            <input
              id="transfer-rent"
              className="input"
              type="number"
              min="1"
              value={rent}
              onChange={(e) => {
                setRent(e.target.value);
                setConfirmed(false);
              }}
              disabled={!target || submitting}
            />
          </div>
          <div className="form-group">
            <label htmlFor="transfer-date">Transfer date</label>
            <input
              id="transfer-date"
              className="input"
              type="date"
              value={effectiveDate}
              max={today}
              min={lease.start_date ? String(lease.start_date).slice(0, 10) : undefined}
              onChange={(e) => {
                setEffectiveDate(e.target.value);
                setConfirmed(false);
              }}
              disabled={submitting}
            />
          </div>
        </div>

        {target && rentNumber > 0 && dateOk && (
          <div className="info-banner-warning mt-sm" style={{ padding: "0.75rem 1rem" }}>
            <div className="text-sm">
              <div>
                <strong>Unit:</strong> {lease.unit_name} → {target.name}
              </div>
              <div>
                <strong>Rent:</strong> {money(lease.rent_amount)} → {money(rentNumber)}
              </div>
              <div>
                <strong>Date:</strong> {effectiveDate}
              </div>
              <div>
                <strong>Deposit:</strong> {money(lease.deposit_amount)} carries over
                {lease.deposit_outstanding ? " (still unpaid)" : ""}. No new deposit is charged.
              </div>
              <div className="mt-xs text-muted">
                This month's rent stays on unit {lease.unit_name}. Unit {target.name} is
                billed from next month. No message is sent to the tenant.
              </div>
            </div>
            <label className="flex items-center gap-sm mt-sm text-sm">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(e) => setConfirmed(e.target.checked)}
                disabled={submitting}
              />
              <span>I've checked these details. Transfer the tenant.</span>
            </label>
          </div>
        )}

        {!dateOk && effectiveDate && (
          <p className="error-text mt-sm">
            The transfer date must be between the lease start and today.
          </p>
        )}
        {error && <p className="error-text mt-sm">{error}</p>}

        <div className="flex gap-sm mt-md">
          <button className="btn btn-primary" onClick={handleSubmit} disabled={!canSubmit}>
            {submitting ? "Transferring…" : "Transfer tenant"}
          </button>
          <button className="btn btn-secondary" onClick={onClose} disabled={submitting} type="button">
            Cancel
          </button>
        </div>
    </Modal>
  );
}

export default function LeaseDetail() {
  const { leaseId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();

  // The same lease detail page is mounted under both /owner and /manager.
  // Links derive from the role so a PM stays inside /manager. Move-out
  // initiation and termination are owner-only.
  const role = user?.role?.toLowerCase();
  const base = role === "property_manager" ? "/manager" : "/owner";
  const isManager = role === "property_manager";
  // Bundle 2: landlord + property manager can transfer.
  const canTransfer = role === "landlord" || role === "property_manager";

  const [lease, setLease] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [uploadingSigned, setUploadingSigned] = useState(false);
  const [initiating, setInitiating] = useState(false);
  const [initiatingMoveIn, setInitiatingMoveIn] = useState(false);
  const [showTransfer, setShowTransfer] = useState(false);
  const [currentReadingInput, setCurrentReadingInput] = useState("");
  const [savingReading, setSavingReading] = useState(false);
  const [currentReadingError, setCurrentReadingError] = useState("");

  const fetchLease = async () => {
    try {
      setLoading(true);
      const data = await getLease(leaseId);
      setLease(data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load lease");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLease();
  }, [leaseId]);

  /* Initiate move-in → creates the move-in inspection, redirects to it.
     Only reachable when the auto-created move-in is missing (recovery
     path). No confirmation dialog — this is a routine action, unlike
     move-out which is a termination decision. */
  const handleInitiateMoveIn = async () => {
    setInitiatingMoveIn(true);
    try {
      const result = await initiateMoveIn(leaseId);
      // Redirect straight to the move-in inspection page
      navigate(`${base}/leases/${leaseId}/inspections/${result.inspection_id}`);
    } catch (err) {
      alert(err.response?.data?.detail || "Failed to start move-in inspection");
    } finally {
      setInitiatingMoveIn(false);
    }
  };

  /* Initiate move-out → creates the move-out inspection, redirects to it */
  const handleInitiateMoveOut = async () => {
    if (
      !confirm(
        "Initiate move-out? This will create a move-out inspection that you must complete and sign with the tenant before the lease can be terminated.",
      )
    )
      return;

    setInitiating(true);
    try {
      const result = await initiateMoveOut(leaseId);
      // Redirect straight to the move-out inspection page
      navigate(`${base}/leases/${leaseId}/inspections/${result.inspection_id}`);
    } catch (err) {
      alert(err.response?.data?.detail || "Failed to initiate move-out");
    } finally {
      setInitiating(false);
    }
  };

  /* Save the current water meter reading on an active lease. */
  const handleSaveCurrentReading = async () => {
    setSavingReading(true);
    setCurrentReadingError("");
    try {
      const val = parseFloat(currentReadingInput);
      if (isNaN(val)) {
        setCurrentReadingError("Enter a valid number.");
        return;
      }
      if (
        lease.water_previous_reading != null &&
        val < lease.water_previous_reading
      ) {
        setCurrentReadingError(
          "Current reading cannot be lower than previous reading."
        );
        return;
      }
      await updateLease(lease.id, { water_current_reading: val });
      setCurrentReadingInput("");
      await fetchLease();
    } catch (err) {
      setCurrentReadingError(
        err?.response?.data?.detail || "Could not save reading."
      );
    } finally {
      setSavingReading(false);
    }
  };

  const handleSignedUpload = async (e) => {
    const files = Array.from(e.target.files);

    if (files.length === 0) return;

    if (files.length > 3) {
      alert("You can upload a maximum of 3 files.");
      e.target.value = "";
      return;
    }

    setUploadingSigned(true);

    try {
      await uploadSignedLease(leaseId, files);
      fetchLease();
    } catch (err) {
      alert(err.response?.data?.detail || "Upload failed");
    } finally {
      setUploadingSigned(false);
      e.target.value = "";
    }
  };

  // After a successful transfer: landlord → the new unit's page (as the
  // spec asks); property managers have no unit page, so → the new lease.
  const handleTransferDone = (res) => {
    setShowTransfer(false);
    if (isManager) {
      navigate(`${base}/leases/${res.lease.id}`);
    } else {
      navigate(`${base}/units/${res.new_unit_id}`);
    }
  };

  if (loading) return <p>Loading...</p>;
  if (error) return <div className="error-text">{error}</div>;
  if (!lease) return <p>Lease not found</p>;

  const moveIn = lease.move_in_inspection;
  const moveOut = lease.move_out_inspection;

  // Move-out states
  const hasMoveOutDraft = moveOut?.status === "draft";
  const hasMoveOutSigned = moveOut?.status === "signed";

  return (
    <section className="properties-page">
      <PageHeader
        crumbs={[{ label: "Leases", to: `${base}/leases` }, { label: lease.tenant_name || "Lease" }]}
        title={lease.tenant_name}
        subtitle={`${lease.unit_name} — ${lease.property_name}`}
        actions={
          <span className={`role-badge status-${lease.status}`}>
            {lease.status}
          </span>
        }
      />

      {/* ─── Transfer links (Bundle 2) ─── */}
      {lease.status === "transferred" && lease.transferred_to_lease_id && (
        <div className="card detail-card info-banner-warning">
          <p className="text-sm">
            This tenant moved to another unit
            {lease.end_date ? ` on ${new Date(lease.end_date).toLocaleDateString()}` : ""}.
            Their balance and deposit carried over to the new lease.{" "}
            <Link to={`${base}/leases/${lease.transferred_to_lease_id}`}>
              Open the current lease →
            </Link>
          </p>
        </div>
      )}
      {lease.transferred_from_lease_id && (
        <div className="card detail-card">
          <p className="text-sm">
            Moved in by transfer from another unit. Balance and deposit carried
            over.{" "}
            <Link to={`${base}/leases/${lease.transferred_from_lease_id}`}>
              View the previous lease →
            </Link>
          </p>
        </div>
      )}

      {/* ─── Lease details card ─── */}
      <div className="card detail-card">
        <h3>Lease Details</h3>

        <div className="two-col">
          <div>
            <div className="text-sm text-muted">Start Date</div>
            <div className="text-bold">
              {new Date(lease.start_date).toLocaleDateString()}
            </div>
          </div>
          <div>
            <div className="text-sm text-muted">End Date</div>
            <div className="text-bold">
              {lease.end_date
                ? new Date(lease.end_date).toLocaleDateString()
                : "Open-ended"}
            </div>
          </div>
        </div>

        <div className="two-col mt-md">
          <div>
            <div className="text-sm text-muted">Move-in Date</div>
            <div className="text-bold">
              {lease.move_in_date
                ? new Date(lease.move_in_date).toLocaleDateString()
                : "Same as start date"}
            </div>
          </div>
          <div>
            <div className="text-sm text-muted">Billing Day</div>
            <div className="text-bold">Day {lease.billing_day} of month</div>
          </div>
        </div>

        <div className="two-col mt-md">
          <div>
            <div className="text-sm text-muted">Monthly Rent</div>
            <div className="text-bold">
              KES {Number(lease.rent_amount).toLocaleString()}
            </div>
          </div>
          <div>
            <div className="text-sm text-muted">Base Deposit</div>
            <div className="text-bold">
              KES {Number(lease.deposit_amount).toLocaleString()}
            </div>
          </div>
        </div>

        {lease.signed_on_behalf_of && (
          <div className="mt-md">
            <div className="text-sm text-muted">Signed On Behalf Of</div>
            <div className="text-bold">{lease.signed_on_behalf_of}</div>
          </div>
        )}

        {/* Signed lease documents */}
        <div className="mt-md">
          <div className="flex items-center justify-between mb-sm">
            <div className="text-sm text-muted">Signed Lease Documents</div>

            <label className="btn btn-secondary btn-sm doc-upload-label">
              {uploadingSigned ? "Uploading..." : "Upload / Replace Documents"}

              <input
                type="file"
                accept="application/pdf,image/*"
                multiple
                onChange={handleSignedUpload}
                disabled={uploadingSigned}
                className="doc-upload-hidden-input"
              />
            </label>
          </div>

          {/* Uploaded documents list */}
          {lease.signed_lease_urls?.length > 0 ? (
            <div className="flex flex-col gap-sm">
              {lease.signed_lease_urls.map((url, index) => {
                const filename = decodeURIComponent(
                  url.split("/").pop()?.split("?")[0] ||
                    `Document ${index + 1}`,
                );

                const isImage = /\.(jpg|jpeg|png|gif|webp)$/i.test(filename);

                return (
                  <div key={index} className="doc-upload-row">
                    <div className="doc-upload-row-info">
                      <div className="text-bold">
                        {isImage ? "Image Document" : "PDF Document"} #
                        {index + 1}
                      </div>

                      <div className="text-xs text-muted file-name-ellipsis">
                        {filename}
                      </div>
                    </div>

                    <div className="flex gap-sm">
                      <a
                        href={fileUrl(url)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="btn btn-secondary btn-sm"
                      >
                        View
                      </a>

                      <a
                        href={fileUrl(url)}
                        download
                        className="btn btn-secondary btn-sm"
                      >
                        Download
                      </a>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="empty-state-sm">
              <p className="text-sm">No signed lease documents uploaded yet.</p>

              <p className="text-xs text-muted">
                Upload up to 3 PDF or image files.
              </p>
            </div>
          )}
        </div>
      </div>

      {/* ─── Inspections card ─── */}
      <div className="card detail-card">
        <h3>Inspections</h3>

        {/* Move-In Inspection */}
        <div className="doc-upload-row inspection-status-row">
          <div className="doc-upload-row-info">
            <div className="text-bold">Move-In Inspection</div>
            <div className="text-sm text-muted">
              {moveIn ? (
                <>
                  Status: <strong>{moveIn.status}</strong>
                  {moveIn.inspection_date &&
                    ` · Conducted ${new Date(moveIn.inspection_date).toLocaleDateString()}`}
                </>
              ) : (
                "Not started"
              )}
            </div>
          </div>
          {moveIn ? (
            <Link
              to={`${base}/leases/${leaseId}/inspections/${moveIn.id}`}
              className="btn btn-primary btn-sm"
            >
              {moveIn.status === "draft" ? "Conduct" : "View"}
            </Link>
          ) : (
            <button
              className="btn btn-primary btn-sm"
              onClick={handleInitiateMoveIn}
              disabled={initiatingMoveIn}
            >
              {initiatingMoveIn ? "Starting..." : "Start Move-In"}
            </button>
          )}
        </div>

        {/* Move-Out Inspection */}
        <div className="doc-upload-row inspection-status-row">
          <div className="doc-upload-row-info">
            <div className="text-bold">Move-Out Inspection</div>
            <div className="text-sm text-muted">
              {moveOut ? (
                <>
                  Status: <strong>{moveOut.status}</strong>
                  {moveOut.inspection_date &&
                    ` · Conducted ${new Date(moveOut.inspection_date).toLocaleDateString()}`}
                </>
              ) : lease.status === "active" ? (
                isManager
                  ? "Not started"
                  : "Click 'Initiate Move-Out' below to begin"
              ) : (
                "Not applicable"
              )}
            </div>
          </div>
          {moveOut && (
            <Link
              to={`${base}/leases/${leaseId}/inspections/${moveOut.id}`}
              className="btn btn-primary btn-sm"
            >
              {moveOut.status === "draft" ? "Conduct" : "View"}
            </Link>
          )}
        </div>
      </div>

      {/* ─── Deposits (Bundle 3) ─── */}
      <DepositsCard lease={lease} canEdit={canTransfer} onSaved={fetchLease} />

      {/* ─── Monthly Utilities (D14.3) ─── */}
      <div className="card mb-md">
        <h3 className="text-bold mb-sm">Monthly Utilities</h3>

        {/* Water meter */}
        {(
          lease.water_per_unit_rate ||
          lease.water_previous_reading != null ||
          lease.water_current_reading != null
        ) && (
          <div className="mb-md">
            <h4 className="text-bold text-sm mb-sm">Water</h4>
            <div className="text-sm mb-sm">
              <div>
                Rate per unit:{lease.water_per_unit_rate != null
                  ? ` KES ${lease.water_per_unit_rate}`
                  : " —"}
              </div>
              <div>
                Previous reading:{lease.water_previous_reading != null
                  ? ` ${lease.water_previous_reading}`
                  : " —"}
              </div>
              {lease.water_current_reading != null && (
                <div>
                  Current reading: {lease.water_current_reading}
                </div>
              )}
              {lease.water_last_read_at && (
                <div>
                  Last read:{new Date(lease.water_last_read_at).toLocaleDateString()}
                </div>
              )}
            </div>

            <div className="flex gap-sm items-end">
              <div style={{ flex: 1 }}>
                <label className="text-sm">New meter reading</label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  className="input"
                  value={currentReadingInput}
                  onChange={(e) => setCurrentReadingInput(e.target.value)}
                  placeholder="Enter current reading"
                />
              </div>
              <button
                className="btn btn-primary btn-sm"
                onClick={handleSaveCurrentReading}
                disabled={savingReading || !currentReadingInput}
              >
                {savingReading ? "Saving…" : "Save reading"}
              </button>
            </div>
            {currentReadingError && (
              <p className="error-text text-sm mt-sm">{currentReadingError}</p>
            )}
          </div>
        )}

        {/* Flat charges */}
        {(
          lease.garbage_monthly != null ||
          lease.electricity_monthly != null ||
          lease.service_charge_monthly != null
        ) && (
          <div>
            <h4 className="text-bold text-sm mb-sm">Other monthly charges</h4>
            {lease.garbage_monthly != null && (
              <div className="text-sm">
                Garbage: KES {lease.garbage_monthly}
              </div>
            )}
            {lease.electricity_monthly != null && (
              <div className="text-sm">
                Electricity: KES {lease.electricity_monthly}
              </div>
            )}
            {lease.service_charge_monthly != null && (
              <div className="text-sm">
                Service charge: KES {lease.service_charge_monthly}
              </div>
            )}
          </div>
        )}

        {/* Empty state if nothing configured */}
        {!lease.water_per_unit_rate &&
          lease.water_previous_reading == null &&
          lease.water_current_reading == null &&
          lease.garbage_monthly == null &&
          lease.electricity_monthly == null &&
          lease.service_charge_monthly == null && (
          <p className="text-muted text-sm">
            No recurring utilities configured on this lease.
          </p>
        )}
      </div>

      {/* ─── Transfer action (Bundle 2 — landlord + property manager) ─── */}
      {lease.status === "active" && canTransfer && (
        <div className="card detail-card">
          <h3>Move to Another Unit</h3>
          <p className="text-sm">
            Move this tenant to a vacant unit in {lease.property_name} without
            ending the tenancy. Their balance and deposit carry over, and this
            unit keeps the lease history.
          </p>
          <div className="flex gap-sm mt-md">
            <button className="btn btn-primary" onClick={() => setShowTransfer(true)}>
              Transfer to another unit
            </button>
          </div>
        </div>
      )}

      {showTransfer && (
        <TransferDialog
          lease={lease}
          onClose={() => setShowTransfer(false)}
          onDone={handleTransferDone}
        />
      )}

      {/* ─── Move-out action (owner only — PMs cannot initiate move-out or
              terminate a lease) ─── */}
      {lease.status === "active" && !isManager && (
        <div className="card detail-card info-banner-warning">
          <h3>End This Tenancy</h3>
          <p className="text-sm">
            To terminate this lease, you must first conduct and sign a move-out
            inspection with the tenant. This documents the unit's condition at
            handover and determines any deposit deductions for damage.
          </p>

          <div className="flex gap-sm mt-md">
            {!moveOut && (
              <button
                className="btn btn-primary"
                onClick={handleInitiateMoveOut}
                disabled={initiating}
              >
                {initiating ? "Creating inspection..." : "Initiate Move-Out"}
              </button>
            )}
            {hasMoveOutDraft && (
              <Link
                to={`${base}/leases/${leaseId}/inspections/${moveOut.id}`}
                className="btn btn-primary"
              >
                Continue Move-Out Inspection
              </Link>
            )}
            {hasMoveOutSigned && (
              <div className="text-sm text-muted">
                Move-out inspection is signed but lease status is still active.
                Refresh the page to see updated status.
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
