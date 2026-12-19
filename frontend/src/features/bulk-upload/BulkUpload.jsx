//frontend\src\features\bulk-upload\BulkUpload.jsx
//
// Bulk Upload page (Sprint 7 cleanup, Batch 2).
//
// A single page with three panels — Properties, Units, Tenants — each with:
//   - "Download CSV Template" and "Download Excel Template" buttons
//   - a file picker + Preview + Confirm & Upload
//   - a results block showing imported / skipped counts with a
//     collapsible list of exactly which rows failed and why
//
// Skipped rows come back with a `reason` field the backend sets during
// per-row validation (missing required column, duplicate, bad number,
// unknown property, etc.). We surface every reason verbatim so the user
// can fix the file and re-upload rather than guess.
//
// Sprint 7.5 (Dec 2026) — upload UX polish:
//   - "Download skipped rows" / "Download error rows" buttons in every panel.
//     Exports the failed rows as CSV with the original columns plus an
//     "Error" column (fallback Row/Identifier/Error shape for XLSX uploads).
//   - Properties and Units now have a mandatory preview step, matching the
//     tenant panel. "Confirm & Upload" stays disabled until a preview has
//     run on the currently selected file and found at least one ready row.
//     Picking a different file clears the preview, so a stale preview can't
//     green-light a different file. Create-only behaviour is unchanged —
//     rows that already exist are shown as errors, never updated.
//   - Tenants now uses the same panel, so all three uploads behave the same:
//     preview required, Confirm gated on ready rows, and a Clear button. The
//     old separate TenantBulkUploadPanel is gone.
//
// Bundle 4 (Dec 2026) — tenant upload takes the optional deposit columns
// from Bundle 3 (water_deposit_rate, water_deposit_basis, garbage_deposit,
// electricity_deposit, service_charge_deposit). The preview shows them per
// row; old files without these columns work exactly as before.

import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import SEO from "../../components/SEO";
import {
  downloadPropertiesTemplate,
  downloadPropertiesTemplateXlsx,
  downloadUnitsTemplate,
  downloadUnitsTemplateXlsx,
  downloadTenantsTemplate,
  downloadTenantsTemplateXlsx,
  uploadPropertiesCSV,
  uploadUnitsCSV,
  uploadTenantsCSV,
  previewPropertiesCSV,
  previewUnitsCSV,
  previewTenantsCSV,
  downloadBlob,
} from "../../api/bulkUploads";
import { exportFailedRows } from "../../utils/csvExport";
import { createAbortController, isAbortError } from "../../utils/abortController";
import HistoricalImportPanel from "./HistoricalImportPanel";

/* ─── Shared formatters ───────────────────────────────────────────── */

const formatCurrency = (value) => {
  if (value === null || value === undefined || value === "") return "";
  const num = parseFloat(value);
  if (isNaN(num)) return value;
  return `KES ${num.toLocaleString("en-KE")}`;
};

const formatDate = (value) => {
  if (!value) return "";
  const d = new Date(value + "T00:00:00");
  if (isNaN(d.getTime())) return value;
  return d.toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
};

const dash = (v) => (v === null || v === undefined || v === "" ? "—" : v);

// Bundle 4: one line per optional deposit, e.g. "Water 3,000 (150 × 20)".
const OPTIONAL_DEPOSIT_LABELS = [
  ["water", "Water"],
  ["garbage", "Garbage"],
  ["electricity", "Electricity"],
  ["service_charge", "Service charge"],
];

const optionalDepositsText = (d) => {
  if (!d) return [];
  return OPTIONAL_DEPOSIT_LABELS.filter(([k]) => d[k]).map(([k, label]) => {
    const amount = `${label} ${Number(d[k]).toLocaleString("en-KE")}`;
    return k === "water" && d.water_rate
      ? `${amount} (${Number(d.water_rate).toLocaleString("en-KE")} × ${Number(d.water_basis).toLocaleString("en-KE")})`
      : amount;
  });
};

const renderOptionalDeposits = (r) => {
  const lines = optionalDepositsText(r.optional_deposits);
  if (lines.length === 0) return "—";
  return lines.map((line) => <div key={line}>{line}</div>);
};

