"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Bell, ChevronRight, Languages, LockKeyhole, Moon, Settings, Sun, Volume2, X } from "lucide-react";
import { isAxiosError } from "axios";
import { useAppLanguage } from "@/lib/language";
import api from "@/services/api";
import { useAccountSettings } from "./AccountSettings";
import styles from "./settingsDialog.module.css";

type Settings = ReturnType<typeof useAccountSettings>["preferences"];

const words = {
  vi: {
    title: "Cài đặt", close: "Đóng", loading: "Đang tải cài đặt…", retry: "Thử lại",
    loadError: "Không đồng bộ được ngôn ngữ tài khoản.", saveError: "Không lưu được cài đặt. Vui lòng thử lại.",
    language: "Ngôn ngữ", languageHint: "Ngôn ngữ hiển thị", appearance: "Giao diện", appearanceHint: "Chế độ hiển thị hệ thống",
    light: "Sáng", dark: "Tối", notifications: "Thông báo", notificationsHint: "Nhận thông báo từ hệ thống",
    sound: "Âm thanh", soundHint: "Âm thanh khi có thông báo mới", password: "Đổi mật khẩu", passwordHint: "Bảo mật tài khoản của bạn",
    current: "Mật khẩu hiện tại", next: "Mật khẩu mới", confirm: "Nhập lại mật khẩu mới", back: "Quay lại",
    rules: "Dùng 8–64 ký tự, gồm chữ hoa, chữ thường, chữ số và ký tự đặc biệt.",
    invalid: "Kiểm tra độ dài, ký tự và mật khẩu nhập lại.", incorrect: "Mật khẩu hiện tại không đúng.",
    same: "Mật khẩu mới phải khác mật khẩu hiện tại.", changed: "Đã đổi mật khẩu.", wait: "Vui lòng thử lại sau.",
    submit: "Lưu mật khẩu",
  },
  en: {
    title: "Settings", close: "Close", loading: "Loading settings…", retry: "Retry",
    loadError: "Could not sync account language.", saveError: "Could not save settings. Please try again.",
    language: "Language", languageHint: "Display language", appearance: "Appearance", appearanceHint: "System display mode",
    light: "Light", dark: "Dark", notifications: "Notifications", notificationsHint: "Receive system notifications",
    sound: "Sound", soundHint: "Play a sound for new notifications", password: "Change password", passwordHint: "Protect your account",
    current: "Current password", next: "New password", confirm: "Confirm new password", back: "Back",
    rules: "Use 8–64 characters, including uppercase, lowercase, a number, and a special character.",
    invalid: "Check the length, characters, and password confirmation.", incorrect: "Your current password is incorrect.",
    same: "Choose a password different from your current password.", changed: "Password changed.", wait: "Please try again later.",
    submit: "Save password",
  },
};

