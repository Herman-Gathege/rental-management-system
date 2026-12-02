//frontend/src/features/bulk-upload/HistoricalImportPanel.jsx
//
// Historical data import — Sprint 7.5 (Dec 2026), workstream A.
//
// Flow: download template → set cut-off → pick .xlsx → Preview →
// fix every error → tick the confirmation → Import → reconciliation report.
//
// Safety rules surfaced in the UI:
//   - Import is all-or-nothing. The button stays disabled while the preview
//     has ANY error, and the server re-checks on commit.
//   - Picking a different file or changing the cut-off clears the preview,
//     so a stale preview can never approve a different import.
//   - Payments must be typed rent/deposit in the file; the UI never guesses.
//   - No tenant WhatsApp/email messages are sent.

import { useRef, useState } from "react";
import {
  downloadHistoricalTemplate,
  previewHistoricalImport,
  commitHistoricalImport,
  downloadBlob,
} from "../../api/bulkUploads";
import { rowsToCSV, downloadCSV } from "../../utils/csvExport";

const DEFAULT_CUTOFF = "2026-11-30";

const money = (v) => {
  if (v === null || v === undefined || v === "") return "—";
  const n = parseFloat(v);
  if (isNaN(n)) return v;
  return `KES ${n.toLocaleString("en-KE", { maximumFractionDigits: 2 })}`;
};

const fmtDate = (v) => {
  if (!v) return "—";
  const d = new Date(v + "T00:00:00");
  if (isNaN(d.getTime())) return v;
  return d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
};

const cell = { padding: "0.5rem", verticalAlign: "top" };
const headRow = { borderBottom: "2px solid #e5e7eb", textAlign: "left" };
const bodyRow = { borderBottom: "1px solid #f3f4f6" };
const GREEN = "#16a34a";
const RED = "#dc2626";
const AMBER = "#b45309";
const GREY = "#6b7280";

function ResultCell({ row }) {
  return (
    <td style={cell}>
      {row.status === "ready" && <span style={{ color: GREEN, fontWeight: 500 }}>READY</span>}
      {row.status === "duplicate" && (
        <span style={{ color: GREY, fontWeight: 500 }}>ALREADY IMPORTED — skipped</span>
      )}
      {row.status === "error" &&
        row.errors.map((e, i) => (
          <div key={i} style={{ color: RED, fontWeight: 500 }}>ERROR: {e}</div>
        ))}
      {row.warnings.map((w, i) => (
        <div key={`w${i}`} style={{ color: AMBER, fontSize: "0.8rem" }}>⚠ {w}</div>
      ))}
    </td>
  );
}

function Stat({ label, value, color }) {
  return (
    <div style={{ minWidth: 130 }}>
      <div className="text-xs text-muted">{label}</div>
      <div className="text-bold" style={{ color: color || "inherit" }}>{value}</div>
    </div>
  );
}

