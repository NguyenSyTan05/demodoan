"use client";

import { confirmDialog, notify } from "@/lib/notify";
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { timeoutSignal } from "@/lib/compat";
import { isAxiosError } from "axios";
import { ChevronDown, ChevronRight, ChevronUp, Clock3, Languages, RotateCcw, ShieldCheck } from "lucide-react";
import { useNavigate } from "@/lib/router-compat";
import { useAppLanguage } from "@/lib/language";
import { aiFetch } from "@/lib/ai";
import authService from "../../services/auth.service";
import api from "../../services/api";
import studentService from "../../services/student.service";
import StudentDashboard from "./StudentDashboard";
import styles from "./studentQA.module.css";

type Session = { id: string; title: string; status: string };
type ClassOption = {
  id: string; code: string; name: string; lecturerId?: string; lecturerName: string; sessions: Session[];
};
type Question = {
  id: string; text: string; createdAt: string | null; isOwn: boolean; isRepresentative?: boolean;
};
type Group = {
  id: string; classId: string; classCode: string; className: string; courseName: string | null;
  lecturerId?: string; lecturerName: string; sessionId: string; sessionTitle: string; sessionTime: string | null;
  title: string; questions: Question[]; questionCount: number; studentCount: number;
  answer: { vi: string; en: string; respondent: string; answeredAt: string | null } | null;
};
type Feed = { classes: ClassOption[]; groups: Group[] };
type Tab = "all" | "mine" | "pending" | "answered";
type Draft = { id: string; text: string; session: string; timestamp: string };
type Text = (vi: string, en: string) => string;
const LIMIT = 5000;
const PREVIEW_COUNT = 2;
const EMPTY_FEED: Feed = { classes: [], groups: [] };
const canAsk = (session: Session) => session.status === "LIVE" || session.status === "SCHEDULED";
const lecturerKey = (item: { lecturerId?: string; lecturerName: string }) => item.lecturerId || item.lecturerName;
const dateValue = (value: string | null) => value ? Date.parse(value) || 0 : 0;
const searchable = (value: string) => value.toLocaleLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d");

