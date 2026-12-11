// frontend/src/features/payments/EditPaymentModal.jsx
import { useState, useEffect } from "react";
import { updatePayment } from "../../api/payments";
import ConfirmEditDialog from "../../components/ConfirmEditDialog";
import Modal from "../../components/Modal";

const PAYMENT_METHODS = ["cash", "mpesa", "bank"];
const PAYMENT_TYPES = ["rent", "deposit"];

const FIELD_LABELS = {
  amount: "Amount (KES)",
  payment_method: "Payment Method",
  reference: "Reference",
  payment_date: "Payment Date",
  payment_type: "Payment Type",
};

export default function EditPaymentModal({
  payment,
  onClose,
  onSuccess,
}) {
  const [form, setForm] = useState({
    amount: payment.amount,
    payment_method: payment.payment_method,
    reference: payment.reference || "",
    payment_date: payment.payment_date,
    payment_type: payment.payment_type,
  });
  const [showConfirm, setShowConfirm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Keep form in sync if payment prop changes
  useEffect(() => {
    setForm({
      amount: payment.amount,
      payment_method: payment.payment_method,
      reference: payment.reference || "",
      payment_date: payment.payment_date,
      payment_type: payment.payment_type,
    });
  }, [payment]);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setForm((prev) => ({ ...prev, [name]: name === "amount" ? parseFloat(value) || 0 : value }));
  };

  const handleSubmit = () => {
    setError("");
    // Find changed fields
    const oldValues = {
      amount: payment.amount,
      payment_method: payment.payment_method,
      reference: payment.reference || "",
      payment_date: payment.payment_date,
      payment_type: payment.payment_type,
    };
    const newValues = { ...form };
    const hasChanges = Object.keys(newValues).some(
      (key) => String(oldValues[key]) !== String(newValues[key])
    );
    if (!hasChanges) {
      setError("No changes to save.");
      return;
    }
    setShowConfirm(true);
  };

  const handleConfirm = async () => {
    setSubmitting(true);
    setError("");
    try {
      await updatePayment(payment.id, form);
      setSuccess("Payment updated successfully");
      setShowConfirm(false);
      setTimeout(() => {
        setSuccess("");
        onSuccess();
        onClose();
      }, 1500);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to update payment");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelConfirm = () => {
    setShowConfirm(false);
  };

  return (
    <>
      <Modal title="Edit Payment" onClose={onClose}>
        {error && <div className="error-text mb-md">{error}</div>}
        {success && <div className="success-banner mb-md">{success}</div>}

        <div className="form-stack">
          <div className="form-group">
            <label htmlFor="amount">Amount (KES)</label>
            <input
              id="amount"
              name="amount"
              type="number"
              step="0.01"
              min="0"
              className="input"
              value={form.amount}
              onChange={handleChange}
              required
            />
          </div>

          <div className="form-group">
            <label htmlFor="payment_method">Payment Method</label>
            <select
              id="payment_method"
              name="payment_method"
              className="input"
              value={form.payment_method}
              onChange={handleChange}
              required
            >
              {PAYMENT_METHODS.map((m) => (
                <option key={m} value={m}>
                  {m.charAt(0).toUpperCase() + m.slice(1)}
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label htmlFor="reference">Reference <span className="text-sm text-muted">(optional)</span></label>
            <input
              id="reference"
              name="reference"
              type="text"
              className="input"
              value={form.reference}
              onChange={handleChange}
            />
          </div>

          <div className="form-group">
            <label htmlFor="payment_date">Payment Date</label>
            <input
              id="payment_date"
              name="payment_date"
              type="date"
              className="input"
              value={form.payment_date}
              onChange={handleChange}
              required
            />
          </div>

          <div className="form-group">
            <label htmlFor="payment_type">Payment Type</label>
            <select
              id="payment_type"
              name="payment_type"
              className="input"
              value={form.payment_type}
              onChange={handleChange}
              required
            >
              {PAYMENT_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t.charAt(0).toUpperCase() + t.slice(1)}
                </option>
              ))}
            </select>
          </div>

          <div className="flex gap-sm mt-md">
            <button
              className="btn btn-primary"
              onClick={handleSubmit}
              disabled={submitting}
            >
              {submitting ? "Saving…" : "Save Changes"}
            </button>
            <button className="btn btn-secondary" onClick={onClose} disabled={submitting} type="button">
              Cancel
            </button>
          </div>
        </div>
      </Modal>

      {showConfirm && (
        <ConfirmEditDialog
          title="Confirm Payment Edit"
          oldValues={{
            amount: payment.amount,
            payment_method: payment.payment_method,
            reference: payment.reference || "",
            payment_date: payment.payment_date,
            payment_type: payment.payment_type,
          }}
          newValues={form}
          fieldLabels={FIELD_LABELS}
          onConfirm={handleConfirm}
          onCancel={handleCancelConfirm}
          submitting={submitting}
        />
      )}
    </>
  );
}
