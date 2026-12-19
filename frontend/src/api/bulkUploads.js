//frontend\src\api\bulkUploads.js
//
// Bulk upload API — properties, units, tenants. Landlord-only backend; the
// nav link should already be gated so this is called with the
// right role.
//
// Sprint 7.5 (Dec 2026): added previewPropertiesCSV and previewUnitsCSV,
// mirroring the existing tenant preview. Read-only server-side.

import API from "./client";

// ─── Template downloads ─────────────────────────────────────────────

export const downloadPropertiesTemplate = async () => {
  const response = await API.get("/bulk-uploads/properties/template", {
    responseType: "blob",
  });
  return response.data;
};

export const downloadPropertiesTemplateXlsx = async () => {
  const response = await API.get("/bulk-uploads/properties/template.xlsx", {
    responseType: "blob",
  });
  return response.data;
};

export const downloadUnitsTemplate = async () => {
  const response = await API.get("/bulk-uploads/units/template", {
    responseType: "blob",
  });
  return response.data;
};

export const downloadUnitsTemplateXlsx = async () => {
  const response = await API.get("/bulk-uploads/units/template.xlsx", {
    responseType: "blob",
  });
  return response.data;
};

export const downloadTenantsTemplate = async () => {
  const response = await API.get("/bulk-uploads/tenants/template", {
    responseType: "blob",
  });
  return response.data;
};

export const downloadTenantsTemplateXlsx = async () => {
  const response = await API.get("/bulk-uploads/tenants/template.xlsx", {
    responseType: "blob",
  });
  return response.data;
};

// ─── Previews (read-only) ───────────────────────────────────────────

const postFile = async (url, file, signal) => {
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await API.post(url, formData, {
    headers: { "Content-Type": "multipart/form-data" },
    ...(signal ? { signal } : {}),
  });
  return data;
};

export const previewPropertiesCSV = (file, signal) =>
  postFile("/bulk-uploads/properties/preview", file, signal);

export const previewUnitsCSV = (file, signal) =>
  postFile("/bulk-uploads/units/preview", file, signal);

export const previewTenantsCSV = (file, signal) =>
  postFile("/bulk-uploads/tenants/preview", file, signal);

// ─── Uploads ────────────────────────────────────────────────────────

export const uploadPropertiesCSV = (file, signal) =>
  postFile("/bulk-uploads/properties", file, signal);

export const uploadUnitsCSV = (file, signal) =>
  postFile("/bulk-uploads/units", file, signal);

export const uploadTenantsCSV = (file, signal) =>
  postFile("/bulk-uploads/tenants", file, signal);

// ─── Historical import (Sprint 7.5) ─────────────────────────────────
// Preview and commit both send the same file + cut-off date. The server
// re-validates on commit, so the client can't commit a stale preview.

export const downloadHistoricalTemplate = async () => {
  const response = await API.get("/bulk-uploads/historical/template.xlsx", {
    responseType: "blob",
  });
  return response.data;
};

const postHistorical = async (url, file, cutoffDate) => {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("cutoff_date", cutoffDate);
  const { data } = await API.post(url, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
};

export const previewHistoricalImport = (file, cutoffDate) =>
  postHistorical("/bulk-uploads/historical/preview", file, cutoffDate);

export const commitHistoricalImport = (file, cutoffDate) =>
  postHistorical("/bulk-uploads/historical/commit", file, cutoffDate);

// ─── Browser download helper ────────────────────────────────────────

// Wraps a Blob in the standard "create link, click, revoke" download
// dance. Used by BulkUpload.jsx to save the template CSV to disk.
export const downloadBlob = (blob, filename) => {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
};
