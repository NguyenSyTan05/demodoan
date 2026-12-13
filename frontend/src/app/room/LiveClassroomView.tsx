"use client";

import { confirmDialog } from "@/lib/notify";
import CaptionScroll, { CaptionScrollBoth } from "@/components/room/CaptionScroll";
import { PenDisplay, type Stroke } from "@/components/room/PenLayer";
import { StageControls, useStageView } from "@/components/room/StageControls";
import { last, timeoutSignal } from "@/lib/compat";
import { useCallback, useEffect, useRef, useState, type FormEvent, type PointerEvent } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { BookmarkCheck, Bot, Check, ChevronLeft, ChevronRight, Eraser, Languages, Lock, Minimize2, MessageSquare, MicOff, PenTool, Send, X } from "lucide-react";
import NotificationBell from "@/components/shell/NotificationBell";
import RoomQuestionTranslation from "./RoomQuestionTranslation";
import QAToast from "@/components/room/QAToast/QAToast";
import { aiFetch } from "@/lib/ai";
import { setAppLanguage, useAppLanguage } from "@/lib/language";
import type { SessionInfo } from "@/page/sinhvien/useStudentSession";
import api from "@/services/api";
import studentService from "@/services/student.service";
import type { TranScript } from "@/types";
import { filterInRoomClusters, getVisibleCaptionTracks, type CaptionLangFilter, type QuestionCluster } from "./classroomLogic";
import { useRoomMedia } from "./useRoomMedia";

const SlideFollower = dynamic(() => import("@/components/room/SlideFollower/SlideFollower"), { ssr: false });

export const control = "inline-flex min-h-9 min-w-9 shrink-0 cursor-pointer items-center justify-center gap-2 rounded-2xl bg-slate-800 px-3 text-sm font-semibold text-white hover:bg-slate-700 disabled:cursor-not-allowed disabled:text-slate-400";
export const primary = "inline-flex min-h-9 min-w-9 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-xl bg-[#1d63ed] px-3 py-1.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50";
const input = "w-full resize-y rounded-2xl border border-slate-200 px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-500";
const modes: CaptionLangFilter[] = ["EN", "VI", "ALL"];
const maxQuestion = 5000;
type Text = (vi: string, en: string) => string;

interface Poll {
  id: string;
  text: string;
  options: { id: string; label: string; image: boolean }[];
  answered: boolean;
}

function QuickPoll({ poll, t, path }: { poll: Poll; t: Text; path: string }) {
  const [images, setImages] = useState<Record<string, string>>({});
  const [answer, setAnswer] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const endpoint = path + "/" + encodeURIComponent(poll.id);
  const options = poll.options;
  const imageKey = options.filter(option => option.image).map(option => option.id).join(",");

  useEffect(() => {
    const request = new AbortController();
    const urls: Record<string, string> = {};
    for (const id of imageKey.split(",").filter(Boolean)) {
      void api.get<Blob>(endpoint + "/images/" + encodeURIComponent(id), { responseType: "blob", signal: request.signal })
        .then(({ data }) => {
          if (request.signal.aborted) return;
          urls[id] = URL.createObjectURL(data);
          setImages({ ...urls });
        }).catch(() => {});
    }
    return () => {
      request.abort();
      Object.values(urls).forEach(url => URL.revokeObjectURL(url));
    };
  }, [imageKey, endpoint]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!answer || status === "sending" || status === "sent" || poll.answered) return;
    setStatus("sending");
    try {
      await api.post(endpoint + "/answer", { answer }, { validateStatus: code => code === 201 || code === 409 });
      setStatus("sent");
    } catch {
      setStatus("error");
    }
  }

  return <form onSubmit={submit} className="max-h-full min-h-0 overflow-y-auto rounded-[20px] border border-blue-700/55 bg-[#192133] p-4 text-white shadow-xl lg:max-w-[414px]">
    <h2 className="mb-1 text-sm font-bold text-blue-300">{imageKey ? t("CÂU HỎI HÌNH ẢNH TRỰC TIẾP", "LIVE IMAGE QUESTION") : t("CÂU HỎI NHANH", "LIVE QUICK QUESTION")}</h2>
    <p className="mb-3 text-sm leading-snug font-semibold">{poll.text}</p>
    {status === "sent" || poll.answered ? <p role="status" className="text-sm text-emerald-300">{t("Đã gửi đáp án.", "Answer submitted.")}</p> :
      <>
        <div className="grid grid-cols-2 gap-2.5">
          {options.map((option, index) => <button key={option.id} type="button" aria-pressed={answer === option.id}
            onClick={() => setAnswer(option.id)} className="min-w-0 cursor-pointer rounded-2xl border border-white/15 bg-white/5 p-2 text-left text-sm hover:bg-white/10 aria-pressed:border-blue-300">
            {images[option.id] && <div role="img" aria-label={t("Hình ", "Image ") + (index + 1)}
              className="mb-1.5 aspect-[2.35] w-full rounded-lg bg-slate-50 bg-contain bg-center bg-no-repeat"
              style={{ backgroundImage: "url(" + images[option.id] + ")" }} />}
            <span className="block font-semibold">{imageKey ? t("Hình ", "Image ") + (index + 1) : String.fromCharCode(65 + index)}</span>
            <span className="block break-words text-xs text-slate-300">{option.label}</span>
          </button>)}
        </div>
        {answer && <button type="submit" className={primary + " mt-2"} disabled={status === "sending"}>{t("Gửi đáp án", "Submit answer")}</button>}
        {status === "error" && <p role="alert" className="mt-2 text-sm text-red-300">{t("Không gửi được đáp án.", "Could not submit the answer.")}</p>}
      </>}
  </form>;
}

