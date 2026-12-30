// frontend/src/features/leases/CreateLease.jsx
//
// Bundle 3 (Dec 2026):
//   - Base deposit is required (0 allowed for no deposit).
//   - "Optional deposits" section: water (rate x basis), garbage, electricity
//     and service charge. Only the ones switched on for the selected unit's
//     property are shown; the section is hidden when none are.
//
// Dec 2026 UX pass:
//   - The form is grouped into numbered sections (Unit & tenant, Term & rent,
//     Deposits, Monthly charges, More details) with one short hint each.
//   - Required fields carry a small red asterisk (the base deposit marker
//     used the error-banner style, which showed as a pink box).
//   - Monthly charges use the same two-column layout as the rest of the form
//     (instead of grid-2 / grid-3), and water shows a worked example once a
//     rate is entered.
//   - A starting meter reading of 0 is accepted (a new meter starts at 0).
//
// Dec 2026: vacant units that are Blocked or Under repair still show in the
// unit list, greyed out with the reason, and can't be picked (the server
// refuses them too).
import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { createLease, uploadSignedLease } from "../../api/leases";
import { getUnits } from "../../api/units";
import { getTenants } from "../../api/tenants";
import { getProperties } from "../../api/properties";
import CollapsibleSection from "../../components/CollapsibleSection";
import SEO from "../../components/SEO";

const OPTIONAL_DEPOSITS = [
  { field: "garbage_deposit", switch: "offers_garbage_deposit", label: "Garbage deposit" },
  { field: "electricity_deposit", switch: "offers_electricity_deposit", label: "Electricity deposit" },
  { field: "service_charge_deposit", switch: "offers_service_charge_deposit", label: "Service charge deposit" },
];

const BLOCK_LABEL = { blocked: "Blocked", under_repair: "Under repair" };
const isBlocked = (u) => !!BLOCK_LABEL[u.status];

const toNum = (v) => (v === "" || v === null || v === undefined ? null : Number(v));

// Small red asterisk for required fields.
const Req = () => (
  <span aria-hidden="true" style={{ color: "#dc2626", marginLeft: 2 }}>*</span>
);

// A titled group of fields, separated from the one above by a thin line.
function FormSection({ step, title, hint, children, first = false }) {
  return (
    <div
      style={
        first
          ? undefined
          : { marginTop: 24, paddingTop: 16, borderTop: "1px solid #e5e7eb" }
      }
    >
      <h3 style={{ fontSize: 16, margin: "0 0 4px" }}>
        {step ? <span className="text-muted" style={{ marginRight: 6 }}>{step}.</span> : null}
        {title}
      </h3>
      {hint && <p className="text-sm text-muted" style={{ margin: "0 0 12px" }}>{hint}</p>}
      {children}
    </div>
  );
}

// Three equal columns that wrap to fewer on narrow screens.
const THREE_COL = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
  gap: 12,
};

