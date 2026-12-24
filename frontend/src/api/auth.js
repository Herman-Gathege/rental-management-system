//frontend/src/api/auth.js
import API from "./client";

/* LOGIN */
export const loginUser = async (email, password) => {
  const { data } = await API.post("/auth/login", {
    email,
    password,
  });
  return data;
};

/* REGISTER LANDLORD */
export const registerUser = async (payload) => {
  const { data } = await API.post("/auth/register", payload);
  return data;
};

/* GET CURRENT USER */
export const getMe = async () => {
  const { data } = await API.get("/auth/me");
  return data;
};

/* UPDATE PROFILE (currently just full_name) — returns the updated /me payload */
export const updateProfile = async (payload) => {
  const { data } = await API.put("/auth/me", payload);
  return data;
};

/* CHANGE PASSWORD — payload: { current_password, new_password } */
export const changePassword = async (payload) => {
  const { data } = await API.post("/auth/change-password", payload);
  return data;
};

/* ─── Email verification OTP (D15B) ─── */

/* Verify the 6-digit email code for the signed-in user. */
export const verifyOtp = async (code) => {
  const { data } = await API.post("/auth/verify-otp", { code });
  return data;
};

/* Resend the email OTP (60s throttle server-side). */
export const resendOtp = async () => {
  const { data } = await API.post("/auth/resend-otp", {});
  return data;
};

/* FORGOT PASSWORD — backend expects query params, not JSON body. */
export const forgotPassword = (email) =>
  API.post("/auth/forgot-password", null, { params: { email } });

/* RESET PASSWORD — backend expects query params: token + new_password. */
export const resetPassword = (token, new_password) =>
  API.post("/auth/reset-password", null, {
    params: { token, new_password },
  });
