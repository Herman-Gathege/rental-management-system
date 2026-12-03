// frontend/src/utils/csvExport.js
//
// CSV utilities — Sprint 7.5 (payment & bulk-upload UX polish, Dec 2026).
//
// Three small jobs:
//   1. rowsToCSV + downloadCSV — generate and download CSV files in the browser
//   2. parseCSVFile — read a File object (CSV) back into row objects, preserving
//      1-based row numbers that match the backend's row_number convention
//   3. exportFailedRows — orchestration: given the original uploaded File and a
//      list of failed rows from the backend, produce a "<name>-failed-rows.csv"
//      the user can correct and re-upload
//
// When the uploaded file was CSV, failed-rows.csv reproduces the original
// columns + an "Error" column at the end (Option A per the spec — easy to fix
// and re-upload). When it was XLSX (or no file is available), we fall back to a
// minimal {row_number, identifier, Error} CSV, since re-parsing XLSX in the
// browser would require a 400KB library and that's out of scope.
//
// CSV generation is RFC 4180 compliant — fields containing commas, quotes or
// newlines are properly quoted and internal quotes escaped. The parser handles
// the same.

function escapeCSVField(value) {
  if (value === null || value === undefined) return "";
  const s = String(value);
  // Quote if the field contains comma, quote, CR or LF; escape internal quotes.
  if (/[",\r\n]/.test(s)) {
    return '"' + s.replace(/"/g, '""') + '"';
  }
  return s;
}

// Convert array of row objects to a CSV string.
// `headers` is an array of column names to emit, in order. Missing keys on a
// row become empty cells. Returns "" if rows is empty.
export function rowsToCSV(rows, headers) {
  if (!rows || rows.length === 0) return "";
  const headerLine = headers.map(escapeCSVField).join(",");
  const dataLines = rows.map((row) =>
    headers.map((h) => escapeCSVField(row[h])).join(","),
  );
  return [headerLine, ...dataLines].join("\r\n");
}

// Trigger a browser download for a CSV string. No server round-trip.
export function downloadCSV(filename, csvString) {
  // Prepend UTF-8 BOM so Excel on Windows opens KES/non-ASCII cleanly.
  const blob = new Blob(["\uFEFF" + csvString], {
    type: "text/csv;charset=utf-8;",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

// Minimal RFC-4180-ish CSV parser. Handles quoted fields with embedded commas
// and newlines. No dependency on PapaParse — we only need it for this one job.
function parseCSVString(text) {
  if (!text) return { headers: [], rows: [] };

  // Strip UTF-8 BOM if present.
  if (text.charCodeAt(0) === 0xfeff) {
    text = text.slice(1);
  }

  const rows = [];
  let currentRow = [];
  let currentField = "";
  let inQuotes = false;
  let i = 0;

  while (i < text.length) {
    const ch = text[i];
    const next = text[i + 1];

    if (inQuotes) {
      if (ch === '"' && next === '"') {
        currentField += '"';
        i += 2;
        continue;
      }
      if (ch === '"') {
        inQuotes = false;
        i++;
        continue;
      }
      currentField += ch;
      i++;
      continue;
    }

    if (ch === '"') {
      inQuotes = true;
      i++;
      continue;
    }
    if (ch === ",") {
      currentRow.push(currentField);
      currentField = "";
      i++;
      continue;
    }
    if (ch === "\r") {
      // Skip — handled by the \n that normally follows, or by a lone \r EOL.
      i++;
      continue;
    }
    if (ch === "\n") {
      currentRow.push(currentField);
      rows.push(currentRow);
      currentRow = [];
      currentField = "";
      i++;
      continue;
    }
    currentField += ch;
    i++;
  }

  // Flush the last row (file not ending in newline is common).
  if (currentField !== "" || currentRow.length > 0) {
    currentRow.push(currentField);
    rows.push(currentRow);
  }

  if (rows.length === 0) return { headers: [], rows: [] };

  const headers = rows[0];
  const dataRows = rows.slice(1).map((row, idx) => {
    // _rowNumber mirrors the backend convention: row 1 is the header,
    // first data row is row 2.
    const obj = { _rowNumber: idx + 2 };
    headers.forEach((h, colIdx) => {
      obj[h] = row[colIdx] !== undefined ? row[colIdx] : "";
    });
    return obj;
  });

  return { headers, rows: dataRows };
}

// Read a CSV File object and parse it. Returns a Promise resolving to
// { headers: string[], rows: Array<{_rowNumber, ...fields}> }.
export function parseCSVFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        resolve(parseCSVString(e.target.result));
      } catch (err) {
        reject(err);
      }
    };
    reader.onerror = () => reject(new Error("Failed to read file"));
    reader.readAsText(file, "utf-8");
  });
}

