// frontend/src/utils/fileUrl.js
//
// Uploaded files (receipts, tenant documents, signed leases, ticket
// attachments) are served by the backend at <API>/uploads/<path>.
//
// Links saved while the server's PUBLIC_API_URL wasn't set point at
// http://localhost:8000/uploads/..., which only works on a developer's
// machine. fileUrl() rewrites those to the real backend address
// (VITE_API_URL), so old links open on the live site too. Links that already
// point somewhere real are returned unchanged.
const LOCAL_UPLOAD = /^https?:\/\/(?:localhost|127\.0\.0\.1)(?::\d+)?(\/uploads\/.*)$/i;

export function fileUrl(url) {
  if (!url) return url;
  const base = String(import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");
  const m = String(url).match(LOCAL_UPLOAD);
  if (m && base) return `${base}${m[1]}`;
  return url;
}