/* ─── Preview column configs ──────────────────────────────────────── */
// Each entry: { header, render(row) }. Row number and Result columns are
// added by the PreviewTable automatically.

const PROPERTY_PREVIEW_COLUMNS = [
  { header: "Name", render: (r) => dash(r.name) },
  { header: "Address", render: (r) => dash(r.address) },
  { header: "City", render: (r) => dash(r.city) },
  { header: "Country", render: (r) => dash(r.country) },
];

const UNIT_PREVIEW_COLUMNS = [
  { header: "Property", render: (r) => dash(r.property_name) },
  { header: "Unit", render: (r) => dash(r.name) },
  { header: "Rent", render: (r) => dash(formatCurrency(r.rent_amount)) },
  { header: "Beds", render: (r) => dash(r.bedrooms) },
  { header: "Baths", render: (r) => dash(r.bathrooms) },
  { header: "Size (m²)", render: (r) => dash(r.size_sqm) },
  { header: "Description", render: (r) => dash(r.description) },
];

const TENANT_PREVIEW_COLUMNS = [
  { header: "Tenant", render: (r) => r.identifier },
  { header: "Unit", render: (r) => dash(r.unit_name) },
  { header: "Rent", render: (r) => formatCurrency(r.rent_amount) },
  { header: "Deposit", render: (r) => formatCurrency(r.deposit_amount) },
  { header: "Optional Deposits", render: renderOptionalDeposits },
  { header: "Start Date", render: (r) => formatDate(r.start_date) },
  { header: "End Date", render: (r) => formatDate(r.end_date) },
  { header: "Billing Day", render: (r) => dash(r.billing_day) },
  { header: "Status", render: (r) => dash(r.lease_status) },
];

export default function BulkUpload() {
  return (
    <section className="properties-page">
      <SEO title="Bulk Upload · AlphaOne" />
      <div className="flex items-center gap-sm mb-sm">
        <Link to="/owner/dashboard" className="text-sm checklist-back-link">
          ← Dashboard
        </Link>
      </div>

      <div className="properties-header">
        <div>
          <h2>Bulk Upload</h2>
          <p className="text-muted text-sm">
            Import properties, units, and tenants from CSV or Excel files.
            Download a template, fill it in, preview it, then confirm. Invalid
            rows are skipped and reported — valid rows still get imported.
          </p>
        </div>
      </div>

      <div className="card detail-card mt-md">
        <PreviewableUploadPanel
          title="Properties"
          failedRowsFilename="properties-failed-rows.csv"
          description={
            "Import multiple properties at once. Each property needs a name, " +
            "address, city, and country. Property names must be unique within " +
            "your organization."
          }
          templateCsvFn={downloadPropertiesTemplate}
          templateCsvFilename="properties-template.csv"
          templateXlsxFn={downloadPropertiesTemplateXlsx}
          templateXlsxFilename="properties-template.xlsx"
          previewFn={(f, signal) => previewPropertiesCSV(f, signal)}
          previewColumns={PROPERTY_PREVIEW_COLUMNS}
          uploadFn={(f, signal) => uploadPropertiesCSV(f, signal)}
        />
      </div>

      <div className="card detail-card mt-md">
        <PreviewableUploadPanel
          title="Units"
          failedRowsFilename="units-failed-rows.csv"
          description={
            "Import multiple units at once. Each unit references its property " +
            "by name (property_name column), so make sure the property already " +
            "exists — upload properties first if you're starting fresh. " +
            "Required columns: property_name, name, rent_amount."
          }
          templateCsvFn={downloadUnitsTemplate}
          templateCsvFilename="units-template.csv"
          templateXlsxFn={downloadUnitsTemplateXlsx}
          templateXlsxFilename="units-template.xlsx"
          previewFn={(f, signal) => previewUnitsCSV(f, signal)}
          previewColumns={UNIT_PREVIEW_COLUMNS}
          uploadFn={(f, signal) => uploadUnitsCSV(f, signal)}
        />
      </div>

      <div className="card detail-card mt-md">
        <PreviewableUploadPanel
          title="Tenants"
          failedRowsFilename="tenants-failed-rows.csv"
          description={
            "Import multiple tenants at once. You can now include lease information " +
            "so tenants are onboarded with their units in one step. Each tenant needs " +
            "a full name and phone number. Phone numbers and emails must be unique " +
            "within your organization. Landlord phone numbers cannot be used. " +
            "When using Excel, set phone column cells to Text format before " +
            "entering numbers so leading zeros are preserved. " +
            "Optional deposit columns (water_deposit_rate + water_deposit_basis, " +
            "garbage_deposit, electricity_deposit, service_charge_deposit) can be " +
            "left blank; a filled one must be switched on for that property in " +
            "Edit Property. Older templates without these columns still work."
          }
          templateCsvFn={downloadTenantsTemplate}
          templateCsvFilename="tenants-template.csv"
          templateXlsxFn={downloadTenantsTemplateXlsx}
          templateXlsxFilename="tenants-template.xlsx"
          previewFn={(f, signal) => previewTenantsCSV(f, signal)}
          previewColumns={TENANT_PREVIEW_COLUMNS}
          uploadFn={(f, signal) => uploadTenantsCSV(f, signal)}
          renderImportedExtra={(r) => (
            <>
              {r.unit_name && ` → ${r.unit_name}`}
              {r.rent_amount && ` (Rent: ${formatCurrency(r.rent_amount)})`}
              {optionalDepositsText(r.optional_deposits).length > 0 &&
                ` · ${optionalDepositsText(r.optional_deposits).join(", ")}`}
            </>
          )}
        />
      </div>

      {/* Sprint 7.5 (A): historical import — former tenants, dated leases,
          generated rent charges, deposits and payments up to a cut-off. */}
      <div className="card detail-card mt-md">
        <HistoricalImportPanel />
      </div>
    </section>
  );
}

