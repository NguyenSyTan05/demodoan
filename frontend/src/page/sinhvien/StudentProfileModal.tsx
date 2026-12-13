"use client";

import { notify } from "@/lib/notify";
import { useEffect, useRef, useState } from "react";
import { Camera, X } from "lucide-react";
import authService from "../../services/auth.service";
import api from "../../services/api";
import styles from "../giangvien/LecturerProfileModal.module.css";

type StudentUser = {
  full_name?: string;
  name?: string;
  email?: string;
  student_code?: string;
  studentCode?: string;
  avatar_url?: string;
  avatarUrl?: string;
  avatar?: string;
};
type Details = { gender: string; birthday: string; idNumber: string; address: string; avatar: string };
const EMPTY: Details = { gender: "", birthday: "", idNumber: "", address: "", avatar: "" };

export default function StudentProfileModal({ isEnglish, onClose }: { isEnglish: boolean; onClose: () => void }) {
  const [user, setUser] = useState<StudentUser | null>(() => authService.getCurrentUser() as StudentUser | null);
  const [details, setDetails] = useState<Details>(EMPTY);
  const [previewOpen, setPreviewOpen] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const name = user?.full_name || user?.name || (isEnglish ? "Student" : "Sinh viên");
  const existingAvatar = user?.avatar_url || user?.avatarUrl || user?.avatar || "";
  const today = new Date();
  const maxBirthday = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;

  useEffect(() => {
    const stored = authService.getProfileDetails(user) as Partial<Details>;
    setDetails({ ...EMPTY, ...stored, avatar: stored.avatar || existingAvatar });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [existingAvatar]);

  useEffect(() => {
    let active = true;
    api.get<{ student_code?: string }>("/auth/student/profile").then(({ data }) => {
      if (!active || !data.student_code) return;
      setUser((current) => ({ ...current, student_code: data.student_code }));
      try {
        const raw = JSON.parse(localStorage.getItem("user") || "null");
        if (raw) localStorage.setItem("user", JSON.stringify({ ...raw, student_code: data.student_code }));
      } catch { /* bỏ qua */ }
    }).catch(() => {});
    return () => { active = false; };
  }, []);

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  const update = (key: keyof Details, value: string) => setDetails((current) => ({ ...current, [key]: value }));
  const onAvatar = (file?: File) => {
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      notify.error(isEnglish ? "Image must be 2 MB or smaller." : "Ảnh tối đa 2 MB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => update("avatar", String(reader.result || ""));
    reader.readAsDataURL(file);
  };
  const save = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (details.birthday) {
      const birthday = new Date(`${details.birthday}T00:00:00`);
      const earliest = new Date("1900-01-01T00:00:00");
      const latest = new Date(`${maxBirthday}T00:00:00`);
      if (Number.isNaN(birthday.getTime()) || birthday < earliest || birthday > latest) {
        notify.error(isEnglish ? "Date of birth must be between 01/01/1900 and today." : "Ngày sinh phải từ 01/01/1900 đến hôm nay.");
        return;
      }
    }
    if (!authService.saveProfileDetails(user, details)) {
      notify.error(isEnglish ? "Could not save: browser storage is full or blocked. Try a smaller image." : "Không lưu được: bộ nhớ trình duyệt đầy hoặc bị chặn. Hãy thử ảnh nhỏ hơn.");
      return;
    }
    const updated = { ...user, avatar_url: details.avatar };
    setUser(updated);
    window.dispatchEvent(new CustomEvent("classbridge:user-updated", { detail: updated }));
    onClose();
  };

  const labels = isEnglish
    ? { title: "Personal profile", username: "Username", code: "Student ID", gender: "Gender", birthday: "Date of birth", id: "ID number", address: "Current address", change: "Change avatar", image: "Image up to 2 MB", close: "Close", save: "Save changes", choose: "Select" }
    : { title: "Hồ sơ cá nhân", username: "Tên người dùng", code: "Mã số sinh viên", gender: "Giới tính", birthday: "Ngày sinh", id: "CCCD", address: "Địa chỉ hiện tại", change: "Thay đổi ảnh đại diện", image: "Ảnh tối đa 2 MB", close: "Đóng", save: "Lưu thay đổi", choose: "Chọn giới tính" };

  return (
    <div className={styles.backdrop} onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className={styles.dialog} role="dialog" aria-modal="true" aria-labelledby="student-profile-title">
        <header className={styles.header}><h2 id="student-profile-title">{labels.title}</h2><button type="button" onClick={onClose} aria-label={labels.close}><X size={22} /></button></header>
        <form onSubmit={save}>
          <div className={styles.body}>
            <div className={styles.fields}>
              <label>{labels.username}<input value={name} readOnly /></label>
              <label>{labels.code}<input value={user?.student_code || user?.studentCode || ""} placeholder="—" readOnly /></label>
              <label>{labels.gender}<select value={details.gender} onChange={(event) => update("gender", event.target.value)}><option value="">{labels.choose}</option><option value="male">{isEnglish ? "Male" : "Nam"}</option><option value="female">{isEnglish ? "Female" : "Nữ"}</option><option value="other">{isEnglish ? "Other" : "Khác"}</option></select></label>
              <label>{labels.birthday}<input type="date" min="1900-01-01" max={maxBirthday} value={details.birthday} onChange={(event) => update("birthday", event.target.value)} /></label>
              <label>{labels.id}<input value={details.idNumber} onChange={(event) => update("idNumber", event.target.value)} placeholder={isEnglish ? "Enter ID number" : "Nhập số CCCD"} /></label>
              <label>Email<input value={user?.email || ""} readOnly /></label>
              <label>{labels.address}<textarea rows={3} value={details.address} onChange={(event) => update("address", event.target.value)} /></label>
            </div>
            <div className={styles.avatarColumn}>
              <div className={`${styles.avatar} ${styles.studentAvatar}`}>
                {details.avatar ? <button type="button" className={styles.avatarPreviewButton} onClick={() => setPreviewOpen(true)} aria-label={isEnglish ? "Preview avatar" : "Xem ảnh đại diện"}><img src={details.avatar} alt={isEnglish ? "Avatar preview" : "Ảnh đại diện"} /></button> : <span>{name.trim().charAt(0).toLocaleUpperCase()}</span>}
                <button type="button" className={styles.changeAvatar} onClick={() => fileRef.current?.click()}><Camera size={15} />{labels.change}</button>
              </div>
              <small>{labels.image}</small>
              <input ref={fileRef} hidden type="file" accept="image/*" onChange={(event) => onAvatar(event.target.files?.[0])} />
            </div>
          </div>
          <footer className={styles.footer}><button type="button" onClick={onClose}>{labels.close}</button><button type="submit">{labels.save}</button></footer>
        </form>
      </section>
      {previewOpen && details.avatar && <div className={styles.previewBackdrop} onMouseDown={(event) => event.target === event.currentTarget && setPreviewOpen(false)}><button type="button" className={styles.previewClose} onClick={() => setPreviewOpen(false)} aria-label={isEnglish ? "Close preview" : "Đóng xem ảnh"}><X size={24} /></button><img src={details.avatar} alt={isEnglish ? "Avatar preview" : "Ảnh đại diện"} /></div>}
    </div>
  );
}
