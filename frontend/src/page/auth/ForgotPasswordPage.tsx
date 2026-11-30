"use client";

import {
  useEffect,
  useState,
  useSyncExternalStore,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { Link } from "@/lib/router-compat";
import { Eye, EyeOff, Lock, Mail } from "lucide-react";
import SiteHeader from "@/components/shell/site-header";
import authService from "../../services/auth.service";
import styles from "./register.module.css";

type Language = "vi" | "en";
type Challenge = {
  challengeId: string;
  expiresIn: number;
};

const copy = {
  vi: {
    title: "Quên mật khẩu",
    subtitle: "Khôi phục quyền truy cập ClassBridge của bạn.",
    step1: "Bước 1/3 · Email tài khoản",
    step2: "Bước 2/3 · Xác thực email",
    step3: "Bước 3/3 · Đặt mật khẩu mới",
    step4: "Hoàn tất",
    processing: "Đang xử lý...",
    email: "Email đã đăng ký",
    emailPlaceholder: "Nhập email tài khoản của bạn",
    continue: "GỬI MÃ XÁC MINH",
    sent: "Nếu email có tài khoản, mã xác minh sẽ được gửi đến",
    checkSpam: "Hãy kiểm tra cả thư mục thư rác nếu bạn chưa thấy email.",
    chooseNumber: "Nhập mã gồm 6 chữ số được gửi trong email:",
    codeLabel: "Mã xác minh",
    verify: "XÁC MINH",
    resendPrompt: "Chưa nhận được mã?",
    resend: "Gửi lại mã",
    expires: "Mã hết hạn sau",
    expired: "Mã đã hết hạn. Hãy gửi lại mã mới.",
    password: "Mật khẩu mới",
    confirmPassword: "Nhập lại mật khẩu mới",
    hidePassword: "Ẩn mật khẩu",
    showPassword: "Hiện mật khẩu",
    passwordHint: "Dùng 8–64 ký tự, gồm chữ hoa, chữ thường, số và ký tự đặc biệt.",
    reset: "ĐẶT LẠI MẬT KHẨU",
    successTitle: "Đã đổi mật khẩu",
    successMessage: "Bạn có thể đăng nhập bằng mật khẩu mới.",
    login: "ĐẾN ĐĂNG NHẬP",
    emailRequired: "Vui lòng nhập email.",
    invalidEmail: "Vui lòng nhập email hợp lệ.",
    invalidNumber: "Mã chưa đúng. Hãy kiểm tra lại email và thử lại.",
    passwordRequired: "Vui lòng nhập mật khẩu mới.",
    confirmPasswordRequired: "Vui lòng nhập lại mật khẩu mới.",
    passwordInvalid: "Mật khẩu chưa đáp ứng đủ yêu cầu.",
    samePassword: "Mật khẩu mới phải khác mật khẩu hiện tại.",
    mismatch: "Mật khẩu nhập lại chưa khớp.",
    rateLimited: "Bạn thao tác quá nhanh. Vui lòng đợi rồi thử lại.",
    unavailable: "Dịch vụ hiện không khả dụng. Vui lòng thử lại sau.",
    backendUnavailable: "Không kết nối được máy chủ. Vui lòng thử lại sau.",
    failed: "Không thể hoàn tất yêu cầu. Vui lòng thử lại.",
  },
  en: {
    title: "Forgot password",
    subtitle: "Recover access to your ClassBridge account.",
    step1: "Step 1/3 · Account email",
    step2: "Step 2/3 · Verify your email",
    step3: "Step 3/3 · Set a new password",
    step4: "Complete",
    processing: "Working...",
    email: "Registered email",
    emailPlaceholder: "Enter your account email",
    continue: "SEND VERIFICATION CODE",
    sent: "If an account exists for this email, a verification number was sent to",
    checkSpam: "Check your spam folder if the email is not in your inbox.",
    chooseNumber: "Enter the 6-digit code sent to your email:",
    codeLabel: "Verification code",
    verify: "VERIFY",
    resendPrompt: "Didn't receive the number?",
    resend: "Resend code",
    expires: "Code expires in",
    expired: "The code expired. Request a new one.",
    password: "New password",
    confirmPassword: "Confirm new password",
    hidePassword: "Hide password",
    showPassword: "Show password",
    passwordHint: "Use 8–64 characters with uppercase, lowercase, a number, and a symbol.",
    reset: "RESET PASSWORD",
    successTitle: "Password changed",
    successMessage: "You can now log in with your new password.",
    login: "GO TO LOGIN",
    emailRequired: "Please enter your email address.",
    invalidEmail: "Please enter a valid email address.",
    invalidNumber: "That code was incorrect. Check your email and try again.",
    passwordRequired: "Please enter a new password.",
    confirmPasswordRequired: "Please confirm your new password.",
    passwordInvalid: "Your password does not meet all requirements.",
    samePassword: "Your new password must be different from your current password.",
    mismatch: "The passwords do not match.",
    rateLimited: "Too many attempts. Please wait and try again.",
    unavailable: "This service is unavailable. Please try again later.",
    backendUnavailable: "Could not connect to the server. Please try again later.",
    failed: "Could not complete the request. Please try again.",
  },
} as const;

type ErrorKey = keyof typeof copy.en;

const COMMON_PASSWORDS = [
  "password", "password1", "password123", "password123!", "qwerty123",
  "admin123", "welcome1", "letmein123", "iloveyou1", "abc12345",
  "12345678", "123456789", "qwerty123!", "student123!",
];

function subscribeToLanguage(onStoreChange: () => void) {
  window.addEventListener("storage", onStoreChange);
  window.addEventListener("classbridge-language-change", onStoreChange);
  return () => {
    window.removeEventListener("storage", onStoreChange);
    window.removeEventListener("classbridge-language-change", onStoreChange);
  };
}

function getLanguageSnapshot(): Language {
  return localStorage.getItem("app_lang") === "en" ? "en" : "vi";
}

function getServerLanguageSnapshot(): Language {
  return "vi";
}

function getApiError(error: unknown) {
  if (!error || typeof error !== "object" || !("response" in error)) {
    return {
      hasResponse: false,
      status: undefined as number | undefined,
      code: "",
      message: "",
    };
  }
  const response = error.response;
  if (!response || typeof response !== "object") {
    return { hasResponse: true, status: undefined, code: "", message: "" };
  }
  const data = "data" in response ? response.data : undefined;
  return {
    hasResponse: true,
    status: "status" in response && typeof response.status === "number"
      ? response.status
      : undefined,
    code:
      data && typeof data === "object" && "code" in data && typeof data.code === "string"
        ? data.code
        : "",
    message:
      data && typeof data === "object" && "message" in data && typeof data.message === "string"
        ? data.message
        : "",
  };
}

export default function ForgotPasswordPage() {
  const language = useSyncExternalStore(
    subscribeToLanguage,
    getLanguageSnapshot,
    getServerLanguageSnapshot,
  );
  const t = copy[language];
  const [step, setStep] = useState<1 | 2 | 3 | 4>(1);
  const [email, setEmail] = useState("");
  const [challengeId, setChallengeId] = useState("");
  const [code, setCode] = useState("");
  const [expiresAt, setExpiresAt] = useState<number | null>(null);
  const [now, setNow] = useState(0);
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<ErrorKey | "">("");
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const secondsLeft = expiresAt
    ? Math.max(0, Math.ceil((expiresAt - now) / 1000))
    : 0;
  const timeLabel = `${String(Math.floor(secondsLeft / 60)).padStart(2, "0")}:${String(secondsLeft % 60).padStart(2, "0")}`;

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  useEffect(() => {
    if (!expiresAt || step !== 2) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt, step]);

  const setLanguage = (nextLanguage: Language) => {
    localStorage.setItem("app_lang", nextLanguage);
    window.dispatchEvent(
      new CustomEvent("classbridge-language-change", {
        detail: nextLanguage.toUpperCase(),
      }),
    );
  };

  const showApiError = (apiError: unknown, fallback: ErrorKey): ErrorKey => {
    const details = getApiError(apiError);
    if (details.status === 429) return "rateLimited";
    if (details.status === 503) return "unavailable";
    if (!details.hasResponse) return "backendUnavailable";
    if (details.code === "password_unchanged") return "samePassword";
    if (details.message.includes("email")) return "invalidEmail";
    if (details.message.toLowerCase().includes("password") || details.message.includes("Mật khẩu")) return "passwordInvalid";
    if (details.message.toLowerCase().includes("number") || details.message.includes("Mã")) return "invalidNumber";
    return fallback;
  };

  const applyChallenge = (challenge: Challenge) => {
    setChallengeId(challenge.challengeId);
    setCode("");
    const receivedAt = Date.now();
    setNow(receivedAt);
    setExpiresAt(receivedAt + challenge.expiresIn * 1000);
  };

  const requestCode = async (requestedEmail: string) => {
    setLoading(true);
    setError("");
    try {
      const challenge = await authService.requestPasswordReset(requestedEmail);
      applyChallenge(challenge);
      setStep(2);
    } catch (requestError: unknown) {
      setError(showApiError(requestError, "failed"));
    } finally {
      setLoading(false);
    }
  };

  const handleRequestCode = async (event: FormEvent) => {
    event.preventDefault();
    const normalizedEmail = email.trim().toLowerCase();
    if (!normalizedEmail) {
      setError("emailRequired");
      document.getElementById("forgot-email")?.focus();
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalizedEmail)) {
      setError("invalidEmail");
      document.getElementById("forgot-email")?.focus();
      return;
    }
    setEmail(normalizedEmail);
    await requestCode(normalizedEmail);
  };

  const handleVerify = async (event: FormEvent) => {
    event.preventDefault();
    if (loading) return;
    if (secondsLeft <= 0) {
      setError("expired");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const result = await authService.verifyPasswordReset(challengeId, code.trim());
      if (result.verified) {
        setStep(3);
      } else {
        setError("invalidNumber");
      }
    } catch (verifyError: unknown) {
      setError(showApiError(verifyError, "invalidNumber"));
    } finally {
      setLoading(false);
    }
  };

  const handleResetPassword = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    if (!password) {
      setError("passwordRequired");
      document.getElementById("reset-password")?.focus();
      return;
    }
    if (!confirmPassword) {
      setError("confirmPasswordRequired");
      document.getElementById("reset-confirm-password")?.focus();
      return;
    }
    const passwordIsValid =
      password.length >= 8 &&
      password.length <= 64 &&
      /[A-Z]/.test(password) &&
      /[a-z]/.test(password) &&
      /[0-9]/.test(password) &&
      /[^A-Za-z0-9\s]/.test(password) &&
      !COMMON_PASSWORDS.includes(password.toLowerCase());
    if (!passwordIsValid) {
      setError("passwordInvalid");
      document.getElementById("reset-password")?.focus();
      return;
    }
    if (password !== confirmPassword) {
      setError("mismatch");
      document.getElementById("reset-confirm-password")?.focus();
      return;
    }

    setLoading(true);
    try {
      await authService.resetPassword(challengeId, password, confirmPassword);
      setStep(4);
    } catch (resetError: unknown) {
      setError(showApiError(resetError, "failed"));
    } finally {
      setLoading(false);
    }
  };

  const handleEmailKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  };

  const handleResetPasswordKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    event.preventDefault();

    if (event.currentTarget.id === "reset-password") {
      if (!password) {
        setError("passwordRequired");
        event.currentTarget.focus();
        return;
      }
      const passwordIsValid =
        password.length >= 8 &&
        password.length <= 64 &&
        /[A-Z]/.test(password) &&
        /[a-z]/.test(password) &&
        /[0-9]/.test(password) &&
        /[^A-Za-z0-9\s]/.test(password) &&
        !COMMON_PASSWORDS.includes(password.toLowerCase());
      if (!passwordIsValid) {
        setError("passwordInvalid");
        event.currentTarget.focus();
        return;
      }
      document.getElementById("reset-confirm-password")?.focus();
      return;
    }

    event.currentTarget.form?.requestSubmit();
  };

  const resendCode = () => {
    if (!loading) void requestCode(email);
  };

  return (
    <div className={styles.page}>
      <SiteHeader variant="auth" language={language} onLanguageChange={setLanguage} />
      <main className={styles.main}>
        <section className={styles.card} aria-labelledby="forgot-password-title">
          <h1 id="forgot-password-title" className={styles.title}>
            {step === 4 ? t.successTitle : t.title}
          </h1>
          <p className={styles.subtitle}>
            {step === 4 ? t.successMessage : t.subtitle}
          </p>

          {step < 4 && (
            <div
              className={styles.steps}
              role="img"
              aria-label={step === 1 ? t.step1 : step === 2 ? t.step2 : t.step3}
            >
              {[1, 2, 3].map((number) => (
                <span
                  key={number}
                  className={`${styles.step} ${step >= number ? styles.stepActive : ""}`}
                />
              ))}
            </div>
          )}

          {error && <div className={styles.error} role="alert">{t[error]}</div>}

          {step === 1 && (
            <form onSubmit={handleRequestCode} noValidate>
              <p className={styles.stepLabel}>{t.step1}</p>
              <div className={styles.formGroup}>
                <label className={styles.roleLegend} htmlFor="forgot-email">{t.email}</label>
                <div className={styles.inputWrap}>
                  <span className={styles.inputIcon}><Mail size={16} aria-hidden="true" /></span>
                  <input
                    id="forgot-email"
                    className={styles.input}
                    type="email"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    onKeyDown={handleEmailKeyDown}
                    placeholder={t.emailPlaceholder}
                    autoComplete="email"
                    maxLength={254}
                    required
                  />
                </div>
              </div>
              <button className={styles.submitBtn} type="submit" disabled={loading}>
                {loading ? t.processing : t.continue}
              </button>
            </form>
          )}

          {step === 2 && (
            <div>
              <p className={styles.stepLabel}>{t.step2}</p>
              <p className={styles.hint}>{t.sent} <strong>{email}</strong>.</p>
              <p className={styles.hint}>{t.checkSpam}</p>
              <p className={`${styles.timer} ${secondsLeft === 0 ? styles.timerExpired : ""}`} role="timer">
                {secondsLeft === 0 ? t.expired : `${t.expires} ${timeLabel}`}
              </p>
              <form onSubmit={handleVerify} noValidate>
                <label className={styles.roleLegend} htmlFor="reset-code">{t.chooseNumber}</label>
                <div className={styles.inputWrap}>
                  <span className={styles.inputIcon}><Mail size={16} aria-hidden="true" /></span>
                  <input
                    id="reset-code"
                    className={styles.input}
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    pattern="[0-9]*"
                    maxLength={6}
                    value={code}
                    onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
                    placeholder="______"
                    aria-label={t.codeLabel}
                  />
                </div>
                <button
                  className={styles.submitBtn}
                  type="submit"
                  disabled={loading || secondsLeft === 0 || code.length !== 6}
                >
                  {loading ? t.processing : t.verify}
                </button>
              </form>
              <p className={styles.hint}>
                {t.resendPrompt}{" "}
                <button
                  type="button"
                  className={styles.linkBtn}
                  onClick={resendCode}
                  disabled={loading}
                >
                  {t.resend}
                </button>
              </p>
            </div>
          )}

          {step === 3 && (
            <form onSubmit={handleResetPassword} noValidate>
              <p className={styles.stepLabel}>{t.step3}</p>
              <div className={styles.formGroup}>
                <label className={styles.roleLegend} htmlFor="reset-password">{t.password}</label>
                <div className={styles.inputWrap}>
                  <span className={styles.inputIcon}><Lock size={16} aria-hidden="true" /></span>
                  <input
                    id="reset-password"
                    className={`${styles.input} ${styles.passwordInput}`}
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    onKeyDown={handleResetPasswordKeyDown}
                    autoComplete="new-password"
                    maxLength={64}
                    required
                  />
                  <button
                    type="button"
                    className={styles.inputToggle}
                    onClick={() => setShowPassword((visible) => !visible)}
                    aria-label={showPassword ? t.hidePassword : t.showPassword}
                  >
                    {showPassword
                      ? <EyeOff size={16} aria-hidden="true" />
                      : <Eye size={16} aria-hidden="true" />}
                  </button>
                </div>
              </div>
              <div className={styles.formGroup}>
                <label className={styles.roleLegend} htmlFor="reset-confirm-password">{t.confirmPassword}</label>
                <div className={styles.inputWrap}>
                  <span className={styles.inputIcon}><Lock size={16} aria-hidden="true" /></span>
                  <input
                    id="reset-confirm-password"
                    className={`${styles.input} ${styles.passwordInput}`}
                    type={showConfirmPassword ? "text" : "password"}
                    value={confirmPassword}
                    onChange={(event) => setConfirmPassword(event.target.value)}
                    onKeyDown={handleResetPasswordKeyDown}
                    autoComplete="new-password"
                    maxLength={64}
                    required
                  />
                  <button
                    type="button"
                    className={styles.inputToggle}
                    onClick={() => setShowConfirmPassword((visible) => !visible)}
                    aria-label={showConfirmPassword ? t.hidePassword : t.showPassword}
                  >
                    {showConfirmPassword
                      ? <EyeOff size={16} aria-hidden="true" />
                      : <Eye size={16} aria-hidden="true" />}
                  </button>
                </div>
              </div>
              <p className={styles.hint}>{t.passwordHint}</p>
              <button className={styles.submitBtn} type="submit" disabled={loading}>
                {loading ? t.processing : t.reset}
              </button>
            </form>
          )}

          {step === 4 && (
            <Link to="/login" className={styles.submitBtn}>
              {t.login}
            </Link>
          )}
        </section>
      </main>
    </div>
  );
}
