// frontend/src/api/payments.js
import API from "./client";

export const recordPayment = async (payload) => {
  const { data } = await API.post("/payments/", payload);
  return data;
};

export const updatePayment = async (paymentId, payload) => {
  const { data } = await API.put(`/payments/${paymentId}`, payload);
  return data;
};

// getPayments supports optional pagination. When `limit` is passed, the backend
// returns { items, total, limit, offset }; otherwise it returns a bare array
// (backward compatible). Callers that pass a limit should read `.items`/`.total`.
//
// Dec 2026 (Item D): optional `filters` = { payment_method, payment_type,
// from_date, to_date } — applied on the server so they work with pagination.
export const getPayments = async (
  tenantId = null,
  leaseId = null,
  propertyId = null,
  limit = null,
  offset = null,
  search = null,
  filters = {}
) => {
  const params = {};
  if (tenantId) params.tenant_id = tenantId;
  if (leaseId) params.lease_id = leaseId;
  if (propertyId) params.property_id = propertyId;
  if (limit != null) params.limit = limit;
  if (offset != null) params.offset = offset;
  if (search) params.search = search;
  if (filters.payment_method) params.payment_method = filters.payment_method;
  if (filters.payment_type) params.payment_type = filters.payment_type;
  if (filters.from_date) params.from_date = filters.from_date;
  if (filters.to_date) params.to_date = filters.to_date;
  const { data } = await API.get("/payments/", { params });
  return data;
};

export const getPayment = async (paymentId) => {
  const { data } = await API.get(`/payments/${paymentId}`);
  return data;
};
