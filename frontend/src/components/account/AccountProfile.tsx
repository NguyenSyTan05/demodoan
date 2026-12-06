"use client";

import { useEffect, useId, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import Image from "next/image";
import { Camera, CircleAlert, CircleCheck, X } from "lucide-react";
import { isAxiosError } from "axios";
import { openDialog } from "@/lib/compat";
import { useAppLanguage } from "@/lib/language";
import api from "@/services/api";
import styles from "./account-profile.module.css";

type Profile = {
  fullName: string;
  loginEmail: string;
  student_code?: string;
  lecturer_code?: string | null;
  contactEmail: string | null;
  birthDate: string | null;
  gender: string | null;
  avatar: string | null;
  extended: boolean;
};
type Draft = Pick<Profile, "fullName" | "contactEmail" | "birthDate" | "gender" | "avatar">;
type Role = "lecturer" | "student";
const endpoints = { lecturer: "/auth/lecturer/profile", student: "/auth/student/profile" };
const maxAvatarBytes = 256 * 1024;
const copy = {
  vi: {
    title: "Hồ sơ cá nhân", description: "Thông tin tài khoản ClassBridge của bạn.",
    name: "Họ và tên", email: "Email liên hệ", emailHint: "Địa chỉ hiển thị trong hồ sơ.",
    loginEmail: "Email đăng nhập", studentCode: "Mã sinh viên", lecturerCode: "Mã giảng viên", birthDate: "Ngày sinh", gender: "Giới tính", role: "Vai trò", lecturer: "Giảng viên", student: "Sinh viên",
    select: "Chưa chọn", female: "Nữ", male: "Nam", other: "Khác", undisclosed: "Không muốn trả lời",
    pick: "Chọn ảnh đại diện", remove: "Gỡ ảnh", help: "JPG, PNG hoặc WebP, tối đa 256 KB.",
    invalidAvatar: "Chọn ảnh JPG, PNG hoặc WebP tối đa 256 KB.", save: "Lưu hồ sơ", saving: "Đang lưu…",
    saved: "Đã lưu hồ sơ thành công.", loading: "Đang tải hồ sơ…", loadError: "Không tải được hồ sơ.", retry: "Thử lại",
    saveError: "Không lưu được hồ sơ. Kiểm tra thông tin và thử lại.",
    unavailable: "Email liên hệ, ngày sinh và giới tính sẽ mở khi cơ sở dữ liệu được cập nhật.",
  },
  en: {
    title: "Personal profile", description: "Your ClassBridge account information.",
    name: "Full name", email: "Contact email", emailHint: "The address displayed on your profile.",
    loginEmail: "Sign-in email", studentCode: "Student ID", lecturerCode: "Lecturer ID", birthDate: "Date of birth", gender: "Gender", role: "Role", lecturer: "Lecturer", student: "Student",
    select: "Not set", female: "Female", male: "Male", other: "Other", undisclosed: "Prefer not to say",
    pick: "Choose profile photo", remove: "Remove photo", help: "JPG, PNG, or WebP up to 256 KB.",
    invalidAvatar: "Choose a JPG, PNG, or WebP image up to 256 KB.", save: "Save profile", saving: "Saving…",
    saved: "Profile saved.", loading: "Loading profile…", loadError: "Could not load your profile.", retry: "Retry",
    saveError: "Could not save your profile. Check the information and try again.",
    unavailable: "Contact email, date of birth, and gender will be enabled after the database update.",
  },
} as const;
const genders = ["female", "male", "other", "undisclosed"] as const;
const todayInVietnam = () => new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Ho_Chi_Minh", year: "numeric", month: "2-digit", day: "2-digit",
}).format(new Date());

function updateHeader(profile: Profile, role: Role) {
  try {
    const user = JSON.parse(localStorage.getItem("user") || "null");
    const sameRole = role === "lecturer" ? user?.role === "giang_vien" : ["student", "sinh_vien"].includes(user?.role);
    if (sameRole && user?.email?.toLowerCase() === profile.loginEmail.toLowerCase() &&
        (user.full_name !== profile.fullName || user.avatar_url !== profile.avatar)) {
      localStorage.setItem("user", JSON.stringify({ ...user, full_name: profile.fullName, avatar_url: profile.avatar }));
      window.dispatchEvent(new Event("classbridge-account-profile-change"));
    }
  } catch {
    // The profile API remains the source of truth if browser storage is unavailable.
  }
}

