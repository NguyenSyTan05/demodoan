"use client";

import { useEffect, useRef, useState } from "react";
import { openDialog } from "@/lib/compat";
import { ArrowUpRight, Volume2, X } from "lucide-react";
import api from "@/services/api";
import styles from "./studentLearning.module.css";

type Text = (vi: string, en: string) => string;
type Keyword = {
  id: string; en: string; vi: string | null; definitionEn: string | null; definitionVi: string | null;
  example: string | null; source: string; classId: string; classCode: string; className: string;
  courseId: string | null; courseName: string | null; sessionId: string | null; sessionTitle: string | null;
};
type LessonOption = { id: string; title: string; classId: string; classCode: string; className: string; courseId: string | null; courseName?: string | null };
export default function StudentKeywords({ language }: { language: "vi" | "en" }) {
  const t: Text = (vi, en) => language === "vi" ? vi : en;
  const [items, setItems] = useState<Keyword[] | null>(null);
  const [lessons, setLessons] = useState<LessonOption[]>([]);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [course, setCourse] = useState("");
  const [session, setSession] = useState("");
  const [classId, setClassId] = useState("");
  const [term, setTerm] = useState<Keyword | null>(null);
  const [speechFailed, setSpeechFailed] = useState(false);
  const dialog = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    Promise.all([
      api.get<{ items: Keyword[] }>("/learning/keywords", { signal: ctrl.signal }),
      api.get<{ sessions: LessonOption[] }>("/learning/sessions", { signal: ctrl.signal }),
    ]).then(([words, schedule]) => {
      setItems(words.data.items); setLessons(schedule.data.sessions); setError(false);
    }).catch(() => { if (!ctrl.signal.aborted) setError(true); });
    return () => ctrl.abort();
  }, [retry]);

  useEffect(() => {
    if (term) openDialog(dialog.current);
  }, [term]);

  const courseKey = (item: { courseId: string | null; classId: string }) => item.courseId ?? item.classId;
  const courses = new Map([...lessons, ...(items ?? [])].map(item => [courseKey(item), item.courseName || item.className]));
  const matchedLessons = lessons.filter(item => !course || courseKey(item) === course);
  const classes = new Map(matchedLessons.map(item => [item.classId, item]));
  for (const item of items ?? []) {
    if ((!course || courseKey(item) === course) && !classes.has(item.classId)) {
      classes.set(item.classId, { id: "", title: "", classId: item.classId, className: item.className, classCode: item.classCode, courseId: item.courseId });
    }
  }
  const lessonOptions = matchedLessons.filter(item => !classId || item.classId === classId);
  const rows = (items ?? []).filter(item => (!course || courseKey(item) === course) && (!classId || item.classId === classId) && (!session || !item.sessionId || item.sessionId === session));
  function speak(word: string) {
    if (!("speechSynthesis" in window)) { setSpeechFailed(true); return; }
    const utterance = new SpeechSynthesisUtterance(word);
    utterance.lang = "en-US";
    utterance.onerror = event => { if (event.error !== "interrupted" && event.error !== "canceled") setSpeechFailed(true); };
    setSpeechFailed(false);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  }
  return <section className={styles.page}>
    <header><h1>{t("Bảng từ vựng chuyên ngành", "Specialized Keywords")}</h1>
      <p>{t("Tổng hợp từ khóa theo môn học và buổi học. Chọn một dòng để xem giải thích chi tiết.", "Review vocabulary by course and lesson. Open a row for details.")}</p></header>
    <div className={styles.keywordFilters}>
      <label>{t("Môn", "Course")}<select value={course} onChange={event => { setCourse(event.target.value); setClassId(""); setSession(""); }}>
        <option value="">{t("Tất cả môn học", "All courses")}</option>
        {Array.from(courses, ([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
      <label><span className={styles.srOnly}>{t("Buổi học", "Lesson")}</span><select value={session} onChange={event => setSession(event.target.value)}>
        <option value="">{t("Tất cả buổi học", "All lessons")}</option>
        {lessonOptions.map(item => <option key={item.id} value={item.id}>{item.classCode} · {item.title}</option>)}
      </select></label>
      <label><span className={styles.srOnly}>{t("Học phần", "Class")}</span><select value={classId} onChange={event => {
        setClassId(event.target.value);
        if (event.target.value && !matchedLessons.some(item => item.id === session && item.classId === event.target.value)) setSession("");
      }}>
        <option value="">{t("Tất cả học phần", "All classes")}</option>
        {Array.from(classes, ([id, item]) => <option value={id} key={id}>{item.classCode} · {item.className}</option>)}
      </select></label>
    </div>
      <section className={styles.panel}>
        <div className={styles.tableHeading}><h2>{t("Bảng từ vựng chuyên ngành", "Specialized vocabulary")} ({rows.length} {t("từ khóa", "terms")})</h2>
          <span className={styles.muted}>{t("Bấm vào dòng để xem giải thích sâu", "Select a row to learn more")}</span></div>
        {error ? <p role="alert">{t("Không tải được từ khóa.", "Could not load keywords.")} <button className={styles.control} onClick={() => setRetry(n => n + 1)}>{t("Thử lại", "Retry")}</button></p>
          : !items ? <p role="status">{t("Đang tải từ khóa…", "Loading keywords…")}</p>
          : !rows.length ? <p>{t("Chưa có từ khóa phù hợp.", "No keywords match the filters.")}</p> : <div className={styles.tableScroll}>
            <table className={styles.table}><thead><tr><th>{t("Thuật ngữ (EN)", "Term (EN)")}</th><th>{t("Nghĩa tiếng Việt", "Vietnamese meaning")}</th>
              <th>{t("Môn / Buổi học", "Course / Lesson")}</th><th>{t("Nguồn", "Source")}</th><th>{t("Thao tác", "Actions")}</th></tr></thead>
              <tbody>{rows.map(item => <tr key={item.id + item.classId} onClick={event => {
                if (!(event.target instanceof Element) || !event.target.closest("button")) setTerm(item);
              }}>
                <td><button className={styles.term} type="button" onClick={() => setTerm(item)}>{item.en}</button></td>
                <td>{item.vi || "—"}</td><td>{item.classCode}<small>{item.sessionTitle || item.courseName || item.className}</small></td>
                <td>{item.source === "LECTURER" ? t("Giảng viên", "Lecturer") : item.source === "IMPORTED" ? t("Tài liệu nhập", "Imported") : "AI"}</td>
                <td><div className={styles.actions}>
                  <button className={styles.iconButton} type="button" aria-label={t(`Phát âm ${item.en}`, `Pronounce ${item.en}`)} onClick={() => speak(item.en)}>
                    <Volume2 size={16} /></button>
                  <button className={styles.control} type="button" onClick={() => setTerm(item)}>{t("Giải thích sâu", "Explain")}<ArrowUpRight size={14} /></button>
                </div></td>
              </tr>)}</tbody></table>
          </div>}
        {speechFailed && <p role="alert">{t("Trình duyệt chưa phát âm được thuật ngữ này.", "The browser could not pronounce this term.")}</p>}
      </section>
    <dialog className={styles.termDialog} ref={dialog} aria-labelledby="student-term-title" onClose={() => setTerm(null)}>
      {term && <><div className={styles.tableHeading}><h2 id="student-term-title">{term.en}</h2>
        <button type="button" className={styles.iconButton} aria-label={t("Đóng", "Close")} onClick={() => dialog.current?.close()}><X size={20} /></button></div>
        <p className={styles.muted}>{term.classCode} · {term.sessionTitle || term.className}</p>
        {term.vi && <p><strong>{term.vi}</strong></p>}
        {term.definitionVi && <p>{term.definitionVi}</p>}
        {term.definitionEn && <p lang="en">{term.definitionEn}</p>}
        {term.example && <p>{t("Ví dụ", "Example")} · {term.example}</p>}
        {!term.definitionEn && !term.definitionVi && <p>{t("Chưa có giải thích chi tiết cho từ khóa này.", "No detailed definition is available for this term.")}</p>}
        <button type="button" className={styles.control} onClick={() => speak(term.en)}><Volume2 size={16} />{t("Phát âm", "Pronounce")}</button>
        {speechFailed && <p role="alert">{t("Trình duyệt chưa phát âm được thuật ngữ này.", "The browser could not pronounce this term.")}</p>}
      </>}
    </dialog>
  </section>;
}
