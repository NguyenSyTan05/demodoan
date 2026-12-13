"use client";

import { confirmDialog, notify } from "@/lib/notify";
import { useEffect, useState, type FormEvent } from "react";
import { isAxiosError } from "axios";
import { Plus, Trash2, X } from "lucide-react";
import { localizeMessage, useAppLanguage, type LocalizedMessage } from "@/lib/language";
import { localizedTimetableError } from "@/services/class-timetable.service";
import api from "../../../services/api";
import type { ClassItem } from "./classTypes";
import styles from "./edit-class-modal.module.css";

type ScheduleDraft = {
  id?: string;
  date: string;
  startTime: string;
  endTime: string;
  room: string;
  location: string;
  meetingUrl: string;
  mode: "OFFLINE" | "ONLINE";
  active: boolean;
  sessionStatus: string;
  status?: string;
};

type ClassDraft = {
  classCode: string;
  name: string;
  courseCode: string;
  courseName: string;
  description: string;
  courseType: string;
  customCourseType: string;
};

type EditDetailsResponse = {
  class: ClassDraft;
  schedules: Array<ScheduleDraft & { id: string; status: string }>;
};

type Props = {
  classItem: Pick<ClassItem, "id">;
  onClose: () => void;
  onSaved: () => void;
};

const COPY = {
  vi: {
    title: "Chỉnh sửa thông tin lớp",
    close: "Đóng",
    loading: "Đang tải thông tin lớp...",
    loadError: "Không thể tải thông tin lớp.",
    className: "Tên lớp",
    courseCode: "Tên lớp (mã lớp)",
    courseName: "Tên môn học",
    type: "Loại hình",
    other: "Khác",
    customType: "Mã loại hình",
    description: "Mô tả",
    schedules: "Lịch học",
    addSchedule: "Thêm buổi",
    date: "Ngày",
    start: "Bắt đầu",
    end: "Kết thúc",
    room: "Phòng",
    location: "Địa điểm",
    meetingUrl: "Đường dẫn",
    mode: "Hình thức",
    online: "Online",
    offline: "Offline",
    active: "Đang hoạt động",
    locked: "Buổi đã diễn ra/đang diễn ra: không thể đổi giờ hoặc hủy.",
    remove: "Xóa buổi học",
    confirmRemove: "Xóa buổi học này khi lưu thay đổi?",
    showCancelled: "Hiện buổi đã hủy",
    cancel: "Hủy",
    save: "Lưu thay đổi",
    saving: "Đang lưu...",
    required: "Vui lòng nhập đầy đủ mã lớp, mã môn, tên môn và tên lớp.",
    otherRequired: "Vui lòng nhập mã loại hình khác.",
    scheduleRequired: "Cần ít nhất một lịch học đang hoạt động.",
    invalidTime: "Giờ kết thúc phải sau giờ bắt đầu.",
    overlap: (other: string) => `Trùng với ${other}.`,
    saved: "Đã cập nhật lớp học.",
    saveError: "Không thể cập nhật lớp học.",
    types: ["Lý thuyết (LEC)", "Đồ án (PRJ)", "Thực hành (LAB)", "Hội thảo (SEM)", "Hướng dẫn (TUT)"],
  },
  en: {
    title: "Edit class information",
    close: "Close",
    loading: "Loading class information...",
    loadError: "Could not load class information.",
    className: "Class name",
    courseCode: "Class name (code)",
    courseName: "Course name",
    type: "Type",
    other: "Other",
    customType: "Type code",
    description: "Description",
    schedules: "Schedule",
    addSchedule: "Add session",
    date: "Date",
    start: "Start",
    end: "End",
    room: "Room",
    location: "Location",
    meetingUrl: "Meeting link",
    mode: "Mode",
    online: "Online",
    offline: "Offline",
    active: "Active",
    locked: "Past/live sessions cannot have their time changed or be cancelled.",
    remove: "Remove session",
    confirmRemove: "Remove this session when you save the changes?",
    showCancelled: "Show cancelled sessions",
    cancel: "Cancel",
    save: "Save changes",
    saving: "Saving...",
    required: "Enter the class code, course code, course name, and class name.",
    otherRequired: "Enter the other type code.",
    scheduleRequired: "At least one active session is required.",
    invalidTime: "The end time must be after the start time.",
    overlap: (other: string) => `Conflicts with ${other}.`,
    saved: "Class updated.",
    saveError: "Could not update the class.",
    types: ["Lecture (LEC)", "Project (PRJ)", "Lab (LAB)", "Seminar (SEM)", "Tutorial (TUT)"],
  },
} as const;

const TYPES = ["LEC", "PRJ", "LAB", "SEM", "TUT"];
const newSchedule = (): ScheduleDraft => ({
  date: "",
  startTime: "",
  endTime: "",
  room: "",
  location: "",
  meetingUrl: "",
  mode: "OFFLINE",
  active: true,
  sessionStatus: "",
});

