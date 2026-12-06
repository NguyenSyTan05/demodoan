"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Bot,
  CheckCircle2,
  Clock3,
  Loader2,
  MessageSquareText,
  RefreshCw,
  Send,
  Users,
} from "lucide-react";
import api from "@/services/api";
import { aiFetch } from "@/lib/ai";
import { useAppLanguage, type AppLanguage } from "@/lib/language";
import RoomQuestionTranslation from "@/app/room/RoomQuestionTranslation";
import styles from "./lecturer-question-workspace.module.css";
import metricStyles from "./mobile-metrics.module.css";

type Session = {
  id: string;
  title: string;
  classId: string;
  className: string;
  classCode: string;
  startsAt: string | null;
};

type StudentQuestion = { id: string; text: string; createdAt: string | null };
type LecturerClass = { id: string; name: string; classCode: string };
type StudentGroup = {
  id: string;
  representativeId: string;
  classId: string;
  classCode: string;
  className: string;
  sessionId: string;
  sessionTitle: string;
  title: string;
  questions: StudentQuestion[];
  questionCount: number;
  studentCount: number;
  updatedAt: string | null;
  answer: { id: string; text: string; answeredAt: string | null } | null;
};

type Ticket = {
  id: string;
  classId: string;
  classCode: string;
  className: string;
  question: string;
  status: "OPEN" | "IN_PROGRESS" | "ANSWERED";
  answer: string | null;
};

type Tab = "students" | "bot";
type Metric = "all" | "pending" | "answered" | "open";

const AUTO_REFRESH_MS = 30_000;

function formatTime(value: string | null, language: AppLanguage) {
  if (!value || !Number.isFinite(Date.parse(value))) return language === "vi" ? "Chưa có thời gian" : "No timestamp";
  return new Intl.DateTimeFormat(language === "vi" ? "vi-VN" : "en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Ho_Chi_Minh",
  }).format(new Date(value));
}

