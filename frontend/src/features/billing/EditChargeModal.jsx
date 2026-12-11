// frontend/src/features/billing/EditChargeModal.jsx
import { useState, useEffect } from "react";
import { updateCharge } from "../../api/charges";
import ConfirmEditDialog from "../../components/ConfirmEditDialog";
import Modal from "../../components/Modal";

const FIELD_LABELS = {
  amount: "Amount (KES)",
  due_date: "Due Date",
};

export default function EditChargeModal({
  charge,
  onClose,
  onSuccess,
}) {
  const [form, setForm] = useState({
    amount: charge.amount,
    due_date: charge.due_date,
  });
  const [showConfirm, setShowConfirm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  // Keep form in sync if charge prop changes
  useEffect(() => {
    setForm({
      amount: charge.amount,
      due_date: charge.due_date,
    });
  }, [charge]);

  const handleChange = (e) => {
    const { name, value } = e.target;
    setForm((prev) => ({ ...prev, [name]: name === "amount" ? parseFloat(value) || 0 : value }));
  };

  const handleSubmit = () => {
    setError("");
    const oldValues = {
      amount: charge.amount,
      due_date: charge.due_date,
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
      await updateCharge(charge.id, form);
      setSuccess("Charge updated successfully");
      setShowConfirm(false);
      setTimeout(() => {
        setSuccess("");
        onSuccess();
        onClose();
      }, 1500);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to update charge");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelConfirm = () => {
    setShowConfirm(false);
  };

  return (
    <>
      <Modal title="Edit Charge" onClose={onClose}>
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
            <label htmlFor="due_date">Due Date</label>
            <input
              id="due_date"
              name="due_date"
              type="date"
              className="input"
              value={form.due_date}
              onChange={handleChange}
              required
            />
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
          title="Confirm Charge Edit"
          oldValues={{
            amount: charge.amount,
            due_date: charge.due_date,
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
