"use client";

import CaptionScroll, { CaptionScrollBoth } from "@/components/room/CaptionScroll";
import { PEN_COLORS, PenDisplay, PenDrawLayer, PenToolbar, type Stroke } from "@/components/room/PenLayer";
import { StageControls, useStageView } from "@/components/room/StageControls";
import { useAppLanguage } from "@/lib/language";
import { uploadSessionFile } from "@/services/session-files.service";
import { last } from "@/lib/compat";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Camera, ChevronLeft, ChevronRight, FileUp, ListChecks, Lock, MessageSquare, Mic, MonitorUp, PenTool, Presentation, Sparkles, Users, X } from "lucide-react";
import { aiFetch } from "@/lib/ai";
import api from "@/services/api";
import type { TranScript } from "@/types";
import { control, primary, StageVideo } from "./LiveClassroomView";
import { LecturerPollStage, LecturerQuickPoll, type LecturerPoll } from "./LecturerQuickPoll";
import { useRoomMedia } from "./useRoomMedia";
import { ParticipantsDialog } from "./ParticipantsDialog";
import { PresentFilesDialog } from "./PresentFilesDialog";

const SlideFollower = dynamic(() => import("@/components/room/SlideFollower/SlideFollower"), { ssr: false });

type Session = { id: string; title: string; className: string; status: string; deliveryMode: string; studentCount: number };
type Question = { id: string; text: string; timestamp: string };
type Cluster = { representative_id: string; representative_text: string; total_count: number; questions: Question[] };
type Answer = { representative_id: string; answer_text: string };
type Author = { clientId: string; studentName: string | null; studentEmail: string | null };
type SessionMaterial = {
  fileId: string;
  fileName: string;
  extension: string;
  firstSlide: { number: number; title: string | null; text: string | null; imageUrl: string | null } | null;
  previewUrl: string | null;
};

interface Props {
  sessionId: string;
  enTrans: TranScript[];
  vnTrans: TranScript[];
  speechLang: "auto" | "en" | "vi";
  onSpeechLang: (value: Props["speechLang"]) => void;
  onMic: (isMuted: boolean) => Promise<boolean>;
  onRoomStatus: (active: boolean) => void;
  onExit: () => void;
}

const apiRoot = "/auth/lecturer/sessions/";
const input = "w-full rounded-xl border border-slate-200 px-3 py-2 text-sm";
const captionModes = ["EN", "VI", "ALL"] as const;
type CaptionMode = (typeof captionModes)[number];
const compactControl = "max-[1280px]:size-9 max-[1280px]:gap-0 max-[1280px]:px-0";
const compactLabel = "max-[1280px]:sr-only";

export default function LecturerClassroomView(props: Props) {
  const language = useAppLanguage();
  const t = (vi: string, en: string) => language === "vi" ? vi : en;
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const request = new AbortController();
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const { data } = await api.get<{ session: Session }>(apiRoot + encodeURIComponent(props.sessionId), { signal: request.signal });
        if (!request.signal.aborted) { setSession(data.session); setError(false); props.onRoomStatus(data.session.status === "live"); }
      } catch {
        if (!request.signal.aborted) setError(true);
      } finally {
        loading = false;
      }
    }
    void load();
    const timer = window.setInterval(load, 8_000);
    return () => { request.abort(); window.clearInterval(timer); props.onRoomStatus(false); };
  }, [props.sessionId, props.onRoomStatus, retry]);

  if (!session || session.status !== "live") {
    // Nói rõ vì sao chưa vào được phòng (thay cho một câu chung): buổi trực tiếp (offline), chưa bắt đầu, hoặc đã kết thúc.
    const offline = session?.deliveryMode?.toUpperCase() === "OFFLINE";
    const reason = !session ? t("Đang vào phòng học…", "Joining the classroom…")
      : session.status === "ended" ? t("Buổi học đã kết thúc.", "This session has ended.")
        : offline ? t("Buổi học này được lên lịch học trực tiếp (offline) nên không mở phòng học trực tuyến. Hãy đổi hình thức học sang Online trong lịch học rồi bắt đầu lại.",
          "This session is scheduled as in-person (offline), so the online classroom is not available. Change the delivery mode to Online in the schedule, then start it again.")
          : t("Buổi học chưa bắt đầu. Hãy bấm “Bắt đầu buổi học” ở trang chi tiết buổi học.", "The session has not started. Press “Start session” on the session details page.");
    return <main className="grid min-h-dvh place-items-center bg-[#0b132b] px-6 text-center text-white">
      <div className="max-w-md">
        <p role={error ? "alert" : "status"}>{error ? t("Không tải được phòng học hoặc bạn không phụ trách buổi này.", "Could not load the classroom, or you are not in charge of this session.") : reason}</p>
        <div className="mt-3 flex flex-wrap justify-center gap-2">
          {error && <button className={primary} type="button" onClick={() => { setError(false); setRetry(value => value + 1); }}>{t("Thử lại", "Retry")}</button>}
          {session && !error && session.status !== "ended" && <Link href={"/giangvien/classroom/" + encodeURIComponent(session.id)} className={primary}>{t("Mở chi tiết buổi học", "Open session details")}</Link>}
          <button className={control} type="button" onClick={props.onExit}>{t("Về danh sách buổi học", "Back to sessions")}</button>
        </div>
      </div>
    </main>;
  }
  return <LecturerRoom {...props} session={session} />;
}

