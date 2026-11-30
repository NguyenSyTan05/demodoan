"use client";

import { Upload, X } from "lucide-react";
import { useAppLanguage } from "@/lib/language";
import type { ClassSessionItem } from "./classTypes";
import styles from "./class.module.css";

const COPY = {
  vi: {
    title: "Lịch học & bài giảng",
    close: "Đóng",
    loading: "Đang tải buổi học...",
    empty: "Lớp này chưa có buổi học nào trong thời khoá biểu.",
    singleSchedule: "Lịch đơn",
    weekly: "Lặp hằng tuần",
    room: "Phòng",
    hasSlides: "Đã có bài giảng",
    upload: "Tải bài giảng lên cho buổi này",
    uploading: "Đang tải...",
    import: "Import bài giảng",
  },
  en: {
    title: "Schedule & lecture materials",
    close: "Close",
    loading: "Loading sessions...",
    empty: "This class has no scheduled sessions.",
    singleSchedule: "One-time schedule",
    weekly: "Repeats weekly",
    room: "Room",
    hasSlides: "Materials uploaded",
    upload: "Upload lecture materials for this session",
    uploading: "Uploading...",
    import: "Import materials",
  },
} as const;

type ClassSessionsModalProps = {
  className: string;
  sessions: ClassSessionItem[];
  loading: boolean;
  uploadingScheduleId: string | null;
  onClose: () => void;
  onUpload: (
    scheduleId: string,
    event: React.ChangeEvent<HTMLInputElement>,
  ) => void;
};

export default function ClassSessionsModal({
  className,
  sessions,
  loading,
  uploadingScheduleId,
  onClose,
  onUpload,
}: ClassSessionsModalProps) {
  const language = useAppLanguage();
  const t = COPY[language];
  return (
    <div className={styles.modalOverlay}>
      <div className={`${styles.modalContent} ${styles.sessionsModal}`}>
        <div className={styles.modalHeader}>
          <h2>{t.title} — {className}</h2>
          <button
            type="button"
            className={styles.closeModalBtn}
            onClick={onClose}
            aria-label={t.close}
          >
            <X size={18} />
          </button>
        </div>
        <div className={styles.sessionsBody}>
          {loading ? (
            <p className={styles.sessionsMessage}>{t.loading}</p>
          ) : sessions.length === 0 ? (
            <p className={styles.sessionsMessage}>
              {t.empty}
            </p>
          ) : (
            sessions.map((session) => (
              <div key={session.id} className={styles.sessionRow}>
                <div className={styles.sessionInfo}>
                  <strong>{session.title}</strong>
                  <span>
                    {session.weekday || t.singleSchedule}
                    {session.dateLabel ? `, ${session.dateLabel}` : ""} ·{" "}
                    {session.startTimeLabel} - {session.endTimeLabel}
                    {session.recurring ? ` · ${t.weekly}` : ""}
                  </span>
                  {session.room && <span>{t.room}: {session.room}</span>}
                </div>
                <div className={styles.sessionUpload}>
                  {session.hasSlides && (
                    <span className={styles.slidesBadge}>{t.hasSlides}</span>
                  )}
                  <label
                    className={styles.uploadLabel}
                    aria-label={t.upload}
                  >
                    <Upload size={14} />
                    {uploadingScheduleId === session.id
                      ? t.uploading
                      : t.import}
                    <input
                      type="file"
                      accept=".pdf,.ppt,.pptx,.doc,.docx,.odt,.odp"
                      disabled={uploadingScheduleId === session.id}
                      onChange={(event) => onUpload(session.id, event)}
                    />
                  </label>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
