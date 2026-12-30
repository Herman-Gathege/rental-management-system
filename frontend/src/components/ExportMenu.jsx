// frontend/src/components/ExportMenu.jsx
//
// "Export" button with an Excel / CSV / PDF menu (Batch B, Item 1).
//
// Props:
//   columns  [{ label, value: (row) => any }] — match the visible table
//   rows     the current filtered rows (client-side lists), OR
//   getRows  async () => rows — for server-paginated lists, so the export
//            covers every row matching the filters, not just the page shown
//   filename base file name, e.g. "payments" (a date is added)
//   title    heading printed on the PDF
//   disabled e.g. when the list is empty
//
// Dec 2026: CSV (.csv) added — same columns and rows as the Excel export.
import { useEffect, useRef, useState } from "react";
import { FiDownload, FiChevronDown, FiFileText, FiFile, FiList } from "react-icons/fi";
import { Button, Menu, MenuItem, CircularProgress } from "@mui/material";
import { exportExcel, exportCsv, exportPdf } from "../utils/exportTable";

export default function ExportMenu({ columns, rows, getRows, filename, title, disabled }) {
  const [anchorEl, setAnchorEl] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const ref = useRef(null);

  const open = Boolean(anchorEl);
  const isEmpty = !getRows && (!rows || rows.length === 0);

  useEffect(() => {
    if (!open) return;
    const onKey = (e) => e.key === "Escape" && setAnchorEl(null);
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  const handleOpen = (e) => setAnchorEl(e.currentTarget);
  const handleClose = () => setAnchorEl(null);

  const run = async (kind) => {
    setAnchorEl(null);
    setBusy(true);
    setError("");
    try {
      const data = getRows ? await getRows() : rows;
      const list = Array.isArray(data) ? data : data?.items || [];
      const args = { columns, rows: list, filename, title, sheetName: title || filename };
      if (kind === "xlsx") exportExcel(args);
      else if (kind === "csv") exportCsv(args);
      else exportPdf(args);
    } catch (err) {
      setError(err?.response?.data?.detail || "Export failed. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div ref={ref} style={{ position: "relative", display: "inline-block" }}>
      <Button
        variant="outlined"
        size="small"
        onClick={handleOpen}
        disabled={disabled || busy || isEmpty}
        aria-haspopup="true"
        aria-expanded={open ? "true" : undefined}
        aria-controls={open ? "export-menu" : undefined}
        startIcon={<FiDownload size={14} aria-hidden="true" />}
        endIcon={busy ? <CircularProgress size={14} /> : <FiChevronDown size={14} aria-hidden="true" />}
      >
        {busy ? "Preparing…" : "Export"}
      </Button>

      <Menu
        id="export-menu"
        anchorEl={anchorEl}
        open={open}
        onClose={handleClose}
      >
        <MenuItem onClick={() => run("xlsx")} disabled={busy}>
          <FiFileText size={14} aria-hidden="true" style={{ marginRight: 8 }} />
          Excel (.xlsx)
        </MenuItem>
        <MenuItem onClick={() => run("csv")} disabled={busy}>
          <FiList size={14} aria-hidden="true" style={{ marginRight: 8 }} />
          CSV (.csv)
        </MenuItem>
        <MenuItem onClick={() => run("pdf")} disabled={busy}>
          <FiFile size={14} aria-hidden="true" style={{ marginRight: 8 }} />
          PDF (.pdf)
        </MenuItem>
      </Menu>

      {error && <div className="error-text text-sm mt-xs">{error}</div>}
    </div>
  );
}