/* ─── Shared preview table ────────────────────────────────────────── */

function PreviewTable({ rows, columns }) {
  return (
    <div style={{ overflowX: "auto" }}>
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.875rem" }}>
        <thead>
          <tr style={{ borderBottom: "2px solid #e5e7eb", textAlign: "left" }}>
            <th style={{ padding: "0.5rem" }}>Row</th>
            {columns.map((c) => (
              <th key={c.header} style={{ padding: "0.5rem" }}>{c.header}</th>
            ))}
            <th style={{ padding: "0.5rem" }}>Result</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.row_number} style={{ borderBottom: "1px solid #f3f4f6" }}>
              <td style={{ padding: "0.5rem" }}>{r.row_number}</td>
              {columns.map((c) => (
                <td key={c.header} style={{ padding: "0.5rem" }}>{c.render(r)}</td>
              ))}
              <td style={{ padding: "0.5rem" }}>
                {r.status === "ready" ? (
                  <span style={{ color: "#16a34a", fontWeight: 500 }}>READY</span>
                ) : (
                  <span style={{ color: "#dc2626", fontWeight: 500 }}>ERROR: {r.reason}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ─── Shared result block (post-upload) ───────────────────────────── */

function UploadResult({ result, title, onDownloadSkipped, renderImportedExtra }) {
  return (
    <div className="mt-md">
      <div className="text-sm">
        <strong style={{ color: "#16a34a" }}>{result.imported_count}</strong>{" "}
        imported ·{" "}
        <strong style={{ color: result.skipped_count > 0 ? "#dc2626" : "#6b7280" }}>
          {result.skipped_count}
        </strong>{" "}
        skipped · {result.total_rows} data row{result.total_rows === 1 ? "" : "s"} in file
      </div>

      {result.imported.length > 0 && (
        <details className="mt-sm">
          <summary className="text-sm" style={{ cursor: "pointer", color: "#16a34a" }}>
            ✓ Imported ({result.imported.length})
          </summary>
          <ul style={{ paddingLeft: "1.5rem", fontSize: "0.875rem", marginTop: 4 }}>
            {result.imported.map((r) => (
              <li key={`imp-${r.row_number}`}>
                Row {r.row_number}: {r.identifier}
                {renderImportedExtra ? renderImportedExtra(r) : null}
              </li>
            ))}
          </ul>
        </details>
      )}

      {result.skipped.length > 0 && (
        <details open className="mt-sm">
          <summary className="text-sm" style={{ cursor: "pointer", color: "#dc2626" }}>
            ✗ Skipped ({result.skipped.length})
          </summary>
          <ul style={{ paddingLeft: "1.5rem", fontSize: "0.875rem", marginTop: 4 }}>
            {result.skipped.map((r) => (
              <li key={`skp-${r.row_number}`}>
                Row {r.row_number}: <strong>{r.identifier}</strong> — {r.reason}
              </li>
            ))}
          </ul>
          <div className="mt-sm">
            <button
              className="btn btn-secondary btn-sm"
              onClick={onDownloadSkipped}
              title="Download the skipped rows as a CSV you can fix and re-upload"
            >
              Download {result.skipped.length} skipped row
              {result.skipped.length === 1 ? "" : "s"}
            </button>
          </div>
        </details>
      )}

      {result.imported_count > 0 && (
        <p className="text-sm text-muted mt-sm">
          Refresh the {title.toLowerCase()} list page to see the imported rows.
        </p>
      )}
    </div>
  );
}

/* ─── Properties / Units panel with mandatory preview ─────────────── */

function PreviewableUploadPanel({
  title,
  description,
  templateCsvFn,
  templateCsvFilename,
  templateXlsxFn,
  templateXlsxFilename,
  previewFn,
  previewColumns,
  uploadFn,
  failedRowsFilename,
  renderImportedExtra,
}) {
  const fileInputRef = useRef(null);
  const abortRef = useRef(null);
  const [file, setFile] = useState(null);
  const [previewing, setPreviewing] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [csvLoading, setCsvLoading] = useState(false);
  const [xlsxLoading, setXlsxLoading] = useState(false);

  const handleDownloadTemplate = async (fn, filename, setLoading) => {
    setLoading(true);
    try {
      const blob = await fn();
      downloadBlob(blob, filename);
    } catch (err) {
      alert(err?.response?.data?.detail || "Failed to download template");
    } finally {
      setLoading(false);
    }
  };

  // A new file invalidates any preview/result from the previous file.
  const handleFileChange = (e) => {
    setFile(e.target.files[0] || null);
    setPreview(null);
    setResult(null);
    setError("");
  };

  const handleClear = () => {
    setFile(null);
    setPreview(null);
    setResult(null);
    setError("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleCancel = () => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    setFile(null);
    setPreview(null);
    setResult(null);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handlePreview = async () => {
    if (!file) return;
    setPreviewing(true);
    setError("");
    setPreview(null);
    setResult(null);
    abortRef.current = createAbortController();
    try {
      const data = await previewFn(file, abortRef.current.signal);
      setPreview(data);
    } catch (err) {
      if (isAbortError(err)) return;
      setError(err?.response?.data?.detail || "Preview failed");
    } finally {
      setPreviewing(false);
      abortRef.current = null;
    }
  };

  const handleUpload = async () => {
    if (!file || !preview) return;
    setUploading(true);
    setError("");
    setResult(null);
    abortRef.current = createAbortController();
    try {
      const data = await uploadFn(file, abortRef.current.signal);
      setResult(data);
      setPreview(null);
    } catch (err) {
      if (isAbortError(err)) return;
      setError(err?.response?.data?.detail || "Upload failed");
    } finally {
      setUploading(false);
      abortRef.current = null;
    }
  };

  const handleDownloadPreviewErrors = async () => {
    if (!preview) return;
    const errorRows = preview.rows
      .filter((r) => r.status === "error")
      .map((r) => ({ row_number: r.row_number, identifier: r.identifier, reason: r.reason }));
    if (errorRows.length === 0) return;
    await exportFailedRows(
      file,
      errorRows,
      failedRowsFilename.replace("-failed-rows", "-preview-errors"),
    );
  };

  const handleDownloadSkipped = async () => {
    if (!result || !result.skipped || result.skipped.length === 0) return;
    await exportFailedRows(file, result.skipped, failedRowsFilename);
  };

  // Upload is only allowed once a preview of THIS file found ready rows.
  const canConfirm =
    !!file && !!preview && preview.ready_count > 0 && !uploading && !previewing;

  const confirmLabel = uploading
    ? "Uploading…"
    : preview && preview.ready_count > 0
      ? `Confirm & Upload ${preview.ready_count}`
      : "Confirm & Upload";

  return (
    <div>
      <h3>{title}</h3>
      <p className="text-sm text-muted">{description}</p>

      <div className="flex gap-sm items-center flex-wrap mt-md">
        <button
          className="btn btn-secondary btn-sm"
          onClick={() => handleDownloadTemplate(templateCsvFn, templateCsvFilename, setCsvLoading)}
          disabled={csvLoading || xlsxLoading}
        >
          {csvLoading ? "Preparing…" : "CSV Template"}
        </button>

        <button
          className="btn btn-secondary btn-sm"
          onClick={() => handleDownloadTemplate(templateXlsxFn, templateXlsxFilename, setXlsxLoading)}
          disabled={csvLoading || xlsxLoading}
        >
          {xlsxLoading ? "Preparing…" : "Excel Template"}
        </button>

        <label className="btn btn-secondary btn-sm">
          Upload Here
          <input
            type="file"
            accept=".csv,.xlsx"
            onChange={handleFileChange}
            disabled={uploading || previewing}
            ref={fileInputRef}
            style={{ display: "none" }}
          />
        </label>

        <button
          className="btn btn-secondary btn-sm"
          onClick={handlePreview}
          disabled={!file || previewing || uploading}
        >
          {previewing ? "Previewing…" : "Preview"}
        </button>

        <button
          className="btn btn-primary btn-sm"
          onClick={handleUpload}
          disabled={!canConfirm}
          title={!preview ? "Preview the file first" : undefined}
        >
          {confirmLabel}
        </button>

        {(file || preview || result) && (
          <>
            <button
              className="btn btn-secondary btn-sm"
              onClick={handleClear}
              disabled={uploading || previewing}
            >
              Clear
            </button>
            {(uploading || previewing) && (
              <button
                className="btn btn-secondary btn-sm"
                onClick={handleCancel}
              >
                Cancel
              </button>
            )}
          </>
        )}
      </div>

      {file && !preview && !result && !previewing && (
        <p className="text-sm text-muted mt-sm">
          Click <strong>Preview</strong> to check the file before anything is saved.
        </p>
      )}

      {error && <div className="error-text mt-sm">{error}</div>}

      {preview && (
        <div className="mt-md">
          <div className="text-sm mb-sm">
            <strong style={{ color: "#16a34a" }}>{preview.ready_count}</strong>{" "}
            ready to create ·{" "}
            <strong style={{ color: preview.error_count > 0 ? "#dc2626" : "#6b7280" }}>
              {preview.error_count}
            </strong>{" "}
            will be skipped · {preview.total_rows} data row
            {preview.total_rows === 1 ? "" : "s"} in file
          </div>

          {preview.ready_count === 0 && (
            <p className="text-sm mb-sm" style={{ color: "#dc2626" }}>
              No rows can be imported. Fix the errors below and preview again.
            </p>
          )}

          {preview.error_count > 0 && (
            <div className="mb-sm">
              <button
                className="btn btn-secondary btn-sm"
                onClick={handleDownloadPreviewErrors}
                title="Download the rows with errors as a CSV you can fix and re-upload"
              >
                Download {preview.error_count} error row
                {preview.error_count === 1 ? "" : "s"}
              </button>
            </div>
          )}

          {preview.rows.length > 0 && (
            <PreviewTable rows={preview.rows} columns={previewColumns} />
          )}
        </div>
      )}

      {result && (
        <UploadResult
          result={result}
          title={title}
          onDownloadSkipped={handleDownloadSkipped}
          renderImportedExtra={renderImportedExtra}
        />
      )}
    </div>
  );
}
