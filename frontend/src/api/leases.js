//frontend\src\api\leases.js
import API from "./client";
/* CREATE LEASE */
export const createLease = async (payload) => {
  const { data } = await API.post("/leases/", payload);
  return data;
};
/* LIST LEASES
   filters: { status, property_id, unit_id } — unit_id returns one unit's
   lease history (Bundle 2). */
export const getLeases = async (filters = {}) => {
  const { data } = await API.get("/leases/", { params: filters });
  return data;
};
/* GET ONE LEASE */
export const getLease = async (leaseId) => {
  const { data } = await API.get(`/leases/${leaseId}`);
  return data;
};
/* UPDATE LEASE */
export const updateLease = async (leaseId, payload) => {
  const { data } = await API.put(`/leases/${leaseId}`, payload);
  return data;
};
/* TRANSFER TENANT TO ANOTHER UNIT (Bundle 2)
   payload: { target_unit_id, rent_amount, effective_date: "YYYY-MM-DD" }
   Landlord + Property Manager only. All-or-nothing on the server.
   Returns { message, old_lease_id, new_unit_id, rent_balance,
             deposit_outstanding, lease } where lease is the new lease. */
export const transferLease = async (leaseId, payload) => {
  const { data } = await API.post(`/leases/${leaseId}/transfer`, payload);
  return data;
};
/* INITIATE MOVE-IN
   Recovery path when the auto-created move-in inspection is missing
   (e.g. the lease was created before the checklist template had items,
   or the empty draft was manually deleted). Idempotent — returns the
   existing move-in if one already exists. */
export const initiateMoveIn = async (leaseId) => {
  const { data } = await API.post(`/leases/${leaseId}/initiate-move-in`);
  return data;
};
/* INITIATE MOVE-OUT
   Creates a draft move-out inspection. Lease stays 'active' until
   the move-out inspection is signed. */
export const initiateMoveOut = async (leaseId) => {
  const { data } = await API.post(`/leases/${leaseId}/initiate-move-out`);
  return data;
};
/* TERMINATE LEASE — direct termination, requires signed move-out inspection */
export const terminateLease = async (leaseId) => {
  const { data } = await API.post(`/leases/${leaseId}/terminate`);
  return data;
};
/* UPLOAD SIGNED LEASE DOCUMENTS */
export const uploadSignedLease = async (leaseId, files) => {
  const formData = new FormData();
  files.forEach((file) => {
    formData.append("files", file);
  });
  const { data } = await API.post(
    `/leases/${leaseId}/signed-document`,
    formData,
    {
      headers: {
        "Content-Type": "multipart/form-data",
      },
    }
  );
  return data;
};