export default function SettingsDialog({ onClose, loadError, retry }: {
  onClose: () => void; loadError: boolean; retry: () => void;
}) {
  const { preferences, available, update } = useAccountSettings();
  const dialog = useRef<HTMLDialogElement>(null);
  const text = words[useAppLanguage()];
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [message, setMessage] = useState<keyof typeof text>();
  const [success, setSuccess] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal();
  }, []);

  async function save(changes: Partial<Settings>) {
    setMessage(undefined);
    setSuccess(false);
    setBusy(true);
    try { await update(changes); }
    catch { setMessage("saveError"); }
    finally { setBusy(false); }
  }

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setMessage(undefined);
    setSuccess(false);
    try {
      await api.put("/auth/account/password", {
        currentPassword: form.get("current"), password: form.get("next"), confirmPassword: form.get("confirm"),
      });
      setPasswordOpen(false);
      setSuccess(true);
      setMessage("changed");
    } catch (error) {
      const code = isAxiosError(error) ? error.response?.data?.code : undefined;
      setMessage(code === "incorrect_current_password" ? "incorrect" : code === "invalid_password" ? "invalid"
        : code === "password_unchanged" ? "same" : "wait");
    } finally { setBusy(false); }
  }

  function togglePassword(open: boolean) {
    setMessage(undefined);
    setSuccess(false);
    setPasswordOpen(open);
  }

  return <dialog ref={dialog} className={styles.dialog} onClose={onClose} aria-labelledby="settings-title">
    <header className={styles.header}>
      <h2 id="settings-title"><Settings size={22} aria-hidden="true" />{passwordOpen ? text.password : text.title}</h2>
      <button type="button" className={styles.close} onClick={() => dialog.current?.close()} aria-label={text.close}><X size={20} /></button>
    </header>
    {passwordOpen ? <form className={styles.form} onSubmit={changePassword}>
      <label>{text.current}<input name="current" type="password" autoComplete="current-password" required maxLength={64} autoFocus /></label>
      <label>{text.next}<input name="next" type="password" autoComplete="new-password" required minLength={8} maxLength={64} aria-describedby="settings-password-rules" /></label>
      <label>{text.confirm}<input name="confirm" type="password" autoComplete="new-password" required minLength={8} maxLength={64} /></label>
      <p id="settings-password-rules">{text.rules}</p>
      <div className={styles.actions}>
        <button type="button" onClick={() => togglePassword(false)} disabled={busy}>{text.back}</button>
        <button type="submit" disabled={busy}>{text.submit}</button>
      </div>
    </form> : <>
      {(!available || loadError) && <p role={loadError ? "alert" : "status"}>
        {loadError ? text.loadError : text.loading} {loadError && <button type="button" onClick={retry}>{text.retry}</button>}
      </p>}
      <div className={styles.row}>
        <Languages size={22} aria-hidden="true" /><div><label htmlFor="settings-language">{text.language}</label><small>{text.languageHint}</small></div>
        <select id="settings-language" value={preferences.language} disabled={busy || !available}
          onChange={event => void save({ language: event.target.value === "en" ? "en" : "vi" })}>
          <option value="vi">Tiếng Việt</option><option value="en">English</option>
        </select>
      </div>
      <div className={styles.row}>
        <Moon size={22} aria-hidden="true" /><div><strong>{text.appearance}</strong><small>{text.appearanceHint}</small></div>
        <div className={styles.segmented} role="group" aria-label={text.appearance}>
          <button type="button" aria-pressed={preferences.theme === "light"} disabled={busy || !available} onClick={() => void save({ theme: "light" })}><Sun size={16} />{text.light}</button>
          <button type="button" aria-pressed={preferences.theme === "dark"} disabled={busy || !available} onClick={() => void save({ theme: "dark" })}><Moon size={16} />{text.dark}</button>
        </div>
      </div>
      <div className={styles.row}>
        <Bell size={22} aria-hidden="true" /><div><strong>{text.notifications}</strong><small>{text.notificationsHint}</small></div>
        <button type="button" role="switch" className={styles.switch} aria-checked={preferences.notifications}
          aria-label={text.notifications} disabled={busy || !available} onClick={() => void save({ notifications: !preferences.notifications })} />
      </div>
      <div className={styles.row}>
        <Volume2 size={22} aria-hidden="true" /><div><strong>{text.sound}</strong><small>{text.soundHint}</small></div>
        <button type="button" role="switch" className={styles.switch} aria-checked={preferences.sound}
          aria-label={text.sound} disabled={busy || !available} onClick={() => void save({ sound: !preferences.sound })} />
      </div>
      <button type="button" className={styles.row + " " + styles.password} onClick={() => togglePassword(true)}>
        <LockKeyhole size={22} aria-hidden="true" /><span><strong>{text.password}</strong><small>{text.passwordHint}</small></span>
        <ChevronRight size={20} aria-hidden="true" />
      </button>
    </>}
    {message && <p className={styles.message} role={success ? "status" : "alert"}>{text[message]}</p>}
  </dialog>;
}
