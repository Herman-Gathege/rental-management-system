// frontend/src/features/properties/EditProperty.jsx
//
// Bundle 3 (Dec 2026): "Optional deposits" switches. Each one turns on an
// optional deposit field on this property's leases (water, garbage,
// electricity, service charge). All off by default; leases already carrying
// a deposit keep it if a switch is later turned off.
//
// Dec 2026: breadcrumb header (Dashboard > Properties > name > Edit). The
// name in the crumb is the saved one, so it doesn't change while typing.
import { useState, useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getProperty, updateProperty } from "../../api/properties";
import PageHeader from "../../components/PageHeader";

const DEPOSIT_SWITCHES = [
  { key: "offers_water_deposit", label: "Water deposit", hint: "Worked out per lease as rate per unit × basis." },
  { key: "offers_garbage_deposit", label: "Garbage deposit" },
  { key: "offers_electricity_deposit", label: "Electricity deposit" },
  { key: "offers_service_charge_deposit", label: "Service charge deposit" },
];

export default function EditProperty() {
  const { propertyId } = useParams();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    name: "",
    address: "",
    city: "",
    country: "",
    offers_water_deposit: false,
    offers_garbage_deposit: false,
    offers_electricity_deposit: false,
    offers_service_charge_deposit: false,
  });
  const [savedName, setSavedName] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const fetch = async () => {
      try {
        const data = await getProperty(propertyId);
        setSavedName(data.name || "");
        setForm({
          name: data.name,
          address: data.address,
          city: data.city,
          country: data.country,
          offers_water_deposit: !!data.offers_water_deposit,
          offers_garbage_deposit: !!data.offers_garbage_deposit,
          offers_electricity_deposit: !!data.offers_electricity_deposit,
          offers_service_charge_deposit: !!data.offers_service_charge_deposit,
        });
      } catch (err) {
        setError("Failed to load property");
      } finally {
        setLoading(false);
      }
    };
    fetch();
  }, [propertyId]);

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });
  const handleToggle = (e) => setForm({ ...form, [e.target.name]: e.target.checked });

  const handleSubmit = async () => {
    setError("");
    setSubmitting(true);
    try {
      await updateProperty(propertyId, form);
      navigate(`/owner/properties/${propertyId}`);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to update");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <p>Loading...</p>;

  return (
    <section className="properties-page">
      <PageHeader
        crumbs={[
          { label: "Properties", to: "/owner/properties" },
          { label: savedName || "Property", to: `/owner/properties/${propertyId}` },
          { label: "Edit" },
        ]}
        title="Edit Property"
      />
      {error && <div className="error-text">{error}</div>}
      <div className="property-form card">
        <div className="form-group"><label>Name</label><input className="input" name="name" value={form.name} onChange={handleChange} /></div>
        <div className="form-group"><label>Address</label><input className="input" name="address" value={form.address} onChange={handleChange} /></div>
        <div className="form-group"><label>City</label><input className="input" name="city" value={form.city} onChange={handleChange} /></div>
        <div className="form-group"><label>Country</label><input className="input" name="country" value={form.country} onChange={handleChange} /></div>

        {/* ─── Optional deposits (Bundle 3) ─── */}
        <div className="card mt-md">
          <h3>Optional deposits</h3>
          <p className="text-sm text-muted">
            Turn on the deposits you charge on this property. They then appear
            as optional fields when you create or edit a lease here. The base
            deposit is always on.
          </p>
          {DEPOSIT_SWITCHES.map((d) => (
            <div className="form-group" key={d.key}>
              <label className="flex gap-sm items-center">
                <input
                  type="checkbox"
                  name={d.key}
                  checked={form[d.key]}
                  onChange={handleToggle}
                />
                {d.label}
              </label>
              {d.hint && <p className="text-sm text-muted">{d.hint}</p>}
            </div>
          ))}
        </div>

        <div className="flex gap-sm mt-md">
          <button className="btn btn-primary" onClick={handleSubmit} disabled={submitting}>{submitting ? "Saving..." : "Save Changes"}</button>
          <button className="btn btn-secondary" onClick={() => navigate(`/owner/properties/${propertyId}`)}>Cancel</button>
        </div>
      </div>
    </section>
  );
}
