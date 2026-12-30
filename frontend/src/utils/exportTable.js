// frontend/src/utils/exportTable.js
//
// Table export helper (Batch B, Item 1). Turns { columns, rows } into an
// Excel (.xlsx), CSV (.csv) or PDF (.pdf) download.
//
//   columns: [{ label: "Tenant", value: (row) => row.tenant_name }, ...]
//   rows:    the rows to export — callers pass the CURRENT filtered rows.
//
// Numbers stay numbers in Excel (so they can be summed); everything else is
// written as text. Empty rows still produce a file with the header row.
import * as XLSX from "xlsx";
import { jsPDF } from "jspdf";
import autoTable from "jspdf-autotable";

const cellValue = (col, row) => {
  const v = col.value(row);
  if (v === null || v === undefined) return "";
  return v;
};

export function buildMatrix(columns, rows) {
  const head = columns.map((c) => c.label);
  const body = (rows || []).map((r) => columns.map((c) => cellValue(c, r)));
  return { head, body };
}

// "Payments" -> "payments-2026-12-29"
const stamped = (filename) => {
  const d = new Date();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${filename}-${d.getFullYear()}-${mm}-${dd}`;
};

export function exportExcel({ columns, rows, filename, sheetName = "Sheet1" }) {
  const { head, body } = buildMatrix(columns, rows);
  const sheet = XLSX.utils.aoa_to_sheet([head, ...body]);
  // Rough column widths from the longest value in each column.
  sheet["!cols"] = head.map((h, i) => ({
    wch: Math.min(
      50,
      Math.max(String(h).length, ...body.map((r) => String(r[i] ?? "").length)) + 2
    ),
  }));
  const book = XLSX.utils.book_new();
  // Sheet names are limited to 31 characters and can't contain : \ / ? * [ ]
  XLSX.utils.book_append_sheet(book, sheet, sheetName.replace(/[:\\/?*[\]]/g, "").slice(0, 31));
  XLSX.writeFile(book, `${stamped(filename)}.xlsx`);
}

// CSV: RFC 4180 quoting, CRLF line endings, and a UTF-8 BOM so Excel shows
// characters like "—" and "·" correctly when the file is double-clicked.
const csvCell = (v) => {
  const s = v === null || v === undefined ? "" : String(v);
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

export function exportCsv({ columns, rows, filename }) {
  const { head, body } = buildMatrix(columns, rows);
  const text = [head, ...body].map((r) => r.map(csvCell).join(",")).join("\r\n");
  const blob = new Blob(["\uFEFF" + text], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${stamped(filename)}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function exportPdf({ columns, rows, filename, title }) {
  const { head, body } = buildMatrix(columns, rows);
  // Wide tables go landscape so they stay readable on A4.
  const doc = new jsPDF({
    orientation: columns.length > 6 ? "landscape" : "portrait",
    unit: "pt",
    format: "a4",
  });
  doc.setFontSize(14);
  doc.text(title || filename, 40, 40);
  doc.setFontSize(9);
  doc.setTextColor(110);
  doc.text(`Exported ${new Date().toLocaleString("en-GB")} · ${body.length} row${body.length === 1 ? "" : "s"}`, 40, 56);
  autoTable(doc, {
    head: [head],
    body: body.map((r) => r.map((v) => (typeof v === "number" ? v.toLocaleString("en-KE") : String(v)))),
    startY: 68,
    margin: { left: 40, right: 40 },
    styles: { fontSize: 8, cellPadding: 4, overflow: "linebreak" },
    headStyles: { fillColor: [37, 99, 235], textColor: 255 },
    alternateRowStyles: { fillColor: [245, 247, 250] },
  });
  doc.save(`${stamped(filename)}.pdf`);
}
