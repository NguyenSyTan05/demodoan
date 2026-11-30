"use client";

import {
  useEffect,
  useState,
  useSyncExternalStore,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { usePathname } from "next/navigation";
import Image from "next/image";
import { Link, useNavigate } from "@/lib/router-compat";
import SiteHeader from "@/components/shell/site-header";
import authService from "../../services/auth.service";
import { clearExpiredSession, getStoredSession, ROLE_HOME } from "@/lib/session";
import { classJoinCode, studentJoinPath } from "@/lib/class-join";
import styles from "./login.module.css";

// Giao diện lấy từ /sinhvien; logic đăng nhập dùng API Flask (/auth/login).
const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

type Language = "vi" | "en";

const copy = {
  vi: {
    welcome: "Chào mừng trở lại",
    subtitle: "Truy cập vào ClassBridge – AI của bạn",
    joinHint: "Để tham gia lớp qua mã QR, hãy đăng nhập bằng tài khoản sinh viên.",
    joinStudentRequired: "Vui lòng đăng nhập bằng tài khoản sinh viên để tham gia lớp.",
    email: "Địa chỉ Email",
    emailPlaceholder: "Vui lòng nhập email của bạn",
    password: "Mật khẩu",
    passwordPlaceholder: "Vui lòng nhập mật khẩu",
    hidePassword: "Ẩn mật khẩu",
    showPassword: "Hiện mật khẩu",
    forgotPassword: "Quên mật khẩu?",
    processing: "Đang xử lý...",
    login: "Đăng nhập ngay",
    noAccount: "Bạn chưa có tài khoản?",
    register: "Đăng ký ngay →",
    expired: "Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại.",
    invalidEmail: "Email chưa đúng định dạng, ví dụ student@gmail.com.",
    requiredPassword: "Vui lòng nhập mật khẩu.",
    invalidAccount: "Tài khoản không hợp lệ.",
    emailNotRegistered: "Email này chưa được đăng ký.",
    accountDisabled: "Tài khoản này đã bị vô hiệu hóa.",
    incorrectPassword: "Mật khẩu không chính xác.",
    serverInvalidEmail: "Email chưa đúng định dạng.",
    serverInvalidPassword: "Mật khẩu phải có từ 1 đến 64 ký tự.",
    rateLimited: "Bạn đã thử đăng nhập quá nhiều lần. Vui lòng thử lại sau.",
    unavailable: "Đăng nhập tạm thời không khả dụng. Vui lòng thử lại sau.",
    connectionFailed: "Không kết nối được máy chủ. Vui lòng kiểm tra backend.",
    failed: "Đăng nhập thất bại. Vui lòng thử lại.",
  },
  en: {
    welcome: "Welcome back",
    subtitle: "Access your ClassBridge – AI account",
    joinHint: "To join this class from the QR code, sign in with a student account.",
    joinStudentRequired: "Please sign in with a student account to join this class.",
    email: "Email address",
    emailPlaceholder: "Enter your email address",
    password: "Password",
    passwordPlaceholder: "Enter your password",
    hidePassword: "Hide password",
    showPassword: "Show password",
    forgotPassword: "Forgot password?",
    processing: "Signing in...",
    login: "Log in",
    noAccount: "Don't have an account?",
    register: "Create an account →",
    expired: "Your session is invalid or has expired. Please log in again.",
    invalidEmail: "Enter a valid email address, such as student@gmail.com.",
    requiredPassword: "Please enter your password.",
    invalidAccount: "This account is invalid.",
    emailNotRegistered: "This email is not registered.",
    accountDisabled: "This account has been disabled.",
    incorrectPassword: "The password is incorrect.",
    serverInvalidEmail: "The email address is invalid.",
    serverInvalidPassword: "Password must contain 1 to 64 characters.",
    rateLimited: "Too many login attempts. Please try again later.",
    unavailable: "Login is temporarily unavailable. Please try again later.",
    connectionFailed: "Could not connect to the server. Please check the backend.",
    failed: "Login failed. Please try again.",
  },
} as const;

const localizeError = (message: string, language: Language): string => {
  const key = (Object.keys(copy.en) as Array<keyof typeof copy.en>).find(
    (candidate) => copy.en[candidate] === message || copy.vi[candidate] === message,
  );
  return key ? copy[language][key] : message;
};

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

function subscribeToLocation(onStoreChange: () => void) {
  window.addEventListener("popstate", onStoreChange);
  return () => window.removeEventListener("popstate", onStoreChange);
}

function getExpiredSnapshot(): boolean {
  return new URLSearchParams(window.location.search).get("expired") === "1";
}

function getServerExpiredSnapshot(): boolean {
  return false;
}

function getJoinSnapshot(): string | null {
  return classJoinCode(window.location.search);
}

function isStudent(role: string | undefined): boolean {
  return role === "sinh_vien" || role === "student";
}

function loginDestination(role: string | undefined, home: string): string {
  const joinCode = classJoinCode(window.location.search);
  return joinCode && isStudent(role)
    ? studentJoinPath(joinCode)
    : home;
}

function getLoginErrorDetails(error: unknown) {
  if (!error || typeof error !== "object" || !("response" in error)) {
    return { hasResponse: false as const };
  }

  const response = error.response;
  if (!response || typeof response !== "object") {
    return { hasResponse: true as const };
  }

  const data = "data" in response ? response.data : undefined;
  return {
    hasResponse: true as const,
    status: "status" in response && typeof response.status === "number"
      ? response.status
      : undefined,
    code:
      data && typeof data === "object" && "code" in data && typeof data.code === "string"
        ? data.code
        : undefined,
  };
}

export default function LoginPage() {
  const navigate = useNavigate();
  const pathname = usePathname();
  const language = useSyncExternalStore(
    subscribeToLanguage,
    getLanguageSnapshot,
    getServerLanguageSnapshot,
  );
  const expiredFromUrl = useSyncExternalStore(
    subscribeToLocation,
    getExpiredSnapshot,
    getServerExpiredSnapshot,
  );
  const joinCode = useSyncExternalStore(subscribeToLocation, getJoinSnapshot, () => null);
  const text = copy[language];
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [ignoreExpired, setIgnoreExpired] = useState(false);
  const displayedError = error || (expiredFromUrl && !ignoreExpired ? text.expired : "");

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const changeLanguage = (nextLanguage: Language) => {
    localStorage.setItem("app_lang", nextLanguage);
    window.dispatchEvent(
      new CustomEvent("classbridge-language-change", {
        detail: nextLanguage.toUpperCase(),
      }),
    );
  };

  // Bị đẩy về /login?expired=1 khi token hết hạn
  useEffect(() => {
    // Đã đăng nhập và token còn hạn -> không bắt đăng nhập lại
    const session = getStoredSession();
    if (session) {
      if (classJoinCode(window.location.search) && !isStudent(session.user.role)) return;
      navigate(loginDestination(session.user.role, session.home), { replace: true });
      return;
    }
    clearExpiredSession(); // token cũ đã hết hạn -> dọn localStorage

  }, [navigate, pathname]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setIgnoreExpired(true);

    if (!EMAIL_REGEX.test(email.trim())) {
      setError(text.invalidEmail);
      document.getElementById("login-email")?.focus();
      return;
    }
    if (!password) {
      setError(text.requiredPassword);
      document.getElementById("login-password")?.focus();
      return;
    }

    setLoading(true);
    try {
      const data = await authService.login(email.trim().toLowerCase(), password);
      const target = ROLE_HOME[data.user?.role];
      if (joinCode && !isStudent(data.user?.role)) setError(text.joinStudentRequired);
      else if (target) navigate(loginDestination(data.user?.role, target), { replace: true });
      else setError(text.invalidAccount);
    } catch (err: unknown) {
      const details = getLoginErrorDetails(err);
      if (details.code === "email_not_found") setError(text.emailNotRegistered);
      else if (details.code === "account_disabled") setError(text.accountDisabled);
      else if (details.code === "password_incorrect") setError(text.incorrectPassword);
      else if (details.code === "invalid_email") setError(text.serverInvalidEmail);
      else if (details.code === "invalid_password") setError(text.serverInvalidPassword);
      else if (details.status === 429) setError(text.rateLimited);
      else if (details.status === 503) setError(text.unavailable);
      else if (!details.hasResponse) setError(text.connectionFailed);
      else setError(text.failed);
    } finally {
      setLoading(false);
    }
  };

  const handleInputKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    event.preventDefault();

    if (event.currentTarget.id === "login-email") {
      if (!EMAIL_REGEX.test(email.trim())) {
        setError(text.invalidEmail);
        event.currentTarget.focus();
        return;
      }
      document.getElementById("login-password")?.focus();
      return;
    }

    event.currentTarget.form?.requestSubmit();
  };

  return (
    <div className={styles.container}>
      <SiteHeader
        variant="auth"
        authAction="register"
        language={language}
        onLanguageChange={changeLanguage}
      />
      <main className={styles.main}>
        <div className={styles.card}>
          <div className={styles.title}>
            <h1>{text.welcome}</h1>
            <p>{text.subtitle}</p>
            {joinCode && <p>{text.joinHint}</p>}
          </div>

          {displayedError && (
            <div className={styles["error-box"]} role="alert">
              {localizeError(displayedError, language)}
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate>
            <div className={styles["form-login"]}>
              <label className={styles["form-label"]} htmlFor="login-email">
                {text.email}
              </label>
              <div className={styles["input-wrapper"]}>
                <Image src="/mail.png" alt="" width={20} height={20} />
                <input
                  id="login-email"
                  type="email"
                  maxLength={254}
                  placeholder={text.emailPlaceholder}
                  className={styles["form-input"]}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  onKeyDown={handleInputKeyDown}
                  autoComplete="email"
                  required
                />
              </div>
            </div>

            <div className={styles["form-login"]}>
              <label className={styles["form-label"]} htmlFor="login-password">
                {text.password}
              </label>
              <div className={styles["input-wrapper"]}>
                <Image src="/lock.png" alt="" width={20} height={20} />
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  maxLength={64}
                  placeholder={text.passwordPlaceholder}
                  className={styles["form-input"]}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  onKeyDown={handleInputKeyDown}
                  autoComplete="current-password"
                  required
                />
                <button
                  type="button"
                  className={styles["eye-btn"]}
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? text.hidePassword : text.showPassword}
                >
                  <Image src="/eye.png" alt="" width={20} height={20} />
                </button>
              </div>
            </div>

            <div className={styles["form-options"]}>
              <span />
              <Link to="/forgot-password" className={styles["forgot-pass"]}>
                {text.forgotPassword}
              </Link>
            </div>

            <button type="submit" className={styles["btn-submit"]} disabled={loading}>
              {loading ? text.processing : text.login}
            </button>
          </form>

          <p className={styles["register-prompt"]}>
            {text.noAccount} <Link to="/register">{text.register}</Link>
          </p>
        </div>
      </main>
    </div>
  );
}
