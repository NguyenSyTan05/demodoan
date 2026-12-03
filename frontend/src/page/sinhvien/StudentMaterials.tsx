"use client";

import { useEffect, useRef, useState } from "react";
import { last } from "@/lib/compat";
import Link from "next/link";
import { Download, FileText, Mic, Sparkles } from "lucide-react";
import api from "@/services/api";
import { aiFetch } from "@/lib/ai";
import styles from "./studentLearning.module.css";

type Session = { id: string; title: string; classId: string; className: string; classCode: string; startsAt: string; status: string };
type Lesson = {
  lessonTitle: string; overview: string; transcript: string; focus: string[];
  notes: { title: string; points: string[] }[];
  files: { id: string; name: string; category: string }[];
  slides: { number: number; title: string | null; content: string | null }[];
};
type Tab = "slides" | "summary" | "scription";
type Text = (vi: string, en: string) => string;
const maxTranscript = 20_000;

function downloadText(text: string, title: string) {
  saveDownload(new Blob([text], { type: "text/markdown;charset=utf-8" }), title + ".md");
}

function saveDownload(blob: Blob, filename: string) {
  const href = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = href;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(href), 30_000);
}

function RecordingButton({ t, onText, onError, disabled }: {
  t: Text; onText: (value: string) => void; onError: () => void; disabled: boolean;
}) {
  const [state, setState] = useState<"idle" | "opening" | "recording" | "transcribing">("idle");
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const lifetime = useRef<AbortController | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    lifetime.current = controller;
    return () => {
      controller.abort();
      window.clearTimeout(timer.current);
      if (recorder.current?.state === "recording") recorder.current.stop();
      recorder.current?.stream.getTracks().forEach(track => track.stop());
    };
  }, []);
  async function toggle() {
    if (recorder.current?.state === "recording") {
      recorder.current.stop();
      return;
    }
    const signal = lifetime.current?.signal;
    let stream: MediaStream | undefined;
    setState("opening");
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
          sampleRate: { ideal: 16000 },
        },
      });
      if (signal?.aborted) { stream.getTracks().forEach(track => track.stop()); return; }
      const mic = new MediaRecorder(stream);
      recorder.current = mic;
      const chunks: Blob[] = [];
      mic.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      mic.onstop = async () => {
        window.clearTimeout(timer.current);
        mic.stream.getTracks().forEach(track => track.stop());
        recorder.current = null;
        if (signal?.aborted) return;
        setState("transcribing");
        try {
          const response = await aiFetch("/api/v1/transcribe", {
            method: "POST", body: new Blob(chunks, { type: mic.mimeType }), signal,
          }, null);
          if (!response.ok) throw new Error();
          const { text } = await response.json() as { text?: string };
          if (!text?.trim()) throw new Error();
          onText(text.trim());
        } catch { if (!signal?.aborted) onError(); }
        finally { if (!signal?.aborted) setState("idle"); }
      };
      mic.start();
      setState("recording");
      timer.current = window.setTimeout(() => { if (mic.state === "recording") mic.stop(); }, 12_000);
    } catch {
      stream?.getTracks().forEach(track => track.stop());
      if (!signal?.aborted) { setState("idle"); onError(); }
    }
  }
  return <button type="button" className={styles.control} disabled={disabled || state === "opening" || state === "transcribing"} onClick={() => void toggle()}>
    <Mic size={16} aria-hidden="true" />
    {state === "recording" ? t("Dừng ghi âm", "Stop recording") : state === "transcribing" ? t("Đang nhận dạng…", "Transcribing…") :
      state === "opening" ? t("Đang mở micro…", "Opening microphone…") : t("Ghi âm giọng giảng bài", "Record lecture audio")}
  </button>;
}