export function SlideAnnotation({ t }: { t: Text }) {
  const [color, setColor] = useState("#2563eb");
  const [strokes, setStrokes] = useState<Stroke[]>([]);
  const pointer = useRef<number | null>(null);

  function point(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    return (event.clientX - box.left) / box.width * 1000 + "," + (event.clientY - box.top) / box.height * 1000;
  }

  return <>
    <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-label={t("Lớp vẽ cục bộ", "Local drawing layer")}
      className="absolute inset-0 z-10 h-full w-full cursor-crosshair touch-none"
      onPointerDown={event => {
        const start = point(event);
        pointer.current = event.pointerId;
        event.currentTarget.setPointerCapture(event.pointerId);
        setStrokes(previous => [...previous, { color, points: start }]);
      }}
      onPointerMove={event => {
        if (pointer.current !== event.pointerId) return;
        const next = point(event);
        setStrokes(previous => previous.map((stroke, i) => i + 1 === previous.length ? { ...stroke, points: stroke.points + " " + next } : stroke));
      }}
      onLostPointerCapture={() => { pointer.current = null; }}>
      <rect width="1000" height="1000" fill="transparent" />
      {strokes.map((stroke, i) => <polyline key={i} points={stroke.points} stroke={stroke.color} opacity={stroke.color === "#facc15" ? 0.5 : 1}
        vectorEffect="non-scaling-stroke" strokeWidth={stroke.color === "#facc15" ? 10 : 3} strokeLinecap="round" strokeLinejoin="round" fill="none" />)}
    </svg>
    <div className="absolute top-3 right-3 z-20 flex items-center gap-2 rounded-xl bg-slate-900 p-2 text-white">
      <button type="button" className="size-5 cursor-pointer rounded-full bg-blue-600 aria-pressed:ring-2" aria-label={t("Bút xanh", "Blue pen")}
        aria-pressed={color === "#2563eb"} onClick={() => setColor("#2563eb")} />
      <button type="button" className="size-5 cursor-pointer rounded-full bg-yellow-400 aria-pressed:ring-2" aria-label={t("Bút vàng", "Yellow pen")}
        aria-pressed={color === "#facc15"} onClick={() => setColor("#facc15")} />
      <button type="button" className="cursor-pointer" aria-label={t("Xóa nét vẽ", "Clear drawing")} onClick={() => setStrokes([])}><Eraser size={17} /></button>
    </div>
  </>;
}

export function StageVideo({ stream }: { stream: MediaStream }) {
  const element = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const video = element.current;
    if (!video) return;
    video.srcObject = stream;
    return () => { video.srcObject = null; };
  }, [stream]);
  return <video ref={element} autoPlay playsInline muted className="h-full max-h-[72dvh] w-full bg-black object-contain" />;
}

