"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Bot,
  CheckCircle2,
  ChevronRight,
  ClipboardCheck,
  Loader2,
  MessageSquareText,
  RefreshCw,
  Send,
  Sparkles,
  Users,
} from "lucide-react";
import api from "@/services/api";
import { aiFetch } from "@/lib/ai";
import styles from "./lecturer-qna-workspace.module.css";

type Session = {
  id: string;
  title: string;
  className: string;
  startsAt: string;
  status: "upcoming" | "live" | "ended";
};

type Question = {
  id: string;
  text: string;
  timestamp: string;
};

type Cluster = {
  cluster_id: number;
  representative_id: string;
  representative_text: string;
  total_count: number;
  mean_similarity: number;
  questions: Question[];
};

type Answer = {
  representative_id: string;
  answer_text: string;
  answered_at: string;
};

type RagSuggestion = {
  answer: string;
  confidence: number;
  citations: { label: string; excerpt: string }[];
};

type Tab = "groups" | "bot";

const isForwarded = (cluster: Cluster) =>
  cluster.questions.some((question) =>
    question.text.startsWith("[Cần GV giải đáp]"),
  );

const displayQuestion = (text: string) =>
  text.replace(/^\[Cần GV giải đáp\]\s*/u, "");

const errorText = async (response: Response, fallback: string) => {
  try {
    const payload = await response.json();
    if (typeof payload?.detail === "string") return payload.detail;
    if (typeof payload?.detail?.message === "string") return payload.detail.message;
  } catch {
    // The endpoint did not return a JSON error body.
  }
  return fallback;
};

