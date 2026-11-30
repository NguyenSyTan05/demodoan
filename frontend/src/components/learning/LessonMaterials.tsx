"use client";

import { useEffect, useState } from "react";
import {
  BookOpenText, CheckCircle2, Download, FileText, Languages, Lightbulb,
  ListTree, Mic, PencilLine, Presentation, RefreshCw, Save, Sparkles,
} from "lucide-react";
import api from "@/services/api";
import { useAppLanguage } from "@/lib/language";
import styles from "./learning.module.css";

type Lesson = {
  overview: string;
  focus: string[];
  notes: { title: string; points: string[] }[];
  vocabulary: { term: string; meaning: string }[];
  files: { id: string; name: string; category: string }[];
  slides: { number: number; title: string | null; content: string | null }[];
  sources?: { transcriptCount: number; slideCount: number; lecturerReviewed: boolean };
};
type StudentTab = "slides" | "summary" | "notes";

function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

function categoryName(category: string, vi: boolean) {
  const names: Record<string, [string, string]> = {
    SLIDE: ["Slide bài giảng", "Lecture slides"],
    LECTURE: ["Tài liệu bài giảng", "Lecture document"],
    SUMMARY_EXPORT: ["Bản tóm tắt", "Summary export"],
  };
  return (names[category] || ["Tài liệu", "Document"])[vi ? 0 : 1];
}