export default function LiveClassroomView({ info, userName, enTrans, vnTrans, onExit, onMinimize }: {
  info: SessionInfo; userName: string; enTrans: TranScript[]; vnTrans: TranScript[]; onExit: () => void; onMinimize?: () => void;
}) {
  const language = useAppLanguage();
  const t: Text = (vi, en) => language === "vi" ? vi : en;
  const [chatOpen, setChatOpen] = useState(true);
  const [penActive, setPenActive] = useState(false);
  const [captionLangMode, setCaptionLangMode] = useState<CaptionLangFilter>("ALL");
  const [slides, setSlides] = useState({ page: 1, total: 0 });
  const [remotePen, setRemotePen] = useState<Stroke[]>([]);  // nét bút của giảng viên trên trang đang xem
  const slidePage = useRef(1);
  const { attach: attachStage, view: stage } = useStageView();
  const [groups, setGroups] = useState<QuestionCluster[]>([]);
  const [inRoomPoll, setInRoomPoll] = useState<Poll | null>(null);
  const [feedError, setFeedError] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [question, setQuestion] = useState("");
  const [sendState, setSendState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [removingId, setRemovingId] = useState("");
  const [removeError, setRemoveError] = useState(false);
  const pending = useRef<{ id: string; text: string; timestamp: string } | null>(null);
  const speech = useRef<HTMLDialogElement>(null);
  const [speechDraft, setSpeechDraft] = useState("");
  const [speechPhase, setSpeechPhase] = useState<"idle" | "opening" | "recording" | "transcribing">("idle");
  const [speechError, setSpeechError] = useState(false);
  const stopSpeech = useRef<(() => void) | null>(null);
  const isLive = info.status === "LIVE";
  const media = useRoomMedia(isLive);
  const quickPath = "/auth/student/sessions/" + encodeURIComponent(info.id) + "/quick-questions";
  const materials = "/sinhvien/materials?" + new URLSearchParams({ classId: info.class.id, sessionId: info.id });
  const onPageChange = useCallback((page: number, total: number) => { slidePage.current = page; setSlides({ page, total }); }, []);
  // Nét của trang khác (tin 'pen' đến muộn sau khi đổi trang) bị bỏ qua; 'state'/'page' luôn mang nét đúng của trang.
  const onPen = useCallback((strokes: Stroke[], page: number, source: "state" | "page" | "pen") => {
    if (source === "pen" && page !== slidePage.current) return;
    setRemotePen(strokes);
  }, []);
  // Nét giảng viên vẽ trên màn hình đang chia sẻ; mất khi dừng chia sẻ màn hình.
  const [screenPen, setScreenPen] = useState<Stroke[]>([]);
  const onScreenPen = useCallback((_share: string, strokes: Stroke[]) => setScreenPen(strokes), []);
  useEffect(() => { if (media.kind !== "screen") setScreenPen([]); }, [media.kind, media.presenter]);

  useEffect(() => () => stopSpeech.current?.(), []);

  useEffect(() => {
    if (!isLive) return;
    const request = new AbortController();
    function sync() {
      void studentService.getQuestionFeed(request.signal).then((feed: { groups: QuestionCluster[] }) => {
        if (request.signal.aborted) return;
        setGroups(filterInRoomClusters(feed.groups, info.class.code, info.id));
        setFeedError(false);
      }).catch(() => { if (!request.signal.aborted) setFeedError(true); });
    }
    sync();
    const timer = window.setInterval(sync, 8000);
    return () => { request.abort(); window.clearInterval(timer); };
  }, [info.class.code, info.id, isLive, refresh]);

  useEffect(() => {
    if (!isLive) return;
    const request = new AbortController();
    let loading = false;
    async function loadPoll() {
      if (loading) return;
      loading = true;
      try {
        const { data } = await api.get<{ question: Poll | null }>(quickPath, { signal: request.signal });
        if (!request.signal.aborted) setInRoomPoll(data.question);
      } catch {
        if (!request.signal.aborted) setInRoomPoll(null);
      } finally {
        loading = false;
      }
    }
    void loadPoll();
    const timer = window.setInterval(loadPoll, 4000);
    return () => { request.abort(); window.clearInterval(timer); };
  }, [isLive, quickPath]);

  /** Sinh viên xóa câu hỏi do chính mình gửi (ai-service chỉ cho xóa nếu đúng chủ câu hỏi). */
  async function removeOwnQuestion(id: string) {
    if (removingId) return;
    if (!(await confirmDialog({ message: t("Xóa câu hỏi này? Giảng viên sẽ không còn thấy câu hỏi.", "Delete this question? The lecturer will no longer see it."), danger: true }))) return;
    setRemovingId(id);
    setRemoveError(false);
    try {
      const response = await aiFetch("/api/v1/questions/" + encodeURIComponent(id), { method: "DELETE" }, info.id);
      if (!response.ok && response.status !== 404) throw new Error("delete failed");
      setGroups(current => current
        .map(group => ({ ...group, questions: group.questions.filter(item => item.id !== id) }))
        .filter(group => group.questions.length > 0));
      setRefresh(value => value + 1);
    } catch {
      setRemoveError(true);
    } finally {
      setRemovingId("");
    }
  }

  async function submitQuestion(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!isLive || !text || sendState === "sending") return;
    const draft = pending.current?.text === text ? pending.current :
      { id: globalThis.crypto?.randomUUID?.() ?? "q-" + Date.now() + "-" + Math.random().toString(36).slice(2), text, timestamp: new Date().toISOString() };
    pending.current = draft;
    setSendState("sending");
    try {
      const response = await aiFetch("/api/v1/questions?confirm=true", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(draft),
        signal: timeoutSignal(15_000),
      }, info.id);
      if (!response.ok) throw new Error("Question not confirmed");
      pending.current = null;
      setQuestion("");
      setSendState("sent");
      setRefresh(value => value + 1);
    } catch {
      setSendState("error");
    }
  }

  async function recordSpeech() {
    if (stopSpeech.current) { stopSpeech.current(); return; }
    setSpeechError(false);
    setSpeechPhase("opening");
    let stream: MediaStream | undefined;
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
      if (!speech.current?.open) {
        stream.getTracks().forEach(track => track.stop());
        setSpeechPhase("idle");
        return;
      }
      const recorder = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      recorder.onstop = async () => {
        window.clearTimeout(timer);
        stopSpeech.current = null;
        recorder.stream.getTracks().forEach(track => track.stop());
        try {
          if (!speech.current?.open) return;
          setSpeechPhase("transcribing");
          const response = await aiFetch("/api/v1/transcribe", {
            method: "POST", body: new Blob(chunks, { type: recorder.mimeType }), signal: timeoutSignal(30_000),
          }, null);
          if (!response.ok) throw new Error("Transcription failed");
          const { text } = await response.json() as { text: string };
          if (!text.trim()) throw new Error("Empty recording");
          if (speech.current?.open) setSpeechDraft(value => [value, text].filter(Boolean).join("\n").slice(0, maxQuestion));
        } catch {
          if (speech.current?.open) setSpeechError(true);
        } finally {
          setSpeechPhase("idle");
        }
      };
      recorder.start();
      stopSpeech.current = () => { if (recorder.state === "recording") recorder.stop(); };
      const timer = window.setTimeout(() => stopSpeech.current?.(), 12_000);
      setSpeechPhase("recording");
    } catch {
      stream?.getTracks().forEach(track => track.stop());
      setSpeechError(true);
      setSpeechPhase("idle");
    }
  }

  const { showEn, showVi } = getVisibleCaptionTracks(captionLangMode);
  const lastEn = last(enTrans);
  const lastVi = last(vnTrans);
  const initials = userName.trim().split(/\s+/).slice(-2).map(part => part[0]).join("").toLocaleUpperCase();
  const roomMessage = info.status === "SCHEDULED" ? t("Phòng chờ: giảng viên chưa bắt đầu buổi học.", "Waiting for the lecturer to start the lesson.")
    : t("Buổi học này không còn diễn ra.", "This lesson is no longer active.");

  return <div data-testid="student-online-classroom" className="flex min-h-dvh flex-col bg-[#0b132b] text-white lg:h-dvh lg:overflow-hidden">
    <header className="relative z-30 flex min-h-[60px] flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-4 py-2.5 text-[#081a3c] sm:px-7">
      <div className="flex min-w-0 flex-wrap items-center gap-2 sm:flex-1 sm:flex-nowrap sm:gap-3.5">
        <span className="text-xl font-bold sm:text-2xl">ClassBridge</span>
        <span className="hidden h-5 border-l border-blue-200 sm:inline" aria-hidden />
        <h1 className="min-w-0 text-sm font-semibold sm:truncate sm:text-lg" title={info.class.name + " · " + info.title}>{info.class.name} · {info.title}</h1>
        <span className={"inline-flex shrink-0 items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs leading-none font-bold text-white " + (isLive ? "bg-[#ec0012]" : "bg-slate-600")}>
          <span className="size-2 rounded-full bg-white" />{isLive ? "LIVE ONLINE" : info.status === "SCHEDULED" ? t("PHÒNG CHỜ", "WAITING ROOM") : t("ĐÃ ĐÓNG", "CLOSED")}
        </span>
      </div>
      <div className="ml-auto flex shrink-0 items-center gap-2.5">
        <div className="inline-flex overflow-hidden rounded-xl border border-slate-200 text-sm font-semibold">
          {(["en", "vi"] as const).map(value => <button type="button" key={value} aria-pressed={language === value}
            onClick={() => setAppLanguage(value)} className="min-h-9 min-w-10 cursor-pointer px-2.5 py-1 aria-pressed:bg-[#1d63ed] aria-pressed:text-white">{value === "en" ? "En" : "Vi"}</button>)}
        </div>
        <span className="grid size-9 place-items-center rounded-full bg-[#061a4d] text-xs font-bold text-white" aria-hidden>{initials || "CB"}</span>
        <span className="hidden max-w-56 truncate text-sm font-semibold sm:block">{userName}</span>
        <div className="[&_.nb-button]:size-10! [&_.nb-button]:text-slate-600! [&_.nb-button:hover]:bg-slate-100! [&_.nb-button:focus-visible]:outline-blue-600! [&_.nb-badge]:border-white! [&_.nb-panel]:right-0!">
          <NotificationBell />
        </div>
        {isLive && onMinimize && <button type="button" onClick={onMinimize}
          className="grid size-9 shrink-0 place-items-center rounded-xl border border-slate-200 hover:bg-slate-100"
          aria-label={t("Thu nhỏ phòng học", "Minimize classroom")} title={t("Thu nhỏ phòng học", "Minimize classroom")}>
          <Minimize2 size={17} aria-hidden="true" />
        </button>}
      </div>
    </header>

    {isLive && <QAToast />}
    <div className={"min-h-0 flex-1 lg:grid " + (chatOpen ? "lg:grid-cols-[minmax(0,3fr)_minmax(310px,1fr)]" : "lg:grid-cols-1")}>
      <main className="flex min-h-0 min-w-0 flex-col gap-3 p-3.5 max-lg:landscape:flex-row">
        <div className={"grid flex-1 items-center gap-4 rounded-[20px] bg-white p-3.5 shadow-xl lg:min-h-0 " + (inRoomPoll ? "lg:grid-cols-[minmax(0,2fr)_minmax(240px,1fr)]" : "")}>
          <div ref={attachStage} className={"relative h-full min-h-[200px] min-w-0 overflow-hidden rounded-xl max-lg:h-[34dvh] max-lg:max-h-[420px] max-lg:landscape:h-full max-lg:landscape:max-h-none lg:min-h-0 " + stage.frameClass}>
            {isLive ? <>
              <SlideFollower onPageChange={onPageChange} emptyTitle={t("Giảng viên chưa chia sẻ slide", "No slides shared yet")}
                emptyDescription={t("Slide sẽ tự hiện và chuyển trang theo giảng viên.", "Slides will appear and follow the lecturer automatically.")}
                zoom={stage.zoom} onPen={onPen} onScreenPen={onScreenPen}
                overlay={<PenDisplay strokes={remotePen} label={t("Nét bút của giảng viên", "Lecturer's pen marks")} />} />
              {media.stream && <div className="absolute inset-0"><StageVideo stream={media.stream} /></div>}
              {media.stream && media.kind === "screen" && <PenDisplay strokes={screenPen} label={t("Nét bút của giảng viên trên màn hình chia sẻ", "Lecturer's pen marks on the shared screen")} />}
            </> :
              <div className="grid h-full place-items-center p-4 text-center text-slate-700" role="status">{roomMessage}</div>}
            {penActive && <SlideAnnotation key={slides.page} t={t} />}
            {isLive && <StageControls view={stage} />}
          </div>
          {isLive && inRoomPoll && <QuickPoll key={inRoomPoll.id} poll={inRoomPoll} t={t} path={quickPath} />}
        </div>

        <section className="shrink-0 rounded-[20px] border border-slate-700/70 bg-[#121c35] px-3.5 py-3 max-lg:sticky max-lg:bottom-0 max-lg:z-20 max-lg:landscape:static max-lg:landscape:w-[46%] max-lg:landscape:shrink-0 max-lg:landscape:self-stretch max-lg:landscape:overflow-y-auto max-lg:landscape:shadow-none max-lg:pb-[max(0.75rem,env(safe-area-inset-bottom))] max-lg:shadow-[0_-8px_20px_rgba(0,0,0,0.35)]">
          <div className="mb-2 flex flex-wrap items-center gap-2.5">
            <h2 className="text-sm font-semibold text-blue-200/80">{t("DỊCH THUẬT TRỰC TIẾP (LIVE CAPTIONS)", "LIVE CAPTIONS")}</h2>
            <div className="inline-flex overflow-hidden rounded-xl border border-slate-700 text-xs font-bold" aria-label={t("Ngôn ngữ phụ đề", "Caption language")}>
              {modes.map(mode => <button key={mode} type="button" aria-pressed={captionLangMode === mode} onClick={() => setCaptionLangMode(mode)}
                className="min-h-9 min-w-10 cursor-pointer px-2.5 py-1.5 aria-pressed:bg-[#1d63ed]">{mode}</button>)}
            </div>
            {(lastEn || lastVi) && <span className="inline-flex items-center gap-1 rounded-full border border-emerald-800 px-2 py-1 text-xs text-emerald-300">
              <BookmarkCheck size={13} />{t("Phụ đề trong phiên", "Captions this session")} ({Math.max(enTrans.length, vnTrans.length)})
            </span>}
          </div>
          {showEn && showVi && (lastEn || lastVi) ? <div className="text-sm break-words">
            {/* Giảng viên có thể nói tiếng Việt hoặc tiếng Anh: nhãn theo ngôn ngữ, ô lời gốc có dấu "Gốc". */}
            <CaptionScrollBoth enTrans={enTrans} vnTrans={vnTrans} enLabel={t("Tiếng Anh (EN)", "English (EN)")} viLabel={t("Tiếng Việt (VI)", "Vietnamese (VI)")} empty="" />
          </div> : <div className="space-y-1 text-sm break-words">
            {showEn && lastEn && <div><strong className="text-blue-300">{t("Tiếng Anh", "English")} (EN):</strong><CaptionScroll items={enTrans} empty="" /></div>}
            {showVi && lastVi && <div className="text-emerald-300"><strong>{t("Tiếng Việt", "Vietnamese")} (VI):</strong><CaptionScroll items={vnTrans} empty="" /></div>}
            {!(showEn && lastEn) && !(showVi && lastVi) && <p className="text-slate-400">{t("Đang chờ phụ đề…", "Waiting for captions…")}</p>}
          </div>}
        </section>
      </main>

      {chatOpen && <aside className="flex min-h-0 min-w-0 flex-col border-t border-slate-200 bg-white px-4 py-4.5 text-[#081a3c] lg:border-t-0 lg:border-l">
        <div className="mb-3.5 flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div><h2 className="text-lg font-bold">{t("Hỏi đáp Ẩn danh / Q&A", "Anonymous Q&A")}</h2><p className="text-sm text-slate-500">{info.title}</p></div>
          <button type="button" className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-xl border border-slate-200 text-slate-500 hover:bg-slate-100"
            aria-label={t("Thu Chat", "Hide chat")} onClick={() => setChatOpen(false)}><ChevronRight size={17} /></button>
        </div>
        <form onSubmit={submitQuestion}>
          <textarea className={input} aria-label={t("Câu hỏi cho giảng viên", "Question for the lecturer")}
            placeholder={t("Hỏi giảng viên trong buổi học này…", "Ask the lecturer during this lesson…")} maxLength={maxQuestion} rows={2}
            disabled={!isLive || sendState === "sending"} value={question} onChange={event => { setQuestion(event.target.value); setSendState("idle"); }} />
          <div className="my-2 flex min-h-10 items-center justify-between gap-2">
            <span className="inline-flex items-center gap-2 text-sm text-slate-700">
              <Check size={15} aria-hidden className="rounded-[3px] bg-blue-600 p-0.5 text-white" />
              {t("Ẩn danh với cả lớp", "Anonymous to the class")}
            </span>
            <button type="submit" className={primary + " size-9 px-0"} disabled={!isLive || !question.trim() || sendState === "sending"}
              aria-label={t("Gửi câu hỏi", "Send question")}><Send size={17} /></button>
          </div>
          <RoomQuestionTranslation value={question} limit={maxQuestion} disabled={sendState === "sending"} t={t}
            onApply={(source, translated) => setQuestion(current => current === source ? translated : current)} />
          {sendState === "sent" && <p role="status" className="mb-2 text-sm text-emerald-700">{t("Đã gửi câu hỏi.", "Question sent.")}</p>}
          {sendState === "error" && <p role="alert" className="mb-2 text-sm text-red-700">{t("Chưa xác nhận được câu hỏi đã lưu. Vui lòng thử lại.", "Could not confirm the question was saved. Please retry.")}</p>}
        </form>
        <section className="min-h-0 flex-1 overflow-y-auto">
          <h3 className="mb-2 text-sm font-semibold">{t("Câu hỏi trong buổi học", "Lesson questions")} ({groups.length})</h3>
          {feedError && <p role="alert" className="text-sm text-red-700">{t("Không tải được câu hỏi.", "Could not load questions.")}{" "}
            <button className="cursor-pointer underline" type="button" onClick={() => setRefresh(value => value + 1)}>{t("Thử lại", "Retry")}</button></p>}
          {removeError && <p role="alert" className="mb-2 text-sm text-red-700">{t("Chưa xóa được câu hỏi. Bạn có thể thử lại.", "Could not delete the question. Please retry.")}</p>}
          {!feedError && !groups.length && <p className="text-sm text-slate-500">{t("Chưa có câu hỏi trong buổi học.", "No questions in this lesson yet.")}</p>}
          {groups.map(group => <details key={group.id} className="mb-2 rounded-2xl bg-slate-100 px-3.5 py-2.5 text-sm">
            <summary className="cursor-pointer list-none">
              <strong className="block font-semibold">{group.title}</strong>
              <span className="text-slate-500">{t("Người gửi: Ẩn danh", "Sender: Anonymous")} · {group.questionCount} {t("câu hỏi", "questions")}</span>
            </summary>
            <ul className="mt-2 list-disc space-y-1 pl-4">{group.questions.map(item => <li key={item.id}>{item.text}
              {item.isOwn && <button type="button" disabled={removingId === item.id} onClick={() => void removeOwnQuestion(item.id)}
                className="ml-2 cursor-pointer text-xs font-semibold text-red-700 underline disabled:opacity-50"
                aria-label={t("Xóa câu hỏi của tôi", "Delete my question")}>{removingId === item.id ? t("Đang xóa…", "Deleting…") : t("Xóa", "Delete")}</button>}
            </li>)}</ul>
            {group.answer && <p className="mt-2 rounded-lg bg-blue-50 p-2 text-blue-900">{(language === "vi" ? group.answer.vi || group.answer.en : group.answer.en || group.answer.vi)}</p>}
          </details>)}
        </section>
        <Link href={materials} className="mt-4 rounded-2xl border border-blue-200 bg-blue-50 p-3.5 text-sm text-blue-950 hover:bg-blue-100">
          <strong className="flex items-center gap-2"><Bot size={17} />{t("Tài liệu & ghi chú buổi học", "Lesson materials & notes")}</strong>
          <span className="mt-1 block text-slate-600">{t("Xem ghi chú tự động đã được lưu cho buổi học", "View the saved automatic lesson notes")}</span>
        </Link>
      </aside>}
    </div>

    <footer className="flex min-h-16 shrink-0 flex-wrap items-center justify-between gap-2.5 border-t border-slate-800 bg-[#101b39] px-4 py-2.5 sm:px-7">
      <span className="inline-flex min-h-9 items-center gap-2 rounded-xl bg-slate-800 px-3 font-mono text-sm text-slate-200" title={t("Slide theo giảng viên", "Slides follow the lecturer")}>
        <ChevronLeft size={15} className="text-slate-500" aria-hidden /> Slide {slides.total ? slides.page + "/" + slides.total : "—"} <ChevronRight size={15} className="text-slate-500" aria-hidden /><Lock size={14} className="text-amber-300" />
      </span>
      <div className="order-3 flex flex-wrap gap-2 sm:order-0">
        <button type="button" className={primary + " min-h-9"} onClick={() => setCaptionLangMode(modes[(modes.indexOf(captionLangMode) + 1) % modes.length])}>
          <Languages size={16} />{t("Dịch", "Captions")} · {captionLangMode}
        </button>
        <button type="button" className={control} disabled={!isLive || speechPhase !== "idle"} onClick={() => { speech.current?.showModal(); void recordSpeech(); }} aria-label={t("Bật micro để nhập câu hỏi", "Use the microphone to draft a question")}><MicOff size={16} />Mic</button>
        <button type="button" className={control} disabled={!media.isPresenting && (!media.ready || !media.allowStudents || !!media.presenter)}
          title={!media.allowStudents ? t("Giảng viên chưa mở quyền chia sẻ", "The lecturer has not opened sharing") : undefined}
          onClick={() => media.isPresenting ? media.stop() : void media.start("screen")}><Lock size={16} />
          {media.isPresenting ? t("Dừng chia sẻ", "Stop sharing") : media.allowStudents ? t("Chia sẻ màn hình", "Share screen") : t("Chia sẻ (Khóa)", "Share (Locked)")}
        </button>
        <button type="button" className={chatOpen ? primary + " min-h-9" : control} aria-expanded={chatOpen} onClick={() => setChatOpen(value => !value)}>
          <MessageSquare size={16} />{chatOpen ? t("Thu Chat", "Hide chat") : t("Mở Chat", "Show chat")}
        </button>
        <button type="button" className={control + " aria-pressed:bg-blue-700"} aria-pressed={penActive} onClick={() => setPenActive(value => !value)}>
          <PenTool size={16} />{t("Bút tương tác", "Annotation pen")}
        </button>
      </div>
      {media.problem && <span role="status" className="text-sm text-amber-200">{media.problem === "denied"
        ? t("Quyền chia sẻ đã bị khóa.", "Sharing is locked.")
        : t("Không thể mở hoặc nhận chia sẻ màn hình.", "Could not start or receive screen sharing.")}</span>}
      <button type="button" className={primary + " min-h-9 bg-[#ec0012] px-4 hover:bg-red-700"} onClick={onExit}>{t("Rời khỏi", "Leave")}</button>
    </footer>

    <dialog ref={speech} onClose={() => stopSpeech.current?.()} className="m-auto w-[min(92vw,540px)] rounded-2xl bg-white p-5 text-slate-900 backdrop:bg-slate-950/70">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-lg font-bold">{t("Soạn câu hỏi bằng giọng nói", "Draft a question by voice")}</h2>
        <button type="button" className="cursor-pointer" onClick={() => speech.current?.close()} aria-label={t("Đóng", "Close")}><X size={19} /></button>
      </div>
      <p className="mb-3 text-sm text-slate-600">{t("Ghi âm hoặc nhập nội dung để chuẩn bị câu hỏi cho giảng viên.", "Record or type to draft a question for the lecturer.")}</p>
      <textarea className={input} rows={4} aria-label={t("Nội dung câu hỏi", "Question draft")} maxLength={maxQuestion} value={speechDraft} onChange={event => setSpeechDraft(event.target.value)} />
      {speechError && <p role="alert" className="mb-2 text-sm text-red-700">{t("Không nhận dạng được ghi âm. Bạn vẫn có thể nhập nội dung.", "Could not transcribe the recording. You can still type your question.")}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className={control} disabled={speechPhase === "opening" || speechPhase === "transcribing"} onClick={() => void recordSpeech()}>
          {speechPhase === "recording" ? t("Dừng ghi âm", "Stop recording") : speechPhase === "opening" ? t("Đang mở micro…", "Opening microphone…") :
            speechPhase === "transcribing" ? t("Đang nhận dạng…", "Transcribing…") : t("Ghi âm", "Record")}
        </button>
        <button type="button" className={primary} disabled={speechPhase !== "idle" || !speechDraft.trim() || sendState === "sending"} onClick={() => {
          setQuestion(speechDraft.trim()); setSendState("idle"); setSpeechDraft(""); setChatOpen(true); speech.current?.close();
        }}>{t("Đưa vào ô câu hỏi", "Use in question box")}</button>
      </div>
    </dialog>
  </div>;
}
