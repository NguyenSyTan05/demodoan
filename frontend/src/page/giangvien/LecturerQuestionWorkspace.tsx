"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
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
import styles from "./lecturer-question-workspace.module.css";

type Session = {
  id: string;
  title: string;
  className: string;
  status: "upcoming" | "live" | "ended";
};

type StudentQuestion = { id: string; text: string; createdAt: string | null };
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
  className: string;
  question: string;
  status: "OPEN" | "IN_PROGRESS" | "ANSWERED";
  answer: string | null;
};

type Tab = "students" | "bot";

const AUTO_REFRESH_MS = 30_000;

function formatTime(value: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return "Chưa có thời gian";
  return new Intl.DateTimeFormat("vi-VN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Ho_Chi_Minh",
  }).format(new Date(value));
}

async function responseMessage(error: unknown, fallback: string) {
  if (typeof error === "object" && error && "response" in error) {
    const response = (error as { response?: { data?: { message?: unknown } } }).response;
    if (typeof response?.data?.message === "string") return response.data.message;
  }
  return fallback;
}

export default function LecturerQuestionWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const sessionId = searchParams.get("session") || "";
  const activeTab: Tab = searchParams.get("tab") === "bot" ? "bot" : "students";
  const [sessions, setSessions] = useState<Session[]>([]);
  const [groups, setGroups] = useState<StudentGroup[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [selectedGroupId, setSelectedGroupId] = useState("");
  const [selectedTicketId, setSelectedTicketId] = useState("");
  const [answerDraft, setAnswerDraft] = useState("");
  const [ticketDraft, setTicketDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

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
    if (!quiet) setLoading(true);
    try {
      const [sessionResponse, groupResponse, ticketResponse] = await Promise.all([
        api.get<{ sessions: Session[] }>("/learning/sessions"),
        api.get<{ groups: StudentGroup[] }>("/auth/lecturer/classes/questions", {
          params: sessionId ? { session: sessionId } : undefined,
        }),
        api.get<{ items: Ticket[] }>("/chatbot/inbox"),
      ]);
      const availableSessions = sessionResponse.data.sessions ?? [];
      const nextGroups = groupResponse.data.groups ?? [];
      const nextTickets = ticketResponse.data.items ?? [];
      setSessions(availableSessions);
      setGroups(nextGroups);
      setTickets(nextTickets);
      setSelectedGroupId((current) => nextGroups.some((group) => group.id === current) ? current : nextGroups[0]?.id ?? "");
      setSelectedTicketId((current) => nextTickets.some((ticket) => ticket.id === current) ? current : nextTickets.find((ticket) => ticket.status !== "ANSWERED")?.id ?? nextTickets[0]?.id ?? "");
      setError("");

      if (!sessionId && availableSessions.length) {
        const defaultSession = availableSessions.find((session) => session.status === "live") ?? availableSessions[0];
        changeQuery({ session: defaultSession.id });
      }
    } catch (loadError: unknown) {
      if (!quiet) setError(await responseMessage(loadError, "Không thể tải dữ liệu hỏi đáp. Vui lòng thử lại."));
    } finally {
      if (!quiet) setLoading(false);
    }
  }, [changeQuery, sessionId]);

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
    };
  }, [loadWorkspace]);

  const selectedGroup = groups.find((group) => group.id === selectedGroupId) ?? null;
  const selectedTicket = tickets.find((ticket) => ticket.id === selectedTicketId) ?? null;
  const pendingGroups = groups.filter((group) => !group.answer).length;
  const answeredGroups = groups.length - pendingGroups;
  const openTickets = tickets.filter((ticket) => ticket.status !== "ANSWERED").length;
  const questionCount = useMemo(() => groups.reduce((count, group) => count + group.questionCount, 0), [groups]);

  const selectGroup = (group: StudentGroup) => {
    setSelectedGroupId(group.id);
    setAnswerDraft(group.answer?.text ?? "");
    setNotice("");
  };

  const selectTicket = (ticket: Ticket) => {
    setSelectedTicketId(ticket.id);
    setTicketDraft(ticket.answer ?? "");
    setNotice("");
  };

  const sendGroupAnswer = async () => {
    if (!selectedGroup || !answerDraft.trim() || sending) return;
    setSending(true);
    setError("");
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
      if (!response.ok) throw new Error("Không thể gửi phản hồi cho nhóm câu hỏi.");
      const answeredAt = new Date().toISOString();
      setGroups((current) => current.map((group) => group.id === selectedGroup.id
        ? { ...group, answer: { id: group.answer?.id ?? group.id, text: answerDraft.trim(), answeredAt } }
        : group));
      setNotice("Đã gửi phản hồi đến các sinh viên trong nhóm.");
      void loadWorkspace(true);
    } catch (sendError: unknown) {
      setError(sendError instanceof Error ? sendError.message : "Không thể gửi phản hồi cho nhóm câu hỏi.");
    } finally {
      setSending(false);
    }
  };

  const sendTicketAnswer = async () => {
    if (!selectedTicket || !ticketDraft.trim() || sending || selectedTicket.status === "ANSWERED") return;
    setSending(true);
    setError("");
    try {
      await api.post(`/chatbot/inbox/${encodeURIComponent(selectedTicket.id)}/reply`, { answer: ticketDraft.trim() });
      setTickets((current) => current.map((ticket) => ticket.id === selectedTicket.id
        ? { ...ticket, status: "ANSWERED", answer: ticketDraft.trim() }
        : ticket));
      setNotice("Đã trả lời và gửi thông báo cho sinh viên.");
      void loadWorkspace(true);
    } catch (sendError: unknown) {
      setError(await responseMessage(sendError, "Không thể trả lời câu hỏi từ ClassBot."));
    } finally {
      setSending(false);
    }
  };

  return <main className={styles.page}>
    <header className={styles.intro}>
      <div>
        <span className={styles.eyebrow}>GIẢNG VIÊN</span>
        <h1>Q&amp;A &amp; Phản hồi</h1>
        <p>Theo dõi câu hỏi của sinh viên, phản hồi theo nhóm và xử lý các yêu cầu được ClassBot chuyển tiếp.</p>
      </div>
      <span className={styles.refreshHint}><RefreshCw size={14} /> Tự làm mới mỗi 30 giây</span>
    </header>

    <section className={styles.metrics} aria-label="Tổng quan hỏi đáp">
      <article className={styles.metricCard}><MessageSquareText size={19} /><span>Tổng câu hỏi sinh viên</span><strong>{questionCount}</strong></article>
      <article className={styles.metricCard}><Clock3 size={19} /><span>Đang chờ phản hồi</span><strong className={styles.pendingNumber}>{pendingGroups}</strong></article>
      <article className={styles.metricCard}><CheckCircle2 size={19} /><span>Đã phản hồi</span><strong className={styles.answeredNumber}>{answeredGroups}</strong></article>
      <article className={styles.metricCard}><Bot size={19} /><span>ClassBot chuyển tiếp</span><strong className={styles.botNumber}>{openTickets}</strong></article>
    </section>

    <section className={styles.toolbar}>
      <div className={styles.tabs} role="tablist" aria-label="Nội dung hỏi đáp">
        <button type="button" role="tab" aria-selected={activeTab === "students"}
          className={activeTab === "students" ? styles.tabActive : styles.tab}
          onClick={() => changeQuery({ tab: null })}>Nhóm câu hỏi sinh viên <span>{groups.length}</span></button>
        <button type="button" role="tab" aria-selected={activeTab === "bot"}
          className={activeTab === "bot" ? styles.tabActive : styles.tab}
          onClick={() => changeQuery({ tab: "bot" })}>ClassBot chuyển tiếp <span>{openTickets}</span></button>
      </div>
      <div className={styles.toolbarActions}>
        <label className={styles.sessionPicker}>
          <span>Buổi học</span>
          <select value={sessionId} disabled={!sessions.length} onChange={(event) => changeQuery({ session: event.target.value || null })}>
            {!sessions.length && <option value="">Chưa có buổi học</option>}
            {sessions.map((session) => <option key={session.id} value={session.id}>{session.className} · {session.title}</option>)}
          </select>
        </label>
        <button type="button" className={styles.refreshButton} onClick={() => void loadWorkspace()} disabled={loading}>
          <RefreshCw size={15} className={loading ? styles.spinning : undefined} /> Làm mới
        </button>
      </div>
    </section>

    {error && <p className={styles.error} role="alert">{error}</p>}

    {activeTab === "students" ? <section className={styles.workspace}>
      <aside className={styles.listPanel} aria-label="Nhóm câu hỏi sinh viên">
        <div className={styles.panelTitle}><div><span className={styles.eyebrow}>DANH SÁCH</span><h2>Nhóm câu hỏi sinh viên</h2></div><Users size={18} /></div>
        <div className={styles.listMeta}>{pendingGroups} nhóm chờ phản hồi · {answeredGroups} nhóm đã phản hồi</div>
        <div className={styles.itemList}>
          {loading ? <div className={styles.empty}><Loader2 className={styles.spinning} /> Đang tải câu hỏi…</div>
            : groups.length ? groups.map((group, index) => <button key={group.id} type="button"
              className={selectedGroup?.id === group.id ? styles.listItemActive : styles.listItem} onClick={() => selectGroup(group)}>
              <strong>Nhóm #{index + 1}: {group.title}</strong>
              <span><Users size={12} /> {group.studentCount} sinh viên · {group.questionCount} câu hỏi</span>
              <em className={group.answer ? styles.answeredBadge : styles.pendingBadge}>{group.answer ? "Đã phản hồi" : "Đang chờ"}</em>
            </button>) : <div className={styles.empty}><MessageSquareText size={25} /><strong>Chưa có câu hỏi sinh viên</strong><span>Câu hỏi mới sẽ tự xuất hiện tại đây.</span></div>}
        </div>
      </aside>

      <section className={styles.detailPanel} aria-live="polite">
        {selectedGroup ? <>
          <header className={styles.detailHeader}><div><span className={styles.eyebrow}>{selectedGroup.className} · {selectedGroup.sessionTitle}</span><h2>{selectedGroup.title}</h2></div>
            <span className={selectedGroup.answer ? styles.answeredBadge : styles.pendingBadge}>{selectedGroup.answer ? <CheckCircle2 size={13} /> : <Clock3 size={13} />}{selectedGroup.answer ? "Đã phản hồi" : "Đang chờ phản hồi"}</span></header>
          <p className={styles.questionsLabel}>Các câu hỏi từ sinh viên ({selectedGroup.questions.length})</p>
          <div className={styles.questionList}>{selectedGroup.questions.map((question, index) => <article className={styles.questionCard} key={question.id}>
            <span>{index + 1}</span><div><p>{question.text}</p><time dateTime={question.createdAt ?? undefined}>{formatTime(question.createdAt)}</time></div>
          </article>)}</div>
          {selectedGroup.answer && <section className={styles.answerBlock}><CheckCircle2 size={16} /><div><strong>Phản hồi đã gửi</strong><p>{selectedGroup.answer.text}</p><time>{formatTime(selectedGroup.answer.answeredAt)}</time></div></section>}
          <label className={styles.composer}><span>Phản hồi đến toàn bộ nhóm</span><textarea value={answerDraft} onChange={(event) => setAnswerDraft(event.target.value)} maxLength={4000} rows={4}
            placeholder="Nhập phản hồi cho các sinh viên trong nhóm…" /></label>
          <footer className={styles.composerFooter}><span>{notice || `Phản hồi sẽ gửi đến ${selectedGroup.studentCount} sinh viên.`}</span>
            <button type="button" className={styles.sendButton} onClick={() => void sendGroupAnswer()} disabled={!answerDraft.trim() || sending}>{sending ? <Loader2 size={15} className={styles.spinning} /> : <Send size={15} />} Gửi phản hồi</button></footer>
        </> : <div className={styles.emptyDetail}><MessageSquareText size={32} /><h2>Chọn một nhóm câu hỏi</h2><p>Câu hỏi của sinh viên sẽ được cập nhật tự động mỗi 30 giây.</p></div>}
      </section>
    </section> : <section className={styles.workspace}>
      <aside className={styles.listPanel} aria-label="Câu hỏi được ClassBot chuyển tiếp">
        <div className={styles.panelTitle}><div><span className={styles.eyebrow}>CLASSBOT</span><h2>Yêu cầu chuyển tiếp</h2></div><Bot size={18} /></div>
        <div className={styles.listMeta}>{openTickets} yêu cầu đang chờ xử lý</div>
        <div className={styles.itemList}>{loading ? <div className={styles.empty}><Loader2 className={styles.spinning} /> Đang tải…</div>
          : tickets.length ? tickets.map((ticket) => <button key={ticket.id} type="button" className={selectedTicket?.id === ticket.id ? styles.listItemActive : styles.listItem} onClick={() => selectTicket(ticket)}>
            <strong>{ticket.question}</strong><span>{ticket.className}</span><em className={ticket.status === "ANSWERED" ? styles.answeredBadge : styles.botBadge}>{ticket.status === "ANSWERED" ? "Đã trả lời" : "Cần phản hồi"}</em>
          </button>) : <div className={styles.empty}><Bot size={25} /><strong>Chưa có yêu cầu chuyển tiếp</strong><span>ClassBot sẽ báo ngay khi sinh viên cần giảng viên hỗ trợ.</span></div>}</div>
      </aside>
      <section className={styles.detailPanel} aria-live="polite">
        {selectedTicket ? <><header className={styles.detailHeader}><div><span className={styles.eyebrow}>{selectedTicket.className}</span><h2>Câu hỏi được ClassBot chuyển tiếp</h2></div><span className={selectedTicket.status === "ANSWERED" ? styles.answeredBadge : styles.botBadge}><Bot size={13} />{selectedTicket.status === "ANSWERED" ? "Đã trả lời" : "Cần phản hồi"}</span></header>
          <article className={styles.forwardedQuestion}><strong>Câu hỏi của sinh viên</strong><p>{selectedTicket.question}</p></article>
          {selectedTicket.answer && <section className={styles.answerBlock}><CheckCircle2 size={16} /><div><strong>Phản hồi đã gửi</strong><p>{selectedTicket.answer}</p></div></section>}
          {selectedTicket.status !== "ANSWERED" && <><label className={styles.composer}><span>Trả lời qua ClassBot</span><textarea value={ticketDraft} onChange={(event) => setTicketDraft(event.target.value)} maxLength={8000} rows={4} placeholder="Nhập câu trả lời cho sinh viên…" /></label>
            <footer className={styles.composerFooter}><span>{notice || "Sinh viên sẽ nhận được thông báo sau khi bạn gửi."}</span><button type="button" className={styles.sendButton} onClick={() => void sendTicketAnswer()} disabled={!ticketDraft.trim() || sending}>{sending ? <Loader2 size={15} className={styles.spinning} /> : <Send size={15} />} Gửi qua ClassBot</button></footer></>}
        </> : <div className={styles.emptyDetail}><Bot size={32} /><h2>Chọn một yêu cầu ClassBot</h2><p>Yêu cầu mới sẽ tự xuất hiện và có thông báo trên chatbox.</p></div>}
      </section>
    </section>}
  </main>;
}