export default function LessonMaterials({ sessionId, title, teacher = false }: { sessionId: string; title?: string; teacher?: boolean }) {
  const vi = useAppLanguage() === "vi";
  const path = `/learning/sessions/${encodeURIComponent(sessionId)}`;
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [draft, setDraft] = useState("");
  const [tab, setTab] = useState<StudentTab>("summary");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [lastSynced, setLastSynced] = useState<Date | null>(null);

  useEffect(() => {
    let active = true;
    let loading = false;
    const load = async () => {
      if (loading) return;
      loading = true;
      try {
        const { data } = await api.get<Lesson>(path);
        if (active) {
          setLesson(data);
          if (teacher) setDraft(data.focus.join("\n"));
          setLastSynced(new Date());
          setError(false);
        }
      } catch {
        if (active) setError(true);
      } finally {
        loading = false;
      }
    };
    void load();
    const timer = teacher ? undefined : window.setInterval(load, 12_000);
    return () => {
      active = false;
      if (timer) window.clearInterval(timer);
    };
  }, [path, retry, teacher]);

  const empty = vi ? "Chưa có dữ liệu cho buổi học này." : "No data is available for this session yet.";
  const failure = vi ? "Không thể tải hoặc lưu tài liệu. Vui lòng thử lại." : "Could not load or save the lesson materials. Please try again.";

  async function saveFocus() {
    const focus = draft.split("\n").map((line) => line.trim()).filter(Boolean);
    setBusy(true);
    setSaved(false);
    setError(false);
    try {
      await api.patch(`${path}/focus`, { focus });
      setLesson((current) => current ? { ...current, focus } : current);
      setSaved(true);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  async function download(file: Lesson["files"][number]) {
    try {
      const response = await api.get<Blob>(`${path}/files/${file.id}`, { responseType: "blob" });
      if (response.data.type.startsWith("application/json")) {
        const data = JSON.parse(await response.data.text()) as { url?: string };
        if (data.url && /^https?:\/\//i.test(data.url)) window.location.assign(data.url);
        else setError(true);
      } else {
        saveBlob(response.data, file.name);
      }
    } catch {
      setError(true);
    }
  }

  function exportNotes(data: Lesson) {
    const output = [
      title || (vi ? "Ghi chép bài giảng" : "Lecture notes"), "",
      vi ? "TÓM TẮT BÀI GIẢNG" : "LECTURE SUMMARY", data.overview, "",
      vi ? "NỘI DUNG TRỌNG TÂM" : "KEY TAKEAWAYS", ...data.focus.map((point) => `• ${point}`), "",
      vi ? "GHI CHÉP THEO Ý" : "LECTURE OUTLINE",
      ...data.notes.flatMap((note) => [note.title, ...note.points.map((point) => `  • ${point}`), ""]),
      vi ? "TỪ VỰNG" : "GLOSSARY", ...data.vocabulary.map((item) => `${item.term} — ${item.meaning}`),
    ];
    saveBlob(new Blob(["\uFEFF", output.join("\n")], { type: "text/plain;charset=utf-8" }), `${title || "ghi-chep-bai-giang"}.txt`);
  }

  if (!lesson) return <section className={styles.lesson} aria-live="polite">
    {error ? <p className={styles.error}>{failure} <button type="button" onClick={() => setRetry((value) => value + 1)}>{vi ? "Thử lại" : "Retry"}</button></p> : <p className={styles.loading}><RefreshCw size={16} /> {vi ? "Đang tải học liệu…" : "Loading lesson materials…"}</p>}
  </section>;

  if (teacher) {
    const pointCount = draft.split("\n").filter((line) => line.trim()).length;
    return <section className={`${styles.lesson} ${styles.teacherCard}`}>
      <div className={styles.teacherHeading}>
        <span className={styles.iconBadge}><PencilLine size={18} /></span>
        <div><p className={styles.eyebrow}>{vi ? "NỘI DUNG HIỂN THỊ CHO SINH VIÊN" : "STUDENT-VISIBLE CONTENT"}</p><h2>{vi ? "Trọng tâm bài giảng" : "Lesson highlights"}</h2><p>{vi ? "Chỉ chỉnh sửa các ý cốt lõi mà sinh viên cần ghi nhớ." : "Edit only the core points students should remember."}</p></div>
      </div>
      <label className={styles.editorLabel} htmlFor={`focus-${sessionId}`}>{vi ? "Mỗi dòng là một ý trọng tâm" : "One key point per line"}</label>
      <textarea id={`focus-${sessionId}`} rows={8} disabled={busy} value={draft} onChange={(event) => { setDraft(event.target.value); setSaved(false); }} placeholder={vi ? "Ví dụ: Phân biệt tín hiệu số và tín hiệu tương tự." : "Example: Distinguish digital and analog signals."} />
      <div className={styles.teacherActions}><span>{vi ? `${pointCount} ý trọng tâm` : `${pointCount} highlights`}</span><button type="button" className={styles.primaryButton} disabled={busy} onClick={saveFocus}><Save size={16} /> {busy ? (vi ? "Đang lưu…" : "Saving…") : (vi ? "Lưu và cập nhật cho sinh viên" : "Save and update students")}</button></div>
      {saved && <p className={styles.success} role="status"><CheckCircle2 size={16} /> {vi ? "Đã cập nhật. Sinh viên sẽ nhận nội dung mới khi trang tài liệu tự đồng bộ (tối đa khoảng 15 giây)." : "Updated. Students receive the new content on the next automatic refresh (within about 15 seconds)."}</p>}
      {error && <p className={styles.error} role="alert">{failure}</p>}
    </section>;
  }

  const tabs = [
    { id: "slides" as const, label: vi ? "Slide bài giảng" : "Slides", Icon: Presentation },
    { id: "summary" as const, label: vi ? "Tóm tắt AI (STT & Slide)" : "AI summary (STT & slides)", Icon: Sparkles },
    { id: "notes" as const, label: vi ? "AI Scription (Ghi chú tự động)" : "AI Scription (notes)", Icon: ListTree },
  ];
  const transcriptCount = lesson.sources?.transcriptCount ?? 0;
  const slideCount = lesson.sources?.slideCount ?? lesson.slides.length;

  return <section className={`${styles.lesson} ${styles.studentLesson}`}>
    <div className={styles.lessonHeader}><div><p className={styles.eyebrow}>{vi ? "HỌC LIỆU BUỔI HỌC" : "SESSION MATERIALS"}</p><h2>{title || (vi ? "Tài liệu & Tóm tắt AI" : "Materials & AI summary")}</h2></div><button type="button" className={styles.downloadNotes} onClick={() => exportNotes(lesson)}><Download size={16} /> {vi ? "Tải ghi chép" : "Download notes"}</button></div>
    <div className={styles.sourceBar}><span><Mic size={15} /> {vi ? `${transcriptCount} đoạn transcript` : `${transcriptCount} transcript segments`}</span><span><Presentation size={15} /> {vi ? `${slideCount} slide` : `${slideCount} slides`}</span>{lesson.sources?.lecturerReviewed && <span className={styles.reviewed}><CheckCircle2 size={15} /> {vi ? "Đã được giảng viên hiệu chỉnh" : "Lecturer-reviewed"}</span>}</div>
    <div className={styles.tabs} role="tablist" aria-label={vi ? "Loại học liệu" : "Learning material categories"}>{tabs.map(({ id, label, Icon }) => <button key={id} type="button" role="tab" aria-selected={tab === id} className={tab === id ? styles.activeTab : ""} onClick={() => setTab(id)}><Icon size={16} /> {label}</button>)}</div>

    {tab === "slides" && <div className={styles.tabPanel} role="tabpanel">
      <PanelTitle icon={<Presentation size={20} />} title={vi ? "Slide và tài liệu bài giảng" : "Slides and lecture documents"} subtitle={vi ? "Xem nội dung từng slide hoặc tải tệp gốc về máy." : "Review slides or download the original files."} />
      {lesson.files.length > 0 && <div className={styles.fileGrid}>{lesson.files.map((file) => <article className={styles.fileCard} key={file.id}><FileText size={20} /><div><strong>{file.name}</strong><span>{categoryName(file.category, vi)}</span></div><button type="button" aria-label={`${vi ? "Tải" : "Download"} ${file.name}`} onClick={() => void download(file)}><Download size={17} /></button></article>)}</div>}
      {lesson.slides.length ? <div className={styles.slideList}>{lesson.slides.map((slide) => <details key={slide.number} className={styles.slideItem}><summary><span>Slide {slide.number}</span><strong>{slide.title || (vi ? "Chưa có tiêu đề" : "Untitled")}</strong></summary><p>{slide.content || empty}</p></details>)}</div> : !lesson.files.length && <p className={styles.empty}>{empty}</p>}
    </div>}

    {tab === "summary" && <div className={styles.tabPanel} role="tabpanel">
      <PanelTitle icon={<Sparkles size={20} />} title={vi ? "Bài giảng tóm tắt AI" : "AI lecture summary"} subtitle={vi ? "Tổng hợp từ lời giảng đã ghi âm (STT) và học liệu slide." : "Combined from recorded speech-to-text and lecture slides."} />
      <article className={styles.overviewCard}><BookOpenText size={22} /><div><h4>{vi ? "Tóm tắt bài giảng" : "Lesson summary"}</h4><p>{lesson.overview || empty}</p></div></article>
      <article className={styles.focusCard}><div className={styles.focusTitle}><Lightbulb size={20} /><h4>{vi ? "Nội dung trọng tâm" : "Key takeaways"}</h4>{lesson.sources?.lecturerReviewed && <span>{vi ? "Giảng viên đã chỉnh sửa" : "Lecturer updated"}</span>}</div>{lesson.focus.length ? <ol>{lesson.focus.map((point, index) => <li key={`${point}-${index}`}>{point}</li>)}</ol> : <p>{empty}</p>}</article>
    </div>}

    {tab === "notes" && <div className={styles.tabPanel} role="tabpanel">
      <PanelTitle icon={<ListTree size={20} />} title={vi ? "Ghi chép theo ý" : "Lecture outline"} subtitle={vi ? "Dàn ý lớn–nhỏ được tự động cấu trúc từ nội dung bài giảng." : "Major and minor notes automatically structured from the lesson."} />
      {lesson.notes.length ? <ol className={styles.notesList}>{lesson.notes.map((note, index) => <li key={`${note.title}-${index}`}><strong>{note.title}</strong>{note.points.length > 0 && <ul>{note.points.map((point, pointIndex) => <li key={`${point}-${pointIndex}`}>{point}</li>)}</ul>}</li>)}</ol> : <p className={styles.empty}>{empty}</p>}
      <div className={styles.glossaryHeader}><Languages size={20} /><div><h3>{vi ? "Keywords — Bảng từ vựng" : "Keywords — Glossary"}</h3><p>{vi ? "Thuật ngữ được rút ra từ slide và lời giảng." : "Terms extracted from slides and lecture speech."}</p></div></div>
      {lesson.vocabulary.length ? <div className={styles.tableWrap}><table><thead><tr><th>{vi ? "Từ khóa" : "Term"}</th><th>{vi ? "Nghĩa / Giải thích" : "Meaning / Explanation"}</th></tr></thead><tbody>{lesson.vocabulary.map((item, index) => <tr key={`${item.term}-${index}`}><td>{item.term}</td><td>{item.meaning}</td></tr>)}</tbody></table></div> : <p className={styles.empty}>{empty}</p>}
    </div>}
    <div className={styles.syncHint}><RefreshCw size={14} /> {vi ? `Tự động đồng bộ nội dung mới${lastSynced ? ` · vừa kiểm tra lúc ${lastSynced.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })}` : ""}` : `New content is synced automatically${lastSynced ? ` · checked ${lastSynced.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })}` : ""}`}</div>
    {error && <p className={styles.error} role="alert">{failure}</p>}
  </section>;
}

function PanelTitle({ icon, title, subtitle }: { icon: React.ReactNode; title: string; subtitle: string }) {
  return <div className={styles.panelTitle}><div>{icon}<div><h3>{title}</h3><p>{subtitle}</p></div></div></div>;
}
