"use client";

import Image from "next/image";
import { Link } from "@/lib/router-compat";
import {
  Brain,
  House,
  Languages,
  LayoutGrid,
  LogIn,
  LogOut,
  UserPlus,
  UserRound,
} from "lucide-react";
import type { StoredSession } from "@/lib/session";
import styles from "@/page/landing/landing.module.css";

type Language = "vi" | "en";
type SiteHeaderProps = {
  language: Language;
  onLanguageChange: (language: Language) => void;
  variant?: "landing" | "auth";
  authAction?: "login" | "register";
  session?: StoredSession | null;
  onLogout?: () => void;
};

const labels = {
  vi: {
    home: "Trang chủ",
    features: "Tính năng chính",
    solution: "Giải pháp EMI",
    impact: "Hiệu quả",
    login: "Đăng nhập",
    signup: "Đăng ký",
    logout: "Đăng xuất",
    account: "Tài khoản",
    enterSystem: "Vào hệ thống",
    navigation: "Điều hướng chính",
    language: "Ngôn ngữ",
  },
  en: {
    home: "Home",
    features: "Key features",
    solution: "EMI solution",
    impact: "Impact",
    login: "Log in",
    signup: "Sign up",
    logout: "Log out",
    account: "Account",
    enterSystem: "Open workspace",
    navigation: "Main navigation",
    language: "Language",
  },
} as const;

export default function SiteHeader({
  language,
  onLanguageChange,
  variant = "landing",
  authAction = "login",
  session = null,
  onLogout,
}: SiteHeaderProps) {
  const text = labels[language];
  const isLanding = variant === "landing";

  return (
    <header className={styles.header}>
      <Link
        to="/"
        className={styles.logoWrapper}
        aria-label="ClassBridge - Home"
        onClick={(event) => {
          if (
            window.location.pathname === "/" &&
            event.button === 0 &&
            !event.metaKey &&
            !event.ctrlKey &&
            !event.shiftKey &&
            !event.altKey
          ) {
            window.scrollTo({ top: 0, behavior: "smooth" });
          }
        }}
      >
        <span className={styles.logoIcon}>
          <Image
            src="/classbridge-logo-transparent.png"
            alt=""
            width={42}
            height={42}
            preload
          />
        </span>
        <span className={styles.logoText}>ClassBridge</span>
      </Link>

      <nav className={styles.nav} aria-label={text.navigation}>
        {isLanding ? (
          <>
            <a href="#tinh-nang" className={styles.navLink} aria-label={text.features} title={text.features}>
              <Brain className={styles.compactIcon} size={18} aria-hidden="true" />
              <span className={styles.navLabel}>{text.features}</span>
            </a>
            <a href="#giai-phap" className={styles.navLink} aria-label={text.solution} title={text.solution}>
              <Languages className={styles.compactIcon} size={18} aria-hidden="true" />
              <span className={styles.navLabel}>{text.solution}</span>
            </a>
            <a href="#hieu-qua" className={styles.navLink} aria-label={text.impact} title={text.impact}>
              <LayoutGrid className={styles.compactIcon} size={18} aria-hidden="true" />
              <span className={styles.navLabel}>{text.impact}</span>
            </a>
          </>
        ) : (
          <Link to="/" className={styles.navLink} aria-label={text.home} title={text.home}>
            <House className={styles.homeIcon} size={17} aria-hidden="true" />
            <span className={styles.navLabel}>{text.home}</span>
          </Link>
        )}
      </nav>

      <div className={styles.headerActions}>
        <div className={styles.languageToggle} role="group" aria-label={text.language}>
          <button
            type="button"
            className={language === "vi" ? styles.languageActive : styles.languageButton}
            aria-pressed={language === "vi"}
            aria-label="Tiếng Việt"
            title="Tiếng Việt"
            onClick={() => onLanguageChange("vi")}
          >
            VI
          </button>
          <button
            type="button"
            className={language === "en" ? styles.languageActive : styles.languageButton}
            aria-pressed={language === "en"}
            aria-label="English"
            title="English"
            onClick={() => onLanguageChange("en")}
          >
            EN
          </button>
        </div>
        <div className={styles.authGroup}>
          {!isLanding ? (
            <Link
              to={authAction === "register" ? "/register" : "/login"}
              className={authAction === "register" ? styles.signupBtn : styles.loginBtn}
              aria-label={authAction === "register" ? text.signup : text.login}
              title={authAction === "register" ? text.signup : text.login}
            >
              {authAction === "register" ? (
                <UserPlus className={styles.compactIcon} size={16} aria-hidden="true" />
              ) : (
                <LogIn className={styles.compactIcon} size={16} aria-hidden="true" />
              )}
              <span className={styles.actionLabel}>
                {authAction === "register" ? text.signup : text.login}
              </span>
            </Link>
          ) : session ? (
            <>
              <button
                type="button"
                onClick={onLogout}
                className={styles.loginBtn}
                aria-label={text.logout}
                title={text.logout}
              >
                <LogOut className={styles.compactIcon} size={16} aria-hidden="true" />
                <span className={styles.actionLabel}>{text.logout}</span>
              </button>
              <Link
                to={session.home}
                className={`${styles.signupBtn} ${styles.accountLink}`}
                aria-label={`${session.user.full_name || session.user.email || text.account} · ${text.enterSystem}`}
                title={`${session.user.full_name || session.user.email || text.account} · ${text.enterSystem}`}
              >
                <UserRound className={styles.compactIcon} size={16} aria-hidden="true" />
                <span className={styles.actionLabel}>
                  {session.user.full_name || session.user.email || text.account} · {text.enterSystem}
                </span>
              </Link>
            </>
          ) : (
            <>
              <Link to="/login" className={styles.loginBtn} aria-label={text.login} title={text.login}>
                <LogIn className={styles.compactIcon} size={16} aria-hidden="true" />
                <span className={styles.actionLabel}>{text.login}</span>
              </Link>
              <Link to="/register" className={styles.signupBtn} aria-label={text.signup} title={text.signup}>
                <UserPlus className={styles.compactIcon} size={16} aria-hidden="true" />
                <span className={styles.actionLabel}>{text.signup}</span>
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