export function AccountProfileDialog({ role, onClose }: { role: Role; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const closeLabel = useAppLanguage() === "vi" ? "Đóng hồ sơ" : "Close profile";

  useEffect(() => { openDialog(dialog.current); }, []);

  return (
    <dialog ref={dialog} className={styles.dialog} aria-labelledby={titleId}
      onCancel={event => { event.preventDefault(); onClose(); }}
      onClick={event => {
        if (event.target !== event.currentTarget) return;
        const bounds = event.currentTarget.getBoundingClientRect();
        if (event.clientX < bounds.left || event.clientX > bounds.right ||
            event.clientY < bounds.top || event.clientY > bounds.bottom) onClose();
      }}
    >
      <button type="button" className={styles.close} aria-label={closeLabel} onClick={onClose}>
        <X size={20} aria-hidden="true" />
      </button>
      <AccountProfile role={role} dialogTitleId={titleId} />
    </dialog>
  );
}

export default function AccountProfile({ role = "lecturer", dialogTitleId }: { role?: Role; dialogTitleId?: string }) {
  const endpoint = endpoints[role];
  const text = copy[useAppLanguage()];
  const [profile, setProfile] = useState<Profile | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [retry, setRetry] = useState(0);
  const [loadError, setLoadError] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<"saved" | "saveError" | "invalidAvatar" | null>(null);

  function apply(next: Profile) {
    setProfile(next);
    setDraft({
      fullName: next.fullName, contactEmail: next.contactEmail,
      birthDate: next.birthDate, gender: next.gender, avatar: next.avatar,
    });
  }

  useEffect(() => {
    const controller = new AbortController();
    api.get<Profile>(endpoint, { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) {
        apply(data);
        updateHeader(data, role);
      }
    }).catch(() => {
      if (!controller.signal.aborted) setLoadError(true);
    });
    return () => controller.abort();
  }, [endpoint, retry, role]);

  function change(changes: Partial<Draft>) {
    setDraft(current => current ? { ...current, ...changes } : current);
    setMessage(null);
  }

  function selectAvatar(event: ChangeEvent<HTMLInputElement>) {
    const image = event.target.files?.[0];
    event.target.value = "";
    if (!image) return;
    if (!["image/jpeg", "image/png", "image/webp"].includes(image.type) || image.size > maxAvatarBytes || !image.size) {
      setMessage("invalidAvatar");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") change({ avatar: reader.result });
    };
    reader.onerror = () => setMessage("invalidAvatar");
    reader.readAsDataURL(image);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || !profile || saving) return;
    const values = {
      fullName: draft.fullName.trim(),
      ...(draft.avatar !== profile.avatar ? { avatar: draft.avatar } : {}),
      ...(profile.extended ? {
        contactEmail: draft.contactEmail?.trim() || "",
        birthDate: draft.birthDate || "",
        gender: draft.gender || null,
      } : {}),
    };
    setSaving(true);
    setMessage(null);
    try {
      const { data } = await api.patch<Profile>(endpoint, values);
      apply(data);
      setMessage("saved");
      updateHeader(data, role);
    } catch (error) {
      const field = isAxiosError(error) ? error.response?.data?.field : undefined;
      setMessage(field === "avatar" ? "invalidAvatar" : "saveError");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className={dialogTitleId ? styles.dialogContent : styles.page}>
      <div className={styles.card}>
        <header className={styles.header}>
          {dialogTitleId ? <h2 id={dialogTitleId}>{text.title}</h2> : <h1>{text.title}</h1>}
          <p>{text.description}</p>
        </header>
      {!profile || !draft ? (
        <div className={styles.message} role={loadError ? "alert" : "status"}>
          {loadError ? text.loadError : text.loading}
          {loadError && <button type="button" onClick={() => { setLoadError(false); setRetry(value => value + 1); }}>{text.retry}</button>}
        </div>
      ) : (
        <form className={styles.form} onSubmit={save}>
          <fieldset disabled={saving}>
            <div className={styles.identity}>
              <div className={styles.avatar} aria-hidden="true">
                {draft.avatar ? <Image src={draft.avatar} alt="" width={96} height={96} unoptimized /> : draft.fullName.trim().charAt(0).toLocaleUpperCase() || "A"}
              </div>
              <div>
                <strong className={styles.displayName}>{draft.fullName.trim() || profile.fullName}</strong>
                <span className={styles.role}>{text[role]}</span>
                <div className={styles.avatarActions}>
                <label className={styles.pickAvatar}>
                  <Camera size={16} aria-hidden="true" /> {text.pick}
                  <input type="file" accept="image/jpeg,image/png,image/webp" onChange={selectAvatar} />
                </label>
                {draft.avatar && <button type="button" className={styles.removeAvatar} onClick={() => change({ avatar: null })}>{text.remove}</button>}
                </div>
                <small>{text.help}</small>
              </div>
            </div>
            <div className={styles.fields}>
              <label>{text.name}<input required maxLength={100} autoComplete="name" value={draft.fullName} onChange={event => change({ fullName: event.target.value })} /></label>
              <label>{text.email}<input type="email" maxLength={255} autoComplete="email" disabled={!profile.extended} placeholder={profile.loginEmail} value={draft.contactEmail ?? ""} onChange={event => change({ contactEmail: event.target.value })} /><small>{text.emailHint}</small></label>
              <label>{text.birthDate}<input type="date" min="1900-01-01" max={todayInVietnam()} autoComplete="bday" disabled={!profile.extended} value={draft.birthDate ?? ""} onChange={event => change({ birthDate: event.target.value })} /></label>
              <label>{text.gender}<select autoComplete="sex" disabled={!profile.extended} value={draft.gender ?? ""} onChange={event => change({ gender: event.target.value })}><option value="">{text.select}</option>{genders.map(value => <option key={value} value={value}>{text[value]}</option>)}</select></label>
            </div>
            <dl className={styles.readOnly}>
              <div><dt>{text.loginEmail}</dt><dd>{profile.loginEmail}</dd></div>
              {role === "student" && profile.student_code && <div><dt>{text.studentCode}</dt><dd>{profile.student_code}</dd></div>}
              {role === "lecturer" && profile.lecturer_code && <div><dt>{text.lecturerCode}</dt><dd>{profile.lecturer_code}</dd></div>}
            </dl>
            {!profile.extended && <p className={styles.message}>{text.unavailable}</p>}
            <div className={styles.actions}>
              {message && <p className={styles.saveFeedback} role={message === "saved" ? "status" : "alert"}>
                {message === "saved" ? <CircleCheck size={18} aria-hidden="true" /> : <CircleAlert size={18} aria-hidden="true" />}
                <span>{text[message]}</span>
              </p>}
              <button type="submit">{saving ? text.saving : text.save}</button>
            </div>
          </fieldset>
        </form>
      )}
      </div>
    </section>
  );
}
