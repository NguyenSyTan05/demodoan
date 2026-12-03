"use client";

import { useState } from "react";
import { Check, Languages, UserRound } from "lucide-react";
import { setAppLanguage, useAppLanguage } from "@/lib/language";
import authService from "../../services/auth.service";
import styles from "./lecturer-account.module.css";

type AccountUser = {
  full_name?: string;
  name?: string;
  email?: string;
  role?: string;
  avatar_url?: string;
  avatarUrl?: string;
  avatar?: string;
};

export default function ProfileSettingsPage({
  mode,
}: {
  mode: "profile" | "settings";
}) {
  const language = useAppLanguage();
  const [user] = useState<AccountUser | null>(() => {
    try {
      return authService.getCurrentUser();
    } catch {
      return null;
    }
  });
  const isEnglish = language === "en";
  const title = mode === "profile"
    ? isEnglish ? "Personal profile" : "Hồ sơ cá nhân"
    : isEnglish ? "Settings" : "Cài đặt";

  if (mode === "profile") {
    const name = user?.full_name || user?.name || (isEnglish ? "Lecturer" : "Giảng viên");
    const role = isEnglish ? "Lecturer" : "Giảng viên";
    const avatar = user?.avatar_url || user?.avatarUrl || user?.avatar || "";
    return (
      <section className={styles.page}>
        <header className={styles.header}>
          <UserRound size={23} aria-hidden="true" />
          <div>
            <h1>{title}</h1>
            <p>{isEnglish ? "Your ClassBridge account information." : "Thông tin tài khoản ClassBridge của bạn."}</p>
          </div>
        </header>
        <article className={styles.profileCard}>
          <div className={styles.avatar} aria-hidden="true">
            {avatar
              ? <img src={avatar} alt="" />
              : name.trim().charAt(0).toLocaleUpperCase()}
          </div>
          <dl>
            <div>
              <dt>{isEnglish ? "Full name" : "Họ và tên"}</dt>
              <dd>{name}</dd>
            </div>
            <div>
              <dt>Email</dt>
              <dd>{user?.email || "—"}</dd>
            </div>
            <div>
              <dt>{isEnglish ? "Role" : "Vai trò"}</dt>
              <dd>{role}</dd>
            </div>
          </dl>
        </article>
      </section>
    );
  }

  return (
    <section className={styles.page}>
      <header className={styles.header}>
        <Languages size={23} aria-hidden="true" />
        <div>
          <h1>{title}</h1>
          <p>{isEnglish ? "Choose the language used across ClassBridge." : "Chọn ngôn ngữ sử dụng trong ClassBridge."}</p>
        </div>
      </header>
      <div className={styles.settingsCard}>
        <h2>{isEnglish ? "Display language" : "Ngôn ngữ hiển thị"}</h2>
        <div className={styles.languageOptions} role="group" aria-label={isEnglish ? "Display language" : "Ngôn ngữ hiển thị"}>
          <button
            type="button"
            className={language === "vi" ? styles.languageActive : ""}
            aria-pressed={language === "vi"}
            onClick={() => setAppLanguage("vi")}
          >
            Tiếng Việt {language === "vi" && <Check size={17} aria-hidden="true" />}
          </button>
          <button
            type="button"
            className={language === "en" ? styles.languageActive : ""}
            aria-pressed={language === "en"}
            onClick={() => setAppLanguage("en")}
          >
            English {language === "en" && <Check size={17} aria-hidden="true" />}
          </button>
        </div>
      </div>
    </section>
  );
}