function LecturerRoom({ session, enTrans, vnTrans, onMic, onExit }: Props & { session: Session }) {
  const sid = session.id;
  const path = apiRoot + encodeURIComponent(sid);
  const quickPath = path + "/quick-questions";
  const isOnline = session.deliveryMode?.toUpperCase() === "ONLINE";
  const language = useAppLanguage();
  const t = (vi: string, en: string) => language === "vi" ? vi : en;
  const media = useRoomMedia(isOnline);
  const [chat, setChat] = useState(false);
  const [pen, setPen] = useState(false);
  const [mic, setMic] = useState(false);
  const [micBusy, setMicBusy] = useState(false);
  const [slides, setSlides] = useState({ page: 1, total: 0 });
  const { attach: attachStage, view: stageView } = useStageView(direction => void changeSlide(slides.page + direction));
  const [penPages, setPenPages] = useState<Record<number, Stroke[]>>({});  // nét bút của giảng viên theo trang
  const [penColor, setPenColor] = useState<string>(PEN_COLORS.blue);
  const penTimer = useRef<number | undefined>(undefined);
  const penLatest = useRef<{ page: number; strokes: Stroke[] } | null>(null);
  const [materialReload, setMaterialReload] = useState(0);
  const presentDialog = useRef<HTMLDialogElement>(null);
  const [presentOpen, setPresentOpen] = useState(false);
  const [material, setMaterial] = useState<SessionMaterial | null>(null);
  const [preview, setPreview] = useState({ fileId: "", src: "" });
  const [sharingFile, setSharingFile] = useState(false);
  const [notice, setNotice] = useState("");
  const [captionMode, setCaptionMode] = useState<CaptionMode>("ALL");
  const [poll, setPoll] = useState<LecturerPoll>();
  const [closing, setClosing] = useState(false);
  const [pollReload, setPollReload] = useState(0);
  const [groups, setGroups] = useState<Cluster[]>([]);
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [authors, setAuthors] = useState<Author[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [replying, setReplying] = useState("");
  const [qaError, setQaError] = useState(false);
  const [qaReload, setQaReload] = useState(0);
  const quickDialog = useRef<HTMLDialogElement>(null);
  const participants = useRef<HTMLDialogElement>(null);
  const [participantsOpen, setParticipantsOpen] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const syncedMaterial = useRef<string | null>(null);
  const onPageChange = useCallback((page: number, total: number) => setSlides({ page, total }), []);
  const materialFileId = material?.fileId || "";

  useEffect(() => {
    const request = new AbortController();
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const { data } = await api.get<{ material: SessionMaterial | null }>(path + "/materials", { signal: request.signal });
        if (!request.signal.aborted) setMaterial(data.material);
      } catch {
        // The room can still run normally when a session has no imported material.
      } finally { loading = false; }
    }
    void load();
    const timer = window.setInterval(load, 30_000);
    return () => { request.abort(); window.clearInterval(timer); };
  }, [path, materialReload]);

  useEffect(() => {
    let active = true;
    let objectUrl = "";
    const previewUrl = material?.previewUrl;
    if (!previewUrl || !previewUrl.startsWith("/")) return () => { active = false; };
    void api.get<Blob>(previewUrl, { responseType: "blob" })
      .then(({ data }) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(data);
        setPreview({ fileId: materialFileId, src: objectUrl });
      })
      .catch(() => {});
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [materialFileId, material?.previewUrl]);

  useEffect(() => {
    const previewUrl = material?.previewUrl;
    if (!material || !previewUrl || material.extension !== "pdf" || syncedMaterial.current === material.fileId) return;
    const importedMaterial: SessionMaterial = material;
    const importedPreviewUrl: string = previewUrl;
    let active = true;
    async function syncImportedPdf() {
      try {
        const stateResponse = await aiFetch("/api/v1/slides/state", { cache: "no-store" }, sid);
        if (!stateResponse.ok || !active) return;
        const state = await stateResponse.json() as { has_file?: boolean };
        if (state.has_file) {
          syncedMaterial.current = importedMaterial.fileId;
          return;
        }
        const source = importedPreviewUrl.startsWith("/")
          ? await api.get<Blob>(importedPreviewUrl, { responseType: "blob" }).then(({ data }) => data)
          : await fetch(importedPreviewUrl).then(response => {
            if (!response.ok) throw new Error();
            return response.blob();
          });
        if (!active) return;
        const response = await aiFetch("/api/v1/slides/file", {
          method: "POST",
          headers: { "Content-Type": "application/pdf", "X-Filename": encodeURIComponent(importedMaterial.fileName) },
          body: source,
        }, sid);
        if (!response.ok) throw new Error();
        syncedMaterial.current = importedMaterial.fileId;
      } catch {
        // The persisted preview remains visible; the next material refresh can retry the sync.
      }
    }
    void syncImportedPdf();
    return () => { active = false; };
  }, [material, sid]);

  useEffect(() => {
    const request = new AbortController();
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const { data } = await api.get<{ questions: LecturerPoll[] }>(quickPath, { signal: request.signal });
        if (!request.signal.aborted) setPoll(data.questions.find(item => item.isOpen && ["POLL", "MULTIPLE_CHOICE", "TRUE_FALSE"].includes(item.questionType)));
      } catch {
        if (!request.signal.aborted) setNotice("Không tải được câu hỏi nhanh. Hệ thống sẽ thử lại.");
      } finally { loading = false; }
    }
    void load();
    const timer = window.setInterval(load, 4000);
    return () => { request.abort(); window.clearInterval(timer); };
  }, [quickPath, pollReload]);

  useEffect(() => {
    if (!chat) return;
    const request = new AbortController();
    let loading = false;
    let previousQuestions = "";
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const [questionsResponse, answersResponse] = await Promise.all([
          aiFetch("/api/v1/questions", { signal: request.signal }, sid),
          aiFetch("/api/v1/answers", { signal: request.signal }, sid),
        ]);
        if (!questionsResponse.ok || !answersResponse.ok) throw new Error();
        const { questions } = await questionsResponse.json() as { questions: Question[] };
        const { answers } = await answersResponse.json() as { answers: Answer[] };
        if (request.signal.aborted) return;
        setAnswers(answers);
        const fingerprint = JSON.stringify(questions);
        if (fingerprint !== previousQuestions) {
          const metadata = api.get<{ items: Author[] }>("/learning/sessions/" + encodeURIComponent(sid) + "/questions", { signal: request.signal })
            .then(({ data }) => { if (!request.signal.aborted) setAuthors(data.items); }).catch(() => {});
          if (!questions.length) setGroups([]);
          else {
            const response = await aiFetch("/api/v1/questions/aggregate", {
              method: "POST", headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ questions }), signal: request.signal,
            }, sid);
            if (!response.ok) throw new Error();
            const result = await response.json() as { clusters: Cluster[] };
            if (!request.signal.aborted) setGroups(result.clusters);
          }
          await metadata;
          previousQuestions = fingerprint;
        }
        if (!request.signal.aborted) setQaError(false);
      } catch {
        if (!request.signal.aborted) setQaError(true);
      } finally { loading = false; }
    }
    void load();
    const timer = window.setInterval(load, 8000);
    return () => { request.abort(); window.clearInterval(timer); };
  }, [chat, qaReload, sid]);

  /** "Học liệu": chỉ lưu file vào học liệu của buổi (PDF, Word, PowerPoint, ODT, ODP), KHÔNG đổi slide đang chiếu. */
  async function saveMaterial(file: File) {
    if (sharingFile) return;
    const extension = last(file.name.split("."))?.toLowerCase();
    if (!extension || !["pdf", "ppt", "pptx", "doc", "docx", "odt", "odp"].includes(extension) || file.size > 20 * 1024 * 1024) {
      setNotice(t("Chọn PDF, PowerPoint, Word, ODT hoặc ODP tối đa 20 MB.", "Choose a PDF, PowerPoint, Word, ODT or ODP file up to 20 MB."));
      return;
    }
    setSharingFile(true);
    setNotice(t("Đang lưu file…", "Saving the file…"));
    try {
      await uploadSessionFile(sid, file, false);
      setMaterialReload(value => value + 1);
      setNotice(t("Đã lưu “" + file.name + "” vào học liệu (không thay đổi slide đang chiếu). Muốn chiếu, bấm “Trình chiếu”.",
        "Saved “" + file.name + "” to the session materials (the presented slide is unchanged). To present it, press “Present”."));
    } catch {
      setNotice(t("Không thể lưu file. Vui lòng thử lại.", "Could not save the file. Please try again."));
    } finally {
      setSharingFile(false);
    }
  }

  /** Đã chiếu xong một file cho cả phòng: về trang 1, xóa nét bút cũ, nhớ file đã đồng bộ. */
  const onPresented = useCallback((fileId: string, fileName: string) => {
    syncedMaterial.current = fileId;
    setPenPages({});
    setSlides(previous => ({ ...previous, page: 1 }));
    setMaterialReload(value => value + 1);
    setNotice((language === "vi" ? "Đang chiếu: " : "Now presenting: ") + fileName);
  }, [language]);

  function flushPen() {
    const latest = penLatest.current;
    penLatest.current = null;
    if (!latest) return;
    void aiFetch("/api/v1/slides/pen", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ page: latest.page, strokes: latest.strokes }) }, sid)
      .then(response => { if (!response.ok) setNotice(t("Không gửi được nét bút cho sinh viên.", "Could not send the pen marks to students.")); })
      .catch(() => setNotice(t("Không gửi được nét bút cho sinh viên.", "Could not send the pen marks to students.")));
  }

  /** Cập nhật nét của trang hiện tại và gửi cho sinh viên (gộp tối đa ~7 lần/giây khi đang vẽ, gửi ngay khi nhấc bút). */
  function updatePen(next: Stroke[], final: boolean) {
    const page = slides.page;
    setPenPages(previous => ({ ...previous, [page]: next }));
    penLatest.current = { page, strokes: next };
    if (final) {
      window.clearTimeout(penTimer.current);
      penTimer.current = undefined;
      flushPen();
    } else if (penTimer.current === undefined) {
      penTimer.current = window.setTimeout(() => { penTimer.current = undefined; flushPen(); }, 150);
    }
  }

  // Nét bút từ máy chủ: chỉ nhận khi vào phòng/đổi trang (tin "pen" là bản gửi lại chính nét của mình nên bỏ qua).
  const onPen = useCallback((strokes: Stroke[], page: number, source: "state" | "page" | "pen") => {
    if (source === "pen") return;
    setPenPages(previous => ({ ...previous, [page]: strokes }));
  }, []);
  useEffect(() => () => window.clearTimeout(penTimer.current), []);

  async function changeSlide(page: number) {
    if (page < 1 || page > slides.total) return;
    try {
      const response = await aiFetch("/api/v1/slides/event", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slide_number: page }) }, sid);
      if (!response.ok) throw new Error();
      setSlides(previous => ({ ...previous, page }));
    } catch { setNotice("Không chuyển được trang slide."); }
  }

  async function reply(event: FormEvent, group: Cluster) {
    event.preventDefault();
    const id = group.representative_id;
    const text = drafts[id]?.trim();
    if (replying || !text) return;
    setReplying(id);
    try {
      const response = await aiFetch("/api/v1/answers", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ representative_id: id, representative_text: group.representative_text,
          total_count: group.total_count, answer_text: text, question_ids: group.questions.map(item => item.id) }) }, sid);
      if (!response.ok) throw new Error();
      setDrafts(previous => ({ ...previous, [id]: "" }));
      setAnswers(previous => [...previous.filter(item => item.representative_id !== id), { representative_id: id, answer_text: text }]);
      setNotice("Đã gửi trả lời cho nhóm.");
    } catch { setNotice("Không gửi được trả lời. Nội dung nháp vẫn được giữ."); }
    finally { setReplying(""); }
  }

  async function closePoll() {
    if (!poll || closing) return;
    setClosing(true);
    try {
      await api.patch(quickPath + "/" + poll.id + "/close");
      setPoll(undefined);
      setPollReload(value => value + 1);
    } catch { setNotice("Không kết thúc được câu hỏi nhanh."); }
    finally { setClosing(false); }
  }

  async function toggleMic() {
    if (micBusy) return;
    setMicBusy(true);
    try { if (await onMic(mic)) setMic(!mic); }
    finally { setMicBusy(false); }
  }

  const lastEn = last(enTrans);
  const lastVi = last(vnTrans);
  const cameraOn = media.isPresenting && media.kind === "camera";
  const hasActiveShare = !!media.presenter;
  const participantCount = isOnline && media.ready ? media.studentCount : session.studentCount;
  const showEn = captionMode !== "VI";
  const showVi = captionMode !== "EN";
  const englishCaptionStatus = lastEn ? "Đã nhận" : "Đang chờ";
  const vietnameseCaptionStatus = lastVi ? "Đã dịch" : "Đang chờ";
  const showingImportedMaterial = !media.stream && slides.total === 0 && !!material;
  const previewSrc = material?.previewUrl?.startsWith("/")
    ? (preview.fileId === material.fileId ? preview.src : "")
    : material?.previewUrl || "";

  return <div data-testid="lecturer-online-classroom" className="flex h-dvh min-h-0 flex-col overflow-hidden bg-[#0b132b] text-white">
    <div className={"flex min-h-0 flex-1 flex-col lg:grid " + (chat ? "lg:grid-cols-[minmax(0,7fr)_minmax(285px,3fr)] xl:grid-cols-[minmax(0,3fr)_minmax(310px,1fr)]" : "lg:grid-cols-1")}>
      <main className="flex min-h-0 min-w-0 flex-1 flex-col gap-2.5 overflow-hidden p-3 max-lg:overflow-y-auto max-lg:landscape:flex-row max-lg:landscape:overflow-hidden">
        <div className={"grid flex-1 items-center gap-4 rounded-[20px] bg-white p-4 shadow-xl lg:min-h-0 " +
          (poll ? "lg:grid-cols-[minmax(0,3fr)_minmax(215px,2fr)]" : "")}>
          <div ref={attachStage} className={"relative h-full min-h-[200px] min-w-0 overflow-hidden rounded-xl max-lg:h-[34dvh] max-lg:max-h-[420px] max-lg:landscape:h-full max-lg:landscape:max-h-none lg:min-h-0 " + stageView.frameClass}>
            <SlideFollower onPageChange={onPageChange}
              emptyTitle={isOnline ? "Giảng viên chưa chia sẻ slide" : "Buổi học trực tiếp chưa có slide"}
              emptyDescription="Slide sẽ tự hiện và chuyển trang theo giảng viên."
              zoom={stageView.zoom} onPen={onPen}
              overlay={pen && !media.stream
                ? <PenDrawLayer strokes={penPages[slides.page] ?? []} onStrokes={updatePen} color={penColor} label={t("Lớp vẽ trên slide", "Slide drawing layer")} />
                : <PenDisplay strokes={penPages[slides.page] ?? []} label={t("Nét bút trên slide", "Pen marks on the slide")} />} />
            {showingImportedMaterial && <div className="absolute inset-0 z-10 grid place-items-center overflow-hidden bg-white p-4 text-center text-slate-800">
              {material.firstSlide?.imageUrl ? <div role="img" aria-label={material.firstSlide.title || "Slide bài giảng"}
                className="h-full w-full bg-contain bg-center bg-no-repeat" style={{ backgroundImage: `url(${material.firstSlide.imageUrl})` }} />
                : previewSrc ? <iframe className="h-full w-full border-0" src={`${previewSrc}#page=1&toolbar=0&navpanes=0`}
                  title={`Slide bài giảng: ${material.fileName}`} />
                  : material.firstSlide?.text ? <div className="max-w-2xl"><h2 className="text-xl font-bold">{material.firstSlide.title || "Bài giảng"}</h2><p className="mt-3 whitespace-pre-line text-sm text-slate-600">{material.firstSlide.text}</p></div>
                    : <p className="text-sm text-slate-500">Đang tải bài giảng đã import…</p>}
              <span className="absolute bottom-3 left-3 rounded-lg bg-slate-950/75 px-2.5 py-1 text-xs text-white">{material.fileName}</span>
            </div>}
            {isOnline && media.stream && <div className="absolute inset-0"><StageVideo stream={media.stream} /></div>}
            {pen && !media.stream && <PenToolbar color={penColor} onColor={setPenColor} t={t} onClear={() => updatePen([], true)} />}
            <StageControls view={stageView} />
          </div>
          {poll && <LecturerPollStage key={poll.id} poll={poll} endpoint={quickPath} onClose={() => void closePoll()} closing={closing} />}
        </div>
        <section className="shrink-0 rounded-[20px] border border-slate-700/70 bg-[#121c35] px-3.5 py-3 max-lg:landscape:w-[46%] max-lg:landscape:self-stretch max-lg:landscape:overflow-y-auto">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold text-blue-200/80">DỊCH THUẬT TRỰC TIẾP (LIVE CAPTIONS)</h2>
            <div className="inline-flex overflow-hidden rounded-xl border border-slate-700 text-xs font-bold" aria-label="Ngôn ngữ phụ đề">
              {captionModes.map(mode => <button key={mode} type="button" aria-pressed={captionMode === mode} onClick={() => setCaptionMode(mode)}
                className="min-h-9 min-w-10 cursor-pointer px-2.5 py-1.5 aria-pressed:bg-[#1d63ed]">{mode}</button>)}
            </div>
            <span className="max-lg:landscape:hidden inline-flex items-center gap-1 rounded-full border border-blue-800 px-2 py-0.5 text-xs text-blue-200" aria-label={`English captions: ${englishCaptionStatus}`}>
              <strong>EN</strong> {englishCaptionStatus}
            </span>
            <span className="max-lg:landscape:hidden inline-flex items-center gap-1 rounded-full border border-emerald-800 px-2 py-0.5 text-xs text-emerald-300" aria-label={`Vietnamese captions: ${vietnameseCaptionStatus}`}>
              <strong>VI</strong> {vietnameseCaptionStatus}
            </span>
            {!!(lastEn || lastVi) && <span className="rounded-full border border-emerald-800 px-2 py-0.5 text-xs text-emerald-300">
              Phụ đề trong phiên ({Math.max(enTrans.length, vnTrans.length)})
            </span>}
            <Link href={"/giangvien/classroom/" + encodeURIComponent(sid)} className={primary + " sm:ml-auto"}><Sparkles size={15} /> Tóm tắt AI Scription</Link>
          </div>
          {showEn && showVi ? <div className="text-sm">
            <CaptionScrollBoth enTrans={enTrans} vnTrans={vnTrans} enLabel="Giảng viên (EN)" viLabel="Phụ đề (VI)"
              enBadge={englishCaptionStatus} viBadge={vietnameseCaptionStatus} empty="Chưa có phụ đề. Bật mic và bắt đầu nói." />
          </div> : <div className="grid grid-cols-1 gap-2 text-sm" aria-live="polite">
            {showEn && <article className="min-w-0 rounded-xl bg-slate-900/50 px-2.5 py-2">
              <div className="flex items-center justify-between gap-2"><strong className="text-blue-300">Giảng viên (EN)</strong><span className="shrink-0 text-xs text-blue-200">{englishCaptionStatus}</span></div>
              <CaptionScroll items={enTrans} empty="Chưa có nội dung tiếng Anh." className="mt-1 text-slate-100" />
            </article>}
            {showVi && <article className="min-w-0 rounded-xl bg-slate-900/50 px-2.5 py-2">
              <div className="flex items-center justify-between gap-2"><strong className="text-emerald-300">Phụ đề (VI)</strong><span className="shrink-0 text-xs text-emerald-300">{vietnameseCaptionStatus}</span></div>
              <CaptionScroll items={vnTrans} empty="Chưa có bản dịch tiếng Việt." className="mt-1 text-slate-100" />
            </article>}
          </div>}
        </section>
      </main>
      {chat && <aside className="fixed inset-x-3 top-[68px] bottom-[76px] z-30 flex min-h-0 min-w-0 flex-col gap-3 overflow-hidden rounded-2xl border border-slate-200 bg-white p-4 text-[#081a3c] shadow-2xl lg:static lg:z-auto lg:rounded-none lg:border-y-0 lg:border-r-0 lg:border-l lg:shadow-none">
        <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div><h2 className="font-bold">Hỏi đáp sinh viên</h2><p className="text-sm text-slate-500">{session.title}</p></div>
          <button type="button" aria-label="Thu Chat" onClick={() => setChat(false)} className="rounded-lg border border-slate-200 p-1.5 text-slate-500"><ChevronRight size={17} /></button>
        </div>
        {qaError && <p className="text-sm text-red-700" role="alert">Không tải được nhóm câu hỏi. <button type="button" className="underline" onClick={() => setQaReload(value => value + 1)}>Thử lại</button></p>}
        {!qaError && !groups.length && <p className="text-sm text-slate-500">Chưa có câu hỏi trong buổi này.</p>}
        {groups.slice(0, 1).map((group, index) => {
          const id = group.representative_id;
          const answer = answers.find(item => item.representative_id === id);
          const members = new Set(group.questions.map(item => item.id));
          const people = [...new Map(authors.filter(item => item.studentName && members.has(item.clientId))
            .map(item => [item.studentEmail || item.studentName, item])).values()];
          return <article key={id} className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50 p-3 text-sm">
            <h3 className="font-bold">Nhóm #{index + 1} · {group.total_count} câu hỏi</h3>
            <p className="break-words">{group.representative_text}</p>
            {people.length > 0 && <ul className="text-xs text-slate-600">{people.map(person => <li key={person.studentEmail || person.studentName}>
              {person.studentName}{person.studentEmail && <span> ({person.studentEmail})</span>}
            </li>)}</ul>}
            {answer && <p className="rounded-lg bg-blue-50 p-2 text-blue-950">{answer.answer_text}</p>}
            <form onSubmit={event => void reply(event, group)} className="space-y-2">
              <textarea aria-label={"Trả lời nhóm " + (index + 1)} className={input + " bg-white"} rows={2} maxLength={10000}
                placeholder="Nhập câu trả lời 1–nhiều…" value={drafts[id] || ""} onChange={event => setDrafts(previous => ({ ...previous, [id]: event.target.value }))} />
              <button type="submit" className={primary + " w-full"} disabled={!!replying || !drafts[id]?.trim()}>
                {replying === id ? "Đang gửi…" : "Gửi câu trả lời 1–nhiều"}
              </button>
            </form>
          </article>;
        })}
        {groups.length > 1 && <p className="text-xs text-slate-500">Còn {groups.length - 1} nhóm câu hỏi trong Dashboard giảng viên.</p>}
        <Link href={"/dashboard/teacher?session=" + encodeURIComponent(sid)} className="mt-auto text-sm text-blue-700 hover:underline">Mở Dashboard Giảng Viên ↗</Link>
      </aside>}
    </div>
    {(notice || media.problem) && <div role="status" className="flex items-center justify-between gap-2 bg-slate-800 px-4 py-1 text-sm text-amber-100">
      <span>{notice || "Không thể mở hoặc nhận chia sẻ. Kiểm tra quyền trình duyệt và kết nối phòng."}</span>
      {notice && <button type="button" aria-label="Đóng thông báo" className="grid size-9 shrink-0 place-items-center rounded-lg hover:bg-slate-700" onClick={() => setNotice("")}><X size={16} /></button>}
    </div>}
    <footer className="relative flex min-h-16 shrink-0 items-center gap-1.5 overflow-x-auto overflow-y-hidden overscroll-x-contain border-t border-slate-800 bg-[#101b39] px-3 py-2.5 pb-[max(0.625rem,env(safe-area-inset-bottom))] [scrollbar-width:thin]">
      <div className="flex shrink-0 gap-1.5">
        <button type="button" className={control + " px-2"} aria-label="Slide trước" disabled={slides.page <= 1} onClick={() => void changeSlide(slides.page - 1)}><ChevronLeft size={15} /></button>
        <span className="my-auto text-sm"><span className={compactLabel}>Slide </span>{slides.total ? slides.page + "/" + slides.total : "—"}</span>
        <button type="button" className={control + " px-2"} aria-label="Slide tiếp theo" disabled={slides.page >= slides.total} onClick={() => void changeSlide(slides.page + 1)}><ChevronRight size={15} /></button>
      </div>
      <div className="flex min-w-max flex-1 items-center justify-end gap-1.5">
        <button type="button" title="Mic STT" className={control + " " + compactControl + " aria-pressed:bg-emerald-700"} aria-pressed={mic} disabled={micBusy} onClick={() => void toggleMic()}><Mic size={15} /><span className={compactLabel}>Mic STT {mic ? "Bật" : "Tắt"}</span></button>
        <button type="button" title="Sinh viên tham gia" className={control + " " + compactControl} onClick={() => { setParticipantsOpen(true); participants.current?.showModal(); }}><Users size={16} /><span className={compactLabel}>Tham gia ({participantCount})</span></button>
        {isOnline && <>
          <button type="button" title="Camera" className={primary + " " + compactControl} aria-pressed={cameraOn} disabled={!media.ready || (hasActiveShare && !cameraOn)} onClick={() => cameraOn ? media.stop() : void media.start("camera")}><Camera size={16} /><span className={compactLabel}>Camera</span></button>
          <button type="button" title={media.allowStudents ? "Tắt quyền sinh viên chia sẻ" : "Cho phép sinh viên chia sẻ"} className={control + " " + compactControl + " bg-orange-600! hover:bg-orange-700!"} disabled={!media.ready}
            aria-pressed={media.allowStudents} onClick={() => media.grant(!media.allowStudents)}><Lock size={15} /><span className={compactLabel}>{media.allowStudents ? "Tắt quyền SV share" : "Cho phép SV share"}</span></button>
          <button type="button" title="Chia sẻ màn hình" className={control + " " + compactControl} disabled={!media.ready || hasActiveShare} onClick={() => void media.start("screen")}><MonitorUp size={16} /><span className={compactLabel}>Chia sẻ màn hình</span></button>
          <button type="button" title="Tắt chia sẻ" className={control + " " + compactControl + " bg-red-600! hover:bg-red-700!"} disabled={!media.ready || !hasActiveShare} onClick={media.stop}><X size={16} /><span className={compactLabel}>Tắt share</span></button>
        </>}
        <button type="button" title={t("Tải file làm học liệu (không đổi slide)", "Upload a file as session material (does not change the slide)")} className={control + " " + compactControl} disabled={sharingFile} onClick={() => fileInput.current?.click()}><FileUp size={16} /><span className={compactLabel}>{sharingFile ? t("Đang lưu…", "Saving…") : t("Học liệu", "Materials")}</span></button>
        <input ref={fileInput} type="file" accept=".pdf,.ppt,.pptx,.doc,.docx,.odt,.odp" hidden aria-label={t("Chọn file làm học liệu", "Choose a file as session material")} onChange={event => {
          const file = event.target.files?.[0]; event.target.value = ""; if (file) void saveMaterial(file);
        }} />
        <button type="button" title={t("Đổi file trình chiếu", "Change presented file")} className={primary + " " + compactControl} onClick={() => { setPresentOpen(true); presentDialog.current?.showModal(); }}><Presentation size={16} /><span className={compactLabel}>{t("Trình chiếu", "Present")}</span></button>
        <button type="button" title="Tạo câu hỏi nhanh" className={primary + " " + compactControl} onClick={() => quickDialog.current?.showModal()}><ListChecks size={16} /><span className={compactLabel}>Tạo câu hỏi nhanh</span></button>
        <button type="button" title={chat ? "Thu Q&A" : "Mở Q&A"} className={(chat ? primary : control) + " " + compactControl} aria-expanded={chat} onClick={() => setChat(value => !value)}><MessageSquare size={16} /><span className={compactLabel}>{chat ? "Thu Q&A" : "Mở Q&A"}</span></button>
        <button type="button" title="Bút tương tác" className={control + " " + compactControl + " aria-pressed:bg-blue-700"} aria-pressed={pen} onClick={() => setPen(value => !value)}><PenTool size={16} /><span className={compactLabel}>Bút</span></button>
      </div>
      <button type="button" aria-label="Thoát phòng học" title="Thoát phòng học" className={primary + " " + compactControl + " shrink-0 bg-red-600! hover:bg-red-700!"} onClick={onExit}><X size={16} /><span className={compactLabel}>Thoát</span></button>
    </footer>
    <LecturerQuickPoll dialog={quickDialog} endpoint={quickPath}
      onPublish={() => { setPollReload(value => value + 1); setNotice("Đã phát câu hỏi nhanh."); }} />
    <PresentFilesDialog dialog={presentDialog} open={presentOpen} onClosed={() => setPresentOpen(false)} sessionId={sid}
      onPresented={onPresented} canShareScreen={isOnline && media.ready && !hasActiveShare} onShareScreen={() => void media.start("screen")} />
    <ParticipantsDialog dialog={participants} open={participantsOpen} onClosed={() => setParticipantsOpen(false)}
      sessionId={sid} live={session.status === "live"}
      summary={isOnline
        ? (media.ready ? participantCount + " sinh viên đang kết nối trong room." : "Đang kết nối room để nhận số người tham gia.")
        : participantCount + " sinh viên đã được ghi nhận trong buổi học trực tiếp."}
      detailHref={"/giangvien/classroom/" + encodeURIComponent(sid)} />
  </div>;
}
