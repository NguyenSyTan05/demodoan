import api from "./api";

// Gửi mã qua email có thể mất vài giây; đặt hạn chót để giao diện báo lỗi thay vì chờ vô hạn khi máy chủ không trả lời.
const REQUEST_TIMEOUT = { timeout: 40000 };

// Hồ sơ cá nhân bổ sung (giới tính, ngày sinh, CCCD, địa chỉ, ảnh đại diện) hiện lưu theo TỪNG TÀI KHOẢN trên trình duyệt này
// (khóa theo vai trò + email), không dùng chung giữa các tài khoản.
const profileKey = (user) => {
  const kind = user?.role === "giang_vien" || user?.role === "lecturer" ? "lecturer" : "student";
  return `${kind}-profile-details:${String(user?.email || "").toLowerCase()}`;
};

const getProfileDetails = (user) => {
  try {
    const stored = JSON.parse(localStorage.getItem(profileKey(user)) || "{}");
    return stored && typeof stored === "object" ? stored : {};
  } catch {
    return {};
  }
};

/** @returns {boolean} false khi trình duyệt không lưu được (đầy bộ nhớ hoặc bị chặn). */
const saveProfileDetails = (user, details) => {
  try {
    localStorage.setItem(profileKey(user), JSON.stringify(details));
    return true;
  } catch {
    return false;
  }
};

const withAvatar = (user) => {
  if (!user) return user;
  const avatar = getProfileDetails(user).avatar;
  return typeof avatar === "string" && avatar ? { ...user, avatar_url: avatar, avatarUrl: avatar, avatar } : user;
};

const login = async (email, password) => {
  const res = await api.post("/auth/login", { email, password });
  if (res.data.access_token) {
    localStorage.setItem("token", res.data.access_token);
    const user = withAvatar(res.data.user);
    localStorage.setItem("user", JSON.stringify(user));
    res.data.user = user;
  }
  return res.data;
};

const logout = () => {
  localStorage.removeItem("token");
  localStorage.removeItem("user");
};

const getCurrentUser = () => {
  try {
    return withAvatar(JSON.parse(localStorage.getItem("user") || "null"));
  } catch {
    return null;
  }
};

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
  getProfileDetails,
  saveProfileDetails,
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
