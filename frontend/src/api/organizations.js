// frontend/src/api/organizations.js
// Dec 2026: notification settings (landlord email alerts).

import API from "./client";

/* GET current user's organization */
export const getMyOrganization = async () => {
  const { data } = await API.get("/organizations/me");
  return data;
};

/* INVITE a user to the organization */
export const inviteUser = async (email, phone, role) => {
  const { data } = await API.post("/organizations/invite", { email, phone, role });
  return data;
};

/* ACCEPT an invitation by token */
export const acceptInvitation = async (token) => {
  const { data } = await API.post(`/organizations/accept-invite/${token}`);
  return data;
};

/* LIST pending invitations */
export const getInvitations = async () => {
  const { data } = await API.get("/organizations/invitations");
  return data;
};

/* GET notification settings (landlord only) */
export const getNotificationSettings = async () => {
  const { data } = await API.get("/organizations/notification-settings");
  return data;
};

/* UPDATE notification settings (landlord only).
   payload: { landlord_email_alerts: bool, notification_email: string ("" removes it) } */
export const updateNotificationSettings = async (payload) => {
  const { data } = await API.put("/organizations/notification-settings", payload);
  return data;
};