export default function EditClassModal({ classItem, onClose, onSaved }: Props) {
  const language = useAppLanguage();
  const t = COPY[language];
  const [form, setForm] = useState<ClassDraft | null>(null);
  const [schedules, setSchedules] = useState<ScheduleDraft[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [showCancelled, setShowCancelled] = useState(false);
  const [error, setError] = useState<string | LocalizedMessage>("");

  useEffect(() => {
    let active = true;
    api
      .get<EditDetailsResponse>(`/auth/lecturer/classes/${classItem.id}/edit`)
      .then(({ data }) => {
        if (!active) return;
        setForm({
          ...data.class,
          description: data.class.description ?? "",
          courseType: data.class.courseType || "LEC",
          customCourseType: data.class.customCourseType ?? "",
        });
        setSchedules(
          data.schedules.map((schedule) => ({
            ...schedule,
            active:
              schedule.status !== "CANCELLED" &&
              schedule.sessionStatus !== "CANCELLED",
            mode: schedule.mode === "ONLINE" ? "ONLINE" : "OFFLINE",
          })),
        );
      })
      .catch(() => {
        if (active) setError(t.loadError);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [classItem.id, t.loadError]);

  const patchForm = (change: Partial<ClassDraft>) =>
    setForm((current) => (current ? { ...current, ...change } : current));
  const patchSchedule = (index: number, change: Partial<ScheduleDraft>) =>
    setSchedules((current) =>
      current.map((schedule, scheduleIndex) =>
        index === scheduleIndex ? { ...schedule, ...change } : schedule,
      ),
    );

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!form || saving) return;
    setError("");
    if (
      !form.name.trim() ||
      !form.courseCode.trim() ||
      !form.courseName.trim()
    ) {
      setError(t.required);
      return;
    }
    if (form.courseType === "OTHER" && !form.customCourseType.trim()) {
      setError(t.otherRequired);
      return;
    }
    if (!schedules.some((schedule) => schedule.active)) {
      setError(t.scheduleRequired);
      return;
    }
    const activeSchedules = schedules.filter((schedule) => schedule.active);
    for (const schedule of activeSchedules) {
      if (!schedule.date || !schedule.startTime || !schedule.endTime || schedule.endTime <= schedule.startTime) {
        setError(t.invalidTime);
        return;
      }
    }
    for (let index = 0; index < activeSchedules.length; index += 1) {
      const current = activeSchedules[index];
      const conflictingIndex = activeSchedules.findIndex(
        (other, otherIndex) =>
          otherIndex !== index &&
          current.date === other.date &&
          current.startTime < other.endTime &&
          other.startTime < current.endTime,
      );
      if (conflictingIndex >= 0) {
        const other = activeSchedules[conflictingIndex];
        setError(
          t.overlap(
            `Buổi ${conflictingIndex + 1} (${other.date} ${other.startTime}-${other.endTime})`,
          ),
        );
        return;
      }
    }

    setSaving(true);
    try {
      await api.put(`/auth/lecturer/classes/${classItem.id}`, {
        classCode: form.classCode.trim(),
        name: form.name.trim(),
        courseCode: form.courseCode.trim(),
        courseName: form.courseName.trim(),
        description: form.description,
        courseType: form.courseType,
        customCourseType: form.courseType === "OTHER" ? form.customCourseType.trim() : "",
        schedules: schedules.map((schedule) => ({
          id: schedule.id,
          date: schedule.date,
          startTime: schedule.startTime,
          endTime: schedule.endTime,
          room: schedule.room,
          location: schedule.location,
          meetingUrl: schedule.meetingUrl,
          mode: schedule.mode,
          active: schedule.active,
        })),
      });
      notify.success(t.saved);
      onSaved();
      onClose();
    } catch (saveError) {
      setError(localizedTimetableError(isAxiosError(saveError) ? saveError.response?.data : undefined,
        [COPY.vi.saveError, COPY.en.saveError]));
    } finally {
      setSaving(false);
    }
  };

  const locked = (schedule: ScheduleDraft) =>
    schedule.status === "COMPLETED" ||
    schedule.sessionStatus === "LIVE" ||
    schedule.sessionStatus === "ENDED";

  return (
    <div className={styles.overlay}>
      <section className={styles.modal} role="dialog" aria-modal="true" aria-labelledby="edit-class-title">
        <header className={styles.header}>
          <h2 id="edit-class-title">{t.title}</h2>
          <button type="button" className={styles.iconButton} onClick={onClose} aria-label={t.close}>
            <X size={18} />
          </button>
        </header>
        {loading ? (
          <p className={styles.message}>{t.loading}</p>
        ) : !form ? (
          <p className={styles.error} role="alert">{error || t.loadError}</p>
        ) : (
          <form className={styles.form} onSubmit={submit}>
            <div className={styles.classFields}>
              <label>{t.className}<input required maxLength={150} value={form.name} onChange={(event) => patchForm({ name: event.target.value })} /></label>
              <label>{t.courseCode}<input required maxLength={30} value={form.courseCode} onChange={(event) => patchForm({ courseCode: event.target.value })} /></label>
              <label>{t.courseName}<input required maxLength={200} value={form.courseName} onChange={(event) => patchForm({ courseName: event.target.value })} /></label>
              <label>{t.type}
                <select value={form.courseType} onChange={(event) => patchForm({ courseType: event.target.value })}>
                  {TYPES.map((type, index) => <option key={type} value={type}>{t.types[index]}</option>)}
                  <option value="OTHER">{t.other}</option>
                </select>
              </label>
              {form.courseType === "OTHER" && (
                <label>{t.customType}<input required maxLength={30} value={form.customCourseType} onChange={(event) => patchForm({ customCourseType: event.target.value })} /></label>
              )}
              <label className={styles.description}>{t.description}
                <textarea maxLength={2000} rows={3} value={form.description} onChange={(event) => patchForm({ description: event.target.value })} />
              </label>
            </div>

            <div className={styles.scheduleHeading}>
              <h3>{t.schedules}</h3>
              {schedules.some(schedule => !schedule.active) && (
                <label className={styles.active}><input type="checkbox" checked={showCancelled}
                  onChange={event => setShowCancelled(event.target.checked)} />{t.showCancelled}</label>
              )}
              <button type="button" className={styles.secondary} onClick={() => setSchedules((current) => [...current, newSchedule()])}>
                <Plus size={16} /> {t.addSchedule}
              </button>
            </div>
            <div className={styles.scheduleList}>
              {schedules.map((schedule, index) => (schedule.active || showCancelled) && (
                <fieldset className={styles.schedule} key={schedule.id ?? `new-${index}`}>
                  <legend>{index + 1}</legend>
                  <label>{t.date}<input type="date" required={schedule.active} disabled={!schedule.active || locked(schedule)} value={schedule.date} onChange={(event) => patchSchedule(index, { date: event.target.value })} /></label>
                  <label>{t.start}<input type="time" required={schedule.active} disabled={!schedule.active || locked(schedule)} value={schedule.startTime} onChange={(event) => patchSchedule(index, { startTime: event.target.value })} /></label>
                  <label>{t.end}<input type="time" min={schedule.startTime || undefined} required={schedule.active} disabled={!schedule.active || locked(schedule)} value={schedule.endTime} onChange={(event) => patchSchedule(index, { endTime: event.target.value })} /></label>
                  <label>{t.room}<input maxLength={100} value={schedule.room} onChange={(event) => patchSchedule(index, { room: event.target.value })} /></label>
                  <label>{t.location}<input maxLength={200} value={schedule.location} onChange={(event) => patchSchedule(index, { location: event.target.value })} /></label>
                  <label>{t.meetingUrl}<input type="url" maxLength={2000} value={schedule.meetingUrl} onChange={(event) => patchSchedule(index, { meetingUrl: event.target.value })} /></label>
                  <label>{t.mode}
                    <select value={schedule.mode} onChange={(event) => patchSchedule(index, { mode: event.target.value as ScheduleDraft["mode"] })}>
                      <option value="OFFLINE">{t.offline}</option>
                      <option value="ONLINE">{t.online}</option>
                    </select>
                  </label>
                  {schedule.id ? (
                    <label className={styles.active}>
                      <input type="checkbox" checked={schedule.active} disabled={locked(schedule)} onChange={(event) => patchSchedule(index, { active: event.target.checked })} />
                      {t.active}
                    </label>
                  ) : null}
                  {!locked(schedule) && (
                    <button type="button" className={styles.remove} disabled={saving}
                      aria-label={t.remove + " " + (index + 1)} title={t.remove}
                      onClick={() => {
                        if (schedule.id) {
                          void confirmDialog({ message: t.confirmRemove, danger: true }).then(accepted => { if (accepted) patchSchedule(index, { active: false }); });
                        } else {
                          setSchedules(current => current.filter((_, itemIndex) => itemIndex !== index));
                        }
                      }}>
                      <Trash2 size={16} aria-hidden="true" />
                    </button>
                  )}
                  {locked(schedule) && <small className={styles.locked}>{t.locked}</small>}
                </fieldset>
              ))}
            </div>
            {error && <p className={styles.error} role="alert">{typeof error === "string" ? error : localizeMessage(error, language)}</p>}
            <footer className={styles.actions}>
              <button type="button" className={styles.secondary} disabled={saving} onClick={onClose}>{t.cancel}</button>
              <button type="submit" className={styles.primary} disabled={saving}>{saving ? t.saving : t.save}</button>
            </footer>
          </form>
        )}
      </section>
    </div>
  );
}