// True if the File looks like a CSV (by extension). We can't easily re-parse
// XLSX in the browser without a library, so this gates whether the full
// "original row + Error" export is possible.
export function isCSVFile(file) {
  if (!file || !file.name) return false;
  return file.name.toLowerCase().endsWith(".csv");
}

// Fallback minimal export when we can't re-parse the original file.
// Produces a CSV with Row Number, Identifier and Error columns.
function downloadMinimalFailedRows(failedRows, filename) {
  const rows = failedRows.map((f) => ({
    "Row Number": f.row_number != null ? f.row_number : "",
    Identifier: f.identifier || f.reference || "",
    Error: f.reason || "",
  }));
  const csv = rowsToCSV(rows, ["Row Number", "Identifier", "Error"]);
  downloadCSV(filename, csv);
}

// Main entry point for "Download failed rows as CSV" buttons.
//
// `file` — the original uploaded File object (may be CSV or XLSX, or null)
// `failedRows` — array of { row_number, identifier?, reference?, reason }
//                row_number should match the backend's 1-based convention
//                (header is row 1, first data row is row 2)
// `filename`   — the download filename (e.g. "payments-failed-rows.csv")
//
// Behaviour:
//   - CSV upload: re-parses the file and produces original columns + "Error"
//   - XLSX upload or no file: falls back to minimal Row/Identifier/Error CSV
//   - Rows that can't be matched by row_number fall through to the minimal
//     format so the user never gets an empty download
export async function exportFailedRows(file, failedRows, filename = "failed-rows.csv") {
  if (!failedRows || failedRows.length === 0) return;

  // No file or non-CSV file → minimal export.
  if (!file || !isCSVFile(file)) {
    downloadMinimalFailedRows(failedRows, filename);
    return;
  }

  let parsed;
  try {
    parsed = await parseCSVFile(file);
  } catch (err) {
    // Reading failed for some reason — don't leave the user empty-handed.
    downloadMinimalFailedRows(failedRows, filename);
    return;
  }

  const { headers, rows } = parsed;
  if (!headers.length || !rows.length) {
    downloadMinimalFailedRows(failedRows, filename);
    return;
  }

  // Index failures by row number for quick lookup.
  const reasonByRowNumber = {};
  for (const f of failedRows) {
    if (f.row_number != null) {
      reasonByRowNumber[f.row_number] = f.reason || "";
    }
  }

  // Pull the original rows whose numbers appear in the failure list.
  const matchedRows = rows
    .filter((r) => reasonByRowNumber[r._rowNumber] !== undefined)
    .map((r) => {
      const copy = { ...r };
      delete copy._rowNumber;
      copy.Error = reasonByRowNumber[r._rowNumber];
      return copy;
    });

  if (matchedRows.length === 0) {
    // Backend returned failures but none matched by row_number — probably a
    // parser mismatch. Fall back so the user still gets something useful.
    downloadMinimalFailedRows(failedRows, filename);
    return;
  }

  // Emit original headers + an appended "Error" column.
  const outHeaders = [...headers, "Error"];
  const csv = rowsToCSV(matchedRows, outHeaders);
  downloadCSV(filename, csv);
}