export default function LecturerQuestionWorkspace() {
  const language = useAppLanguage();
  const t = (vi: string, en: string) => language === "vi" ? vi : en;
  const router = useRouter();
  const searchParams = useSearchParams();
  const classId = searchParams.get("classId") || "";
  const sessionId = searchParams.get("session") || "";
  const recentSessionIds = searchParams.get("sessions");
  const topic = searchParams.get("topic") || "";
  const courseId = searchParams.get("courseId") || "";
  const scopedQuestions = Boolean(topic || courseId);
  const scopeKey = JSON.stringify([classId, sessionId, courseId, topic]);
  const activeTab: Tab = searchParams.get("tab") === "bot" ? "bot" : "students";
  const statusFilter = searchParams.get("status");
  const groupFilter = statusFilter === "pending" || statusFilter === "answered" ? statusFilter : "all";
  const showOpenTickets = activeTab === "bot" && statusFilter === "open";
  const [lecturerClasses, setLecturerClasses] = useState<LecturerClass[]>([]);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [groups, setGroups] = useState<StudentGroup[]>([]);
  const [questionScope, setQuestionScope] = useState<{ key: string; ids: Set<string> }>();
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState("");
  const [selectedTicketId, setSelectedTicketId] = useState("");
  const [groupDraft, setGroupDraft] = useState<{ id: string; text: string }>();
  const [botDraft, setBotDraft] = useState<{ id: string; text: string }>();
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<"load" | "group" | "ticket" | null>(null);
  const [notice, setNotice] = useState<"group" | "ticket" | null>(null);
  const activeLoad = useRef<AbortController | null>(null);
  const errors = {
    load: t("Không thể tải dữ liệu hỏi đáp. Vui lòng thử lại.", "Could not load Q&A. Please try again."),
    group: t("Không thể gửi phản hồi cho nhóm câu hỏi.", "Could not send a reply to the question group."),
    ticket: t("Không thể trả lời câu hỏi từ ClassBot.", "Could not reply to the ClassBot question."),
  };
  const notices = {
    group: t("Đã gửi phản hồi đến các sinh viên trong nhóm.", "The reply was sent to the students in the group."),
    ticket: t("Đã trả lời và gửi thông báo cho sinh viên.", "Reply sent. The student was notified."),
  };

  const changeQuery = useCallback((changes: Record<string, string | null>) => {
    const next = new URLSearchParams(searchParams.toString());
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    const query = next.toString();
    router.replace(query ? `/giangvien/qna?${query}` : "/giangvien/qna");
  }, [router, searchParams]);

  const loadWorkspace = useCallback(async (quiet = false) => {
    if (quiet && activeLoad.current) return;
    activeLoad.current?.abort();
    const request = new AbortController();
    activeLoad.current = request;
    if (!quiet) setLoading(true);
    try {
      const [sessionResponse, groupResponse, ticketResponse, scopeResponse] = await Promise.all([
        api.get<{ sessions: Session[] }>("/learning/sessions", { signal: request.signal }),
        api.get<{ groups: StudentGroup[] }>("/auth/lecturer/classes/questions", {
          params: sessionId ? { session: sessionId } : undefined,
          signal: request.signal,
        }),
        api.get<{ items: Ticket[] }>("/chatbot/inbox", { signal: request.signal }),
        scopedQuestions ? api.get<{ items: string[] }>("/giang-vien/dashboard/confusion/question-ids", {
          params: { classId: classId || undefined, session: sessionId || undefined,
            courseId: courseId || undefined, topic: topic || undefined },
          signal: request.signal,
        }) : undefined,
      ]);
      if (request.signal.aborted) return;
      const availableSessions = sessionResponse.data.sessions ?? [];
      const nextGroups = groupResponse.data.groups ?? [];
      const nextTickets = ticketResponse.data.items ?? [];
      setSessions(availableSessions);
      setGroups(nextGroups);
      setQuestionScope(scopeResponse ? { key: scopeKey, ids: new Set(scopeResponse.data.items) } : undefined);
      setTickets(nextTickets);
      setSelectedGroupId((current) => nextGroups.some((group) => group.id === current) ? current : nextGroups[0]?.id ?? "");
      setSelectedTicketId((current) => nextTickets.some((ticket) => ticket.id === current) ? current : nextTickets.find((ticket) => ticket.status !== "ANSWERED")?.id ?? nextTickets[0]?.id ?? "");
      setError(null);
    } catch {
      if (!quiet && !request.signal.aborted) setError("load");
    } finally {
      if (activeLoad.current === request) {
        activeLoad.current = null;
        if (!quiet) setLoading(false);
      }
    }
  }, [sessionId, classId, courseId, topic, scopeKey, scopedQuestions]);

  useEffect(() => {
    const request = new AbortController();
    api.get<{ classes: LecturerClass[] }>("/auth/lecturer/classes", { signal: request.signal })
      .then(({ data }) => setLecturerClasses(data.classes))
      .catch(() => {
        // Sessions, questions and tickets still identify classes if this request fails.
      });
    return () => request.abort();
  }, []);

  useEffect(() => {
    const initial = window.setTimeout(() => void loadWorkspace(), 0);
    const refresh = () => {
      if (document.visibilityState === "visible") void loadWorkspace(true);
    };
    const timer = window.setInterval(refresh, AUTO_REFRESH_MS);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("online", refresh);
    return () => {
      window.clearTimeout(initial);
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("online", refresh);
      activeLoad.current?.abort();
      activeLoad.current = null;
    };
  }, [loadWorkspace]);

  const classOptions = new Map<string, LecturerClass>();
  for (const item of [...sessions, ...groups, ...tickets]) {
    classOptions.set(item.classId, { id: item.classId, name: item.className, classCode: item.classCode });
  }
  for (const item of lecturerClasses) classOptions.set(item.id, item);
  const classes = Array.from(classOptions.values()).sort((left, right) => left.name.localeCompare(right.name, language));
  const classSessions = classId ? sessions.filter(session => session.classId === classId) : sessions;
  const classGroups = useMemo(() => {
    const allowedSessions = recentSessionIds === null ? null : new Set(recentSessionIds.split(",").filter(Boolean).slice(0, 5));
    const matching = groups.filter(group => (!classId || group.classId === classId)
      && (sessionId || !allowedSessions || allowedSessions.has(group.sessionId)));
    if (!scopedQuestions) return matching;
    if (questionScope?.key !== scopeKey) return [];
    return matching.flatMap(group => {
      const questions = group.questions.filter(question => questionScope.ids.has(question.id));
      return questions.length ? [{ ...group, questions, questionCount: questions.length }] : [];
    });
  }, [groups, classId, recentSessionIds, sessionId, questionScope, scopeKey, scopedQuestions]);
  const classTickets = classId ? tickets.filter(ticket => ticket.classId === classId) : tickets;
  const visibleGroups = classGroups.filter(group => groupFilter === "all" || Boolean(group.answer) === (groupFilter === "answered"));
  const visibleTickets = showOpenTickets ? classTickets.filter(ticket => ticket.status !== "ANSWERED") : classTickets;
  const selectedGroup = visibleGroups.find(group => group.id === selectedGroupId) ?? visibleGroups[0];
  const selectedTicket = visibleTickets.find(ticket => ticket.id === selectedTicketId) ?? visibleTickets[0];
  const answerDraft = groupDraft && groupDraft.id === selectedGroup?.id ? groupDraft.text : selectedGroup?.answer?.text ?? "";
  const ticketDraft = botDraft && botDraft.id === selectedTicket?.id ? botDraft.text : selectedTicket?.answer ?? "";
  const pendingGroups = classGroups.filter((group) => !group.answer).length;
  const answeredGroups = classGroups.length - pendingGroups;
  const openTickets = classTickets.filter((ticket) => ticket.status !== "ANSWERED").length;
  const questionCount = classGroups.reduce((count, group) => count + group.questionCount, 0);

  const metrics = [
    { id: "all", label: t("Tổng câu hỏi sinh viên", "Total student questions"), count: questionCount, Icon: MessageSquareText },
    { id: "pending", label: t("Đang chờ phản hồi", "Awaiting reply"), count: pendingGroups, Icon: Clock3 },
    { id: "answered", label: t("Đã phản hồi", "Answered"), count: answeredGroups, Icon: CheckCircle2 },
    { id: "open", label: t("ClassBot chuyển tiếp", "Forwarded by ClassBot"), count: openTickets, Icon: Bot },
  ] as const;
  const selectedMetric = activeTab === "students" ? groupFilter : showOpenTickets ? "open" : null;

  function selectMetric(metric: Metric) {
    setNotice(null);
    changeQuery({ tab: metric === "open" ? "bot" : null, status: metric === "all" ? null : metric });
  }

  const selectGroup = (group: StudentGroup) => {
    setSelectedGroupId(group.id);
    setNotice(null);
  };

  const selectTicket = (ticket: Ticket) => {
    setSelectedTicketId(ticket.id);
    setNotice(null);
  };

  const sendGroupAnswer = async () => {
    if (!selectedGroup || !answerDraft.trim() || sending) return;
    setSending(true);
    setError(null);
    try {
      const response = await aiFetch("/api/v1/answers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          representative_id: selectedGroup.representativeId,
          representative_text: selectedGroup.title,
          total_count: selectedGroup.questionCount,
          answer_text: answerDraft.trim(),
        }),
      }, selectedGroup.sessionId);
      if (!response.ok) throw new Error(String(response.status));
      const answeredAt = new Date().toISOString();
      setGroups((current) => current.map((group) => group.id === selectedGroup.id
        ? { ...group, answer: { id: group.answer?.id ?? group.id, text: answerDraft.trim(), answeredAt } }
        : group));
      setNotice("group");
      void loadWorkspace(true);
    } catch {
      setError("group");
    } finally {
      setSending(false);
    }
  };

  const sendTicketAnswer = async () => {
    if (!selectedTicket || !ticketDraft.trim() || sending || selectedTicket.status === "ANSWERED") return;
    setSending(true);
    setError(null);
    try {
      await api.post(`/chatbot/inbox/${encodeURIComponent(selectedTicket.id)}/reply`, { answer: ticketDraft.trim() });
      setTickets((current) => current.map((ticket) => ticket.id === selectedTicket.id
        ? { ...ticket, status: "ANSWERED", answer: ticketDraft.trim() }
        : ticket));
      setNotice("ticket");
      void loadWorkspace(true);
    } catch {
      setError("ticket");
    } finally {
      setSending(false);
    }
  };

  return <main className={styles.page}>
    <header className={styles.intro}>
      <div>
        <h1>{t("Q&A & Phản hồi", "Q&A & replies")}</h1>
        <p>{t("Theo dõi câu hỏi của sinh viên, phản hồi theo nhóm và xử lý các yêu cầu được ClassBot chuyển tiếp.", "Review student questions, reply to groups and handle requests forwarded by ClassBot.")}</p>
      </div>
      <span className={styles.refreshHint}><RefreshCw size={14} /> {t("Tự làm mới mỗi 30 giây", "Refreshes every 30 seconds")}</span>
    </header>

    <section className={styles.metrics + " " + metricStyles.grid} aria-label={t("Tổng quan hỏi đáp", "Q&A overview")}>
      {metrics.map(({ id, label, count, Icon }) => (
        <button key={id} type="button" className={styles.metricCard + " " + metricStyles.card} data-metric={id}
          aria-pressed={selectedMetric === id} aria-controls="lecturer-qa-results" onClick={() => selectMetric(id)}>
          <Icon size={19} className={metricStyles.icon} aria-hidden="true" />
          <span className={metricStyles.label}>{label}</span>
          <strong className={metricStyles.value}>{count}</strong>
        </button>
      ))}
    </section>

    <section className={styles.toolbar}>
      <div className={styles.tabs} role="tablist" aria-label={t("Nội dung hỏi đáp", "Q&A views")}>
        <button type="button" role="tab" aria-selected={activeTab === "students"}
          className={activeTab === "students" ? styles.tabActive : styles.tab}
          onClick={() => changeQuery({ tab: null, status: null })}>{t("Nhóm câu hỏi sinh viên", "Student question groups")} <span>{classGroups.length}</span></button>
        <button type="button" role="tab" aria-selected={activeTab === "bot"}
          className={activeTab === "bot" ? styles.tabActive : styles.tab}
          onClick={() => changeQuery({ tab: "bot", status: null })}>{t("ClassBot chuyển tiếp", "Forwarded by ClassBot")} <span>{openTickets}</span></button>
      </div>
      <div className={styles.toolbarActions}>
        <label className={styles.sessionPicker}>
          <span>{t("Lớp học", "Class")}</span>
          <select value={classId} onChange={(event) => {
            setNotice(null);
            changeQuery({ classId: event.target.value || null, session: null, sessions: null, courseId: null, topic: null });
          }}>
            <option value="">{t("Tất cả lớp học", "All classes")}</option>
            {classes.map(item => <option key={item.id} value={item.id}>
              {[item.classCode, item.name].filter(Boolean).join(" · ")}
            </option>)}
          </select>
        </label>
        <label className={styles.sessionPicker}>
          <span>{t("Buổi học", "Session")}</span>
          <select value={sessionId || (recentSessionIds !== null ? "last5" : "")} disabled={!classSessions.length} onChange={(event) =>
            changeQuery({ session: event.target.value || null, sessions: null, topic: null })}>
            <option value="">{t("Tất cả buổi học", "All sessions")}</option>
            {recentSessionIds !== null && <option value="last5" disabled>{t("5 buổi gần nhất", "Last 5 sessions")}</option>}
            {classSessions.map((session) => <option key={session.id} value={session.id}>
              {[session.classCode, session.className, session.title !== session.className ? session.title : "", formatTime(session.startsAt, language)]
                .filter(Boolean).join(" · ")}
            </option>)}
          </select>
        </label>
        {scopedQuestions && <button type="button" className={styles.refreshButton}
          onClick={() => changeQuery({ courseId: null, topic: null })}>
          {t("Bỏ lọc từ bản đồ nhiệt", "Clear heatmap filter")}
        </button>}
        <button type="button" className={styles.refreshButton} onClick={() => void loadWorkspace()} disabled={loading}>
          <RefreshCw size={15} className={loading ? styles.spinning : undefined} /> {t("Làm mới", "Refresh")}
        </button>
      </div>
    </section>

    {error && <p className={styles.error} role="alert">{errors[error]}</p>}

    {activeTab === "students" ? <section id="lecturer-qa-results" className={styles.workspace}>
      <aside className={styles.listPanel} aria-label={t("Nhóm câu hỏi sinh viên", "Student question groups")}>
        <div className={styles.panelTitle}><div><span className={styles.eyebrow}>{t("DANH SÁCH", "LIST")}</span><h2>{t("Nhóm câu hỏi sinh viên", "Student question groups")}</h2></div><Users size={18} /></div>
        <div className={styles.listMeta}>{pendingGroups} {t("nhóm chờ phản hồi", "pending groups")} · {answeredGroups} {t("nhóm đã phản hồi", "answered groups")}</div>
        <div className={styles.itemList}>
          {loading ? <div className={styles.empty}><Loader2 className={styles.spinning} /> {t("Đang tải câu hỏi…", "Loading questions…")}</div>
            : visibleGroups.length ? visibleGroups.map((group, index) => <button key={group.id} type="button"
              className={selectedGroup?.id === group.id ? styles.listItemActive : styles.listItem} onClick={() => selectGroup(group)}>
              <strong>{t("Nhóm", "Group")} #{index + 1}: {group.title}</strong>
              <span><Users size={12} /> {group.studentCount} {t("sinh viên", "students")} · {group.questionCount} {t("câu hỏi", "questions")}</span>
              <em className={group.answer ? styles.answeredBadge : styles.pendingBadge}>{group.answer ? t("Đã phản hồi", "Answered") : t("Đang chờ", "Pending")}</em>
            </button>) : <div className={styles.empty}><MessageSquareText size={25} /><strong>{groupFilter === "all" ? t("Chưa có câu hỏi sinh viên", "No student questions") : t("Không có nhóm phù hợp", "No matching groups")}</strong><span>{t("Câu hỏi mới sẽ tự xuất hiện tại đây.", "New questions will appear here automatically.")}</span></div>}
        </div>
      </aside>

      <section className={styles.detailPanel} aria-live="polite">
        {selectedGroup ? <>
          <header className={styles.detailHeader}><div><span className={styles.eyebrow}>{selectedGroup.className} · {selectedGroup.sessionTitle}</span><h2>{selectedGroup.title}</h2></div>
            <span className={selectedGroup.answer ? styles.answeredBadge : styles.pendingBadge}>{selectedGroup.answer ? <CheckCircle2 size={13} /> : <Clock3 size={13} />}{selectedGroup.answer ? t("Đã phản hồi", "Answered") : t("Đang chờ phản hồi", "Awaiting reply")}</span></header>
          <p className={styles.questionsLabel}>{t("Các câu hỏi từ sinh viên", "Student questions")} ({selectedGroup.questions.length})</p>
          <div className={styles.questionList}>{selectedGroup.questions.map((question, index) => <article className={styles.questionCard} key={question.id}>
            <span>{index + 1}</span><div><p>{question.text}</p><time dateTime={question.createdAt ?? undefined}>{formatTime(question.createdAt, language)}</time></div>
          </article>)}</div>
          {selectedGroup.answer && <section className={styles.answerBlock}><CheckCircle2 size={16} /><div><strong>{t("Phản hồi đã gửi", "Reply sent")}</strong><p>{selectedGroup.answer.text}</p><time>{formatTime(selectedGroup.answer.answeredAt, language)}</time></div></section>}
          <label className={styles.composer}><span>{t("Phản hồi đến toàn bộ nhóm", "Reply to the entire group")}</span><textarea value={answerDraft} onChange={(event) => setGroupDraft({ id: selectedGroup.id, text: event.target.value })} maxLength={4000} rows={4}
            placeholder={t("Nhập phản hồi cho các sinh viên trong nhóm…", "Write a reply to the students in the group…")} /></label>
          <RoomQuestionTranslation key={selectedGroup.id} value={answerDraft} limit={4000} disabled={sending} bidirectional t={t}
            onApply={(_source, text) => setGroupDraft({ id: selectedGroup.id, text })} />
          <footer className={styles.composerFooter}><span>{notice ? notices[notice] : t("Phản hồi sẽ gửi đến " + selectedGroup.studentCount + " sinh viên.", "The reply will be sent to " + selectedGroup.studentCount + " students.")}</span>
            <button type="button" className={styles.sendButton} onClick={() => void sendGroupAnswer()} disabled={!answerDraft.trim() || sending}>{sending ? <Loader2 size={15} className={styles.spinning} /> : <Send size={15} />} {t("Gửi phản hồi", "Send reply")}</button></footer>
        </> : <div className={styles.emptyDetail}><MessageSquareText size={32} /><h2>{t("Chọn một nhóm câu hỏi", "Select a question group")}</h2><p>{t("Câu hỏi của sinh viên sẽ được cập nhật tự động mỗi 30 giây.", "Student questions refresh automatically every 30 seconds.")}</p></div>}
      </section>
    </section> : <section id="lecturer-qa-results" className={styles.workspace}>
      <aside className={styles.listPanel} aria-label={t("Câu hỏi được ClassBot chuyển tiếp", "Questions forwarded by ClassBot")}>
        <div className={styles.panelTitle}><div><span className={styles.eyebrow}>CLASSBOT</span><h2>{t("Yêu cầu chuyển tiếp", "Forwarded requests")}</h2></div><Bot size={18} /></div>
        <div className={styles.listMeta}>{openTickets} {t("yêu cầu đang chờ xử lý", "pending requests")}</div>
        <div className={styles.itemList}>{loading ? <div className={styles.empty}><Loader2 className={styles.spinning} /> {t("Đang tải…", "Loading…")}</div>
          : visibleTickets.length ? visibleTickets.map((ticket) => <button key={ticket.id} type="button" className={selectedTicket?.id === ticket.id ? styles.listItemActive : styles.listItem} onClick={() => selectTicket(ticket)}>
            <strong>{ticket.question}</strong><span>{ticket.className}</span><em className={ticket.status === "ANSWERED" ? styles.answeredBadge : styles.botBadge}>{ticket.status === "ANSWERED" ? t("Đã trả lời", "Answered") : t("Cần phản hồi", "Needs a reply")}</em>
          </button>) : <div className={styles.empty}><Bot size={25} /><strong>{showOpenTickets ? t("Không có yêu cầu chờ xử lý", "No open requests") : t("Chưa có yêu cầu chuyển tiếp", "No forwarded requests")}</strong><span>{t("ClassBot sẽ báo ngay khi sinh viên cần giảng viên hỗ trợ.", "ClassBot will notify you when a student needs help.")}</span></div>}</div>
      </aside>
      <section className={styles.detailPanel} aria-live="polite">
        {selectedTicket ? <><header className={styles.detailHeader}><div><span className={styles.eyebrow}>{selectedTicket.className}</span><h2>{t("Câu hỏi được ClassBot chuyển tiếp", "Questions forwarded by ClassBot")}</h2></div><span className={selectedTicket.status === "ANSWERED" ? styles.answeredBadge : styles.botBadge}><Bot size={13} />{selectedTicket.status === "ANSWERED" ? t("Đã trả lời", "Answered") : t("Cần phản hồi", "Needs a reply")}</span></header>
          <article className={styles.forwardedQuestion}><strong>{t("Câu hỏi của sinh viên", "Student question")}</strong><p>{selectedTicket.question}</p></article>
          {selectedTicket.answer && <section className={styles.answerBlock}><CheckCircle2 size={16} /><div><strong>{t("Phản hồi đã gửi", "Reply sent")}</strong><p>{selectedTicket.answer}</p></div></section>}
          {selectedTicket.status !== "ANSWERED" && <><label className={styles.composer}><span>{t("Trả lời qua ClassBot", "Reply through ClassBot")}</span><textarea value={ticketDraft} onChange={(event) => setBotDraft({ id: selectedTicket.id, text: event.target.value })} maxLength={8000} rows={4} placeholder={t("Nhập câu trả lời cho sinh viên…", "Write a reply for the student…")} /></label>
            <footer className={styles.composerFooter}><span>{notice ? notices[notice] : t("Sinh viên sẽ nhận được thông báo sau khi bạn gửi.", "The student will receive a notification when you send the reply.")}</span><button type="button" className={styles.sendButton} onClick={() => void sendTicketAnswer()} disabled={!ticketDraft.trim() || sending}>{sending ? <Loader2 size={15} className={styles.spinning} /> : <Send size={15} />} {t("Gửi qua ClassBot", "Send through ClassBot")}</button></footer></>}
        </> : <div className={styles.emptyDetail}><Bot size={32} /><h2>{t("Chọn một yêu cầu ClassBot", "Select a ClassBot request")}</h2><p>{t("Yêu cầu mới sẽ tự xuất hiện và có thông báo trên chatbox.", "New requests appear automatically and trigger a chat notification.")}</p></div>}
      </section>
    </section>}
  </main>;
}
