"use client";

import { confirmDialog } from "@/lib/notify";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ArrowUpRight, BookOpen, CalendarDays, Download, GraduationCap, Layers, Lightbulb, NotebookPen, Search, Volume2, X } from "lucide-react";
import { openDialog } from "@/lib/compat";
import api from "@/services/api";
import KeywordPollsPanel from "./KeywordPollsPanel";
import LectureNotebook from "./LectureNotebook";
import LearningProcessingStatus, { type LearningProcessing } from "./LearningProcessingStatus";
import notebookStyles from "./vocabularyNotebook.module.css";
import VocabularyNotebook, { useVocabularyNotebook, type NotebookTerm } from "./VocabularyNotebook";
import sharedStyles from "./studentLearning.module.css";
import keywordStyles from "./studentKeywords.module.css";

const styles = { ...sharedStyles, ...keywordStyles };

type Translate = (vi: string, en: string) => string;
type Source = {
  id: string; kind: "document" | "transcript"; quote: string;
  fileId: string | null; fileName: string | null; extension: string | null; page: number | null;
  chunkIndex: number | null; startSeconds: number | null; endSeconds: number | null;
};
type ClassOption = {
  classId: string; classCode: string; className: string; courseId: string | null; courseName: string | null;
};
type LessonOption = { id: string; title: string; classId: string; status: "live" | "ended" | "upcoming" };
type OpenAIExplanation = {
  definitionVi: string; definitionEn: string; applicationVi: string; applicationEn: string;
  exampleVi: string; exampleEn: string;
};
type GeminiExplanation = {
  meaningVi: string; definitionVi: string; definitionEn: string; explanationVi: string; explanationEn: string;
  exampleVi: string; exampleEn: string;
};
type Keyword = ClassOption & {
  id: string; en: string; vi: string | null; definitionEn: string | null; definitionVi: string | null;
  example: string | null; sessionId: string | null; sessionTitle: string | null;
  source: string; legacy: boolean; sources: Source[]; openAIExplanation?: OpenAIExplanation | null;
  explanation?: GeminiExplanation; explanationStatus?: "pending" | "waitingForQuota" | "failed";
  relatedTerms?: Pick<NotebookTerm, "id" | "en" | "vi">[];
};
type Results = {
  items: Keyword[]; total: number; page: number; pageSize: number; classes: ClassOption[];
  processing: LearningProcessing;
};

function timestamp(seconds: number) {
  const elapsed = Math.floor(seconds);
  return `${Math.floor(elapsed / 60)}:${String(elapsed % 60).padStart(2, "0")}`;
}

function sourceLabel(source: Source, t: Translate, compact = false) {
  if (source.kind === "transcript") {
    const position = source.startSeconds !== null
      ? timestamp(source.startSeconds) + (source.endSeconds !== null ? " – " + timestamp(source.endSeconds) : "")
      : source.chunkIndex !== null ? `#${source.chunkIndex + 1}` : "";
    return [t("Lời giảng", "Transcript"), position].filter(Boolean).join(" · ");
  }
  const ext = source.extension?.replace(/^\./, "");
  const position = source.page === null ? "" : ext === "pdf" ? t(`Trang ${source.page}`, `Page ${source.page}`)
    : ext === "pptx" || ext === "ppt" ? `Slide ${source.page}` : "";
  return compact && position ? position : [source.fileName, position].filter(Boolean).join(" · ");
}

