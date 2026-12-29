// frontend/src/components/ExportMenu.jsx
//
// "Export" button with an Excel / PDF menu (Batch B, Item 1).
//
// Props:
//   columns  [{ label, value: (row) => any }] — match the visible table
//   rows     the current filtered rows (client-side lists), OR
//   getRows  async () => rows — for server-paginated lists, so the export
//            covers every row matching the filters, not just the page shown
//   filename base file name, e.g. "payments" (a date is added)
//   title    heading printed on the PDF
//   disabled e.g. when the list is empty
import { useEffect, useRef, useState } from "react";
import { FiDownload } from "react-icons/fi";
import { exportExcel, exportPdf } from "../utils/exportTable";

export default function ExportMenu({ columns, rows, getRows, filename, title, disabled }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const ref = useRef(null);

  // Close the menu on an outside click or Escape.
  useEffect(() => {
    if (!open) return;
    const onClick = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const isEmpty = !getRows && (!rows || rows.length === 0);

  const run = async (kind) => {
    setOpen(false);
    setBusy(true);
    setError("");
    try {
      const data = getRows ? await getRows() : rows;
      const list = Array.isArray(data) ? data : data?.items || [];
      const args = { columns, rows: list, filename, title, sheetName: title || filename };
      if (kind === "xlsx") exportExcel(args);
      else exportPdf(args);
    } catch (err) {
      setError(err?.response?.data?.detail || "Export failed. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div ref={ref} style={{ position: "relative", display: "inline-block" }}>
      <button
        type="button"
        className="btn btn-secondary btn-sm"
        onClick={() => setOpen((o) => !o)}
        disabled={disabled || busy || isEmpty}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <FiDownload size={14} aria-hidden="true" style={{ marginRight: 6 }} />
        {busy ? "Preparing…" : "Export"}
      </button>

      {open && (
        <div
          role="menu"
          className="card"
          style={{
            position: "absolute",
            right: 0,
            top: "calc(100% + 4px)",
            zIndex: 20,
            minWidth: 160,
            padding: 4,
            display: "flex",
            flexDirection: "column",
          }}
        >
          <button type="button" role="menuitem" className="btn-ghost" style={{ textAlign: "left", padding: "8px 12px" }} onClick={() => run("xlsx")}>
            Excel (.xlsx)
          </button>
          <button type="button" role="menuitem" className="btn-ghost" style={{ textAlign: "left", padding: "8px 12px" }} onClick={() => run("pdf")}>
            PDF (.pdf)
          </button>
        </div>
      )}

      {error && <div className="error-text text-sm mt-xs">{error}</div>}
    </div>
  );
}
