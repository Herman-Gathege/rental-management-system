//frontend/src/features/payments/RecordPayment.jsx
//
// Sprint 7.5 (Dec 2026) — payment allocation safeguards:
//   - Explicit "First payment" acknowledgement. When the selected lease has
//     EITHER an outstanding deposit charge OR no deposit configured at all,
//     the form shows a warning box and disables the Record button until the
//     user ticks "Yes, I've chosen the right type". This stops the silent
//     deposit→rent misallocation the landlord reported.
//   - The warning is explicit about which case you're in:
//       (a) Deposit outstanding → nudges you toward "Security Deposit"
//       (b) No deposit configured → warns that nothing will land in the
//           deposit pool; offers a link to edit the lease
//   - Second and subsequent payments on a lease with the deposit fully
//     settled behave exactly as before — no warning, smart-default Rent.
//
// Dec 2026: used by Finance as well as the landlord. After saving or
// cancelling, each role returns to its own Payment History page. Finance
// can't edit leases, so the "set the deposit first" hint links to Leases for
// the landlord only and tells Finance to ask the landlord.

import { useState, useEffect, useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { recordPayment } from "../../api/payments";
import { getLeases } from "../../api/leases";
import { getTenants } from "../../api/tenants";

export default function RecordPayment() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const isFinance = user?.role === "FINANCE";
  const base = isFinance ? "/finance" : "/owner";
  const [leases, setLeases] = useState([]);
  const [tenants, setTenants] = useState([]);

  const [form, setForm] = useState({
    tenant_id: "",
    lease_id: "",
    amount: "",
    payment_type: "rent",
    payment_method: "mpesa",
    reference: "",
    payment_date: new Date().toISOString().split("T")[0],
  });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // Sprint 7.5: explicit acknowledgement on the first/ambiguous payment.
  // Resets to false whenever the lease selection changes so each new lease
  // requires its own fresh acknowledgement.
  const [firstPaymentAck, setFirstPaymentAck] = useState(false);

  useEffect(() => {
    const fetch = async () => {
      try {
        const [leaseData, tenantData] = await Promise.all([
          getLeases({ status: "active" }),
          getTenants(),
        ]);
        setLeases(leaseData);
        setTenants(tenantData);
      } catch (err) {
        console.error(err);
      }
    };
    fetch();
  }, []);

  // Auto-fill lease when tenant is selected
  useEffect(() => {
    if (form.tenant_id) {
      const tenantLeases = leases.filter((l) => l.tenant_id === form.tenant_id);
      if (tenantLeases.length === 1) {
        setForm((prev) => ({ ...prev, lease_id: tenantLeases[0].id }));
      }
    }
  }, [form.tenant_id, leases]);

  // Selected lease — used to prefill the amount when the payment type changes.
  const selectedLease = leases.find((l) => l.id === form.lease_id);

  // ─── Sprint 7.5: classify the lease into one of three allocation states ───
  // Drives both the smart-default below AND whether the explicit
  // acknowledgement box is shown.
  //
  //   deposit_outstanding     — lease has a deposit charge that isn't paid yet
  //                             → smart-default to Deposit, warn as first payment
  //   no_deposit_configured   — lease has deposit_amount of 0 or null
  //                             → smart-default to Rent, WARN that no deposit
  //                               will be recorded (user may have forgotten)
  //   deposit_settled         — deposit was configured and is now fully paid
  //                             → smart-default to Rent, no warning
  const leaseState = useMemo(() => {
    if (!selectedLease) return null;
    if (
      selectedLease.deposit_outstanding &&
      Number(selectedLease.deposit_amount) > 0
    ) {
      return "deposit_outstanding";
    }
    if (!selectedLease.deposit_amount || Number(selectedLease.deposit_amount) <= 0) {
      return "no_deposit_configured";
    }
    return "deposit_settled";
  }, [selectedLease]);

  // Requires the explicit acknowledgement box to be ticked:
  //   - When the deposit is still outstanding (user is about to allocate)
  //   - When no deposit is configured at all (user may have forgotten to set it)
  const needsFirstPaymentAck =
    leaseState === "deposit_outstanding" ||
    leaseState === "no_deposit_configured";

  // Reset the acknowledgement whenever the lease changes — a fresh pick needs
  // a fresh tick. Otherwise the user could ack on one lease, switch to
  // another, and silently commit the wrong allocation.
  useEffect(() => {
    setFirstPaymentAck(false);
  }, [form.lease_id]);

  // ─── Sprint 7 polish: smart default when a lease is picked ───
  // Business rule: the security deposit is paid at move-in. So the first
  // payment on a lease is almost always the deposit; every payment after
  // that is rent. Rather than default to "Rent" for every payment (which
  // is what caused a landlord to accidentally record the deposit as rent),
  // we ask the backend whether this lease's deposit charge is still unpaid
  // (lease.deposit_outstanding) and pre-select accordingly. The user can
  // still switch the type manually — this only changes the default.
  useEffect(() => {
    if (!selectedLease) return;

    const shouldDefaultToDeposit = leaseState === "deposit_outstanding";

    const nextType = shouldDefaultToDeposit ? "deposit" : "rent";
    const nextAmount = shouldDefaultToDeposit
      ? String(selectedLease.deposit_amount || "")
      : String(selectedLease.rent_amount || "");

    setForm((prev) => ({
      ...prev,
      payment_type: nextType,
      amount: nextAmount,
    }));
  }, [form.lease_id, leases, leaseState, selectedLease]);

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
  };

  // When the user switches type, offer a sensible default amount:
  // rent -> monthly rent; deposit -> deposit amount on the lease.
  const handleTypeChange = (e) => {
    const payment_type = e.target.value;
    let amount = form.amount;
    if (selectedLease) {
      if (payment_type === "deposit" && selectedLease.deposit_amount) {
        amount = String(selectedLease.deposit_amount);
      } else if (payment_type === "rent" && selectedLease.rent_amount) {
        amount = String(selectedLease.rent_amount);
      }
    }
    setForm({ ...form, payment_type, amount });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);

    try {
      await recordPayment({
        ...form,
        amount: parseFloat(form.amount),
      });
      navigate(`${base}/payments`);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to record payment");
    } finally {
      setSubmitting(false);
    }
  };

  // The Record button is disabled while the explicit acknowledgement is
  // required but not yet given. All other existing guards still apply.
  const canSubmit =
    !submitting &&
    !!form.tenant_id &&
    !!form.lease_id &&
    !!form.amount &&
    (!needsFirstPaymentAck || firstPaymentAck);

  return (
    <section className="properties-page">
      <h2>Record Payment</h2>
      {error && <div className="error-text">{error}</div>}

      <div className="property-form card">
        <div className="form-group">
          <label htmlFor="tenant_id">Tenant</label>
          <select id="tenant_id" name="tenant_id" className="input" value={form.tenant_id} onChange={handleChange} required>
            <option value="">Select tenant...</option>
            {tenants.map((t) => (
              <option key={t.id} value={t.id}>{t.full_name} — {t.phone}</option>
            ))}
          </select>
        </div>

        <div className="form-group">
          <label htmlFor="lease_id">Lease</label>
          <select id="lease_id" name="lease_id" className="input" value={form.lease_id} onChange={handleChange} required>
            <option value="">Select lease...</option>
            {leases
              .filter((l) => !form.tenant_id || l.tenant_id === form.tenant_id)
              .map((l) => (
                <option key={l.id} value={l.id}>
                  {l.unit_name} — {l.property_name} (KES {Number(l.rent_amount).toLocaleString()}/mo)
                </option>
              ))}
          </select>
        </div>

        {/* Payment type — rent vs security deposit. Keeping deposit money
            tagged separately is what stops it inflating rent-collection totals. */}
        <div className="form-group">
          <label htmlFor="payment_type">Payment Type</label>
          <select
            id="payment_type"
            name="payment_type"
            className="input"
            value={form.payment_type}
            onChange={handleTypeChange}
          >
            <option value="rent">Rent</option>
            <option value="deposit">Security Deposit</option>
          </select>
          {form.payment_type === "deposit" && (
            <p className="text-sm text-muted mt-xs">
              Recorded as a deposit — held separately and refundable at move-out,
              minus any damages.
            </p>
          )}
        </div>

        {/* ─── Sprint 7.5: first-payment acknowledgement ───
            Only shown when the lease is in the deposit_outstanding or
            no_deposit_configured state. Tick-to-enable the Record button. */}
        {needsFirstPaymentAck && (
          <div
            className="info-banner-warning mt-md"
            style={{
              padding: "0.75rem 1rem",
              borderRadius: "0.5rem",
              borderLeft: "4px solid #f59e0b",
            }}
          >
            {leaseState === "deposit_outstanding" && (
              <>
                <div className="text-sm text-bold mb-xs">
                  First payment on this lease
                </div>
                <p className="text-sm">
                  This lease still has an outstanding deposit of{" "}
                  <strong>
                    KES {Number(selectedLease.deposit_amount || 0).toLocaleString()}
                  </strong>
                  . If this payment is the tenant's deposit, keep the type as{" "}
                  <strong>Security Deposit</strong>. If it's rent, switch above.
                </p>
              </>
            )}
            {leaseState === "no_deposit_configured" && (
              <>
                <div className="text-sm text-bold mb-xs">
                  No deposit configured on this lease
                </div>
                <p className="text-sm">
                  This lease has no deposit amount set, so recording this as
                  rent won't update any deposit balance. If this tenant did pay
                  a deposit,{" "}
                  {isFinance ? (
                    "ask the landlord to set the deposit amount on the lease first"
                  ) : (
                    <>
                      set the deposit amount first in{" "}
                      <Link to="/owner/leases" className="link">
                        Leases
                      </Link>
                    </>
                  )}
                  . Otherwise confirm below.
                </p>
              </>
            )}

            <label className="flex items-center gap-sm mt-sm text-sm">
              <input
                type="checkbox"
                checked={firstPaymentAck}
                onChange={(e) => setFirstPaymentAck(e.target.checked)}
              />
              <span>
                Yes, I've chosen the right payment type for this lease.
              </span>
            </label>
          </div>
        )}

        <div className="two-col">
          <div className="form-group">
            <label htmlFor="amount">Amount (KES)</label>
            <input id="amount" name="amount" className="input" type="number" placeholder="e.g. 15000" value={form.amount} onChange={handleChange} required />
          </div>
          <div className="form-group">
            <label htmlFor="payment_date">Payment Date</label>
            <input id="payment_date" name="payment_date" className="input" type="date" value={form.payment_date} onChange={handleChange} required />
          </div>
        </div>

        <div className="two-col">
          <div className="form-group">
            <label htmlFor="payment_method">Payment Method</label>
            <select id="payment_method" name="payment_method" className="input" value={form.payment_method} onChange={handleChange}>
              <option value="mpesa">M-Pesa</option>
              <option value="cash">Cash</option>
              <option value="bank">Bank Transfer</option>
            </select>
          </div>
          <div className="form-group">
            <label htmlFor="reference">Reference (optional)</label>
            <input id="reference" name="reference" className="input" placeholder="e.g. MPESA code" value={form.reference} onChange={handleChange} />
          </div>
        </div>

        <div className="flex gap-sm mt-md">
          <button
            className="btn btn-primary"
            onClick={handleSubmit}
            disabled={!canSubmit}
            title={
              needsFirstPaymentAck && !firstPaymentAck
                ? "Confirm the payment type above to continue"
                : undefined
            }
          >
            {submitting ? "Recording..." : "Record Payment"}
          </button>
          <button className="btn btn-secondary" onClick={() => navigate(`${base}/payments`)} type="button">Cancel</button>
        </div>
      </div>
    </section>
  );
}
