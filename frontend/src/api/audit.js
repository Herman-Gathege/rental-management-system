// frontend/src/api/audit.js
import API from "./client";

// getAuditLogs supports optional pagination. When `offset` is passed, the
// backend returns { items, total, limit, offset }; otherwise a bare array
// (backward compatible). Callers that paginate should read `.items`/`.total`.
//
// Dec 2026 (Item E): optional `filters` = { from_date, to_date } (YYYY-MM-DD,
// inclusive), applied on the server so they work with pagination.
export const getAuditLogs = async (
  entityType = null,
  entityId = null,
  limit = 50,
  offset = null,
  filters = {}
) => {
  const params = { limit };
  if (entityType) params.entity_type = entityType;
  if (entityId) params.entity_id = entityId;
  if (offset != null) params.offset = offset;
  if (filters.from_date) params.from_date = filters.from_date;
  if (filters.to_date) params.to_date = filters.to_date;
  const { data } = await API.get("/audit/", { params });
  return data;
};
