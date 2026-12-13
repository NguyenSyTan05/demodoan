"use client";

import { useEffect, useRef, useState, type ChangeEvent } from "react";
import Link from "next/link";
import { CheckCircle2, FileText, Sparkles, Upload } from "lucide-react";
import api from "@/services/api";
import { useAppLanguage } from "@/lib/language";
import { apiErrorMessage, notify } from "@/lib/notify";
import styles from "./lecturerMaterials.module.css";

type Tab = "slides" | "summary" | "scription";
type Session = {
  id: string;
  title: string;
  classId: string;
  className: string;
  classCode: string;
  courseName: string;
  status: "upcoming" | "live" | "ended";
};
type Lesson = {
  lessonTitle: string;
  overview: string;
  focus: string[];
  notes: { title: string; points: string[] }[];
  files: { id: string; name: string; category: string }[];
  slides: { number: number; title: string | null; content: string | null }[];
  sources?: { transcriptCount: number; slideCount: number; lecturerReviewed: boolean };
};

const acceptedExtensions = ["pdf", "ppt", "pptx", "doc", "docx", "odt", "odp"];

function isLectureFile(file: Lesson["files"][number]) {
  return file.category === "SLIDE" || file.category === "LECTURE";
}

export default function LecturerMaterialsWorkspace() {
  const vi = useAppLanguage() === "vi";
  const t = (vietnamese: string, english: string) => vi ? vietnamese : english;
  const [sessions, setSessions] = useState<Session[] | null>(null);
  const [selectedClass, setSelectedClass] = useState("");
  const [selectedSession, setSelectedSession] = useState("");
  const [tab, setTab] = useState<Tab>("slides");
  const [lessonState, setLessonState] = useState<{ sessionId: string; lesson: Lesson } | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const request = new AbortController();
    api.get<{ sessions: Session[] }>("/learning/sessions", { signal: request.signal })
      .then(({ data }) => setSessions(data.sessions))
      .catch(() => { if (!request.signal.aborted) setError(t("Không thể tải danh sách buổi học.", "Could not load lessons.")); });
    return () => request.abort();
  // The language only affects the visible error text, not the request.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fallbackSession = sessions?.find(item => item.id === selectedSession)
    ?? sessions?.find(item => item.status === "live")
    ?? sessions?.find(item => item.status === "upcoming")
    ?? sessions?.at(0);
  const classId = sessions?.some(item => item.classId === selectedClass) ? selectedClass : fallbackSession?.classId || "";
  const classSessions = sessions?.filter(item => item.classId === classId) || [];
  const session = classSessions.find(item => item.id === selectedSession)
    ?? classSessions.find(item => item.status === "live")
    ?? classSessions.find(item => item.status === "upcoming")
    ?? classSessions.at(0);
  const lesson = lessonState && lessonState.sessionId === session?.id ? lessonState.lesson : null;
  const loadingLesson = !!session && !lesson;

  useEffect(() => {
    const sessionId = session?.id;
    if (!sessionId) return;
    const requestedSessionId: string = sessionId;
    const request = new AbortController();
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const { data } = await api.get<Lesson>(`/learning/sessions/${encodeURIComponent(requestedSessionId)}`, { signal: request.signal });
        if (!request.signal.aborted) {
          setLessonState({ sessionId: requestedSessionId, lesson: data });
          setError("");
        }
      } catch (failure) {
        if (!request.signal.aborted) setError(apiErrorMessage(failure, t("Không thể tải học liệu của buổi học.", "Could not load the lesson materials.")));
      } finally {
        loading = false;
      }
    }
    void load();
    const timer = window.setInterval(load, 30_000);
    return () => { request.abort(); window.clearInterval(timer); };
  // Session id is the only data dependency for the request.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session?.id]);

  async function importMaterial(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !session || uploading) return;
    const extension = file.name.split(".").at(-1)?.toLowerCase();
    if (!extension || !acceptedExtensions.includes(extension) || file.size > 20 * 1024 * 1024) {
      notify.error(t("Chỉ import PDF, PowerPoint, Word, ODT hoặc ODP tối đa 20 MB.", "Import a PDF, PowerPoint, Word, ODT, or ODP file up to 20 MB."));
      return;
    }
    setUploading(true);
    setError("");
    setNotice("");
    try {
      const form = new FormData();
      form.append("file", file);
      await api.post(`/auth/lecturer/sessions/${encodeURIComponent(session.id)}/materials`, form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      // Tệp đã lưu xong; nếu chỉ làm mới danh sách bị lỗi thì không báo "import thất bại".
      try {
        const { data } = await api.get<Lesson>(`/learning/sessions/${encodeURIComponent(session.id)}`);
        setLessonState({ sessionId: session.id, lesson: data });
      } catch { /* vòng tự làm mới 30 giây sẽ tải lại */ }
      notify.success(t("Đã import bài giảng. Sinh viên sẽ nhận học liệu mới khi trang của họ tự làm mới.", "Lecture material imported. Students receive it when their page refreshes."));
    } catch (failure) {
      notify.error(apiErrorMessage(failure, t("Không thể import bài giảng. Vui lòng thử lại.", "Could not import the lecture material. Please try again.")));
    } finally {
      setUploading(false);
    }
  }

  const files = lesson?.files.filter(isLectureFile) || [];
  const tabs: { id: Tab; label: string }[] = [
    { id: "slides", label: t("Slide bài giảng", "Lecture slides") },
    { id: "summary", label: t("Tóm tắt AI (STT & Slide)", "AI summary (STT & Slides)") },
    { id: "scription", label: t("AI Scription (Ghi chú tự động)", "AI Scription (Automatic notes)") },
  ];

  return <main className={styles.page}>
    <header className={styles.heading}>
      <h1>{t("Tài liệu & Tóm tắt AI", "Materials & AI summaries")}</h1>
      <p>{t("Import slide bài giảng và theo dõi tóm tắt đã được lưu từ transcript với AI Scription.", "Import lecture slides and review saved notes from transcripts with AI Scription.")}</p>
    </header>

    <div className={styles.tabs} role="tablist" aria-label={t("Nội dung học liệu", "Materials view")}>
      {tabs.map(item => <button key={item.id} type="button" role="tab" aria-selected={tab === item.id} onClick={() => setTab(item.id)}>{item.label}</button>)}
    </div>

    {error && <p className={styles.message} role="alert">{error}</p>}
    {notice && <p className={styles.notice} role="status"><CheckCircle2 size={16} />{notice}</p>}
    {sessions === null ? <p className={styles.status}>{t("Đang tải buổi học…", "Loading lessons…")}</p>
      : !session ? <p className={styles.status}>{t("Chưa có buổi học nào trong lớp của bạn.", "There are no lessons in your classes yet.")}</p>
        : <div className={styles.columns}>
          <section className={styles.panel}>
            <div className={styles.panelHeader}>
              <h2>{tabs.find(item => item.id === tab)?.label}</h2>
              {tab === "slides" && <label className={styles.importButton}>
                <Upload size={16} />{uploading ? t("Đang import…", "Importing…") : t("Import bài giảng", "Import lecture")}
                <input ref={input} type="file" accept=".pdf,.ppt,.pptx,.doc,.docx,.odt,.odp" disabled={uploading} onChange={event => void importMaterial(event)} />
              </label>}
            </div>
            <div className={styles.selects}>
              <label>{t("Môn học / Lớp", "Course / Class")}
                <select value={classId} onChange={event => { setSelectedClass(event.target.value); setSelectedSession(""); }}>
                  {Array.from(new Map(sessions.map(item => [item.classId, item])).values()).map(item => <option key={item.classId} value={item.classId}>{item.classCode} · {item.courseName || item.className}</option>)}
                </select>
              </label>
              <label>{t("Buổi học", "Lesson")}
                <select value={session.id} onChange={event => setSelectedSession(event.target.value)}>
                  {classSessions.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
                </select>
              </label>
            </div>

            {loadingLesson && !lesson ? <p className={styles.status}>{t("Đang tải học liệu…", "Loading materials…")}</p> : tab === "slides" ? <>
              <p className={styles.hint}>{t("Slide của giảng viên được import trực tiếp vào buổi học, không tải xuống từ trang này.", "Lecture slides are imported directly into this lesson; they are not downloaded from this page.")}</p>
              {files.length ? <div className={styles.fileList}>{files.map(file => <article key={file.id} className={styles.fileRow}>
                <FileText size={18} /><span>{file.name}</span><b>{t("Đã import", "Imported")}</b>
              </article>)}</div> : <p className={styles.empty}>{t("Chưa có slide. Chọn “Import bài giảng” để thêm tài liệu cho buổi học.", "No slides yet. Select “Import lecture” to add material to this lesson.")}</p>}
              {lesson?.slides.map(slide => <details className={styles.slide} key={slide.number}>
                <summary>{t("Slide", "Slide")} {slide.number}{slide.title ? ` · ${slide.title}` : ""}</summary><p>{slide.content || t("Chưa có nội dung trích xuất.", "No extracted content yet.")}</p>
              </details>)}
            </> : tab === "summary" ? <div className={styles.summary}>
              <h3>{lesson?.lessonTitle || session.title}</h3>
              <p>{lesson?.overview || t("Tóm tắt AI sẽ xuất hiện sau khi dữ liệu transcript hoặc slide được lưu.", "The AI summary appears after transcript or slide data has been saved.")}</p>
              {!!lesson?.focus.length && <><h4>{t("Nội dung trọng tâm", "Key takeaways")}</h4><ol>{lesson.focus.map((point, index) => <li key={`${point}-${index}`}>{point}</li>)}</ol></>}
            </div> : <div className={styles.summary}>
              <h3>{t("AI Scription — Ghi chú tự động", "AI Scription — Automatic notes")}</h3>
              {lesson?.notes.length ? <ol>{lesson.notes.map((note, index) => <li key={`${note.title}-${index}`}><strong>{note.title}</strong><ul>{note.points.map((point, pointIndex) => <li key={`${point}-${pointIndex}`}>{point}</li>)}</ul></li>)}</ol>
                : <p>{t("Ghi chú sẽ hiển thị sau khi transcript hoặc slide được xử lý và lưu vào cơ sở dữ liệu.", "Notes appear after transcripts or slides have been processed and stored in the database.")}</p>}
            </div>}
          </section>

          <aside className={styles.side}>
            <section className={styles.panel}>
              <h3><FileText size={17} />{t("Slide bài giảng", "Lecture slides")}</h3>
              {files.length ? files.map(file => <div className={styles.sideFile} key={file.id}><FileText size={15} /><span>{file.name}</span><CheckCircle2 size={15} /></div>)
                : <p className={styles.empty}>{t("Chưa có slide được import.", "No imported slides yet.")}</p>}
            </section>
            <section className={styles.panel}>
              <h3><Sparkles size={17} />{t("Tóm tắt bài học", "Lesson summary")}</h3>
              <p className={styles.muted}>{lesson?.overview ? t("Đã lưu tóm tắt trong cơ sở dữ liệu.", "Summary saved in the database.") : t("Chưa có tóm tắt được lưu.", "No saved summary yet.")}</p>
            </section>
            <Link className={styles.qaButton} href={`/giangvien/qna?session=${encodeURIComponent(session.id)}`}>{t("Mở Q&A của buổi học", "Open lesson Q&A")}</Link>
          </aside>
        </div>}
  </main>;
}
