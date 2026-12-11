// frontend/src/components/ConfirmEditDialog.jsx
import Modal from "./Modal";

export default function ConfirmEditDialog({
  title,
  oldValues,
  newValues,
  fieldLabels,
  onConfirm,
  onCancel,
  submitting,
}) {
  // Only show fields that actually changed
  const changedFields = Object.keys(newValues).filter(
    (key) => String(oldValues[key]) !== String(newValues[key])
  );

  if (changedFields.length === 0) {
    return null;
  }

  return (
    <Modal title={title} onClose={onCancel}>
      <p className="text-sm text-muted mb-md">
        Please review the changes before confirming:
      </p>
      <div className="table-wrapper" style={{ maxHeight: 300, overflow: "auto" }}>
        <table className="staff-table" style={{ minWidth: "auto", width: "100%" }}>
          <thead>
            <tr>
              <th style={{ width: "40%" }}>Field</th>
              <th style={{ width: "30%" }}>Old Value</th>
              <th style={{ width: "30%" }}>New Value</th>
            </tr>
          </thead>
          <tbody>
            {changedFields.map((key) => (
              <tr key={key}>
                <td className="text-bold">{fieldLabels[key] || key}</td>
                <td>
                  <span className="text-muted">
                    {oldValues[key] === null || oldValues[key] === undefined || oldValues[key] === ""
                      ? "—"
                      : String(oldValues[key])}
                  </span>
                </td>
                <td className="text-bold" style={{ color: "var(--primary)" }}>
                  {newValues[key] === null || newValues[key] === undefined || newValues[key] === ""
                    ? "—"
                    : String(newValues[key])}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex gap-sm justify-end mt-md">
        <button className="btn btn-secondary" onClick={onCancel} disabled={submitting}>
          Cancel
        </button>
        <button
          className="btn btn-primary"
          onClick={onConfirm}
          disabled={submitting}
        >
          {submitting ? "Saving…" : "Confirm edit"}
        </button>
      </div>
    </Modal>
  );
}