export default function StudentKeywords({ language }: { language: "vi" | "en" }) {
  const t: Translate = (vi, en) => language === "vi" ? vi : en;
  const notebook = useVocabularyNotebook();
  const [view, setView] = useState<"vocabulary" | "notebook">("vocabulary");
  const [lectureDirty,setLectureDirty] = useState(false);
  const [noteFocus, setNoteFocus] = useState<NotebookTerm | null>(null);
  const [noteStatus, setNoteStatus] = useState<"saving" | "saved" | "error">();
  const [result, setResult] = useState<Results>();
  const [lessons, setLessons] = useState<LessonOption[]>([]);
  const [error, setError] = useState(false);
  const [lessonError, setLessonError] = useState(false);
  const [lessonsReady, setLessonsReady] = useState(false);
  const [busy, setBusy] = useState(true);
  const [retry, setRetry] = useState(0);
  const [course, setCourse] = useState("");
  const [classId, setClassId] = useState("");
  const [session, setSession] = useState("");
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<NotebookTerm>();
  const [detail, setDetail] = useState<Keyword>();
  const [detailError, setDetailError] = useState(false);
  const [detailRetry, setDetailRetry] = useState(0);
  const [download, setDownload] = useState<string>();
  const [downloadError, setDownloadError] = useState(false);
  const [speechFailed, setSpeechFailed] = useState(false);
  const dialog = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    api.get<{ sessions: LessonOption[] }>("/learning/sessions", { signal: ctrl.signal })
      .then(({ data }) => { if (!ctrl.signal.aborted) { setLessons(data.sessions); setLessonError(false); } })
      .catch(() => { if (!ctrl.signal.aborted) setLessonError(true); })
      .finally(() => { if (!ctrl.signal.aborted) setLessonsReady(true); });
    return () => ctrl.abort();
  }, [retry]);

  useEffect(() => {
    const ctrl = new AbortController();
    let refresh: ReturnType<typeof setTimeout> | undefined;
    const load = async () => {
      if (document.hidden) {
        refresh = setTimeout(load, 60000);
        return;
      }
      let interval = 60000;
      try {
        const { data } = await api.get<Results>("/learning/keywords", {
          signal: ctrl.signal, params: { courseId: course || undefined, classId: classId || undefined,
            sessionId: session || undefined, q: query || undefined, page },
        });
        if (ctrl.signal.aborted) return;
        setResult(data);
        setError(false);
        if (data.processing.processing) interval = 15000;
      } catch {
        if (!ctrl.signal.aborted) setError(true);
      } finally {
        if (!ctrl.signal.aborted) {
          setBusy(false);
          refresh = setTimeout(load, interval);
        }
      }
    };
    const start = setTimeout(() => { setBusy(true); void load(); }, 0);
    return () => {
      ctrl.abort();
      clearTimeout(start);
      clearTimeout(refresh);
    };
  }, [classId, course, session, query, page, retry]);

  useEffect(() => {
    if (!selected) return;
    const ctrl = new AbortController();
    openDialog(dialog.current);
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = () => api.get<{ item: Keyword }>(`/learning/keywords/${selected.id}`, {
      params: { classId: selected.classId }, signal: ctrl.signal,
    }).then(({ data }) => {
      if (ctrl.signal.aborted) return;
      setDetail(data.item);
      if (["pending","waitingForQuota"].includes(data.item.explanationStatus ?? ""))
        timer = setTimeout(load, data.item.explanationStatus === "waitingForQuota" ? 60000 : 12000);
    }).catch(() => { if (!ctrl.signal.aborted) setDetailError(true); });
    void load();
    return () => { ctrl.abort(); clearTimeout(timer); };
  }, [selected, detailRetry]);

  useEffect(() => {
    if (view === "notebook" && noteFocus) {
      document.getElementById("notebook-" + noteFocus.id + "/" + noteFocus.classId)?.scrollIntoView({ block: "nearest" });
    }
  }, [view, noteFocus]);

  function showDetail(item: NotebookTerm) {
    setNoteStatus(undefined);
    setDetail(undefined);
    setDetailError(false);
    setDownloadError(false);
    setSelected(item);
  }

  const loadNotebookContext = useCallback(async (term: NotebookTerm, signal: AbortSignal) => {
    const { data } = await api.get<{ item: Keyword }>("/learning/keywords/" + term.id, {
      params: { classId: term.classId }, signal,
    });
    const translate: Translate = (vi, en) => language === "vi" ? vi : en;
    return { example: data.item.example, sources: data.item.sources.map(source => sourceLabel(source, translate, true)) };
  }, [language]);

  async function saveToNotebook(item: Keyword) {
    if (noteStatus === "saving") return;
    if (notebook.has(item)) {
      setNoteFocus(item);
      setView("notebook");
      dialog.current?.close();
      return;
    }
    const explanation = language === "vi" ? item.definitionVi || item.definitionEn : item.definitionEn || item.definitionVi;
    const explanationLanguage = (language === "vi" && item.definitionVi) || !item.definitionEn ? "vi" : "en";
    setNoteStatus("saving");
    setNoteStatus(await notebook.add(item, explanation, explanationLanguage) ? "saved" : "error");
  }

  function speak(word: string) {
    if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window)) {
      setSpeechFailed(true);
      return;
    }
    const utterance = new SpeechSynthesisUtterance(word);
    utterance.lang = "en-US";
    utterance.onerror = event => {
      if (event.error !== "interrupted" && event.error !== "canceled") setSpeechFailed(true);
    };
    setSpeechFailed(false);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
  }

  async function downloadSource(item: Keyword, source: Source) {
    setDownload(source.id);
    setDownloadError(false);
    try {
      const { data } = await api.get<Blob>(`/learning/keywords/${item.id}/sources/${source.id}/file`, {
        params: { classId: item.classId }, responseType: "blob",
      });
      const link = document.createElement("a");
      if (data.type.includes("application/json")) {
        const { url } = JSON.parse(await data.text());
        if (typeof url !== "string") throw new Error("Missing source URL");
        const parsed = new URL(url);
        if (!["http:", "https:"].includes(parsed.protocol)) throw new Error("Invalid source URL");
        link.href = parsed.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.click();
      } else {
        const url = URL.createObjectURL(data);
        link.href = url;
        link.download = source.fileName || "ClassBridge";
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    } catch {
      setDownloadError(true);
    } finally {
      setDownload(undefined);
    }
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery(input.trim());
    setPage(1);
  }

  const classes = result?.classes ?? [];
  const courses = new Map(classes.flatMap(item => item.courseId
    ? [[item.courseId, item.courseName || item.className] as const] : []));
  const classOptions = classes.filter(item => !course || item.courseId === course);
  const allowedClasses = new Set(classOptions.map(item => item.classId));
  const lessonOptions = lessons.filter(item => allowedClasses.has(item.classId) && (!classId || classId === item.classId));
  const pollSessionIds = session ? [session] : [...lessonOptions]
    .sort((a, b) => Number(b.status === "live") - Number(a.status === "live"))
    .slice(0, 6).map(item => item.id);
  const noteResults = notebook.entries.filter(({ term, points, personal }) =>
    (!course || term.courseId === course) && (!classId || term.classId === classId)
    && (!session || term.sessionId === session) && (!query || [
      term.en, term.vi ?? "", personal, ...points.map(point => point.text),
    ].some(text => text.toLowerCase().includes(query.toLowerCase()))));
  const numberOfPages = Math.max(1, Math.ceil((result?.total ?? 0) / (result?.pageSize ?? 25)));
  const mayLeaveNotebook = (proceed: () => void) => {
    if (!lectureDirty) { proceed(); return; }
    void confirmDialog({ message: t("Bạn đang chỉnh sửa sổ tay. Bỏ phần chưa lưu và tiếp tục?", "Leave the notebook and discard unsaved changes?"), danger: true })
      .then(accepted => { if (accepted) proceed(); });
  };
  const selectedLesson = lessons.find(item => item.id === session);
  const selectedClass = result?.classes.find(item => item.classId === (selectedLesson?.classId || classId));
  const selectedScope = useMemo(() => selectedClass ? {
    ...selectedClass, sessionId: selectedLesson?.id ?? null, sessionTitle: selectedLesson?.title ?? null,
  } : undefined, [selectedClass,selectedLesson]);
  const legacyLabel = t("Nguồn cũ chưa có trích dẫn", "Legacy entry without citation");
  const speechError = <p role="alert">{t("Trình duyệt chưa phát âm được thuật ngữ này.", "The browser could not pronounce this term.")}</p>;

  return <section className={`${styles.page} ${styles.keywords}`} data-notebook-view={view==="notebook"}>
    <header className={styles.learningHeading}>
      <h1 className={styles.pageTitle}>{view==="notebook"&&<BookOpen size={32} aria-hidden="true"/>}
        {t("Từ vựng & Sổ tay học tập", "Vocabulary & Learning Notebook")}</h1>
      {view==="notebook"&&<p>{t("Khám phá thuật ngữ chuyên ngành và ghi chép kiến thức từ bài giảng, tài liệu và transcript.",
        "Explore specialized vocabulary and notes from lectures, course materials, and transcripts.")}</p>}
    </header>
    <nav className={styles.keywordViews} aria-label={t("Chế độ xem từ vựng", "Vocabulary views")}>
      <button type="button" aria-pressed={view === "vocabulary"} onClick={() => mayLeaveNotebook(() => setView("vocabulary"))}>
        <BookOpen size={17} />{t("Từ vựng chuyên ngành", "Specialized vocabulary")}
      </button>
      <button type="button" aria-pressed={view === "notebook"} onClick={() => { setNoteFocus(null); setView("notebook"); }}>
        <NotebookPen size={17} />Notebook{!!notebook.entries.length && <span>{notebook.entries.length}</span>}
      </button>
    </nav>
    <div className={styles.keywordFilters}>
      <label className={styles.filterField}>
        <span id="keyword-course-label">{view==="notebook"&&<GraduationCap size={17} aria-hidden="true"/>}{t("Môn học", "Course")}</span>
        <select aria-labelledby="keyword-course-label" value={course}
          onChange={event => { const value = event.target.value; mayLeaveNotebook(() => { setCourse(value); setClassId(""); setSession(""); setPage(1); }); }}>
          <option value="">{t("Tất cả môn học", "All courses")}</option>
          {Array.from(courses, ([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
      <label className={styles.filterField}>
        <span id="keyword-lesson-label">{view==="notebook"&&<CalendarDays size={17} aria-hidden="true"/>}{t("Buổi học", "Lesson")}</span>
        <select aria-labelledby="keyword-lesson-label" value={session} disabled={lessonError}
          onChange={event => { const value = event.target.value; mayLeaveNotebook(() => { setSession(value); setPage(1); }); }}>
          <option value="">{t("Tất cả buổi học", "All lessons")}</option>
          {lessonOptions.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
        </select>
      </label>
      <label className={styles.filterField}>
        <span id="keyword-class-label">{view==="notebook"&&<Layers size={17} aria-hidden="true"/>}{t("Học phần", "Class")}</span>
        <select aria-labelledby="keyword-class-label" value={classId}
          onChange={event => { const value = event.target.value; mayLeaveNotebook(() => { setClassId(value); setSession(""); setPage(1); }); }}>
          <option value="">{t("Tất cả học phần", "All classes")}</option>
          {classOptions.map(item => <option value={item.classId} key={item.classId}>{item.classCode} · {item.className}</option>)}
        </select>
      </label>
      <form className={styles.filterField} onSubmit={search}>
        <label htmlFor="keyword-search">{view==="notebook"&&<Search size={17} aria-hidden="true"/>}{view === "notebook"
          ? t("Tìm trong sổ tay", "Find in notebook") : t("Tìm thuật ngữ", "Find a term")}</label>
        <div className={styles.keywordSearch}>
          <input id="keyword-search" type="search" value={input} maxLength={120}
            onChange={event => setInput(event.target.value)}
            placeholder={t("Nhập từ khóa", "Enter a term")} />
          <button type="submit" aria-label={t("Tìm kiếm", "Search")}><Search size={17} /></button>
        </div>
      </form>
    </div>
    {lessonError && <p role="alert">{t("Không tải được bộ lọc buổi học.", "Could not load the lesson filter.")}{" "}
      <button className={styles.control} onClick={() => setRetry(value => value + 1)}>{t("Thử lại", "Retry")}</button></p>}
    {view === "notebook" ? <div className={notebookStyles.notebook}>
      <LectureNotebook key={[course, classId, session].join("/")}
        filters={{ courseId: course, classId, sessionId: session, q: query }} language={language} onOpen={showDetail} onDirtyChange={setLectureDirty} selectedScope={selectedScope} />
      <details className={notebookStyles.card} key={noteFocus ? "personal-open" : "personal"} open={noteFocus ? true : undefined}>
        <summary><strong>{t("Ghi chú cá nhân", "Personal notes")}</strong></summary>
        <div className={notebookStyles.cardBody}>
          <VocabularyNotebook entries={noteResults} focus={noteFocus} language={language}
            filtered={!!(course || classId || session || query)} onOpen={showDetail} onSave={notebook.save}
            onRemove={notebook.remove} loadContext={loadNotebookContext} loading={notebook.loading}
            error={notebook.error} retry={notebook.retry} />
        </div>
      </details>
    </div>
      : <div className={styles.keywordMain}>
      <section className={styles.keywordPanel} aria-busy={busy}>
        <div className={styles.keywordTableHeader}>
          <h2>{result && !error
            ? t(`${result.total} từ khóa`, `${result.total} ${result.total === 1 ? "term" : "terms"}`)
            : t("Thuật ngữ", "Terms")}</h2>
          <p>{t("Bấm vào dòng để xem giải thích sâu", "Select a row for an in-depth explanation")}</p>
        </div>
        {result && !error && <LearningProcessingStatus status={result.processing} t={t} className={styles.keywordStatus} />}
        {error ? <p role="alert">{t("Không tải được từ khóa.", "Could not load keywords.")}{" "}
          <button className={styles.control} onClick={() => setRetry(value => value + 1)}>{t("Thử lại", "Retry")}</button></p>
          : busy ? <p role="status">{t("Đang tải từ khóa…", "Loading keywords…")}</p>
            : !result?.items.length ? (result?.processing.processing || result?.processing.failed ? null
              : <p>{t("Chưa có từ khóa phù hợp.", "No keywords match the filters.")}</p>)
              : <div className={styles.tableScroll}>
                <table className={`${styles.table} ${styles.keywordTable}`}>
                  <thead><tr>
                    <th scope="col">{t("Thuật ngữ (EN)", "Term (EN)")}</th>
                    <th scope="col">{t("Nghĩa tiếng Việt", "Vietnamese meaning")}</th>
                    <th scope="col">{t("Môn / Buổi học", "Course / Lesson")}</th>
                    <th scope="col">{t("Nguồn", "Source")}</th>
                    <th scope="col">{t("Thao tác", "Actions")}</th>
                  </tr></thead>
                  <tbody>{result.items.map(item => <tr key={item.id + item.classId} onClick={event => {
                    if (!(event.target instanceof Element) || !event.target.closest("button")) showDetail(item);
                  }}>
                    <td><button type="button" className={styles.term} onClick={() => showDetail(item)} lang="en">{item.en}</button></td>
                    <td lang="vi"><span className={styles.meaningPreview}>{item.vi || "—"}</span></td>
                    <td><strong className={styles.courseCode}>{item.classCode || item.courseName || item.className}</strong>
                      {item.sessionTitle && <small className={styles.lessonTitle} title={item.sessionTitle}>{item.sessionTitle}</small>}
                    </td>
                    <td className={styles.sourceCell}>{item.sources.length
                      ? item.sources.map(source => <span key={source.id}>{sourceLabel(source, t, true)}</span>)
                      : legacyLabel}</td>
                    <td><div className={styles.termActions}>
                      <button className={styles.speakAction} type="button" onClick={() => speak(item.en)}
                        aria-label={t(`Phát âm ${item.en}`, `Pronounce ${item.en}`)}><Volume2 size={17} /></button>
                      <button className={styles.control} type="button" onClick={() => showDetail(item)}>
                        {t("Giải thích sâu", "In-depth explanation")}<ArrowUpRight size={14} />
                      </button>
                    </div></td>
                  </tr>)}</tbody>
                </table>
              </div>}
        {!error && numberOfPages > 1 && <nav className={styles.keywordPagination} aria-label={t("Phân trang", "Pagination")}>
          <button type="button" className={styles.control} disabled={page <= 1 || busy}
            onClick={() => setPage(value => value - 1)}>{t("Trang trước", "Previous")}</button>
          <span>{page} / {numberOfPages}</span>
          <button type="button" className={styles.control} disabled={page >= numberOfPages || busy}
            onClick={() => setPage(value => value + 1)}>{t("Trang sau", "Next")}</button>
        </nav>}
        {speechFailed && !selected && speechError}
      </section>
      <KeywordPollsPanel key={pollSessionIds.join(",")} sessionIds={pollSessionIds}
        language={language} loadingLessons={!lessonsReady || (!result && !error)} />
    </div>}
    <dialog className={styles.termDialog} ref={dialog} aria-labelledby="student-term-title" onClose={() => setSelected(undefined)}
      onClick={event => { if (event.target === event.currentTarget) dialog.current?.close(); }}>
      {selected && <article className={styles.termBody}>
        <header className={styles.termHeader}>
          <p className={styles.termCourse}>{selected.courseName || selected.className || selected.classCode}</p>
          <button type="button" className={styles.closeTerm} aria-label={t("Đóng", "Close")}
            onClick={() => dialog.current?.close()}><X size={22} /></button>
          <h2 id="student-term-title" lang="en">{selected.en}</h2>
          {(detail?.explanation?.meaningVi || detail?.vi || selected.vi) &&
            <p className={styles.termTranslation} lang="vi">{detail?.explanation?.meaningVi || detail?.vi || selected.vi}</p>}
        </header>
        {detailError ? <p role="alert">{t("Không tải được chi tiết thuật ngữ.", "Could not load the term details.")}{" "}
          <button type="button" className={styles.control}
            onClick={() => { setDetailError(false); setDetailRetry(value => value + 1); }}>{t("Thử lại", "Retry")}</button>
        </p> : !detail ? <p role="status">{t("Đang tải giải thích…", "Loading explanation…")}</p> : <>
          {detail.explanationStatus && <p className={styles.detailStatus} role="status">
            {detail.explanationStatus === "waitingForQuota"
              ? t("Đang chờ hạn mức Gemini.", "Waiting for Gemini quota.")
              : detail.explanationStatus === "failed"
                ? t("Chưa cập nhật được phần giải thích Gemini.", "The Gemini explanation could not be updated.")
                : t("Đang cập nhật giải thích chuyên sâu bằng Gemini…", "Gemini is preparing a deeper explanation…")}
          </p>}
          {(detail.explanation || detail.openAIExplanation || detail.definitionEn) && <section className={styles.detailSection}>
            <h3>{t("Định nghĩa", "Definition")}</h3>
            <p lang={detail.explanation || detail.openAIExplanation ? language : "en"}>
              {detail.explanation ? t(detail.explanation.definitionVi, detail.explanation.definitionEn)
                : detail.openAIExplanation ? t(detail.openAIExplanation.definitionVi, detail.openAIExplanation.definitionEn)
                : detail.definitionEn}
            </p>
          </section>}
          {(detail.explanation || detail.openAIExplanation || detail.definitionVi) && <section className={styles.detailSection}>
            <div className={styles.detailHeading}>
              <h3>{t("Giải thích chuyên sâu", "In-depth explanation")}</h3>
              <span>{detail.explanation || detail.openAIExplanation ? t("AI bổ sung", "AI supplement") : t("Giải thích hiện có", "Existing explanation")}</span>
            </div>
            <p lang={detail.explanation || detail.openAIExplanation ? language : "vi"}>
              {detail.explanation ? t(detail.explanation.explanationVi, detail.explanation.explanationEn)
                : detail.openAIExplanation ? t(detail.openAIExplanation.applicationVi, detail.openAIExplanation.applicationEn)
                : detail.definitionVi}
            </p>
          </section>}
          {(detail.explanation || detail.openAIExplanation || detail.example) && <section className={styles.exampleCard}>
            <h3><Lightbulb size={17} aria-hidden="true" />{t("Ví dụ ứng dụng thực tế", "Practical example")}</h3>
            <p lang={detail.explanation || detail.openAIExplanation ? language : "vi"}>
              {detail.explanation ? t(detail.explanation.exampleVi, detail.explanation.exampleEn)
                : detail.openAIExplanation ? t(detail.openAIExplanation.exampleVi, detail.openAIExplanation.exampleEn) : detail.example}
            </p>
          </section>}
          {!!detail.relatedTerms?.length && <section className={styles.relatedSection}>
            <h3>{t("Thuật ngữ liên quan", "Related terms")}</h3>
            <div>{detail.relatedTerms.map(term => <button key={term.id} type="button" className={styles.control}
              onClick={() => showDetail({...detail, ...term})}>{term.en}</button>)}</div>
          </section>}
          <div className={styles.termFooter}>
            {detail.legacy || !detail.sources.length ? <p>{legacyLabel}</p> : <details className={styles.lectureContext}>
              <summary>{t("Trích dẫn từ bài giảng", "Lecture evidence")}
                {" · "}{detail.sources.map(source => sourceLabel(source, t, true)).join(" / ")}
              </summary>
              {detail.sources.map(source => <div className={styles.termSource} key={source.id}>
                <strong>{sourceLabel(source, t)}</strong>
                <blockquote>{source.quote}</blockquote>
                {source.fileId && <button className={styles.control} type="button" disabled={!!download}
                  onClick={() => void downloadSource(detail, source)}><Download size={16} />
                  {download === source.id ? t("Đang tải…", "Downloading…") : t("Tải file gốc", "Download original file")}
                </button>}
              </div>)}
              {downloadError && <p role="alert">{t("Không tải được file nguồn.", "Could not download the source file.")}</p>}
            </details>}
            <div className={styles.noteActions}>
              <button type="button" className={styles.control} disabled={notebook.loading || noteStatus === "saving"} onClick={() => void saveToNotebook(detail)}>
                <NotebookPen size={16} />{notebook.has(detail) ? t("Mở ghi chú", "Open notes") : t("Lưu vào sổ tay", "Save to notebook")}
              </button>
              <button type="button" className={styles.primaryAction} onClick={() => speak(detail.en)}>
                <Volume2 size={17} />{t("Nghe phát âm", "Listen to pronunciation")}
              </button>
            </div>
          </div>
          {noteStatus === "saved" && <p role="status">{t("Đã lưu vào sổ tay.", "Saved to your notebook.")}</p>}
          {noteStatus === "error" && <p role="alert">{t("Không lưu được ghi chú.", "Could not save this term.")}</p>}
          {speechFailed && speechError}
        </>}
      </article>}
    </dialog>
  </section>;
}