function LessonWorkspace({ session, tab, selector, language, t }: {
  session: Session; tab: Tab; selector: React.ReactNode; language: "vi" | "en"; t: Text;
}) {
  const path = "/learning/sessions/" + encodeURIComponent(session.id);
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [input, setInput] = useState("");
  const [notes, setNotes] = useState<{ markdown: string; mode: "ai" | "extractive" } | null>(null);
  const [work, setWork] = useState<"captions" | "notes" | "download" | null>(null);
  useEffect(() => {
    const abort = new AbortController();
    api.get<Lesson>(path, { signal: abort.signal }).then(({ data }) => setLesson(data)).catch(() => {
      if (!abort.signal.aborted) setError("lesson");
    });
    return () => abort.abort();
  }, [path, retry]);

  async function download(file: Lesson["files"][number]) {
    if (work) return;
    setWork("download"); setError("");
    try {
      const { data } = await api.get<Blob>(path + "/files/" + encodeURIComponent(file.id), { responseType: "blob" });
      if (data.type.startsWith("application/json")) {
        const { url } = JSON.parse(await data.text());
        const link = new URL(url);
        if (!["http:", "https:"].includes(link.protocol)) throw new Error();
        window.location.assign(link.href);
      } else saveDownload(data, file.name);
    } catch { setError("action"); }
    finally { setWork(null); }
  }
  async function loadCaptions() {
    setWork("captions"); setError("");
    try {
      const { data } = await api.get<Lesson>(path);
      setLesson(data);
      if (data.transcript?.trim()) setInput(data.transcript);
      else setError("captions");
    } catch { setError("action"); }
    finally { setWork(null); }
  }
  async function generate() {
    setWork("notes"); setError("");
    try {
      const { data } = await api.post<{ markdown: string; mode: "ai" | "extractive" }>(path + "/scription", { transcript: input, language }, { timeout: 45_000 });
      setNotes(data);
    } catch { setError("action"); }
    finally { setWork(null); }
  }
  const files = lesson?.files.filter(file => file.category !== "SUMMARY_EXPORT") ?? [];
  const summaryFile = lesson?.files.find(file => file.category === "SUMMARY_EXPORT");
  const summary = lesson && [
    "# " + lesson.lessonTitle, lesson.overview,
    ...lesson.notes.flatMap(section => ["## " + section.title, ...section.points.map(point => "- " + point)]),
    ...lesson.focus.map(point => "- " + point),
  ].filter(Boolean).join("\n\n");
  const summaryAvailable = !!(lesson?.overview || lesson?.notes.length || lesson?.focus.length);
  const empty = t("Chưa có dữ liệu cho buổi học này.", "There is no material for this lesson yet.");

  return <div className={styles.columns}>
    <section className={styles.panel}>
      <h2>{tab === "slides" ? t("Slide bài giảng", "Lecture slides") : tab === "summary" ? t("Bài giảng tóm tắt AI (EN/VI)", "AI lesson summary (EN/VI)") :
        t("AI Scription — Tự động ghi chú bài giảng", "AI Scription — Automatic lecture notes")}</h2>
      {tab === "scription" && <p className={styles.muted}>{t("Dùng phụ đề của buổi học, ghi âm hoặc nhập transcript để tạo ghi chú.", "Use this lesson’s captions, record audio, or enter a transcript to create notes.")}</p>}
      <div className={styles.panelTools}>
        {selector}
        {tab === "scription" && <RecordingButton t={t} disabled={!!work}
          onText={text => { setError(""); setInput(old => [old, text].filter(Boolean).join("\n").slice(0, maxTranscript)); }}
          onError={() => setError("recording")} />}
      </div>
      {error && <p className={styles.message} role="alert">{error === "captions" ? t("Buổi học chưa có phụ đề đã lưu.", "No saved captions for this lesson.")
        : error === "recording" ? t("Không thể mở micro hoặc nhận dạng bản ghi. Kiểm tra quyền micro và thử lại.", "Could not access the microphone or transcribe. Check microphone permission and retry.")
        : t("Không thể tải hoặc xử lý tài liệu.", "Could not load or process the material.")}
        {error === "lesson" && <> <button className={styles.control} onClick={() => { setError(""); setRetry(value => value + 1); }}>{t("Thử lại", "Retry")}</button></>}
      </p>}
      {!lesson && !error && tab !== "scription" && <p role="status">{t("Đang tải tài liệu…", "Loading materials…")}</p>}
      {tab === "slides" && lesson && <>
        {!files.length && !lesson.slides.length && <p className={styles.muted}>{empty}</p>}
        {files.map(file => <div className={styles.fileRow} key={file.id}><FileText size={18} aria-hidden="true" /><span>{file.name}</span>
          <button className={styles.control} disabled={!!work} onClick={() => void download(file)}><Download size={15} />{t("Tải xuống", "Download")}</button></div>)}
        {lesson.slides.map((slide, index) => <details className={styles.slide} key={`${slide.number}-${index}`}>
          <summary>Slide {slide.number}{slide.title ? " · " + slide.title : ""}</summary><p>{slide.content || empty}</p>
        </details>)}
      </>}
      {tab === "summary" && lesson && <div className={styles.summary}>
        <span className={styles.muted}>Lesson Title</span><h3>{lesson.lessonTitle}</h3>
        {summaryAvailable ? <>
          {lesson.overview && <p>{lesson.overview}</p>}
          {lesson.notes.length > 0 && <><h4>{t("Khái niệm chính", "Main concepts")}</h4><ol>{lesson.notes.map((section, index) =>
            <li key={index}><strong>{section.title}</strong><ul>{section.points.map((point, n) => <li key={n}>{point}</li>)}</ul></li>)}</ol></>}
          {lesson.focus.length > 0 && <aside className={styles.highlight}><strong>{t("Nội dung trọng tâm", "Key takeaways")}</strong>
            <ul>{lesson.focus.map((point, index) => <li key={index}>{point}</li>)}</ul></aside>}
        </> : <p className={styles.muted}>{empty}</p>}
      </div>}
      {tab === "scription" && <form className={styles.form} onSubmit={event => { event.preventDefault(); void generate(); }}>
        <button type="button" className={styles.control} disabled={!!work} onClick={() => void loadCaptions()}>{work === "captions" ? t("Đang tải…", "Loading…") : t("Nạp từ Live Captions", "Load from Live Captions")}</button>
        <label>{t("Nội dung transcript đầu vào", "Input transcript")}
          <textarea rows={7} maxLength={maxTranscript} value={input} onChange={event => setInput(event.target.value)} />
        </label>
        <button type="submit" className={styles.primary} disabled={!!work || !input.trim()}>
          <Sparkles size={16} />{work === "notes" ? t("Đang tạo ghi chú…", "Creating notes…") : t("Tạo ghi chú AI Scription", "Generate AI Scription notes")}
        </button>
        {notes && <div className={styles.summary} aria-live="polite">
          <h3>{notes.mode === "ai" ? t("Ghi chú AI", "AI notes") : t("Ghi chú trích xuất tự động", "Automatically extracted notes")}</h3>
          <div className={styles.markdown}>{notes.markdown.split("\n").filter(line => line.trim()).map((line, index) =>
            /^#+\s/.test(line) ? <h4 key={index}>{line.replace(/^#+\s+/, "")}</h4> : <p key={index}>{line}</p>)}</div>
          <button type="button" className={styles.control} onClick={() => downloadText(notes.markdown, session.title)}><Download size={15} />{t("Tải ghi chú (.md)", "Download notes (.md)")}</button>
        </div>}
      </form>}
    </section>
    <aside className={styles.side}>
      <section className={styles.panel}>
        <h3><FileText size={17} />{t("Slide bài giảng", "Lecture slides")}</h3>
        {files.length ? files.map(file => <button type="button" key={file.id} className={styles.control} disabled={!!work}
          onClick={() => void download(file)}><Download size={15} />{file.name}</button>) : <p className={styles.muted}>{empty}</p>}
      </section>
      <section className={styles.panel}>
        <h3><FileText size={17} />{t("Tóm tắt bài học (.md)", "Lesson summary (.md)")}</h3>
        <button className={styles.control} type="button" disabled={!!work || (!summaryFile && !summaryAvailable)} onClick={() => {
          if (summaryFile) void download(summaryFile); else if (summary) downloadText(summary, session.title);
        }}><Download size={15} />{t("Tải xuống Tóm tắt", "Download summary")}</button>
      </section>
      <section className={styles.panel}><Link className={styles.primary} href={`/sinhvien/chat?classId=${encodeURIComponent(session.classId)}&sessionId=${encodeURIComponent(session.id)}`}>
        {t("Đặt câu hỏi về buổi học", "Ask about this lesson")}
      </Link></section>
    </aside>
  </div>;
}

export default function StudentMaterials({ language, filter }: { language: "vi" | "en"; filter: { classId?: string; sessionId?: string } }) {
  const t: Text = (vi, en) => language === "vi" ? vi : en;
  const [sessions, setSessions] = useState<Session[] | null>(null);
  const [pickedClass, setPickedClass] = useState(filter.classId ?? "");
  const [pickedSession, setPickedSession] = useState(filter.sessionId ?? "");
  const [tab, setTab] = useState<Tab>("slides");
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    api.get<{ sessions: Session[] }>("/learning/sessions", { signal: abort.signal }).then(({ data }) => {
      setSessions(data.sessions);
      setError(false);
    }).catch(() => { if (!abort.signal.aborted) setError(true); });
    return () => abort.abort();
  }, [retry]);
  const classes = new Map((sessions ?? []).map(item => [item.classId, item]));
  const defaultSession = sessions?.find(item => item.id === pickedSession) ?? sessions?.find(item => item.status === "live")
    ?? sessions?.find(item => item.status === "ended") ?? last(sessions);
  const classId = classes.has(pickedClass) ? pickedClass : defaultSession?.classId;
  const options = sessions?.filter(item => item.classId === classId) ?? [];
  const session = options.find(item => item.id === pickedSession) ?? options.find(item => item.status === "live") ??
    options.find(item => item.status === "ended") ?? last(options);
  const selector = <div className={styles.selects}>
    <label>{t("Môn học / Lớp", "Course / Class")}
      <select value={classId ?? ""} onChange={event => { setPickedClass(event.target.value); setPickedSession(""); }}>
        {Array.from(classes, ([id, item]) => <option key={id} value={id}>{item.classCode} · {item.className}</option>)}
      </select>
    </label>
    <label>{t("Buổi học", "Lesson")}
      <select value={session?.id ?? ""} onChange={event => setPickedSession(event.target.value)}>
        {options.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
      </select>
    </label>
  </div>;
  const labels = { slides: t("Slide bài giảng", "Lecture slides"), summary: t("Tóm tắt AI (STT & Slide)", "AI summary (STT & Slides)"), scription: t("AI Scription (Ghi chú tự động)", "AI Scription (Automatic notes)") };
  return <section className={styles.page}>
    <header><h1>{t("Tài liệu & Tóm tắt AI", "Materials & AI summaries")}</h1>
      <p>{t("Xem slide bài giảng và tạo ghi chú từ transcript với AI Scription.", "Review lecture slides and create notes from transcripts with AI Scription.")}</p></header>
    <div className={styles.tabs} role="group" aria-label={t("Nội dung tài liệu", "Materials view")}>
      {(Object.keys(labels) as Tab[]).map(item => <button type="button" aria-pressed={tab === item} key={item} onClick={() => setTab(item)}>{labels[item]}</button>)}
    </div>
    {error ? <p role="alert">{t("Không tải được buổi học.", "Could not load lessons.")} <button className={styles.control} onClick={() => setRetry(value => value + 1)}>{t("Thử lại", "Retry")}</button></p>
      : sessions === null ? <p role="status">{t("Đang tải buổi học…", "Loading lessons…")}</p>
      : !session ? <p role="status">{t("Chưa có buổi học trong các lớp bạn đã tham gia.", "There are no lessons in your enrolled classes yet.")}</p>
      : <LessonWorkspace key={session.id} session={session} tab={tab} selector={selector} language={language} t={t} />}
  </section>;
}