export default function HistoricalImportPanel() {
  const fileInputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [cutoff, setCutoff] = useState(DEFAULT_CUTOFF);
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [importing, setImporting] = useState(false);
  const [templateLoading, setTemplateLoading] = useState(false);

  const busy = previewing || importing;

  const resetOutcome = () => {
    setPreview(null);
    setResult(null);
    setError("");
    setConfirmed(false);
  };

  const handleFileChange = (e) => {
    setFile(e.target.files[0] || null);
    resetOutcome();
  };

  const handleCutoffChange = (e) => {
    setCutoff(e.target.value);
    resetOutcome();
  };

  const handleClear = () => {
    setFile(null);
    resetOutcome();
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleTemplate = async () => {
    setTemplateLoading(true);
    try {
      const blob = await downloadHistoricalTemplate();
      downloadBlob(blob, "historical-import-template.xlsx");
    } catch (err) {
      alert(err?.response?.data?.detail || "Failed to download template");
    } finally {
      setTemplateLoading(false);
    }
  };

  const handlePreview = async () => {
    if (!file || !cutoff) return;
    setPreviewing(true);
    resetOutcome();
    try {
      setPreview(await previewHistoricalImport(file, cutoff));
    } catch (err) {
      setError(err?.response?.data?.detail || "Preview failed");
    } finally {
      setPreviewing(false);
    }
  };

  const handleImport = async () => {
    if (!file || !preview?.summary?.can_commit || !confirmed) return;
    setImporting(true);
    setError("");
    try {
      const data = await commitHistoricalImport(file, cutoff);
      setResult(data);
      setPreview(null);
      setConfirmed(false);
    } catch (err) {
      setError(err?.response?.data?.detail || "Import failed — nothing was saved.");
    } finally {
      setImporting(false);
    }
  };

  // Errors from both sheets in one CSV the landlord can work through.
  const handleDownloadErrors = () => {
    if (!preview) return;
    const rows = [...preview.leases, ...preview.payments]
      .filter((r) => r.status === "error")
      .map((r) => ({
        Sheet: r.sheet,
        Row: r.row_number,
        lease_ref: r.lease_ref,
        Tenant: r.tenant_name,
        Error: r.errors.join("; "),
      }));
    if (rows.length === 0) return;
    downloadCSV(
      "historical-import-errors.csv",
      rowsToCSV(rows, ["Sheet", "Row", "lease_ref", "Tenant", "Error"]),
    );
  };

  const handleDownloadReconciliation = () => {
    if (!result) return;
    const headers = [
      "lease_ref", "tenant_name", "unit", "period", "lease_status",
      "rent_charged", "rent_paid", "rent_arrears", "rent_credit",
      "deposit_required", "deposit_paid",
    ];
    downloadCSV(
      `historical-import-reconciliation-${result.cutoff_date}.csv`,
      rowsToCSV(result.reconciliation, headers),
    );
  };

  const s = preview?.summary;
  // Show errors first so the landlord sees what to fix without scrolling.
  const sortRows = (rows) =>
    [...rows].sort((a, b) => {
      const rank = (r) => (r.status === "error" ? 0 : r.warnings.length ? 1 : 2);
      return rank(a) - rank(b) || a.row_number - b.row_number;
    });

  return (
    <div>
      <h3>Historical data (past tenants, leases &amp; payments)</h3>
      <p className="text-sm text-muted">
        Import up to two years of rental history: former and current tenants,
        each tenancy as its own dated lease, and every rent and deposit payment.
        Monthly rent charges are generated from each lease up to the cut-off.
        Properties and units must already exist. Nothing is saved until the
        preview has no errors and you confirm. <strong>No messages are sent to tenants.</strong>
      </p>

      <div className="flex gap-sm items-center flex-wrap mt-md">
        <button className="btn btn-secondary btn-sm" onClick={handleTemplate} disabled={templateLoading}>
          {templateLoading ? "Preparing…" : "Excel Template"}
        </button>

        <label className="text-sm flex items-center gap-sm">
          History up to
          <input
            type="date"
            className="input"
            value={cutoff}
            max={new Date().toISOString().split("T")[0]}
            onChange={handleCutoffChange}
            disabled={busy}
            style={{ width: "auto" }}
          />
        </label>

        <input type="file" accept=".xlsx" onChange={handleFileChange} disabled={busy} ref={fileInputRef} />

        <button className="btn btn-secondary btn-sm" onClick={handlePreview} disabled={!file || !cutoff || busy}>
          {previewing ? "Checking…" : "Preview"}
        </button>

        {(file || preview || result) && (
          <button className="btn btn-secondary btn-sm" onClick={handleClear} disabled={busy}>
            Clear
          </button>
        )}
      </div>

      <p className="text-xs text-muted mt-xs">
        Live billing should start the month after the cut-off. Default: history through 30 Nov 2026, live from December 2026.
      </p>

      {error && <div className="error-text mt-sm">{error}</div>}

      {preview && (
        <div className="mt-md">
          <div className="flex gap-md flex-wrap mb-sm">
            <Stat label="Errors to fix" value={s.error_count} color={s.error_count ? RED : GREEN} />
            <Stat label="Warnings" value={s.warning_count} color={s.warning_count ? AMBER : GREY} />
            <Stat label="New ended leases" value={s.leases_new_ended} />
            <Stat label="New active leases" value={s.leases_new_active} />
            <Stat label="Existing leases (history added)" value={s.leases_existing} />
            <Stat label="New / reused tenants" value={`${s.tenants_new} / ${s.tenants_reused}`} />
            <Stat label={`Rent charges (${s.rent_charges_count})`} value={money(s.rent_charges_total)} />
            <Stat label="Deposit charges" value={s.deposit_charges_count} />
            <Stat label={`Rent payments`} value={money(s.rent_payments_total)} />
            <Stat label={`Deposit payments`} value={money(s.deposit_payments_total)} />
            <Stat label="Payments new / already imported" value={`${s.payments_new} / ${s.payments_duplicate}`} />
          </div>

          {s.error_count > 0 && (
            <div className="info-banner-warning mb-sm" style={{ padding: "0.75rem 1rem" }}>
              <p className="text-sm">
                <strong>{s.error_count} row(s) have errors.</strong> The import is all-or-nothing, so
                fix them in your Excel file and preview again.
              </p>
              <button className="btn btn-secondary btn-sm mt-sm" onClick={handleDownloadErrors}>
                Download error list
              </button>
            </div>
          )}

          {s.nothing_to_import && (
            <p className="text-sm mb-sm" style={{ color: GREY }}>
              Everything in this file is already in AlphaOne — nothing new to import.
            </p>
          )}

          <details open className="mt-sm">
            <summary className="text-sm text-bold" style={{ cursor: "pointer" }}>
              Leases sheet ({preview.leases.length} rows)
            </summary>
            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.85rem" }}>
                <thead>
                  <tr style={headRow}>
                    <th style={cell}>Row</th>
                    <th style={cell}>Ref</th>
                    <th style={cell}>Tenant</th>
                    <th style={cell}>Unit</th>
                    <th style={cell}>Period</th>
                    <th style={cell}>Rent / Deposit</th>
                    <th style={cell}>Will do</th>
                    <th style={cell}>Rent charges</th>
                    <th style={cell}>Paid in file (rent / deposit)</th>
                    <th style={cell}>Result</th>
                  </tr>
                </thead>
                <tbody>
                  {sortRows(preview.leases).map((r) => (
                    <tr key={`L${r.row_number}`} style={bodyRow}>
                      <td style={cell}>{r.row_number}</td>
                      <td style={cell}>{r.lease_ref || "—"}</td>
                      <td style={cell}>
                        {r.tenant_name || "—"}
                        {r.tenant_match && (
                          <div className="text-xs text-muted">
                            {r.tenant_match === "existing" ? "existing tenant" : "new tenant"}
                          </div>
                        )}
                      </td>
                      <td style={cell}>{r.unit || "—"}</td>
                      <td style={cell}>
                        {fmtDate(r.start_date)} → {r.end_date ? fmtDate(r.end_date) : "ongoing"}
                      </td>
                      <td style={cell}>
                        {money(r.rent_amount)}
                        <div className="text-xs text-muted">dep {money(r.deposit_amount)}</div>
                      </td>
                      <td style={cell}>{r.action || "—"}</td>
                      <td style={cell}>
                        {r.rent_charges_count} · {money(r.rent_charges_total)}
                      </td>
                      <td style={cell}>
                        {money(r.rent_paid_in_file)}
                        <div className="text-xs text-muted">{money(r.deposit_paid_in_file)}</div>
                      </td>
                      <ResultCell row={r} />
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>

          <details open={preview.payments.some((p) => p.status === "error")} className="mt-sm">
            <summary className="text-sm text-bold" style={{ cursor: "pointer" }}>
              Payments sheet ({preview.payments.length} rows)
            </summary>
            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.85rem" }}>
                <thead>
                  <tr style={headRow}>
                    <th style={cell}>Row</th>
                    <th style={cell}>Lease ref</th>
                    <th style={cell}>Tenant</th>
                    <th style={cell}>Date</th>
                    <th style={cell}>Amount</th>
                    <th style={cell}>Type</th>
                    <th style={cell}>Method</th>
                    <th style={cell}>Reference</th>
                    <th style={cell}>Result</th>
                  </tr>
                </thead>
                <tbody>
                  {sortRows(preview.payments).map((r) => (
                    <tr key={`P${r.row_number}`} style={bodyRow}>
                      <td style={cell}>{r.row_number}</td>
                      <td style={cell}>{r.lease_ref || "—"}</td>
                      <td style={cell}>{r.tenant_name || "—"}</td>
                      <td style={cell}>{fmtDate(r.payment_date)}</td>
                      <td style={cell}>{money(r.amount)}</td>
                      <td style={cell}>{r.payment_type || "—"}</td>
                      <td style={cell}>{r.payment_method || "—"}</td>
                      <td style={cell}>{r.reference || "—"}</td>
                      <ResultCell row={r} />
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>

          {s.can_commit && (
            <div className="mt-md" style={{ borderTop: "1px solid #e5e7eb", paddingTop: "0.75rem" }}>
              <label className="flex items-center gap-sm text-sm">
                <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                <span>
                  I've reviewed this. Import history up to <strong>{fmtDate(s.cutoff_date)}</strong> —{" "}
                  {s.leases_new_ended + s.leases_new_active} new lease(s), {s.rent_charges_count} rent charge(s),{" "}
                  {s.payments_new} payment(s). No messages will be sent to tenants.
                </span>
              </label>
              <button
                className="btn btn-primary btn-sm mt-sm"
                onClick={handleImport}
                disabled={!confirmed || importing}
              >
                {importing ? "Importing…" : "Import history"}
              </button>
            </div>
          )}
        </div>
      )}

      {result && (
        <div className="mt-md">
          <div className="text-sm text-bold" style={{ color: GREEN }}>
            ✓ History imported through {fmtDate(result.cutoff_date)}.
          </div>
          <div className="flex gap-md flex-wrap mt-sm mb-sm">
            <Stat label="New tenants" value={result.tenants_created} />
            <Stat label="New leases" value={result.leases_created} />
            <Stat label="Existing leases updated" value={result.leases_existing_updated} />
            <Stat label="Rent charges" value={result.rent_charges_created} />
            <Stat label="Deposit charges" value={result.deposit_charges_created} />
            <Stat label="Payments" value={result.payments_created} />
            <Stat label="Skipped (already imported)" value={result.payments_skipped_duplicate} />
          </div>

          <div className="text-sm text-bold mt-sm">Reconciliation — check these against your records</div>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.85rem" }}>
              <thead>
                <tr style={headRow}>
                  <th style={cell}>Ref</th>
                  <th style={cell}>Tenant</th>
                  <th style={cell}>Unit</th>
                  <th style={cell}>Period</th>
                  <th style={cell}>Rent charged</th>
                  <th style={cell}>Rent paid</th>
                  <th style={cell}>Arrears</th>
                  <th style={cell}>Credit</th>
                  <th style={cell}>Deposit required</th>
                  <th style={cell}>Deposit paid</th>
                </tr>
              </thead>
              <tbody>
                {result.reconciliation.map((r) => (
                  <tr key={r.lease_id} style={bodyRow}>
                    <td style={cell}>{r.lease_ref}</td>
                    <td style={cell}>{r.tenant_name}</td>
                    <td style={cell}>{r.unit}</td>
                    <td style={cell}>{r.period}</td>
                    <td style={cell}>{money(r.rent_charged)}</td>
                    <td style={cell}>{money(r.rent_paid)}</td>
                    <td style={{ ...cell, color: parseFloat(r.rent_arrears) > 0 ? RED : "inherit" }}>
                      {money(r.rent_arrears)}
                    </td>
                    <td style={cell}>{money(r.rent_credit)}</td>
                    <td style={cell}>{money(r.deposit_required)}</td>
                    <td style={cell}>{money(r.deposit_paid)}</td>
                  </tr>
                ))}
                <tr style={{ fontWeight: 600 }}>
                  <td style={cell} colSpan={4}>Totals</td>
                  <td style={cell}>{money(result.totals.rent_charged)}</td>
                  <td style={cell}>{money(result.totals.rent_paid)}</td>
                  <td style={cell} colSpan={2}></td>
                  <td style={cell}>{money(result.totals.deposit_required)}</td>
                  <td style={cell}>{money(result.totals.deposit_paid)}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <button className="btn btn-secondary btn-sm mt-sm" onClick={handleDownloadReconciliation}>
            Download reconciliation (CSV)
          </button>
        </div>
      )}
    </div>
  );
}
