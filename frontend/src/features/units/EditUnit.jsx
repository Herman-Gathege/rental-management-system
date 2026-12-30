// frontend/src/features/units/EditUnit.jsx
//
// Dec 2026 (Item 9): unit status (Available / Blocked / Under repair) and a
// separate "Freeze" switch. Blocked, under-repair and frozen units are left
// out of the monthly billing run.
// Dec 2026: an optional reason note for Blocked / Under repair (e.g.
// "Construction until March"). Blocked and under-repair units can't take a
// tenant; the note is cleared when the unit goes back to Available.
import { useState, useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getUnit, updateUnit } from "../../api/units";
import PageHeader from "../../components/PageHeader";

export default function EditUnit() {
  const { unitId } = useParams();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    name: "", description: "", bedrooms: "", bathrooms: "", size_sqm: "",
    rent_amount: "", is_active: true, status: "available", is_frozen: false,
    status_note: "",
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const fetch = async () => {
      try {
        const data = await getUnit(unitId);
        setForm({
          name: data.name,
          description: data.description || "",
          bedrooms: data.bedrooms || "",
          bathrooms: data.bathrooms || "",
          size_sqm: data.size_sqm || "",
          rent_amount: data.rent_amount,
          is_active: data.is_active,
          status: data.status || "available",
          is_frozen: !!data.is_frozen,
          status_note: data.status_note || "",
        });
      } catch (err) {
        setError("Failed to load unit");
      } finally {
        setLoading(false);
      }
    };
    fetch();
  }, [unitId]);

  const handleChange = (e) => {
    const val = e.target.type === "checkbox" ? e.target.checked : e.target.value;
    setForm({ ...form, [e.target.name]: val });
  };

  const handleSubmit = async () => {
    setError("");
    setSubmitting(true);
    try {
      const payload = {
        name: form.name,
        description: form.description || null,
        bedrooms: form.bedrooms ? parseInt(form.bedrooms) : null,
        bathrooms: form.bathrooms ? parseInt(form.bathrooms) : null,
        size_sqm: form.size_sqm ? parseFloat(form.size_sqm) : null,
        rent_amount: parseFloat(form.rent_amount),
        is_active: form.is_active,
        status: form.status,
        is_frozen: form.is_frozen,
        status_note: form.status === "available" ? null : form.status_note.trim() || null,
      };
      await updateUnit(unitId, payload);
      navigate("/owner/units");
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to update");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <p>Loading...</p>;

  const notBilled = form.is_frozen || form.status !== "available";

  return (
    <section className="properties-page">
      <PageHeader
        crumbs={[{ label: "Units", to: "/owner/units" }, { label: form.name || "Unit", to: `/owner/units/${unitId}` }, { label: "Edit" }]}
        title="Edit Unit"
      />
      {error && <div className="error-text">{error}</div>}
      <div className="property-form card">
        <div className="form-group"><label>Unit Name</label><input className="input" name="name" value={form.name} onChange={handleChange} /></div>
        <div className="form-group"><label>Monthly Rent (KES)</label><input className="input" name="rent_amount" type="number" value={form.rent_amount} onChange={handleChange} /></div>
        <div className="form-group"><label>Description</label><input className="input" name="description" value={form.description} onChange={handleChange} /></div>
        <div className="two-col">
          <div className="form-group"><label>Bedrooms</label><input className="input" name="bedrooms" type="number" value={form.bedrooms} onChange={handleChange} /></div>
          <div className="form-group"><label>Bathrooms</label><input className="input" name="bathrooms" type="number" value={form.bathrooms} onChange={handleChange} /></div>
        </div>
        <div className="form-group"><label>Size (sqm)</label><input className="input" name="size_sqm" type="number" step="0.1" value={form.size_sqm} onChange={handleChange} /></div>

        {/* Item 9: status + freeze */}
        <div className="form-group">
          <label htmlFor="unit-status">Unit Status</label>
          <select id="unit-status" className="input" name="status" value={form.status} onChange={handleChange}>
            <option value="available">Available</option>
            <option value="blocked">Blocked</option>
            <option value="under_repair">Under repair</option>
          </select>
          {form.status !== "available" && (
            <>
              <input
                className="input mt-sm"
                name="status_note"
                maxLength={200}
                placeholder="Reason (optional), e.g. Construction until March"
                value={form.status_note}
                onChange={handleChange}
                aria-label="Reason the unit is blocked"
              />
              <p className="text-sm text-muted">
                A tenant can't be added to this unit until it's set back to Available.
              </p>
            </>
          )}
        </div>
        <div className="form-group">
          <label>
            <input type="checkbox" name="is_frozen" checked={form.is_frozen} onChange={handleChange} /> Freeze — exclude from billing
          </label>
          {notBilled && (
            <p className="text-sm text-muted">
              This unit won't get rent or utility charges when monthly charges are generated.
            </p>
          )}
        </div>

        <div className="form-group"><label><input type="checkbox" name="is_active" checked={form.is_active} onChange={handleChange} /> Active</label></div>
        <div className="flex gap-sm mt-md">
          <button className="btn btn-primary" onClick={handleSubmit} disabled={submitting}>{submitting ? "Saving..." : "Save Changes"}</button>
          <button className="btn btn-secondary" onClick={() => navigate("/owner/units")}>Cancel</button>
        </div>
      </div>
    </section>
  );
}