export default function LecturerQnaWorkspace() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const sessionId = searchParams.get("session") || "";
  const activeTab: Tab = searchParams.get("tab") === "bot" ? "bot" : "groups";
  const showAnsweredOnly = searchParams.get("view") === "answers";
  const [sessions, setSessions] = useState<Session[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(true);
  const [clusters, setClusters] = useState<Cluster[]>([]);
  const [answers, setAnswers] = useState<Record<string, Answer>>({});
  const [selectedId, setSelectedId] = useState<string>("");
  const [draft, setDraft] = useState("");
  const [suggestion, setSuggestion] = useState<{
    representativeId: string;
    value: RagSuggestion;
  } | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSuggesting, setIsSuggesting] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const changeQuery = useCallback((changes: Record<string, string | null>) => {
    const next = new URLSearchParams(searchParams.toString());
    Object.entries(changes).forEach(([key, value]) => {
      if (value) next.set(key, value);
      else next.delete(key);
    });
    router.replace(`/giangvien/qna?${next.toString()}`);
  }, [router, searchParams]);

  useEffect(() => {
    let active = true;
    api
      .get<{ sessions: Session[] }>("/learning/sessions")
      .then(({ data }) => {
        if (!active) return;
        const available = data.sessions ?? [];
        setSessions(available);
        if (!sessionId && available.length) {
          const defaultSession =
            available.find((session) => session.status === "live") ?? available[0];
          changeQuery({ session: defaultSession.id });
        }
      })
      .catch(() => {
        if (active) setError("Không thể tải danh sách buổi học.");
      })
      .finally(() => {
        if (active) setSessionsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [changeQuery, sessionId]);

  const loadWorkspace = useCallback(async () => {
    if (!sessionId) {
      setClusters([]);
      setAnswers({});
      return;
    }
    setIsLoading(true);
    setError("");
    try {
      const [questionsResponse, answersResponse] = await Promise.all([
        aiFetch("/api/v1/questions"),
        aiFetch("/api/v1/answers"),
      ]);
      if (!questionsResponse.ok) {
        throw new Error(await errorText(questionsResponse, "Không thể tải câu hỏi sinh viên."));
      }

      const questionsPayload = (await questionsResponse.json()).questions as Question[];
      if (answersResponse.ok) {
        const answerPayload = (await answersResponse.json()).answers as Answer[];
        setAnswers(Object.fromEntries(answerPayload.map((answer) => [answer.representative_id, answer])));
      } else {
        setAnswers({});
      }

      if (!questionsPayload.length) {
        setClusters([]);
        setSelectedId("");
        return;
      }

      const aggregateResponse = await aiFetch("/api/v1/questions/aggregate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ questions: questionsPayload }),
      });
      if (!aggregateResponse.ok) {
        throw new Error(await errorText(aggregateResponse, "AI chưa thể gom nhóm câu hỏi."));
      }
      const result = await aggregateResponse.json() as { clusters?: Cluster[] };
      const nextClusters = result.clusters ?? [];
      setClusters(nextClusters);
      setSelectedId((current) =>
        nextClusters.some((cluster) => cluster.representative_id === current)
          ? current
          : nextClusters[0]?.representative_id ?? "",
      );
    } catch (loadError: unknown) {
      setClusters([]);
      setError(loadError instanceof Error ? loadError.message : "Không thể tải Chat and Q&A.");
    } finally {
      setIsLoading(false);
    }
  }, [sessionId]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadWorkspace(), 0);
    return () => window.clearTimeout(timer);
  }, [loadWorkspace]);

  const forwardedClusters = useMemo(
    () => clusters.filter(isForwarded),
    [clusters],
  );
  const tabClusters = activeTab === "bot" ? forwardedClusters : clusters;
  const visibleClusters = showAnsweredOnly
    ? tabClusters.filter((cluster) => Boolean(answers[cluster.representative_id]))
    : tabClusters;
  const selectedCluster =
    visibleClusters.find((cluster) => cluster.representative_id === selectedId) ??
    visibleClusters[0] ??
    null;
  const selectedAnswer = selectedCluster ? answers[selectedCluster.representative_id] : undefined;
  const waitingCount = clusters.filter(
    (cluster) => !answers[cluster.representative_id],
  ).length;
  const answeredCount = Math.max(0, clusters.length - waitingCount);
  const selectedSuggestion =
    suggestion && selectedCluster &&
    suggestion.representativeId === selectedCluster.representative_id
      ? suggestion.value
      : null;

  const selectCluster = (cluster: Cluster) => {
    setSelectedId(cluster.representative_id);
    setSuggestion(null);
    setDraft(answers[cluster.representative_id]?.answer_text ?? "");
    setNotice("");
  };

  const requestSuggestion = async () => {
    if (!selectedCluster || isSuggesting) return;
    setIsSuggesting(true);
    setError("");
    try {
      const response = await aiFetch("/api/v1/chatbot/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: displayQuestion(selectedCluster.representative_text) }),
      });
      if (!response.ok) {
        throw new Error(await errorText(response, "Không thể tạo gợi ý RAG."));
      }
      const result = await response.json() as RagSuggestion;
      setSuggestion({ representativeId: selectedCluster.representative_id, value: result });
    } catch (suggestionError: unknown) {
      setError(suggestionError instanceof Error ? suggestionError.message : "Không thể tạo gợi ý RAG.");
    } finally {
      setIsSuggesting(false);
    }
  };

  const sendAnswer = async () => {
    if (!selectedCluster || !draft.trim() || isSending) return;
    setIsSending(true);
    setError("");
    try {
      const response = await aiFetch("/api/v1/answers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          representative_id: selectedCluster.representative_id,
          representative_text: selectedCluster.representative_text,
          total_count: selectedCluster.total_count,
          answer_text: draft.trim(),
        }),
      });
      if (!response.ok) {
        throw new Error(await errorText(response, "Không thể gửi câu trả lời."));
      }
      setAnswers((current) => ({
        ...current,
        [selectedCluster.representative_id]: {
          representative_id: selectedCluster.representative_id,
          answer_text: draft.trim(),
          answered_at: new Date().toISOString(),
        },
      }));
      setNotice("Đã gửi đáp án cho cả nhóm câu hỏi.");
    } catch (sendError: unknown) {
      setError(sendError instanceof Error ? sendError.message : "Không thể gửi câu trả lời.");
    } finally {
      setIsSending(false);
    }
  };

  return (
    <main className={styles.page}>
      <header className={styles.topbar}>
        <div className={styles.tabs} role="tablist" aria-label="Chat and Q&A">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "groups"}
            className={activeTab === "groups" ? styles.tabActive : styles.tab}
            onClick={() => changeQuery({ tab: "groups", view: null })}
          >
            Nhóm câu hỏi AI <span>{clusters.length}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "bot"}
            className={activeTab === "bot" ? styles.tabActive : styles.tab}
            onClick={() => changeQuery({ tab: "bot", view: null })}
          >
            ClassBot chuyển tiếp <span>{forwardedClusters.length}</span>
          </button>
        </div>
        <div className={styles.topActions}>
          <label className={styles.sessionPicker}>
            <span className={styles.srOnly}>Chọn buổi học</span>
            <select
              value={sessionId}
              disabled={sessionsLoading || !sessions.length}
              onChange={(event) => changeQuery({ session: event.target.value })}
            >
              {!sessions.length && <option>Chưa có buổi học</option>}
              {sessions.map((session) => (
                <option key={session.id} value={session.id}>
                  {session.className} · {session.title}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className={styles.refreshButton} onClick={() => void loadWorkspace()} disabled={isLoading || !sessionId}>
            <RefreshCw size={15} className={isLoading ? styles.spinning : undefined} />
            Làm mới
          </button>
        </div>
      </header>

      {error && <p className={styles.error} role="alert">{error}</p>}

      <section className={styles.workspace}>
        <aside className={styles.groupPanel} aria-label="Danh sách nhóm AI">
          <div className={styles.panelHeading}>
            <div>
              <span className={styles.eyebrow}>CHAT AND Q&A</span>
              <h1>Danh sách nhóm AI</h1>
            </div>
            <Bot size={18} aria-hidden="true" />
          </div>

          <div className={styles.statusMetrics}>
            <span><MessageSquareText size={13} /> {clusters.length} nhóm</span>
            <span><ClipboardCheck size={13} /> {showAnsweredOnly ? answeredCount : waitingCount} {showAnsweredOnly ? "đã trả lời" : "chờ trả lời"}</span>
          </div>

          <div className={styles.groupList}>
            {isLoading ? (
              <div className={styles.loadingState}><Loader2 className={styles.spinning} size={19} /> Đang gom nhóm...</div>
            ) : visibleClusters.length ? (
              visibleClusters.map((cluster, index) => {
                const isSelected = selectedCluster?.representative_id === cluster.representative_id;
                const isAnswered = Boolean(answers[cluster.representative_id]);
                return (
                  <button
                    type="button"
                    key={cluster.representative_id}
                    className={isSelected ? styles.groupActive : styles.groupItem}
                    onClick={() => selectCluster(cluster)}
                  >
                    <span className={styles.groupTitle}>Nhóm #{index + 1}: {displayQuestion(cluster.representative_text)}</span>
                    <span className={styles.groupMeta}>
                      <span><Users size={11} /> {cluster.total_count} lượt hỏi</span>
                      <span className={isAnswered ? styles.answeredBadge : styles.pendingBadge}>
                        {isAnswered ? "Đã trả lời" : "Đang chờ trả lời"}
                      </span>
                    </span>
                  </button>
                );
              })
            ) : (
              <div className={styles.emptyList}>
                <MessageSquareText size={24} />
                <strong>Chưa có câu hỏi</strong>
                <span>Câu hỏi từ sinh viên sẽ xuất hiện tại đây.</span>
              </div>
            )}
          </div>
        </aside>

        <section className={styles.detailPanel} aria-live="polite">
          {selectedCluster ? (
            <>
              <div className={styles.detailHeader}>
                <div>
                  <span className={styles.eyebrow}>NHÓM CÂU HỎI</span>
                  <h2>Nhóm #{visibleClusters.findIndex((cluster) => cluster.representative_id === selectedCluster.representative_id) + 1}: {displayQuestion(selectedCluster.representative_text)}</h2>
                </div>
                <span className={selectedAnswer ? styles.answeredBadge : styles.pendingBadge}>
                  {selectedAnswer ? <CheckCircle2 size={12} /> : null}
                  {selectedAnswer ? "Đã trả lời" : "Đang chờ trả lời"}
                </span>
              </div>

              <p className={styles.questionsLabel}>Câu hỏi từ sinh viên ({selectedCluster.questions.length})</p>
              <div className={styles.answerWorkspace}>
                <div className={styles.studentQuestions}>
                  {selectedCluster.questions.map((question, index) => (
                    <article className={styles.questionCard} key={question.id}>
                      <span className={styles.questionNumber}>{index + 1}</span>
                      <div>
                        <p>{displayQuestion(question.text)}</p>
                        <small>{new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(question.timestamp))}</small>
                      </div>
                    </article>
                  ))}
                </div>

                <aside className={styles.ragPanel}>
                  <div className={styles.ragHeader}>
                    <span><Sparkles size={14} /> Gợi ý trả lời RAG</span>
                    <button type="button" onClick={() => void requestSuggestion()} disabled={isSuggesting}>
                      {isSuggesting ? <Loader2 size={13} className={styles.spinning} /> : <RefreshCw size={13} />}
                      Làm mới AI
                    </button>
                  </div>
                  {selectedSuggestion ? (
                    <div className={styles.ragContent}>
                      <p>{selectedSuggestion.answer}</p>
                      {selectedSuggestion.citations.length > 0 && (
                        <div className={styles.citations}>
                          {selectedSuggestion.citations.slice(0, 2).map((citation, index) => (
                            <span key={`${citation.label}-${index}`}>{citation.label}</span>
                          ))}
                        </div>
                      )}
                      <button type="button" className={styles.useSuggestion} onClick={() => setDraft(selectedSuggestion.answer)}>
                        Dùng gợi ý này <ChevronRight size={13} />
                      </button>
                    </div>
                  ) : (
                    <div className={styles.ragEmpty}>
                      <Sparkles size={19} />
                      <span>Nhấn “Làm mới AI” để tạo gợi ý từ slide và phụ đề.</span>
                    </div>
                  )}
                </aside>
              </div>

              {selectedAnswer && <div className={styles.publishedAnswer}><CheckCircle2 size={16} /><span>{selectedAnswer.answer_text}</span></div>}
              <label className={styles.composer}>
                <span className={styles.srOnly}>Câu trả lời cho nhóm</span>
                <textarea
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  placeholder="Nhập câu trả lời cho cả nhóm sinh viên..."
                  maxLength={4000}
                  rows={3}
                />
              </label>
              <div className={styles.composerFooter}>
                <span>{notice || `Đáp án sẽ gửi đến ${selectedCluster.total_count} câu hỏi liên quan.`}</span>
                <button type="button" className={styles.sendButton} onClick={() => void sendAnswer()} disabled={!draft.trim() || isSending}>
                  {isSending ? <Loader2 size={15} className={styles.spinning} /> : <Send size={15} />}
                  Gửi đáp án 1-nhiều
                </button>
              </div>
            </>
          ) : (
            <div className={styles.emptyDetail}>
              <Bot size={31} />
              <h2>Chọn một nhóm câu hỏi</h2>
              <p>Câu hỏi của sinh viên sẽ được AI gom nhóm tại đây.</p>
              <span>{answeredCount} nhóm đã có đáp án</span>
            </div>
          )}
        </section>
      </section>
    </main>
  );
}
