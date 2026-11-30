"use client";

import axios from "axios";
import { useState } from "react";
import { useAppLanguage } from "@/lib/language";
import { fetchSessionSummaries, type LessonSummary } from "@/services/session-summary.service";
import styles from "./chitiet.module.css";

function hasContent(value: unknown): boolean {
  if (value == null) return false;
  if (typeof value === "string") return value.trim().length > 0;
  if (Array.isArray(value)) return value.some(hasContent);
  if (typeof value === "object") return Object.values(value).some(hasContent);
  return true;
}

function SummaryValue({ value }: { value: unknown }) {
  if (Array.isArray(value)) {
    return <ul>{value.map((item, index) => hasContent(item) && <li key={index}><SummaryValue value={item} /></li>)}</ul>;
  }
  if (value !== null && typeof value === "object") {
    return (
      <dl>
        {Object.entries(value).filter(([, item]) => hasContent(item)).map(([key, item]) => (
          <div key={key}><dt>{key}</dt><dd><SummaryValue value={item} /></dd></div>
        ))}
      </dl>
    );
  }
  return <span>{String(value)}</span>;
}

export default function SessionLessonSummaries({ sessionId }: { sessionId: string }) {
  const language = useAppLanguage();
  const copy = (vi: string, en: string) => language === "en" ? en : vi;
  const [summaries, setSummaries] = useState<LessonSummary[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);

  const load = async () => {
    setLoading(true);
    setErrorStatus(null);
    try {
      setSummaries(await fetchSessionSummaries(sessionId));
    } catch (error: unknown) {
      setSummaries(null);
      setErrorStatus(axios.isAxiosError(error) ? error.response?.status ?? 0 : 0);
    } finally {
      setLoading(false);
    }
  };

  const errorMessage = errorStatus === 400
    ? copy("Mã phiên học không hợp lệ.", "The session ID is invalid.")
    : errorStatus === 401
      ? copy("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "Your login has expired. Please sign in again.")
      : errorStatus === 403
        ? copy("Bạn không có quyền xem tóm tắt này.", "You do not have permission to view these summaries.")
        : errorStatus === 404
          ? copy("Không tìm thấy phiên học.", "Session not found.")
          : copy("Không thể tải tóm tắt bài giảng. Vui lòng thử lại.", "Could not load lesson summaries. Please try again.");

  return (
    <div className={styles.summaryCard}>
      <details onToggle={(event) => {
        if (event.currentTarget.open && !loading) void load();
      }}>
        <summary className={styles.materialDetailsSummary}>
          {copy("Xem tóm tắt bài giảng", "View lesson summaries")}
        </summary>
        {loading ? (
          <p className={styles.materialStatus} role="status">{copy("Đang tải tóm tắt...", "Loading summaries...")}</p>
        ) : errorStatus !== null ? (
          <>
            <p className={styles.materialError} role="alert">{errorMessage}</p>
            <button type="button" className={styles.btnSecondary} onClick={() => void load()}>{copy("Thử lại", "Try again")}</button>
          </>
        ) : summaries?.length === 0 ? (
          <>
            <p className={styles.materialStatus}>{copy("Chưa có tóm tắt bài giảng cho phiên này.", "There are no lesson summaries for this session yet.")}</p>
            <button type="button" className={styles.btnSecondary} onClick={() => void load()}>{copy("Tải lại", "Refresh")}</button>
          </>
        ) : summaries ? (
          <div className={styles.summaryList}>
            {summaries.map((item) => {
              const sections: [string, unknown][] = [
                [copy("Tổng quan", "Overview"), item.overview],
                [copy("Cấu trúc bài giảng", "Lecture structure"), item.lectureStructure],
                [copy("Khái niệm chính", "Key concepts"), item.keyConcepts],
                [copy("Từ vựng", "Vocabulary"), item.vocabulary],
                [copy("Ví dụ", "Examples"), item.examples],
                [copy("Điểm cần ghi nhớ", "Key takeaways"), item.keyTakeaways],
                [copy("Giải thích thêm", "Further clarification"), item.furtherClarification],
              ];
              const status = {
                PENDING: copy("Đang chờ xử lý", "Pending"),
                PROCESSING: copy("Đang xử lý", "Processing"),
                COMPLETED: copy("Hoàn thành", "Completed"),
                FAILED: copy("Tạo tóm tắt thất bại", "Summary generation failed"),
              }[item.generationStatus] ?? item.generationStatus;
              return (
                <article key={item.id} className={styles.summaryItem}>
                  <h3>{item.lessonTitle || copy("Tóm tắt bài giảng", "Lesson summary")}</h3>
                  {item.detectedSubject && <p><strong>{copy("Chủ đề", "Subject")}:</strong> {item.detectedSubject}</p>}
                  <p className={styles.materialStatus}>{copy("Trạng thái", "Status")}: {status}</p>
                  {sections.filter(([, value]) => hasContent(value)).map(([label, value]) => (
                    <section key={label}>
                      <h4>{label}</h4>
                      <SummaryValue value={value} />
                    </section>
                  ))}
                  {!sections.some(([, value]) => hasContent(value)) && (
                    <p className={styles.materialStatus}>{copy("Chưa có nội dung tóm tắt.", "No summary content is available yet.")}</p>
                  )}
                </article>
              );
            })}
            <button type="button" className={styles.btnSecondary} onClick={() => void load()}>{copy("Tải lại", "Refresh")}</button>
          </div>
        ) : null}
      </details>
    </div>
  );
}
