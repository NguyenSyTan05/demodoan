"use client";

import {
  useEffect,
  useState,
  useSyncExternalStore,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { Link, useNavigate } from "@/lib/router-compat";
import { IdCard, Lock, Mail, User, Eye, EyeOff } from "lucide-react";
import authService from "../../services/auth.service";
import { ROLE_HOME } from "@/lib/session";
import SiteHeader from "@/components/shell/site-header";
import styles from "./register.module.css";

type Language = "vi" | "en";
type RegistrationRole = "student" | "lecturer";

const REGISTRATION_CODE_TTL_SECONDS = 300;

const copy = {
  vi: {
    login: "Đăng nhập",
    title: "Tạo tài khoản",
    subtitle: "Tham gia ClassBridge để kết nối lớp học song ngữ.",
    step1Student: "Bước 1/3 · Thông tin sinh viên",
    step1Lecturer: "Bước 1/3 · Thông tin giảng viên",
    stepProgress: "Bước {step} trên 3",
    step2: "Bước 2/3 · Xác thực email",
    step3: "Bước 3/3 · Đặt mật khẩu",
    chooseRole: "Bạn đăng ký với vai trò",
    student: "Sinh viên",
    lecturer: "Giảng viên",
    fullName: "Họ và tên",
    studentCode: "Mã số sinh viên (11 chữ số)",
    email: "Email",
    emailSent: "Chúng tôi đã gửi một con số đến",
    checkSpam: "Nếu chưa thấy email, hãy kiểm tra thư rác hoặc thử gửi lại sau.",
    chooseNumber: "Hãy chọn đúng số có trong email:",
    expired: "Mã đã hết hạn",
    timeLeft: "Thời gian còn lại:",
    resendPrompt: "Không nhận được email?",
    resend: "Gửi lại",
    password: "Mật khẩu",
    confirmPassword: "Nhập lại mật khẩu",
    hidePassword: "Ẩn mật khẩu",
    showPassword: "Hiện mật khẩu",
    passwordLength: "Từ 8 đến 64 ký tự",
    uppercase: "Có ít nhất 1 chữ hoa",
    lowercase: "Có ít nhất 1 chữ thường",
    digit: "Có ít nhất 1 chữ số",
    special: "Có ít nhất 1 ký tự đặc biệt",
    uncommon: "Không phải mật khẩu phổ biến",
    mismatch: "Mật khẩu nhập lại chưa khớp.",
    termsLead: "Tôi đồng ý với",
    terms: "Điều khoản sử dụng",
    and: "và",
    privacy: "Chính sách bảo mật",
    alreadyAccount: "Đã có tài khoản?",
    back: "Quay lại",
    processing: "Đang xử lý...",
    continue: "TIẾP TỤC",
    register: "ĐĂNG KÝ",
    nameRequired: "Vui lòng nhập họ và tên.",
    studentCodeInvalid: "Mã số sinh viên phải gồm đúng 11 chữ số.",
    emailInvalid: "Email chưa đúng định dạng, ví dụ student@gmail.com.",
    passwordInvalid: "Mật khẩu chưa đáp ứng đủ yêu cầu.",
    termsRequired: "Bạn cần đồng ý với Điều khoản sử dụng và Chính sách bảo mật.",
    emailAlreadyRegistered: "Email này đã có tài khoản ClassBridge. Vui lòng đăng nhập.",
    emailNotFound: "Không tìm thấy email này hoặc email không nhận được thư. Vui lòng kiểm tra lại.",
    emailCouldNotVerify: "Chưa xác minh được email này. Vui lòng dùng email khác.",
    emailServiceUnavailable: "Dịch vụ kiểm tra email đang tạm thời không khả dụng. Vui lòng thử lại sau.",
    emailConfiguration: "Cấu hình API kiểm tra email chưa đúng. Vui lòng báo quản trị viên.",
    emailQuota: "Dịch vụ kiểm tra email đã hết lượt sử dụng. Vui lòng báo quản trị viên.",
    rateLimited: "Bạn thao tác quá nhanh. Vui lòng đợi một chút rồi thử lại.",
    serverCouldNotSend: "Máy chủ không gửi được email xác minh. Vui lòng kiểm tra cấu hình SMTP.",
    backendUnavailable: "Không kết nối được máy chủ. Vui lòng kiểm tra backend.",
    expiredVerification: "Mã xác minh đã hết hạn. Vui lòng gửi lại email.",
    wrongNumber: "Số vừa chọn chưa đúng. Đã gửi số mới đến email, hãy chọn lại.",
    cannotVerify: "Không xác minh được email. Vui lòng thử lại.",
    resendFailed: "Không gửi lại được email xác minh.",
    createFailed: "Không thể tạo tài khoản. Vui lòng thử lại.",
    studentIdConflict: "Mã số sinh viên này đã được đăng ký.",
    genericRegistrationError: "Email hoặc mã số sinh viên này đã được đăng ký.",
  },
  en: {
    login: "Log in",
    title: "Create an account",
    subtitle: "Join ClassBridge and connect with your bilingual classroom.",
    step1Student: "Step 1/3 · Student information",
    step1Lecturer: "Step 1/3 · Lecturer information",
    stepProgress: "Step {step} of 3",
    step2: "Step 2/3 · Verify your email",
    step3: "Step 3/3 · Set a password",
    chooseRole: "I am registering as a",
    student: "Student",
    lecturer: "Lecturer",
    fullName: "Full name",
    studentCode: "Student ID (11 digits)",
    email: "Email",
    emailSent: "We sent a number to",
    checkSpam: "If you don't see it, check your spam folder or try resending later.",
    chooseNumber: "Choose the number shown in your email:",
    expired: "Code expired",
    timeLeft: "Time remaining:",
    resendPrompt: "Didn't receive the email?",
    resend: "Resend",
    password: "Password",
    confirmPassword: "Confirm password",
    hidePassword: "Hide password",
    showPassword: "Show password",
    passwordLength: "8 to 64 characters",
    uppercase: "At least 1 uppercase letter",
    lowercase: "At least 1 lowercase letter",
    digit: "At least 1 digit",
    special: "At least 1 special character",
    uncommon: "Not a commonly used password",
    mismatch: "The passwords do not match.",
    termsLead: "I agree to the",
    terms: "Terms of Service",
    and: "and",
    privacy: "Privacy Policy",
    alreadyAccount: "Already have an account?",
    back: "Back",
    processing: "Working...",
    continue: "CONTINUE",
    register: "REGISTER",
    nameRequired: "Please enter your full name.",
    studentCodeInvalid: "Student ID must contain exactly 11 digits.",
    emailInvalid: "Enter a valid email address, such as student@gmail.com.",
    passwordInvalid: "Your password does not meet all requirements.",
    termsRequired: "You must agree to the Terms of Service and Privacy Policy.",
    emailAlreadyRegistered: "This email already has a ClassBridge account. Please log in.",
    emailNotFound: "This email could not be verified or cannot receive messages. Please check it.",
    emailCouldNotVerify: "We could not verify this email. Please use another email address.",
    emailServiceUnavailable: "Email validation is temporarily unavailable. Please try again later.",
    emailConfiguration: "Email validation is misconfigured. Please contact an administrator.",
    emailQuota: "The email validation service has reached its limit. Please contact an administrator.",
    rateLimited: "You're trying too quickly. Please wait a moment and try again.",
    serverCouldNotSend: "The server could not send a verification email. Check the SMTP configuration.",
    backendUnavailable: "Could not connect to the server. Please check the backend.",
    expiredVerification: "The verification code expired. Please resend the email.",
    wrongNumber: "That number was incorrect. A new number was emailed to you; please try again.",
    cannotVerify: "Could not verify your email. Please try again.",
    resendFailed: "Could not resend the verification email.",
    createFailed: "Could not create your account. Please try again.",
    studentIdConflict: "This student ID is already registered.",
    genericRegistrationError: "This email or student ID is already registered.",
  },
} as const;

const localizeError = (message: string, language: Language): string => {
  const key = (Object.keys(copy.en) as Array<keyof typeof copy.en>).find(
    (candidate) => copy.en[candidate] === message || copy.vi[candidate] === message,
  );
  return key ? copy[language][key] : message;
};

const COMMON_PASSWORDS = [
  "password", "password1", "password123", "password123!", "qwerty123",
  "admin123", "welcome1", "letmein123", "iloveyou1", "abc12345",
  "12345678", "123456789", "qwerty123!", "student123!",
];

const subscribeToLanguage = (onStoreChange: () => void) => {
  window.addEventListener("storage", onStoreChange);
  window.addEventListener("classbridge-language-change", onStoreChange);
  return () => {
    window.removeEventListener("storage", onStoreChange);
    window.removeEventListener("classbridge-language-change", onStoreChange);
  };
};

const getLanguageSnapshot = (): Language =>
  localStorage.getItem("app_lang") === "en" ? "en" : "vi";

const getServerLanguageSnapshot = (): Language => "vi";

type ApiErrorDetails = {
  hasResponse: boolean;
  code?: string;
  message?: string;
};

const getApiErrorDetails = (error: unknown): ApiErrorDetails => {
  if (!error || typeof error !== "object" || !("response" in error)) {
    return { hasResponse: false };
  }

  const response = error.response;
  if (!response || typeof response !== "object") {
    return { hasResponse: false };
  }

  const data = "data" in response ? response.data : undefined;
  if (!data || typeof data !== "object") {
    return { hasResponse: true };
  }

  return {
    hasResponse: true,
    code: "code" in data && typeof data.code === "string" ? data.code : undefined,
    message:
      "message" in data && typeof data.message === "string"
        ? data.message
        : undefined,
  };
};

export default function RegisterPage() {
  const navigate = useNavigate();
  const language = useSyncExternalStore(
    subscribeToLanguage,
    getLanguageSnapshot,
    getServerLanguageSnapshot,
  );
  const t = copy[language];
  const [step, setStep] = useState(1);
  const [role, setRole] = useState<RegistrationRole>("student");
  const [fullName, setFullName] = useState("");
  const [studentCode, setStudentCode] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const [challengeId, setChallengeId] = useState("");
  const [verifiedEmail, setVerifiedEmail] = useState("");
  const [choices, setChoices] = useState<number[]>([]);
  const [expiresAt, setExpiresAt] = useState<number | null>(null);
  const [secondsLeft, setSecondsLeft] = useState(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  useEffect(() => {
    if (step !== 2 || expiresAt === null) return;
    const tick = () =>
      setSecondsLeft(Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000)));
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [step, expiresAt]);

  const passwordRules = [
    { ok: password.length >= 8 && password.length <= 64, text: t.passwordLength },
    { ok: /[A-Z]/.test(password), text: t.uppercase },
    { ok: /[a-z]/.test(password), text: t.lowercase },
    { ok: /[0-9]/.test(password), text: t.digit },
    { ok: /[^A-Za-z0-9\s]/.test(password), text: t.special },
    { ok: !COMMON_PASSWORDS.includes(password.toLowerCase()), text: t.uncommon },
  ];
  const unmetRules = password ? passwordRules.filter((rule) => !rule.ok) : [];

  const validateStep1Input = (input: HTMLInputElement): boolean => {
    if (input.id === "register-full-name" && !fullName.trim()) {
      setError(t.nameRequired);
      input.focus();
      return false;
    }
    if (input.id === "register-student-code" && !/^\d{11}$/.test(studentCode)) {
      setError(t.studentCodeInvalid);
      input.focus();
      return false;
    }
    if (
      input.id === "register-email" &&
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim().toLowerCase())
    ) {
      setError(t.emailInvalid);
      input.focus();
      return false;
    }
    return true;
  };

  const validatePasswordInput = (input: HTMLInputElement): boolean => {
    if (passwordRules.some((rule) => !rule.ok)) {
      setError(t.passwordInvalid);
      input.focus();
      return false;
    }
    return true;
  };

  const handleInputKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    event.preventDefault();

    const form = event.currentTarget.form;
    if (!form) return;
    const inputs = Array.from(
      form.querySelectorAll<HTMLInputElement>(
        'input:not([type="checkbox"]):not(:disabled)',
      ),
    );
    const currentIndex = inputs.indexOf(event.currentTarget);
    if (currentIndex < 0) return;

    if (step === 1) {
      for (const input of inputs.slice(0, currentIndex + 1)) {
        if (!validateStep1Input(input)) return;
      }
    } else if (step === 3) {
      const passwordInput = inputs.find((input) => input.id === "register-password");
      if (!passwordInput || !validatePasswordInput(passwordInput)) return;
      if (currentIndex > 0 && password !== confirmPassword) {
        setError(t.mismatch);
        inputs[1]?.focus();
        return;
      }
    }

    const nextInput = inputs[currentIndex + 1];
    if (nextInput) nextInput.focus();
    else form.requestSubmit();
  };

  const setLanguage = (nextLanguage: Language) => {
    localStorage.setItem("app_lang", nextLanguage);
    window.dispatchEvent(
      new CustomEvent("classbridge-language-change", {
        detail: nextLanguage.toUpperCase(),
      }),
    );
  };

  const translateApiError = (error: unknown, fallback: string) => {
    const details = getApiErrorDetails(error);
    const codeMessages: Record<string, string> = {
      email_already_registered: t.emailAlreadyRegistered,
      email_not_found: t.emailNotFound,
      email_could_not_verify: t.emailCouldNotVerify,
      email_validation_unavailable: t.emailServiceUnavailable,
      email_validation_configuration_error: t.emailConfiguration,
      email_validation_quota_exceeded: t.emailQuota,
      email_validation_rate_limited: t.rateLimited,
    };
    if (details.code && codeMessages[details.code]) return codeMessages[details.code];

    const knownMessages: Record<string, string> = {
      "This email is already registered.": t.emailAlreadyRegistered,
      "This student ID is already registered.": t.studentIdConflict,
      "This email or student ID is already registered.": t.genericRegistrationError,
      "Verify your email before registering.": t.cannotVerify,
      "Verify your email again before registering.": t.cannotVerify,
      "Too many registration attempts. Please try again later.": t.rateLimited,
      "Too many verification requests. Please try again later.": t.rateLimited,
      "Too many verification attempts. Please try again later.": t.rateLimited,
      "Please wait before requesting another verification email.": t.rateLimited,
      "Verification expired. Request a new email code.": t.expiredVerification,
      "Select one of the displayed numbers.": t.cannotVerify,
      "Could not check the email. Please try again.": t.emailServiceUnavailable,
      "Could not send the verification email. Check SMTP configuration and try again.":
        t.serverCouldNotSend,
      "Could not resend the verification email. Please try again.": t.resendFailed,
      "Could not create the account. Please try again.": t.createFailed,
    };
    return (details.message && knownMessages[details.message]) || fallback;
  };

  const applyChallenge = (challenge: {
    challengeId?: string;
    expiresIn: number;
    choices: number[];
  }, receivedAt: number) => {
    if (challenge.challengeId) setChallengeId(challenge.challengeId);
    setChoices(challenge.choices);
    setExpiresAt(
      receivedAt + Math.min(challenge.expiresIn, REGISTRATION_CODE_TTL_SECONDS) * 1000,
    );
  };

  const handleStep1 = async () => {
    const normalizedEmail = email.trim().toLowerCase();
    const inputs = Array.from(
      document.querySelectorAll<HTMLInputElement>(
        '#register-form input:not([type="checkbox"]):not(:disabled)',
      ),
    );
    for (const input of inputs) {
      if (!validateStep1Input(input)) return;
    }

    if (challengeId && verifiedEmail === normalizedEmail) {
      setStep(2);
      return;
    }

    setLoading(true);
    try {
      const challenge = await authService.sendRegistrationVerification(normalizedEmail);
      setVerifiedEmail(normalizedEmail);
      applyChallenge(challenge, Date.now());
      setStep(2);
    } catch (err: unknown) {
      const details = getApiErrorDetails(err);
      setError(
        translateApiError(
          err,
          details.hasResponse
            ? t.serverCouldNotSend
            : t.backendUnavailable,
        ),
      );
    } finally {
      setLoading(false);
    }
  };

  const handleChoice = async (selected: number) => {
    if (loading) return;
    if (secondsLeft <= 0) return setError(t.expiredVerification);
    setLoading(true);
    setError("");
    try {
      const result = await authService.verifyRegistrationCode(challengeId, selected);
      if (result.verified) {
        setStep(3);
      } else if (Array.isArray(result.choices)) {
        setError(t.wrongNumber);
        return { expiresIn: result.expiresIn, choices: result.choices };
      } else {
        setError(t.cannotVerify);
      }
    } catch (err: unknown) {
      setError(translateApiError(err, t.cannotVerify));
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    setLoading(true);
    setError("");
    try {
      applyChallenge(
        await authService.sendRegistrationVerification(verifiedEmail),
        Date.now(),
      );
    } catch (err: unknown) {
      setError(translateApiError(err, t.resendFailed));
    } finally {
      setLoading(false);
    }
  };

  const handleStep3 = async () => {
    const passwordInput = document.getElementById("register-password") as HTMLInputElement | null;
    const confirmInput = document.getElementById("register-confirm-password") as HTMLInputElement | null;
    if (passwordRules.some((rule) => !rule.ok)) {
      setError(t.passwordInvalid);
      passwordInput?.focus();
      return;
    }
    if (password !== confirmPassword) {
      setError(t.mismatch);
      confirmInput?.focus();
      return;
    }
    if (!agreed) {
      setError(t.termsRequired);
      document.getElementById("register-terms")?.focus();
      return;
    }

    setLoading(true);
    try {
      await authService.registerAccount({
        fullName: fullName.trim(),
        email: verifiedEmail,
        role,
        ...(role === "student" ? { studentCode } : {}),
        password,
        confirmPassword,
        challengeId,
      });
    } catch (err: unknown) {
      setError(translateApiError(err, t.createFailed));
      setLoading(false);
      return;
    }

    try {
      const data = await authService.login(verifiedEmail, password);
      const destination = ROLE_HOME[data.user?.role];
      navigate(destination || "/login", { replace: true });
    } catch {
      navigate("/login", { replace: true });
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    setError("");
    if (loading) return;
    if (step === 1) void handleStep1();
    else if (step === 3) void handleStep3();
  };

  const mmss = `${String(Math.floor(secondsLeft / 60)).padStart(2, "0")}:${String(secondsLeft % 60).padStart(2, "0")}`;

  return (
    <div className={styles.page}>
      <SiteHeader
        variant="auth"
        language={language}
        onLanguageChange={setLanguage}
      />

      <main className={styles.main}>
        <section className={styles.card}>
          <h1 className={styles.title}>{t.title}</h1>
          <p className={styles.subtitle}>{t.subtitle}</p>

          <div
            className={styles.steps}
            role="img"
            aria-label={t.stepProgress.replace("{step}", String(step))}
          >
            {[1, 2, 3].map((number) => (
              <span
                key={number}
                className={`${styles.step} ${step >= number ? styles.stepActive : ""}`}
              />
            ))}
          </div>

          {error && (
            <div className={styles.error} role="alert">
              {localizeError(error, language)}
            </div>
          )}

          <form id="register-form" onSubmit={handleSubmit} noValidate>
            {step === 1 && (
              <>
                <p className={styles.stepLabel}>
                  {role === "student" ? t.step1Student : t.step1Lecturer}
                </p>
                <fieldset className={styles.roleFieldset}>
                  <legend className={styles.roleLegend}>{t.chooseRole}</legend>
                  <div className={styles.roleOptions}>
                    {(["student", "lecturer"] as const).map((option) => (
                      <button
                        key={option}
                        type="button"
                        className={`${styles.roleOption} ${role === option ? styles.roleSelected : ""}`}
                        aria-pressed={role === option}
                        onClick={() => {
                          setRole(option);
                          setError("");
                        }}
                      >
                        {option === "student" ? t.student : t.lecturer}
                      </button>
                    ))}
                  </div>
                </fieldset>

                <div className={styles.formGroup}>
                  <div className={styles.inputWrap}>
                    <span className={styles.inputIcon}><User size={16} /></span>
                    <input
                      id="register-full-name"
                      type="text"
                      placeholder={t.fullName}
                      aria-label={t.fullName}
                      className={styles.input}
                      maxLength={100}
                      value={fullName}
                      onChange={(event) => setFullName(event.target.value)}
                      onKeyDown={handleInputKeyDown}
                      autoComplete="name"
                      required
                    />
                  </div>
                </div>

                {role === "student" && (
                  <div className={styles.formGroup}>
                    <div className={styles.inputWrap}>
                      <span className={styles.inputIcon}><IdCard size={16} /></span>
                      <input
                        id="register-student-code"
                        type="text"
                        inputMode="numeric"
                        placeholder={t.studentCode}
                        aria-label={t.studentCode}
                        className={styles.input}
                        maxLength={11}
                        value={studentCode}
                        onChange={(event) =>
                          setStudentCode(event.target.value.replace(/\D/g, "").slice(0, 11))
                        }
                        onKeyDown={handleInputKeyDown}
                        required
                      />
                    </div>
                  </div>
                )}

                <div className={styles.formGroup}>
                  <div className={styles.inputWrap}>
                    <span className={styles.inputIcon}><Mail size={16} /></span>
                    <input
                      id="register-email"
                      type="email"
                      placeholder={t.email}
                      aria-label={t.email}
                      className={styles.input}
                      maxLength={254}
                      value={email}
                      onChange={(event) => {
                        setEmail(event.target.value);
                        setChallengeId("");
                        setVerifiedEmail("");
                      }}
                      onKeyDown={handleInputKeyDown}
                      autoComplete="email"
                      required
                    />
                  </div>
                </div>
              </>
            )}

            {step === 2 && (
              <>
                <p className={styles.stepLabel}>{t.step2}</p>
                <p className={styles.hint}>
                  {t.emailSent} <strong>{verifiedEmail}</strong>. {t.chooseNumber}
                </p>
                <p className={styles.hint}>{t.checkSpam}</p>
                <p
                  className={`${styles.timer} ${secondsLeft === 0 ? styles.timerExpired : ""}`}
                  role="timer"
                >
                  {secondsLeft === 0 ? t.expired : `${t.timeLeft} ${mmss}`}
                </p>
                <div className={styles.choices}>
                  {choices.map((choice) => (
                    <button
                      key={choice}
                      type="button"
                      className={styles.choiceBtn}
                      disabled={loading || secondsLeft === 0}
                      onClick={async () => {
                        const nextChallenge = await handleChoice(choice);
                        if (nextChallenge) {
                          applyChallenge(nextChallenge, Date.now());
                        }
                      }}
                    >
                      {choice}
                    </button>
                  ))}
                </div>
                <div className={styles.verificationActions}>
                  <p className={`${styles.hint} ${styles.resendHint}`}>
                    {t.resendPrompt}{" "}
                    <button
                      type="button"
                      className={styles.linkBtn}
                      onClick={() => void handleResend()}
                      disabled={loading}
                    >
                      {t.resend}
                    </button>
                  </p>
                  <button
                    type="button"
                    className={styles.secondaryBtn}
                    onClick={() => {
                      setError("");
                      setStep(1);
                    }}
                    disabled={loading}
                  >
                    {t.back}
                  </button>
                </div>
              </>
            )}

            {step === 3 && (
              <>
                <p className={styles.stepLabel}>{t.step3}</p>
                <div className={styles.formGroup}>
                  <div className={styles.inputWrap}>
                    <span className={styles.inputIcon}><Lock size={16} /></span>
                    <input
                      id="register-password"
                      type={showPassword ? "text" : "password"}
                      placeholder={t.password}
                      aria-label={t.password}
                      className={`${styles.input} ${styles.passwordInput}`}
                      maxLength={64}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      onKeyDown={handleInputKeyDown}
                      autoComplete="new-password"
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
                  {unmetRules.length > 0 && (
                    <ul className={styles.reqList}>
                      {unmetRules.map((rule) => <li key={rule.text}>• {rule.text}</li>)}
                    </ul>
                  )}
                </div>
                <div className={styles.formGroup}>
                  <div className={styles.inputWrap}>
                    <span className={styles.inputIcon}><Lock size={16} /></span>
                    <input
                      id="register-confirm-password"
                      type={showConfirmPassword ? "text" : "password"}
                      placeholder={t.confirmPassword}
                      aria-label={t.confirmPassword}
                      className={`${styles.input} ${styles.passwordInput}`}
                      maxLength={64}
                      value={confirmPassword}
                      onChange={(event) => setConfirmPassword(event.target.value)}
                      onKeyDown={handleInputKeyDown}
                      autoComplete="new-password"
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
                  {confirmPassword && confirmPassword !== password && (
                    <p className={styles.fieldError}>{t.mismatch}</p>
                  )}
                </div>
                <label className={styles.terms}>
                  <input
                    id="register-terms"
                    type="checkbox"
                    className={styles.termsCheckbox}
                    checked={agreed}
                    onChange={(event) => setAgreed(event.target.checked)}
                    required
                  />
                  <span>
                    {t.termsLead}{" "}
                    <a href="/terms" target="_blank" rel="noopener noreferrer" className={styles.link}>{t.terms}</a> {t.and}{" "}
                    <a href="/privacy" target="_blank" rel="noopener noreferrer" className={styles.link}>{t.privacy}</a>
                  </span>
                </label>
              </>
            )}

            {step !== 2 && (
              <div className={styles.actionRow}>
                <span className={styles.signInText}>
                  {step === 1 ? (
                    <>{t.alreadyAccount} <Link to="/login" className={styles.link}>{t.login}</Link></>
                  ) : (
                    <button
                      type="button"
                      className={styles.secondaryBtn}
                      onClick={() => {
                        setError("");
                        setStep(step - 1);
                      }}
                      disabled={loading}
                    >
                      {t.back}
                    </button>
                  )}
                </span>
                <button type="submit" className={styles.submitBtn} disabled={loading}>
                  {loading ? t.processing : step === 3 ? t.register : t.continue}
                </button>
              </div>
            )}
          </form>
        </section>
      </main>
    </div>
  );
}
