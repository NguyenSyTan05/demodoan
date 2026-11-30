import api from "./api";

// Gửi mã qua email có thể mất vài giây; đặt hạn chót để giao diện báo lỗi thay vì chờ vô hạn khi máy chủ không trả lời.
const REQUEST_TIMEOUT = { timeout: 40000 };

const login = async (email, password) => {
  const res = await api.post("/auth/login", { email, password });
  if (res.data.access_token) {
    localStorage.setItem("token", res.data.access_token);
    localStorage.setItem("user", JSON.stringify(res.data.user));
  }
  return res.data;
};

const logout = () => {
  localStorage.removeItem("token");
  localStorage.removeItem("user");
};

const getCurrentUser = () => JSON.parse(localStorage.getItem("user") || "null");

const sendRegistrationVerification = async (email) => {
  const res = await api.post("/auth/verification/send", { email }, REQUEST_TIMEOUT);
  return res.data;
};

const checkRegistrationEmail = async (email) => {
  const res = await api.post("/auth/email/check", { email }, REQUEST_TIMEOUT);
  return res.data;
};

const verifyRegistrationCode = async (challengeId, selectedNumber) => {
  const res = await api.post("/auth/verification/verify", {
    challengeId,
    selectedNumber,
  }, REQUEST_TIMEOUT);
  return res.data;
};

const registerAccount = async (registrationData) => {
  const res = await api.post("/auth/register", registrationData, REQUEST_TIMEOUT);
  return res.data;
};

const requestPasswordReset = async (email) => {
  const res = await api.post("/auth/password/forgot", { email }, REQUEST_TIMEOUT);
  return res.data;
};

const verifyPasswordReset = async (challengeId, code) => {
  const res = await api.post("/auth/password/verify", {
    challengeId,
    code,
  }, REQUEST_TIMEOUT);
  return res.data;
};

const resetPassword = async (challengeId, password, confirmPassword) => {
  const res = await api.post("/auth/password/reset", {
    challengeId,
    password,
    confirmPassword,
  }, REQUEST_TIMEOUT);
  return res.data;
};

export default {
  login,
  logout,
  getCurrentUser,
  checkRegistrationEmail,
  sendRegistrationVerification,
  verifyRegistrationCode,
  registerAccount,
  requestPasswordReset,
  verifyPasswordReset,
  resetPassword,
};
