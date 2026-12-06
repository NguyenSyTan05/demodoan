"use client";

import { useEffect, useState, type FormEvent } from "react";
import Image from "next/image";
import api from "@/services/api";
import styles from "./studentKeywords.module.css";

type Translate = (vi: string, en: string) => string;
type Option = { id: string; text: string; image: boolean };
type Poll = { id: string; title: string; active: boolean; selected: string | null; options: Option[] };
type LessonPoll = Poll & { sessionId: string };

function lessonPath(sessionId: string) {
  return `/learning/sessions/${encodeURIComponent(sessionId)}`;
}

function PollImage({ url, label }: { url: string; label: string }) {
  const [preview, setPreview] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const ctrl = new AbortController();
    let objectUrl: string | undefined;
    api.get<Blob>(url, { responseType: "blob", signal: ctrl.signal })
      .then(({ data }) => {
        if (ctrl.signal.aborted) return;
        objectUrl = URL.createObjectURL(data);
        setPreview(objectUrl);
      })
      .catch(() => { if (!ctrl.signal.aborted) setFailed(true); });
    return () => {
      ctrl.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url]);

  if (failed) return null;
  return <div className={styles.pollImage}>
    {preview && <Image src={preview} alt={label} width={224} height={146} unoptimized />}
  </div>;
}

function PollCard({ poll, t, refresh }: { poll: LessonPoll; t: Translate; refresh: () => void }) {
  const [choice, setChoice] = useState<string>();
  const [submitted, setSubmitted] = useState<string>();
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(false);
  const images = poll.options.some(option => option.image);
  const saved = poll.selected || submitted;
  const selected = saved || choice;
  const selectedIndex = poll.options.findIndex(option => option.id === saved);
  const optionLabel = (index: number) => images
    ? t(`Hình ${index + 1}`, `Image ${index + 1}`)
    : String.fromCharCode(65 + index);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!choice || saved || sending || !poll.active) return;
    setSending(true);
    setError(false);
    try {
      const { data } = await api.post<{ selected: string }>(
        `${lessonPath(poll.sessionId)}/polls/${encodeURIComponent(poll.id)}/vote`, { optionId: choice },
      );
      setSubmitted(data.selected);
      refresh();
    } catch {
      setError(true);
      refresh();
    } finally {
      setSending(false);
    }
  }

  return <form className={styles.pollCard} onSubmit={submit}>
    <p className={styles.pollPrompt}>{t("Câu hỏi từ giảng viên", "Question from your lecturer")}</p>
    <h3>{poll.title}</h3>
    <div className={styles.pollChoices}>
      {poll.options.map((option, index) => {
        const label = optionLabel(index);
        return <button key={option.id} type="button" disabled={!poll.active || !!saved || sending}
          aria-pressed={selected === option.id}
          onClick={() => { setChoice(option.id); setError(false); }}>
          {option.image && <PollImage
            url={`${lessonPath(poll.sessionId)}/poll-options/${encodeURIComponent(option.id)}/image`}
            label={label} />}
          <strong>{label}</strong>
          {!!option.text && option.text !== label && <span>{option.text}</span>}
        </button>;
      })}
    </div>
    {poll.active && choice && !saved && <button type="submit" className={styles.primaryAction} disabled={sending}>
      {sending ? t("Đang gửi…", "Submitting…") : t("Gửi đáp án", "Submit answer")}
    </button>}
    <p className={saved || poll.active ? styles.pollActive : styles.pollPrompt} role="status">
      {saved ? selectedIndex >= 0
        ? t(`Đã gửi đáp án ${optionLabel(selectedIndex)}`, `Answer ${optionLabel(selectedIndex)} submitted`)
        : t("Đã gửi đáp án", "Answer submitted")
        : poll.active ? t("Đang diễn ra", "Open") : t("Đã đóng", "Closed")}
    </p>
    {error && !saved && <p role="alert">{t("Không gửi được đáp án. Hãy kiểm tra câu hỏi còn mở.", "Could not submit. Check whether the question is still open.")}</p>}
  </form>;
}

export default function KeywordPollsPanel({ sessionIds, language, loadingLessons }: {
  sessionIds: string[]; language: "vi" | "en"; loadingLessons: boolean;
}) {
  const t: Translate = (vi, en) => language === "vi" ? vi : en;
  const [polls, setPolls] = useState<LessonPoll[]>();
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const scope = sessionIds.join(",");

  useEffect(() => {
    if (!scope) return;
    const ctrl = new AbortController();
    let refreshTimer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      const response = await Promise.allSettled(scope.split(",").map(async sessionId => {
        const { data } = await api.get<{ polls: Poll[] }>(`${lessonPath(sessionId)}/polls`, { signal: ctrl.signal });
        return data.polls.map(poll => ({ ...poll, sessionId }));
      }));
      if (ctrl.signal.aborted) return;
      const available = response.flatMap(row => row.status === "fulfilled" ? row.value : []);
      const failures = response.filter(row => row.status === "rejected").length;
      setError(failures > 0);
      if (failures !== response.length) {
        setPolls(available.sort((a, b) => Number(b.active) - Number(a.active)));
      }
      refreshTimer = setTimeout(load, 30000);
    }
    void load();
    return () => {
      ctrl.abort();
      clearTimeout(refreshTimer);
    };
  }, [scope, retry]);

  const refresh = () => setRetry(value => value + 1);
  return <aside className={styles.keywordPolls} aria-labelledby="keyword-polls-title">
    <h2 id="keyword-polls-title">{t("Quiz & Polls (Câu hỏi nhanh)", "Quiz & Polls")}</h2>
    {loadingLessons || (scope && !polls && !error) ? <p role="status" className={styles.pollCard}>
      {t("Đang tải câu hỏi…", "Loading quick questions…")}
    </p> : null}
    {error && <div className={styles.pollCard} role="alert">
      <p>{t("Không tải được một số câu hỏi nhanh.", "Some quick questions could not be loaded.")}</p>
      <button type="button" className={styles.primaryAction} onClick={refresh}>{t("Thử lại", "Retry")}</button>
    </div>}
    {!loadingLessons && (!scope || polls?.length === 0) && !error && <p className={styles.pollCard}>
      {t("Chưa có câu hỏi nhanh cho bộ lọc này.", "No quick questions match these filters.")}
    </p>}
    {polls?.map(poll => <PollCard key={`${poll.sessionId}/${poll.id}`} poll={poll} t={t} refresh={refresh} />)}
  </aside>;
}