function QuestionCard({ group, en, t, formatDate, onRemove }: {
  group: Group; en: boolean; t: Text; formatDate: (value: string | null, timeOnly?: boolean) => string;
  onRemove: (group: Group, questionId: string) => Promise<void>;
}) {
  const [removing, setRemoving] = useState("");
  const [open, setOpen] = useState(true);
  const [showAll, setShowAll] = useState(false);
  const bodyId = useId();
  const questionsId = useId();
  const questions = [...group.questions].sort((a, b) =>
    Number(Boolean(b.isRepresentative)) - Number(Boolean(a.isRepresentative))
    || dateValue(a.createdAt) - dateValue(b.createdAt) || a.id.localeCompare(b.id),
  );
  const remaining = questions.length - PREVIEW_COUNT;
  const { answer } = group;

  return (
    <article className={`${styles.questionCard} ${answer ? styles.answeredCard : styles.pendingCard}`}>
      <header className={styles.cardHeader}>
        <h4>{group.title}</h4>
        <div className={styles.cardActions}>
          <span className={`${styles.statusBadge} ${answer ? styles.statusAnswered : styles.statusPending}`}>
            {answer ? t("Đã phản hồi", "Answered") : t("Chờ phản hồi", "Awaiting response")}
          </span>
          <button className={styles.expandButton} type="button" aria-controls={bodyId} aria-expanded={open}
            aria-label={open ? t("Thu gọn nhóm câu hỏi", "Collapse question group") : t("Mở nhóm câu hỏi", "Expand question group")}
            onClick={() => setOpen(!open)}>
            {open ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          </button>
        </div>
        <div className={styles.groupMeta}>
          <span title={group.sessionTime ? formatDate(group.sessionTime) : undefined}>
            {group.lecturerName} · {group.sessionTitle}
          </span>
          <span className={styles.groupCounts}>
            <span>{t(`${group.questionCount} câu hỏi`, `${group.questionCount} questions`)}</span>
            {" · "}
            <span>{t(`${group.studentCount} sinh viên`, `${group.studentCount} students`)}</span>
          </span>
        </div>
      </header>
      <div id={bodyId} hidden={!open}>
        <ul className={styles.originalQuestions} id={questionsId}>
          {(showAll ? questions : questions.slice(0, PREVIEW_COUNT)).map(question => (
            <li className={styles.originalQuestion} key={question.id}>
              <p><span aria-hidden="true">Q: </span>{question.text}</p>
              <div className={styles.questionMeta}>
                <span>{question.isOwn ? t("Câu hỏi của bạn", "Your question") : t("Ẩn danh", "Anonymous")}</span>
                {question.isOwn && <button type="button" disabled={removing === question.id}
                  onClick={async () => { setRemoving(question.id); try { await onRemove(group, question.id); } finally { setRemoving(""); } }}
                  aria-label={t("Xóa câu hỏi của tôi", "Delete my question")}>{removing === question.id ? t("Đang xóa…", "Deleting…") : t("Xóa", "Delete")}</button>}
                <time dateTime={question.createdAt ?? undefined} title={formatDate(question.createdAt)}>
                  {formatDate(question.createdAt, true)}
                </time>
              </div>
            </li>
          ))}
        </ul>
        {remaining > 0 && (
          <button type="button" className={styles.showMoreButton} aria-controls={questionsId} aria-expanded={showAll}
            onClick={() => setShowAll(!showAll)}>
            {showAll ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
            {showAll ? t("Thu gọn", "Show fewer questions") : t(`Xem thêm ${remaining} câu hỏi`, `Show ${remaining} more questions`)}
          </button>
        )}
      </div>
      {answer ? (
        <section className={styles.answerBlock} aria-label={t("Phản hồi của giảng viên", "Lecturer response")}>
          <strong>{t("Phản hồi của giảng viên", "Lecturer response")}</strong>
          <p>{en ? answer.en || answer.vi : answer.vi || answer.en}</p>
          <div className={styles.questionMeta}>
            <span>{answer.respondent || group.lecturerName}</span>
            <time dateTime={answer.answeredAt ?? undefined}>{formatDate(answer.answeredAt)}</time>
          </div>
        </section>
      ) : (
        <div className={styles.waitingBlock}><Clock3 size={12} />{t("Đang chờ giảng viên phản hồi cho cả nhóm câu hỏi này.", "Awaiting the lecturer’s response for this question group.")}</div>
      )}
    </article>
  );
}

export default function StudentQA({ initialClassId = "", initialSessionId = "", showAnswered = false }: {
  initialClassId?: string;
  initialSessionId?: string;
  showAnswered?: boolean;
} = {}) {
  const user = authService.getCurrentUser();
  const en = useAppLanguage() === "en";
  const navigate = useNavigate();
  const t: Text = (vi, english) => en ? english : vi;
  const [feed, setFeed] = useState(EMPTY_FEED);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<"network" | "unavailable" | "forbidden" | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [newAnswers, setNewAnswers] = useState(0);
  const [questionText, setQuestionText] = useState("");
  const [originalText, setOriginalText] = useState<string | null>(null);
  const [translationSource, setTranslationSource] = useState<"vi" | "en">("vi");
  const [translating, setTranslating] = useState(false);
  const [translationError, setTranslationError] = useState<"connection" | "timeout" | "service" | null>(null);
  const [selectedClassId, setSelectedClassId] = useState(initialClassId);
  const [selectedSessionId, setSelectedSessionId] = useState(initialSessionId);
  const [sending, setSending] = useState(false);
  const [sendState, setSendState] = useState<"idle" | "success" | "invalid" | "forbidden" | "error">("idle");
  const [tab, setTab] = useState<Tab>(showAnswered ? "answered" : "all");
  const [search, setSearch] = useState("");
  const [filterClass, setFilterClass] = useState(showAnswered ? initialClassId : "");
  const [filterSession, setFilterSession] = useState("");
  const [filterLecturer, setFilterLecturer] = useState("");
  const textarea = useRef<HTMLTextAreaElement>(null);
  const pendingRequest = useRef<Draft | null>(null);
  const submitLock = useRef(false);
  const translationLock = useRef(false);
  const feedRequest = useRef<AbortController | null>(null);
  const previousFeed = useRef<Feed | null>(null);
  const filters = useRef<HTMLDivElement>(null);

  const loadFeed = useCallback(async (force = false) => {
    if (feedRequest.current && !force) return;
    feedRequest.current?.abort();
    const request = new AbortController();
    feedRequest.current = request;
    try {
      const result: Feed = await studentService.getQuestionFeed(request.signal);
      if (request.signal.aborted) return;
      if (previousFeed.current) {
        const pendingIds = new Set(previousFeed.current.groups.filter(group => !group.answer)
          .flatMap(group => group.questions.filter(question => question.isOwn).map(question => question.id)));
        const answered = result.groups.filter(group => group.answer)
          .flatMap(group => group.questions.filter(question => question.isOwn && pendingIds.has(question.id))).length;
        if (answered) setNewAnswers(count => count + answered);
      }
      previousFeed.current = result;
      setFeed(result);
      setLoadError(null);
    } catch (error) {
      if (request.signal.aborted) return;
      const status = isAxiosError(error) ? error.response?.status : undefined;
      if (status === 401) {
        authService.logout();
        window.location.replace("/login?expired=1");
      } else {
        setLoadError(status === 403 ? "forbidden" : status ? "unavailable" : "network");
      }
    } finally {
      if (!request.signal.aborted) {
        feedRequest.current = null;
        setLoading(false);
        setRefreshing(false);
      }
    }
  }, []);

  useEffect(() => {
    const refresh = () => { if (document.visibilityState === "visible") void loadFeed(); };
    const initial = window.setTimeout(refresh, 0);
    const timer = window.setInterval(refresh, 30_000);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("online", refresh);
    return () => {
      window.clearTimeout(initial);
      window.clearInterval(timer);
      feedRequest.current?.abort();
      feedRequest.current = null;
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("online", refresh);
    };
  }, [loadFeed]);

  useLayoutEffect(() => {
    const entry = textarea.current;
    if (!entry) return;
    const resize = () => {
      entry.style.height = "auto";
      entry.style.height = `${entry.scrollHeight + 2}px`;
    };
    resize();
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, [questionText]);

  const selectedClass = feed.classes.find(item => item.id === selectedClassId);
  const sessions = selectedClass?.sessions ?? [];
  const selectedSession = sessions.find(item => item.id === selectedSessionId);
  const busy = sending || translating;
  const fieldsDisabled = busy || loading;
  const stats = feed.groups.reduce((counts, group) => {
    const own = group.questions.filter(question => question.isOwn).length;
    counts.mine += own;
    counts[group.answer ? "answered" : "pending"] += own;
    return counts;
  }, { mine: 0, pending: 0, answered: 0 });
  const lecturers = [...new Map(feed.classes.map(item => [lecturerKey(item), item.lecturerName]))];
  const filterSessions = feed.classes
    .filter(item => (!filterClass || item.id === filterClass) && (!filterLecturer || lecturerKey(item) === filterLecturer))
    .flatMap(item => item.sessions.map(session => ({ ...session, className: item.name })));

  const formatDate = (value: string | null, timeOnly = false) => dateValue(value)
    ? new Intl.DateTimeFormat(en ? "en-GB" : "vi-VN", {
      dateStyle: timeOnly ? undefined : "medium", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh",
    }).format(dateValue(value)) : t("Chưa có thời gian", "Time unavailable");

  const selectTab = (next: Tab) => {
    setTab(next);
    if (next === "answered") setNewAnswers(0);
  };

  const logout = async () => {
    try { await api.post("/auth/logout"); } catch { /* sign out locally if the audit request fails */ }
    authService.logout();
    navigate("/login", { replace: true });
  };

  const submitQuestion = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (submitLock.current || translationLock.current) return;
    const text = questionText.trim();
    if (!selectedSession || !canAsk(selectedSession) || !text || questionText.length > LIMIT) {
      setSendState("invalid");
      return;
    }
    const previous = pendingRequest.current;
    const draft = previous?.session === selectedSession.id && previous.text === text ? previous : {
      id: globalThis.crypto?.randomUUID?.() ?? `q-${Date.now()}-${Math.random().toString(36).slice(2)}`,
      text, session: selectedSession.id, timestamp: new Date().toISOString(),
    };
    pendingRequest.current = draft;
    submitLock.current = true;
    setSending(true);
    setSendState("idle");
    try {
      const response = await aiFetch("/api/v1/questions?confirm=true", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: draft.id, text: draft.text, timestamp: draft.timestamp }),
        signal: timeoutSignal(15_000),
      }, draft.session);
      if (!response.ok) {
        setSendState(response.status === 403 ? "forbidden" : response.status === 422 ? "invalid" : "error");
        return;
      }
      pendingRequest.current = null;
      setQuestionText("");
      setOriginalText(null);
      setTranslationError(null);
      setSendState("success");
      void loadFeed(true);
    } catch {
      setSendState("error");
    } finally {
      submitLock.current = false;
      setSending(false);
    }
  };

  const translateQuestion = async () => {
    if (translationLock.current || submitLock.current) return;
    if (originalText !== null) {
      setQuestionText(originalText);
      setOriginalText(null);
      return;
    }
    if (!questionText.trim()) return;
    translationLock.current = true;
    setTranslating(true);
    setTranslationError(null);
    setSendState("idle");
    try {
      const response = await aiFetch("/api/v1/translate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: questionText.trim(), source_lang: translationSource }),
        signal: timeoutSignal(60_000),
      }, null);
      if (!response.ok) {
        setTranslationError("service");
        return;
      }
      const { translated_text: translated, target_lang: target } = await response.json().catch(() => ({}));
      const expectedTarget = translationSource === "vi" ? "en" : "vi";
      if (target !== expectedTarget || typeof translated !== "string" || !translated.trim()) {
        setTranslationError("service");
        return;
      }
      setOriginalText(questionText);
      setQuestionText(translated);
    } catch (error) {
      setTranslationError(error instanceof DOMException && error.name === "TimeoutError" ? "timeout" : "connection");
    } finally {
      translationLock.current = false;
      setTranslating(false);
    }
  };

  const tabs = [
    { id: "all", label: t("Tất cả câu hỏi", "All questions") },
    { id: "mine", label: t("Câu hỏi của tôi", "My questions") },
    { id: "pending", label: t("Chờ phản hồi", "Awaiting response") },
    { id: "answered", label: t("Đã phản hồi", "Answered") },
  ] as const;
  const formMessage = {
    idle: "",
    success: t("Đã gửi câu hỏi cho giảng viên.", "Your question was sent to the lecturer."),
    invalid: t("Hãy chọn lớp, buổi học còn mở và nhập câu hỏi tối đa 5.000 ký tự.", "Choose a class and an open session, then enter up to 5,000 characters."),
    forbidden: t("Bạn không có quyền gửi câu hỏi hoặc buổi học đã đóng.", "You cannot post to this session or it has closed."),
    error: t("Chưa xác nhận được câu hỏi đã lưu. Kiểm tra kết nối và thử gửi lại.", "The question could not be confirmed. Check your connection and retry."),
  }[sendState];

  return (
    <StudentDashboard account={user?.email ?? user?.full_name ?? ""} showMyClasses={false}
      showQAPage onLogout={logout} joinNotice="" membershipVersion={0} joinActions={() => null}>
      {(headerQuery, dashboardLanguage) => {
        const query = searchable((search.trim() || headerQuery.trim()));
        const groups = feed.groups.filter(group => {
          if (tab === "mine" && !group.questions.some(question => question.isOwn)) return false;
          if (tab === "pending" && group.answer) return false;
          if (tab === "answered" && !group.answer) return false;
          if (filterClass && group.classId !== filterClass) return false;
          if (filterSession && group.sessionId !== filterSession) return false;
          if (filterLecturer && lecturerKey(group) !== filterLecturer) return false;
          return !query || [group.title, group.className, group.classCode, group.courseName, group.lecturerName,
            group.sessionTitle, ...group.questions.map(question => question.text), group.answer?.vi, group.answer?.en,
          ].some(value => value && searchable(value).includes(query));
        });
        const groupsByClass = new Map<string, Group[]>();
        for (const group of groups) {
          const classGroups = groupsByClass.get(group.classId);
          if (classGroups) classGroups.push(group);
          else groupsByClass.set(group.classId, [group]);
        }
        return (
          <div className={styles.page} lang={dashboardLanguage}>
            <section className={styles.intro} aria-labelledby="qa-heading">
              <div>
                <h1 id="qa-heading">{t("Hỏi đáp & Phản hồi", "Q&A & Feedback")}</h1>
                <p>{t("Theo dõi câu hỏi từ các buổi học và phản hồi của giảng viên.", "Follow questions from your sessions and responses from lecturers.")}</p>
              </div>
              <span className={styles.privacy}><ShieldCheck size={12} />{t("Bảo vệ ẩn danh sinh viên", "Student anonymity protected")}</span>
            </section>
            <section className={styles.stats} aria-label={t("Thống kê câu hỏi của bạn", "Your question statistics")}>
              {tabs.slice(1).map(item => item.id !== "all" && (
                <button key={item.id} type="button" className={styles.statCard} data-kind={item.id}
                  aria-pressed={tab === item.id} onClick={() => {
                    selectTab(item.id);
                    filters.current?.querySelector<HTMLButtonElement>(`[data-tab="${item.id}"]`)?.focus();
                  }}>
                  <span className={styles.statText}>{item.label}<strong>{loading || (loadError && !feed.classes.length) ? "—" : stats[item.id]}</strong></span>
                  <ChevronRight size={13} className={styles.statArrow} />
                </button>
              ))}
            </section>

            <section className={styles.formPanel} aria-labelledby="qa-form-heading">
              <h3 id="qa-form-heading">{t("Đặt câu hỏi mới cho giảng viên", "Ask your lecturer a new question")}</h3>
              <form className={styles.questionForm} onSubmit={submitQuestion} noValidate>
                <div className={styles.formSelects}>
                  <label>{t("Lớp học", "Class")}
                    <select value={selectedClass?.id ?? ""} disabled={fieldsDisabled || !feed.classes.length}
                      onChange={event => { setSelectedClassId(event.target.value); setSelectedSessionId(""); setSendState("idle"); }}>
                      <option value="">{loading ? t("Đang tải lớp học…", "Loading classes…") : feed.classes.length
                        ? t("Chọn lớp học", "Select a class") : loadError ? t("Chưa tải được lớp học", "Classes unavailable")
                          : t("Chưa có lớp đã tham gia", "No enrolled classes")}</option>
                      {feed.classes.map(item => <option key={item.id} value={item.id}>{item.code} · {item.name}</option>)}
                    </select>
                  </label>
                  <label>{t("Buổi học", "Session")}
                    <select value={selectedSession?.id ?? ""} disabled={fieldsDisabled || !sessions.length}
                      onChange={event => { setSelectedSessionId(event.target.value); setSendState("idle"); }}>
                      <option value="">{!selectedClass ? t("Chọn lớp học trước", "Select a class first")
                        : sessions.length ? t("Chọn buổi học", "Select a session") : t("Lớp chưa có buổi học", "No sessions for this class")}</option>
                      {sessions.map(item => <option key={item.id} value={item.id} disabled={!canAsk(item)}>
                        {item.title}{!canAsk(item) ? item.status === "CANCELLED" ? t(" · Đã hủy", " · Cancelled") : t(" · Đã kết thúc", " · Ended") : ""}
                      </option>)}
                    </select>
                  </label>
                </div>
                <div className={styles.questionEntry}>
                  <label><span className={styles.visuallyHidden}>{t("Nội dung câu hỏi", "Your question")}</span>
                    <textarea ref={textarea} value={questionText} maxLength={LIMIT} rows={2} readOnly={busy} required
                      onChange={event => { setQuestionText(event.target.value); setSendState("idle"); setTranslationError(null); }}
                      placeholder={t("Nhập câu hỏi bằng tiếng Việt hoặc tiếng Anh…", "Type your question in Vietnamese or English…")} />
                  </label>
                  <div className={styles.translationControls}>
                    <select aria-label={t("Chiều dịch", "Translation direction")} value={translationSource}
                      disabled={busy || originalText !== null}
                      onChange={event => { setTranslationSource(event.target.value === "vi" ? "vi" : "en"); setTranslationError(null); }}>
                      <option value="vi">{t("Việt → Anh", "Vietnamese → English")}</option>
                      <option value="en">{t("Anh → Việt", "English → Vietnamese")}</option>
                    </select>
                    <button type="button" className={styles.translateButton} onClick={translateQuestion}
                      disabled={busy || (!questionText.trim() && originalText === null)}>
                      {originalText !== null ? <RotateCcw size={16} /> : <Languages size={16} />}
                      {translating ? t("Đang dịch…", "Translating…") : originalText !== null
                        ? t("Khôi phục bản gốc", "Restore original") : t("Dịch", "Translate")}
                    </button>
                  </div>
                </div>
                <div className={styles.formFooter}>
                  <span><ShieldCheck size={11} />{t("Câu hỏi được hiển thị ẩn danh với các sinh viên khác.", "Other students see your question anonymously.")}</span>
                  <div className={styles.formSubmit}>
                    <small className={questionText.length > LIMIT ? styles.errorMessage : undefined}>{questionText.length}/{LIMIT}</small>
                    <button type="submit" disabled={fieldsDisabled || !feed.classes.length}>
                      {sending ? t("Đang gửi…", "Sending…") : t("Gửi câu hỏi", "Send question")}
                    </button>
                  </div>
                </div>
                {formMessage && <p role={sendState === "success" ? "status" : "alert"}
                  className={sendState === "success" ? styles.successMessage : styles.errorMessage}>{formMessage}</p>}
                {translationError && <p className={styles.errorMessage} role="alert">{
                  translationError === "connection" ? t("Không kết nối được dịch vụ dịch. Hãy kiểm tra kết nối và thử lại.", "Could not connect to the translation service. Check your connection and retry.")
                    : translationError === "timeout" ? t("Dịch vụ dịch phản hồi quá lâu. Vui lòng thử lại.", "The translation service took too long. Please retry.")
                      : t("Dịch vụ dịch chưa trả được bản dịch theo chiều đã chọn. Vui lòng thử lại.", "The translation service could not return a translation in the selected direction. Please retry.")
                }</p>}
              </form>
            </section>

            <section aria-label={t("Câu hỏi trong lớp", "Class questions")}>
              <div className={styles.filterPanel} ref={filters}>
                <div className={styles.tabs} role="group" aria-label={t("Lọc trạng thái câu hỏi", "Filter questions by status")}>
                  {tabs.map(item => <button key={item.id} type="button" data-tab={item.id} aria-pressed={tab === item.id}
                    onClick={() => selectTab(item.id)}>{item.label}</button>)}
                </div>
                <div className={styles.filters}>
                  <label><span className={styles.visuallyHidden}>{t("Tìm kiếm", "Search")}</span>
                    <input type="search" value={search} onChange={event => setSearch(event.target.value)}
                      placeholder={t("Tìm kiếm câu hỏi…", "Search questions…")} />
                  </label>
                  <label><span className={styles.visuallyHidden}>{t("Giảng viên", "Lecturer")}</span>
                    <select value={filterLecturer} onChange={event => {
                      const next = event.target.value;
                      setFilterLecturer(next);
                      if (filterClass && !feed.classes.some(item => item.id === filterClass && (!next || lecturerKey(item) === next))) setFilterClass("");
                      if (filterSession && !feed.classes.some(item => (!next || lecturerKey(item) === next) && item.sessions.some(session => session.id === filterSession))) setFilterSession("");
                    }}>
                      <option value="">{t("Tất cả giảng viên", "All lecturers")}</option>
                      {lecturers.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
                    </select>
                  </label>
                  <label><span className={styles.visuallyHidden}>{t("Lớp học", "Class")}</span>
                    <select value={filterClass} onChange={event => {
                      const next = event.target.value;
                      setFilterClass(next);
                      if (next && !feed.classes.find(item => item.id === next)?.sessions.some(session => session.id === filterSession)) setFilterSession("");
                    }}>
                      <option value="">{t("Tất cả lớp học", "All classes")}</option>
                      {feed.classes.filter(item => !filterLecturer || lecturerKey(item) === filterLecturer).map(item =>
                        <option key={item.id} value={item.id}>{item.code} · {item.name}</option>)}
                    </select>
                  </label>
                  <label><span className={styles.visuallyHidden}>{t("Buổi học", "Session")}</span>
                    <select value={filterSession} onChange={event => setFilterSession(event.target.value)}>
                      <option value="">{t("Tất cả buổi học", "All sessions")}</option>
                      {filterSessions.map(item => <option key={item.id} value={item.id}>{filterClass ? item.title : `${item.className} · ${item.title}`}</option>)}
                    </select>
                  </label>
                </div>
                {(search || filterLecturer || filterClass || filterSession || tab !== "all") && (
                  <button type="button" className={styles.resetButton} onClick={() => {
                    setSearch(""); setFilterLecturer(""); setFilterClass(""); setFilterSession(""); setTab("all");
                    filters.current?.querySelector<HTMLInputElement>("input")?.focus();
                  }}><RotateCcw size={14} />{t("Đặt lại bộ lọc", "Reset filters")}</button>
                )}
              </div>
              {newAnswers > 0 && <p className={styles.answerNotice} role="status">
                {t(`Bạn có ${newAnswers} câu hỏi vừa được phản hồi.`, `You have ${newAnswers} newly answered questions.`)}
              </p>}
              {loadError && <div className={styles.loadError} role="alert">
                <span>{loadError === "forbidden" ? t("Tài khoản này không có quyền xem hỏi đáp sinh viên.", "This account cannot view student Q&A.")
                  : loadError === "unavailable" ? t("Máy chủ chưa trả được dữ liệu hỏi đáp. Vui lòng thử lại.", "The server could not load Q&A. Please try again.")
                    : t("Không thể tải dữ liệu hỏi đáp. Kiểm tra kết nối và thử lại.", "Could not load Q&A. Check your connection and retry.")}</span>
                {loadError !== "forbidden" && <button type="button" disabled={refreshing} onClick={() => { setRefreshing(true); void loadFeed(true); }}>
                  {refreshing ? t("Đang tải…", "Loading…") : t("Thử lại", "Retry")}
                </button>}
              </div>}
              {loading ? <p className={styles.emptyState} role="status">{t("Đang tải câu hỏi…", "Loading questions…")}</p>
                : groupsByClass.size > 0 ? <div className={styles.classSections}>
                  {Array.from(groupsByClass, ([classId, classGroups]) => (
                    <section key={classId} className={styles.classSection} aria-labelledby={`qa-class-${classId}`}>
                      <h3 id={`qa-class-${classId}`} className={styles.classHeading}>
                        {classGroups[0].classCode} · {classGroups[0].className}
                      </h3>
                      <div className={styles.cards}>
                        {classGroups.map(group => <QuestionCard key={group.id} group={group} t={t} en={en} formatDate={formatDate}
                          onRemove={async (target, questionId) => {
                            if (!(await confirmDialog({ message: t("Xóa câu hỏi này? Giảng viên sẽ không còn thấy câu hỏi.", "Delete this question? The lecturer will no longer see it."), danger: true }))) return;
                            const response = await aiFetch("/api/v1/questions/" + encodeURIComponent(questionId), { method: "DELETE" }, target.sessionId);
                            if (response.ok || response.status === 404) void loadFeed(true);
                            else notify.error(t("Chưa xóa được câu hỏi. Bạn có thể thử lại.", "Could not delete the question. Please retry."));
                          }} />)}
                      </div>
                    </section>
                  ))}
                </div> : !loadError && <p className={styles.emptyState} role="status">{query || filterClass || filterSession || filterLecturer || tab !== "all"
                  ? t("Không có câu hỏi phù hợp với bộ lọc hiện tại.", "No questions match your filters.")
                  : t("Chưa có câu hỏi trong các lớp bạn tham gia.", "There are no questions in your enrolled classes yet.")}</p>}
            </section>
          </div>
        );
      }}
    </StudentDashboard>
  );
}
