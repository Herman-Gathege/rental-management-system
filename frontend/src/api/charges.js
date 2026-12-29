// frontend/src/api/charges.js
import API from "./client";

export const generateMonthlyCharges = async (billingDate = null) => {
  const params = billingDate ? { billing_date: billingDate } : {};
  const { data } = await API.post("/charges/generate-monthly", null, { params });
  return data;
};

export const updateCharge = async (chargeId, payload) => {
  const { data } = await API.put(`/charges/${chargeId}`, payload);
  return data;
};

// getCharges supports optional pagination. When `limit` is passed, the backend
// returns { items, total, limit, offset }; otherwise a bare array (backward
// compatible). Callers that pass a limit should read `.items`/`.total`.
//
// Dec 2026 (Item E): optional `filters` = { from_date, to_date } on the due
// date, applied on the server so they work with pagination.
export const getCharges = async (
  status = null,
  leaseId = null,
  propertyId = null,
  limit = null,
  offset = null,
  search = null,
  filters = {}
) => {
  const params = {};
  if (status) params.status = status;
  if (leaseId) params.lease_id = leaseId;
  if (propertyId) params.property_id = propertyId;
  if (limit != null) params.limit = limit;
  if (offset != null) params.offset = offset;
  if (search) params.search = search;
  if (filters.from_date) params.from_date = filters.from_date;
  if (filters.to_date) params.to_date = filters.to_date;
  if (filters.charge_type) params.charge_type = filters.charge_type;
  const { data } = await API.get("/charges/", { params });
  return data;
};

export const getCharge = async (chargeId) => {
  const { data } = await API.get(`/charges/${chargeId}`);
  return data;
};