export default function CreateLease() {
  const navigate = useNavigate();

  const [units, setUnits] = useState([]);
  const [tenants, setTenants] = useState([]);
  const [properties, setProperties] = useState([]);

  const [form, setForm] = useState({
    unit_id: "",
    tenant_id: "",
    start_date: "",
    end_date: "",
    move_in_date: "",
    rent_amount: "",
    deposit_amount: "",
    billing_day: "1",
    signed_on_behalf_of: "",
    custom_fields: [],
    // Bundle 3: optional deposits (blank = not charged)
    water_deposit_rate: "",
    water_deposit_basis: "",
    garbage_deposit: "",
    electricity_deposit: "",
    service_charge_deposit: "",
  });

  // D14.3: monthly recurring utility charges (blank = not charged)
  const [waterPerUnitRate, setWaterPerUnitRate] = useState("");
  const [waterPrevReading, setWaterPrevReading] = useState("");
  const [garbageMonthly, setGarbageMonthly] = useState("");
  const [electricityMonthly, setElectricityMonthly] = useState("");
  const [serviceChargeMonthly, setServiceChargeMonthly] = useState("");

  // Optional signed lease PDF — uploaded after the lease is created
  const [signedLeaseFile, setSignedLeaseFile] = useState(null);

  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  /* Load units + tenants on mount */
  useEffect(() => {
    const fetch = async () => {
      try {
        const [unitData, tenantData, propertyData] = await Promise.all([
          getUnits(),
          getTenants(),
          // Deposit switches live on the property. If this fails, the form
          // still works with no optional deposits offered.
          getProperties().catch(() => []),
        ]);
        setProperties(propertyData || []);
        // Only show vacant active units
        setUnits(
          unitData.filter(
            (u) => u.occupancy_status === "vacant" && u.is_active,
          ),
        );
        setTenants(tenantData);
      } catch (err) {
        console.error(err);
      }
    };
    fetch();
  }, []);

  /* Auto-fill rent when unit is selected */
  useEffect(() => {
    if (form.unit_id) {
      const unit = units.find((u) => u.id === form.unit_id);
      if (unit) {
        setForm((prev) => ({ ...prev, rent_amount: String(unit.rent_amount) }));
      }
    }
  }, [form.unit_id, units]);

  /* Compute term in years from dates (display only) */
  const computeTermYears = () => {
    if (!form.start_date || !form.end_date) return null;
    const start = new Date(form.start_date);
    const end = new Date(form.end_date);
    const diffMs = end - start;
    if (diffMs <= 0) return null;
    const years = diffMs / (1000 * 60 * 60 * 24 * 365.25);
    return years.toFixed(1);
  };

  const termYears = computeTermYears();

  /* Bundle 3: which optional deposits the selected unit's property offers */
  const selectedUnit = units.find((u) => u.id === form.unit_id);
  const selectedProperty = selectedUnit
    ? properties.find((p) => p.id === selectedUnit.property_id)
    : null;
  const offersWater = !!selectedProperty?.offers_water_deposit;
  const offeredOthers = OPTIONAL_DEPOSITS.filter((d) => selectedProperty?.[d.switch]);
  const showOptional = offersWater || offeredOthers.length > 0;

  const waterRate = toNum(form.water_deposit_rate);
  const waterBasis = toNum(form.water_deposit_basis);
  const waterAmount = waterRate > 0 && waterBasis > 0 ? waterRate * waterBasis : null;

  const baseDepositMissing = form.deposit_amount === "";

  // Returns an error message, or "" when the deposit fields are fine.
  const depositError = () => {
    const base = toNum(form.deposit_amount);
    if (base === null) {
      return "Base deposit is required. Enter 0 if this tenant pays no base deposit.";
    }
    if (Number.isNaN(base) || base < 0) return "Base deposit can't be negative.";
    if (offersWater) {
      if ((waterRate !== null && waterRate < 0) || (waterBasis !== null && waterBasis < 0)) {
        return "Water rate and basis can't be negative.";
      }
      if ((waterRate > 0) !== (waterBasis > 0) && (waterRate || waterBasis)) {
        return "Water deposit needs both a rate and a basis, or leave both blank.";
      }
    }
    for (const d of offeredOthers) {
      const v = toNum(form[d.field]);
      if (v !== null && (Number.isNaN(v) || v < 0)) return `${d.label} can't be negative.`;
    }
    return "";
  };

  // D14.3: validate monthly recurring utility charges.
  const utilityError = () => {
    const rate = toNum(waterPerUnitRate);
    const prev = toNum(waterPrevReading);
    if ((rate !== null && rate < 0) || (prev !== null && prev < 0)) {
      return "Water rate and reading can't be negative.";
    }
    if (rate > 0 && prev === null) {
      return "Enter the starting meter reading for water (0 for a new meter).";
    }
    for (const [label, v] of [
      ["Garbage", toNum(garbageMonthly)],
      ["Electricity", toNum(electricityMonthly)],
      ["Service charge", toNum(serviceChargeMonthly)],
    ]) {
      if (v !== null && (Number.isNaN(v) || v < 0)) return `${label} can't be negative.`;
    }
    return "";
  };

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
  };

  const handleFileSelect = (e) => {
    const file = e.target.files[0];
    setSignedLeaseFile(file || null);
  };

  const addCustomField = (type) => {
    const newField = {
      id: crypto.randomUUID(),
      type,
      label: "",
      placeholder: "",
      required: false,
      options: [],
      value: "",
    };

    setForm((prev) => ({
      ...prev,
      custom_fields: [...prev.custom_fields, newField],
    }));
  };

  const updateCustomField = (fieldId, key, value) => {
    setForm((prev) => ({
      ...prev,
      custom_fields: prev.custom_fields.map((field) =>
        field.id === fieldId ? { ...field, [key]: value } : field,
      ),
    }));
  };

  const removeCustomField = (fieldId) => {
    setForm((prev) => ({
      ...prev,
      custom_fields: prev.custom_fields.filter((field) => field.id !== fieldId),
    }));
  };

  const handleSubmit = async () => {
    setError("");
    const depositMsg = depositError();
    if (depositMsg) {
      setError(depositMsg);
      return;
    }
    const utilMsg = utilityError();
    if (utilMsg) {
      setError(utilMsg);
      return;
    }
    setSubmitting(true);

    try {
      const payload = {
        unit_id: form.unit_id,
        tenant_id: form.tenant_id,
        start_date: form.start_date,
        end_date: form.end_date || null,
        move_in_date: form.move_in_date || form.start_date,
        rent_amount: parseFloat(form.rent_amount),
        deposit_amount: parseFloat(form.deposit_amount),
        billing_day: parseInt(form.billing_day),
        signed_on_behalf_of: form.signed_on_behalf_of || null,
        custom_fields: form.custom_fields,
      };

      // Bundle 3: send only the optional deposits this property offers and
      // the landlord filled in. Blank = not charged.
      if (offersWater && waterAmount) {
        payload.water_deposit_rate = waterRate;
        payload.water_deposit_basis = waterBasis;
      }
      offeredOthers.forEach((d) => {
        const v = toNum(form[d.field]);
        if (v && v > 0) payload[d.field] = v;
      });

      // D14.3: send monthly recurring utility charges (blank = not charged).
      // Water is only billed with a rate; a reading of 0 is valid.
      if (toNum(waterPerUnitRate) > 0) {
        payload.water_per_unit_rate = parseFloat(waterPerUnitRate);
        payload.water_previous_reading = parseFloat(waterPrevReading);
      }
      if (garbageMonthly) payload.garbage_monthly = parseFloat(garbageMonthly);
      if (electricityMonthly) payload.electricity_monthly = parseFloat(electricityMonthly);
      if (serviceChargeMonthly) payload.service_charge_monthly = parseFloat(serviceChargeMonthly);

      // Step 1: create the lease
      const lease = await createLease(payload);

      // Step 2: upload signed lease PDF if provided
      if (signedLeaseFile) {
        try {
          await uploadSignedLease(lease.id, signedLeaseFile);
        } catch (err) {
          console.error("Signed lease upload failed:", err);
        }
      }

      navigate("/owner/leases");
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to create lease");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="properties-page">
      <SEO title="Create Lease · AlphaOne" />
      <h2>Create Lease</h2>

      {error && <div className="error-text">{error}</div>}

      <div className="property-form card">
        {/* ─── 1. Unit & tenant ─── */}
        <FormSection step={1} title="Unit & tenant" first>
          <div className="two-col">
            <div className="form-group">
              <label htmlFor="unit_id">Unit (vacant only)<Req /></label>
              <select
                id="unit_id"
                name="unit_id"
                className="input"
                value={form.unit_id}
                onChange={handleChange}
                required
              >
                <option value="">Select unit...</option>
                {units.map((u) =>
                  isBlocked(u) ? (
                    <option key={u.id} value={u.id} disabled>
                      {u.name} — {u.property_name} · {BLOCK_LABEL[u.status]}
                      {u.status_note ? ` (${u.status_note})` : ""}
                    </option>
                  ) : (
                    <option key={u.id} value={u.id}>
                      {u.name} — {u.property_name} (KES{" "}
                      {Number(u.rent_amount).toLocaleString()})
                    </option>
                  ),
                )}
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="tenant_id">Tenant<Req /></label>
              <select
                id="tenant_id"
                name="tenant_id"
                className="input"
                value={form.tenant_id}
                onChange={handleChange}
                required
              >
                <option value="">Select tenant...</option>
                {tenants.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.full_name} — {t.phone}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </FormSection>

        {/* ─── 2. Term & rent ─── */}
        <FormSection step={2} title="Term & rent" hint="Rent fills in from the unit; change it if this lease is different.">
          <div className="two-col">
            <div className="form-group">
              <label htmlFor="start_date">Start Date<Req /></label>
              <input
                id="start_date"
                name="start_date"
                className="input"
                type="date"
                value={form.start_date}
                onChange={handleChange}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="end_date">
                End Date{" "}
                {termYears && (
                  <span className="text-sm text-muted">
                    ({termYears} year term)
                  </span>
                )}
              </label>
              <input
                id="end_date"
                name="end_date"
                className="input"
                type="date"
                value={form.end_date}
                onChange={handleChange}
              />
            </div>
          </div>

          <div className="two-col">
            <div className="form-group">
              <label htmlFor="rent_amount">Monthly Rent (KES)<Req /></label>
              <input
                id="rent_amount"
                name="rent_amount"
                className="input"
                type="number"
                value={form.rent_amount}
                onChange={handleChange}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="billing_day">Billing Day (day of month)</label>
              <input
                id="billing_day"
                name="billing_day"
                className="input"
                type="number"
                min="1"
                max="28"
                value={form.billing_day}
                onChange={handleChange}
              />
            </div>
          </div>
        </FormSection>

        {/* ─── 3. Deposits ─── */}
        <FormSection step={3} title="Deposits" hint="Charged once, when the lease is created.">
          <div className="two-col">
            <div className="form-group">
              <label htmlFor="deposit_amount">Base Deposit (KES)<Req /></label>
              <input
                id="deposit_amount"
                name="deposit_amount"
                className="input"
                type="number"
                min="0"
                placeholder="Enter 0 if none"
                value={form.deposit_amount}
                onChange={handleChange}
                required
              />
            </div>
          </div>

          {/* Optional deposits (Bundle 3) — only what this property offers */}
          {showOptional && (
            <>
              <p className="text-sm text-muted" style={{ margin: "4px 0 8px" }}>
                Optional deposits offered on {selectedProperty?.name}. Leave blank if not charged.
              </p>

              {offersWater && (
                <div className="form-group">
                  <label>Water deposit</label>
                  <div className="two-col">
                    <input
                      name="water_deposit_rate"
                      className="input"
                      type="number"
                      min="0"
                      placeholder="Rate per unit (KES)"
                      value={form.water_deposit_rate}
                      onChange={handleChange}
                      aria-label="Water deposit rate per unit"
                    />
                    <input
                      name="water_deposit_basis"
                      className="input"
                      type="number"
                      min="0"
                      placeholder="Number of units"
                      value={form.water_deposit_basis}
                      onChange={handleChange}
                      aria-label="Water deposit number of units"
                    />
                  </div>
                  {waterAmount ? (
                    <p className="text-sm text-muted">
                      Water deposit: KES {waterAmount.toLocaleString()} ({waterRate.toLocaleString()} × {waterBasis.toLocaleString()})
                    </p>
                  ) : null}
                </div>
              )}

              {offeredOthers.length > 0 && (
                <div style={THREE_COL}>
                  {offeredOthers.map((d) => (
                    <div className="form-group" key={d.field}>
                      <label htmlFor={d.field}>{d.label} (KES)</label>
                      <input
                        id={d.field}
                        name={d.field}
                        className="input"
                        type="number"
                        min="0"
                        placeholder="Optional"
                        value={form[d.field]}
                        onChange={handleChange}
                      />
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </FormSection>

        {/* ─── 4. Monthly charges (D14.3) ─── */}
        <FormSection
          step={4}
          title="Monthly charges"
          hint="Added to the tenant's bill every month on top of rent. Leave blank if not charged."
        >
          <div className="two-col">
            <div className="form-group">
              <label htmlFor="water_per_unit_rate">Water rate per unit (KES)</label>
              <input
                id="water_per_unit_rate"
                type="number"
                step="0.01"
                min="0"
                className="input"
                placeholder="e.g. 100"
                value={waterPerUnitRate}
                onChange={(e) => setWaterPerUnitRate(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label htmlFor="water_previous_reading">
                Starting meter reading{toNum(waterPerUnitRate) > 0 ? <Req /> : null}
              </label>
              <input
                id="water_previous_reading"
                type="number"
                step="0.01"
                min="0"
                className="input"
                placeholder="e.g. 1250 (0 for a new meter)"
                value={waterPrevReading}
                onChange={(e) => setWaterPrevReading(e.target.value)}
              />
            </div>
          </div>
          {toNum(waterPerUnitRate) > 0 && (
            <p className="text-sm text-muted" style={{ marginTop: -4 }}>
              Each month: units used × KES {Number(waterPerUnitRate).toLocaleString()}.
              For example, 20 units = KES {(20 * Number(waterPerUnitRate)).toLocaleString()}.
              Record each new reading on the lease page before billing.
            </p>
          )}

          <div style={THREE_COL}>
            <div className="form-group">
              <label htmlFor="garbage_monthly">Garbage (KES)</label>
              <input
                id="garbage_monthly"
                type="number"
                step="0.01"
                min="0"
                className="input"
                placeholder="Optional"
                value={garbageMonthly}
                onChange={(e) => setGarbageMonthly(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label htmlFor="electricity_monthly">Electricity (KES)</label>
              <input
                id="electricity_monthly"
                type="number"
                step="0.01"
                min="0"
                className="input"
                placeholder="Optional"
                value={electricityMonthly}
                onChange={(e) => setElectricityMonthly(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label htmlFor="service_charge_monthly">Service charge (KES)</label>
              <input
                id="service_charge_monthly"
                type="number"
                step="0.01"
                min="0"
                className="input"
                placeholder="Optional"
                value={serviceChargeMonthly}
                onChange={(e) => setServiceChargeMonthly(e.target.value)}
              />
            </div>
          </div>
        </FormSection>

        {/* ─── 5. More details (collapsible) ─── */}
        <FormSection step={5} title="More details">
        <CollapsibleSection
          title="Additional Lease Details"
          summary={
            form.signed_on_behalf_of ||
            (signedLeaseFile ? "PDF attached" : null)
          }
        >
          <div className="form-group">
            <label htmlFor="move_in_date">
              Move-in / Possession Date
              <span className="text-sm text-muted">
                {" "}
                (defaults to start date)
              </span>
            </label>
            <input
              id="move_in_date"
              name="move_in_date"
              className="input"
              type="date"
              value={form.move_in_date}
              onChange={handleChange}
            />
            <p className="text-sm text-muted">
              When keys are handed over, if later than the start date.
            </p>
          </div>

          <div className="form-group">
            <label htmlFor="signed_on_behalf_of">
              Signed on behalf of (optional)
            </label>
            <input
              id="signed_on_behalf_of"
              name="signed_on_behalf_of"
              className="input"
              type="text"
              placeholder='e.g. "John Doe acting for Jane Doe"'
              value={form.signed_on_behalf_of}
              onChange={handleChange}
            />
          </div>

          <div className="form-group">
            <label>Signed Lease Document (optional)</label>
            <div className="doc-upload-row">
              <div className="doc-upload-row-info">
                <div className="text-sm">
                  {signedLeaseFile ? signedLeaseFile.name : "No file selected"}
                </div>
              </div>
              <div className="flex gap-sm">
                {signedLeaseFile ? (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setSignedLeaseFile(null)}
                  >
                    Remove
                  </button>
                ) : (
                  <label className="btn btn-secondary btn-sm doc-upload-label">
                    Choose PDF
                    <input
                      type="file"
                      accept="application/pdf,image/*"
                      onChange={handleFileSelect}
                      className="doc-upload-hidden-input"
                    />
                  </label>
                )}
              </div>
            </div>
          </div>
        </CollapsibleSection>
        </FormSection>

        {/* ─── Custom Fields ─── */}
        <div className="card mt-md">
          <div className="flex justify-between items-center mb-md">
            <div>
              <h3>Add Fields</h3>
              <p className="text-sm text-muted">
                Add extra lease-specific fields (optional).
              </p>
            </div>

            <select
              className="input"
              defaultValue=""
              onChange={(e) => {
                if (e.target.value) {
                  addCustomField(e.target.value);
                  e.target.value = "";
                }
              }}
            >
              <option value="">+ Add Field</option>
              <option value="text">Text</option>
              <option value="textarea">Textarea</option>
              <option value="number">Number</option>
              <option value="date">Date</option>
              <option value="select">Select</option>
            </select>
          </div>

          {form.custom_fields.length === 0 ? (
            <p className="text-sm text-muted">No custom fields added yet.</p>
          ) : (
            form.custom_fields.map((field) => (
              <div key={field.id} className="card mt-sm">
                <div className="form-group">
                  <label>Field Label</label>

                  <input
                    type="text"
                    className="input"
                    placeholder="e.g. Employer Name"
                    value={field.label}
                    onChange={(e) =>
                      updateCustomField(field.id, "label", e.target.value)
                    }
                  />
                </div>

                <div className="form-group">
                  <label>Placeholder</label>

                  <input
                    type="text"
                    className="input"
                    placeholder="Optional placeholder"
                    value={field.placeholder}
                    onChange={(e) =>
                      updateCustomField(field.id, "placeholder", e.target.value)
                    }
                  />
                </div>

                <div className="form-group">
                  <label className="flex gap-sm items-center">
                    <input
                      type="checkbox"
                      checked={field.required}
                      onChange={(e) =>
                        updateCustomField(
                          field.id,
                          "required",
                          e.target.checked,
                        )
                      }
                    />
                    Required field
                  </label>
                </div>

                {field.type === "select" && (
                  <div className="form-group">
                    <label>Options (comma separated)</label>

                    <input
                      type="text"
                      className="input"
                      placeholder="Monthly, Quarterly, Annual"
                      value={field.options.join(", ")}
                      onChange={(e) =>
                        updateCustomField(
                          field.id,
                          "options",
                          e.target.value
                            .split(",")
                            .map((o) => o.trim())
                            .filter(Boolean),
                        )
                      }
                    />
                  </div>
                )}

                <div className="mt-sm">
                  <button
                    type="button"
                    className="btn btn-danger btn-sm"
                    onClick={() => removeCustomField(field.id)}
                  >
                    Remove Field
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        {/* ─── Info note about auto-inspection ─── */}
        <div className="card info-banner mt-md">
          <p className="text-sm">
            <strong>Note:</strong> A move-in inspection will be automatically
            created for this lease. You can conduct the inspection from the
            lease detail page after creation.
          </p>
        </div>

        {/* ─── Submit ─── */}
        <div className="flex gap-sm mt-md">
          <button
            className="btn btn-primary"
            onClick={handleSubmit}
            disabled={
              submitting ||
              !form.unit_id ||
              !form.tenant_id ||
              !form.start_date ||
              !form.rent_amount ||
              baseDepositMissing
            }
          >
            {submitting ? "Creating..." : "Create Lease"}
          </button>
          {baseDepositMissing && form.unit_id && form.tenant_id && (
            <span className="text-sm text-muted" style={{ alignSelf: "center" }}>
              Enter a base deposit (0 if none) to continue.
            </span>
          )}
          <button
            className="btn btn-secondary"
            onClick={() => navigate("/owner/leases")}
            type="button"
          >
            Cancel
          </button>
        </div>
      </div>
    </section>
  );
}
