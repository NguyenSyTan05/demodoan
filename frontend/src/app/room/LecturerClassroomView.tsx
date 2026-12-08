"use client";

import { CaptionScrollBoth } from "@/components/room/CaptionScroll";
import { PEN_COLORS, PenDisplay, PenDrawLayer, PenToolbar, type Stroke } from "@/components/room/PenLayer";
import { StageControls, useStageView } from "@/components/room/StageControls";
import { useAppLanguage } from "@/lib/language";
import { setPresentingFile, uploadSessionFile } from "@/services/session-files.service";
import RoomQuestionTranslation from "./RoomQuestionTranslation";
import { last, timeoutSignal } from "@/lib/compat";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Camera, ChevronLeft, ChevronRight, FileUp, ListChecks, Lock, MessageSquare, Mic, MonitorUp, PenTool, Presentation, Sparkles, Users, X } from "lucide-react";
import { aiFetch } from "@/lib/ai";
import api from "@/services/api";
import type { CaptionNotice, TranScript } from "@/types";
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
  /** Cảnh báo phụ đề: máy chủ bỏ câu vì quá tải, hoặc giảng viên đang nói khác ngôn ngữ đã chọn. */
  captionNotice?: CaptionNotice | null;
  onDismissCaptionNotice?: () => void;
  speechLang: "auto" | "en" | "vi";
  onSpeechLang: (value: Props["speechLang"]) => void;
  onMic: (isMuted: boolean) => Promise<boolean>;
  onRoomStatus: (active: boolean) => void;
  onExit: () => void;
}

const apiRoot = "/auth/lecturer/sessions/";
const input = "w-full rounded-xl border border-slate-200 px-3 py-2 text-sm";
// Nút EN / VI / ALL chọn ngôn ngữ đầu vào (giảng viên nói); đầu ra là ngôn ngữ còn lại. ALL = tự nhận.
const speechModes = [["EN", "en"], ["VI", "vi"], ["ALL", "auto"]] as const;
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

function LecturerRoom({ session, enTrans, vnTrans, captionNotice, onDismissCaptionNotice, speechLang, onSpeechLang, onMic, onExit }: Props & { session: Session }) {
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
  // Giảng viên đã đóng slide cho cả phòng: không tự chiếu lại học liệu cũ cho tới khi chọn "Trình chiếu" file mới.
  const [slideClosed, setSlideClosed] = useState(false);
  const [closingSlide, setClosingSlide] = useState(false);
  const [notice, setNotice] = useState("");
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
    if (slideClosed || !material || !previewUrl || material.extension !== "pdf" || syncedMaterial.current === material.fileId) return;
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
  }, [material, sid, slideClosed]);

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
        if (!request.signal.aborted) setNotice(t("Không tải được câu hỏi nhanh. Hệ thống sẽ thử lại.", "Could not load quick questions. Retrying shortly."));
      } finally { loading = false; }
    }
    void load();
    const timer = window.setInterval(load, 4000);
    return () => { request.abort(); window.clearInterval(timer); };
    // `t` chỉ dùng cho thông báo lỗi; đổi ngôn ngữ không cần tải lại câu hỏi nhanh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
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

  /** Đóng slide đang chiếu cho cả phòng (sinh viên thấy màn hình chờ). */
  async function closeSlide() {
    if (closingSlide || sharingFile) return;
    setClosingSlide(true);
    try {
      const response = await aiFetch("/api/v1/slides/file", { method: "DELETE", signal: timeoutSignal(8000) }, sid);
      if (!response.ok) throw new Error("close failed");
      setSlideClosed(true);
      setSlides({ page: 1, total: 0 });
      setPenPages({});
      setPen(false);
      await setPresentingFile(sid, null).catch(() => {});
      setNotice(t("Đã đóng slide. Chọn “Trình chiếu” để mở slide khác.", "Slides closed. Select “Present” to open another deck."));
    } catch {
      setNotice(t("Chưa đóng được slide. Vui lòng thử lại.", "Could not close the slides. Please try again."));
    } finally {
      setClosingSlide(false);
    }
  }

  /** Đã chiếu xong một file cho cả phòng: về trang 1, xóa nét bút cũ, nhớ file đã đồng bộ. */
  const onPresented = useCallback((fileId: string, fileName: string) => {
    syncedMaterial.current = fileId;
    setSlideClosed(false);
    setPenPages({});
    setSlides(previous => ({ ...previous, page: 1 }));
    setMaterialReload(value => value + 1);
    setNotice((language === "vi" ? "Đang chiếu: " : "Now presenting: ") + fileName); // i18n-ignore: đã chọn theo ngôn ngữ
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

  // Bút trên MÀN HÌNH đang chia sẻ: máy chủ gắn nét với đúng lần chia sẻ nên tự mất khi dừng/đổi chia sẻ.
  const screenShared = !!media.stream && media.kind === "screen";
  const [screenPen, setScreenPen] = useState<Stroke[]>([]);
  const screenPenDrawing = useRef(false);
  const screenPenLatest = useRef<Stroke[] | null>(null);
  const screenPenTimer = useRef<number | undefined>(undefined);
  useEffect(() => { if (!screenShared) setScreenPen([]); }, [screenShared, media.presenter]);
  useEffect(() => () => window.clearTimeout(screenPenTimer.current), []);
  // Tin từ máy chủ chỉ để nạp nét khi vào phòng; trong lúc đang vẽ bỏ qua để không ghi đè nét mới hơn.
  const onScreenPen = useCallback((_share: string, strokes: Stroke[]) => {
    if (!screenPenDrawing.current) setScreenPen(strokes);
  }, []);
  function flushScreenPen() {
    const strokes = screenPenLatest.current;
    screenPenLatest.current = null;
    if (!strokes) return;
    const failed = () => setNotice(t("Không gửi được nét bút trên màn hình cho sinh viên.", "Could not send the screen pen marks to students."));
    void aiFetch("/api/v1/slides/screen-pen", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strokes }) }, sid)
      .then(response => { if (!response.ok) failed(); })
      .catch(failed);
  }
  function updateScreenPen(next: Stroke[], final: boolean) {
    setScreenPen(next);
    screenPenDrawing.current = !final;
    screenPenLatest.current = next;
    if (final) {
      window.clearTimeout(screenPenTimer.current);
      screenPenTimer.current = undefined;
      flushScreenPen();
    } else if (screenPenTimer.current === undefined) {
      screenPenTimer.current = window.setTimeout(() => { screenPenTimer.current = undefined; flushScreenPen(); }, 150);
    }
  }

  async function changeSlide(page: number) {
    if (page < 1 || page > slides.total) return;
    try {
      const response = await aiFetch("/api/v1/slides/event", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slide_number: page }) }, sid);
      if (!response.ok) throw new Error();
      setSlides(previous => ({ ...previous, page }));
    } catch { setNotice(t("Không chuyển được trang slide.", "Could not change the slide.")); }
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
      setNotice(t("Đã gửi trả lời cho nhóm.", "Reply sent to the group."));
    } catch { setNotice(t("Không gửi được trả lời. Nội dung nháp vẫn được giữ.", "Could not send the reply. Your draft is kept.")); }
    finally { setReplying(""); }
  }

  async function closePoll() {
    if (!poll || closing) return;
    setClosing(true);
    try {
      await api.patch(quickPath + "/" + poll.id + "/close");
      setPoll(undefined);
      setPollReload(value => value + 1);
    } catch { setNotice(t("Không kết thúc được câu hỏi nhanh.", "Could not close the quick question.")); }
    finally { setClosing(false); }
  }

  async function toggleMic() {
    if (micBusy) return;
    setMicBusy(true);
    try {
      if (await onMic(mic)) setMic(!mic);
      else setNotice(t("Chưa bật được mic. Hãy kiểm tra quyền micro của trình duyệt.", "Could not turn on the mic. Check the browser's microphone permission."));
    }
    finally { setMicBusy(false); }
  }

  const lastEn = last(enTrans);
  const lastVi = last(vnTrans);
  const cameraOn = media.isPresenting && media.kind === "camera";
  const hasActiveShare = !!media.presenter;
  const participantCount = isOnline && media.ready ? media.studentCount : session.studentCount;
  // Đã chọn ngôn ngữ nói thì chỉ hiện cột đó; chỉ "Tự động" mới cho xem song song.
  // Cột nào cũng có thể là lời gốc hoặc bản dịch (tùy ngôn ngữ giảng viên nói) nên trạng thái chỉ nói có/chưa có phụ đề.
  const englishCaptionStatus = lastEn ? t("Đã nhận", "Received") : t("Đang chờ", "Waiting");
  const vietnameseCaptionStatus = lastVi ? t("Đã nhận", "Received") : t("Đang chờ", "Waiting");
  const captionNoticeText = !captionNotice ? "" : captionNotice.kind === "overload"
    ? t(`Máy chủ đang quá tải: đã bỏ ${captionNotice.dropped} câu chưa kịp nhận dạng. Hãy nói chậm lại hoặc ngắt câu.`,
      `Server overloaded: ${captionNotice.dropped} unrecognised utterance(s) were dropped. Please slow down or pause between sentences.`)
    : captionNotice.spoken === "en"
      ? t("Có vẻ bạn đang nói tiếng Anh nhưng đang chọn VI. Chọn EN hoặc ALL để dịch đúng.", "You seem to be speaking English while VI is selected. Choose EN or ALL for correct translation.")
      : t("Có vẻ bạn đang nói tiếng Việt nhưng đang chọn EN. Chọn VI hoặc ALL để dịch đúng.", "You seem to be speaking Vietnamese while EN is selected. Choose VI or ALL for correct translation.");
  const showingImportedMaterial = !slideClosed && !media.stream && slides.total === 0 && !!material;
  const previewSrc = material?.previewUrl?.startsWith("/")
    ? (preview.fileId === material.fileId ? preview.src : "")
    : material?.previewUrl || "";

  return <div data-testid="lecturer-online-classroom" className="flex h-dvh min-h-0 flex-col overflow-hidden bg-[#0b132b] text-white">
    <div className={"flex min-h-0 flex-1 flex-col lg:grid " + (chat ? "lg:grid-cols-[minmax(0,7fr)_minmax(285px,3fr)] xl:grid-cols-[minmax(0,3fr)_minmax(310px,1fr)]" : "lg:grid-cols-1")}>
      <main className="flex min-h-0 min-w-0 flex-1 flex-col gap-2.5 overflow-hidden p-3 max-lg:overflow-y-auto max-lg:landscape:flex-row max-lg:landscape:overflow-hidden">
        <div className="relative grid flex-1 items-center gap-4 rounded-[20px] bg-white p-4 shadow-xl lg:min-h-0">
          <div ref={attachStage} className={"relative h-full min-h-[200px] min-w-0 overflow-hidden rounded-xl max-lg:h-[34dvh] max-lg:max-h-[420px] max-lg:landscape:h-full max-lg:landscape:max-h-none lg:min-h-0 " + stageView.frameClass}>
            <SlideFollower onPageChange={onPageChange}
              emptyTitle={isOnline ? t("Giảng viên chưa chia sẻ slide", "No slides shared yet") : t("Buổi học trực tiếp chưa có slide", "This in-person session has no slides yet")}
              emptyDescription={t("Slide sẽ tự hiện và chuyển trang theo giảng viên.", "Slides will appear and follow the lecturer automatically.")}
              zoom={stageView.zoom} onPen={onPen} onScreenPen={onScreenPen}
              overlay={pen && !media.stream
                ? <PenDrawLayer strokes={penPages[slides.page] ?? []} onStrokes={updatePen} color={penColor} label={t("Lớp vẽ trên slide", "Slide drawing layer")} />
                : <PenDisplay strokes={penPages[slides.page] ?? []} label={t("Nét bút trên slide", "Pen marks on the slide")} />} />
            {showingImportedMaterial && <div className="absolute inset-0 z-10 grid place-items-center overflow-hidden bg-white p-4 text-center text-slate-800">
              {material.firstSlide?.imageUrl ? <div role="img" aria-label={material.firstSlide.title || t("Slide bài giảng", "Lecture slide")}
                className="h-full w-full bg-contain bg-center bg-no-repeat" style={{ backgroundImage: `url(${material.firstSlide.imageUrl})` }} />
                : previewSrc ? <iframe className="h-full w-full border-0" src={`${previewSrc}#page=1&toolbar=0&navpanes=0`}
                  title={t("Slide bài giảng: ", "Lecture slide: ") + material.fileName} />
                  : material.firstSlide?.text ? <div className="max-w-2xl"><h2 className="text-xl font-bold">{material.firstSlide.title || t("Bài giảng", "Lecture")}</h2><p className="mt-3 whitespace-pre-line text-sm text-slate-600">{material.firstSlide.text}</p></div>
                    : <p className="text-sm text-slate-500">{t("Đang tải bài giảng đã import…", "Loading the imported lecture…")}</p>}
              <span className="absolute bottom-3 left-3 rounded-lg bg-slate-950/75 px-2.5 py-1 text-xs text-white">{material.fileName}</span>
            </div>}
            {isOnline && media.stream && <div className="absolute inset-0"><StageVideo stream={media.stream} /></div>}
            {screenShared && (pen
              ? <PenDrawLayer strokes={screenPen} onStrokes={updateScreenPen} color={penColor} label={t("Lớp vẽ trên màn hình chia sẻ", "Shared screen drawing layer")} />
              : <PenDisplay strokes={screenPen} label={t("Nét bút trên màn hình chia sẻ", "Pen marks on the shared screen")} />)}
            {pen && (!media.stream || screenShared) && <PenToolbar color={penColor} onColor={setPenColor} t={t}
              onClear={() => screenShared ? updateScreenPen([], true) : updatePen([], true)} />}
            {!slideClosed && !media.stream && (slides.total > 0 || showingImportedMaterial) &&
              <button type="button" aria-label={t("Đóng slide", "Close slides")} title={t("Đóng slide", "Close slides")} onClick={() => void closeSlide()} disabled={closingSlide || sharingFile}
                className="absolute top-3 right-3 z-30 grid size-10 cursor-pointer place-items-center rounded-full border border-slate-200 bg-white text-slate-700 shadow-md hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600 disabled:cursor-not-allowed disabled:opacity-50">
                <X size={20} aria-hidden />
              </button>}
            <StageControls view={stageView} />
          </div>
          {poll && <LecturerPollStage key={poll.id} poll={poll} endpoint={quickPath} onClose={() => void closePoll()} closing={closing} />}
        </div>
        <section className="shrink-0 rounded-[20px] border border-slate-700/70 bg-[#121c35] px-3.5 py-3 max-lg:landscape:w-[46%] max-lg:landscape:self-stretch max-lg:landscape:overflow-y-auto">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold text-blue-200/80">{t("DỊCH THUẬT TRỰC TIẾP (LIVE CAPTIONS)", "LIVE CAPTIONS")}</h2>
            <div className="inline-flex overflow-hidden rounded-xl border border-slate-700 text-xs font-bold" role="group" aria-label={t("Ngôn ngữ giảng viên nói", "Spoken language")}>
              {speechModes.map(([mode, lang]) => <button key={mode} type="button" aria-pressed={speechLang === lang} onClick={() => onSpeechLang(lang)}
                title={lang === "en" ? t("Nói tiếng Anh, dịch sang tiếng Việt", "Speak English, translate to Vietnamese") : lang === "vi" ? t("Nói tiếng Việt, dịch sang tiếng Anh", "Speak Vietnamese, translate to English") : t("Tự nhận tiếng Việt / tiếng Anh", "Detect Vietnamese / English automatically")}
                className="min-h-9 min-w-10 cursor-pointer px-2.5 py-1.5 aria-pressed:bg-[#1d63ed]">{mode}</button>)}
            </div>
            <span className="max-lg:landscape:hidden inline-flex items-center gap-1 rounded-full border border-blue-800 px-2 py-0.5 text-xs text-blue-200" aria-label={`English captions: ${englishCaptionStatus}`}>
              <strong>EN</strong> {englishCaptionStatus}
            </span>
            <span className="max-lg:landscape:hidden inline-flex items-center gap-1 rounded-full border border-emerald-800 px-2 py-0.5 text-xs text-emerald-300" aria-label={`Vietnamese captions: ${vietnameseCaptionStatus}`}>
              <strong>VI</strong> {vietnameseCaptionStatus}
            </span>
            {!!(lastEn || lastVi) && <span className="rounded-full border border-emerald-800 px-2 py-0.5 text-xs text-emerald-300">
              {t("Phụ đề trong phiên", "Session captions")} ({Math.max(enTrans.length, vnTrans.length)})
            </span>}
            <Link href={"/giangvien/classroom/" + encodeURIComponent(sid)} className={primary + " sm:ml-auto"}><Sparkles size={15} /> {t("Tóm tắt AI Scription", "AI summary")}</Link>
          </div>
          {captionNoticeText && <div role="status" className="mb-2 flex items-start gap-2 rounded-xl border border-amber-700 bg-amber-950/60 px-3 py-2 text-xs text-amber-200">
            <span className="flex-1">{captionNoticeText}</span>
            {onDismissCaptionNotice && <button type="button" onClick={onDismissCaptionNotice} aria-label={t("Đóng thông báo", "Dismiss")}
              className="cursor-pointer rounded p-0.5 hover:bg-amber-900"><X size={14} aria-hidden /></button>}
          </div>}
          <div className="text-sm">
            {/* Nhãn cột theo NGÔN NGỮ; ô nào là lời gốc được đánh dấu "Gốc" theo từng câu, nên đổi EN/VI/ALL giữa buổi
                không làm sai nhãn các câu cũ. */}
            <CaptionScrollBoth enTrans={enTrans} vnTrans={vnTrans} enLabel={t("Tiếng Anh (EN)", "English (EN)")}
              viLabel={t("Tiếng Việt (VI)", "Vietnamese (VI)")}
              enBadge={englishCaptionStatus} viBadge={vietnameseCaptionStatus} empty={t("Chưa có phụ đề. Bật mic và bắt đầu nói.", "No captions yet. Turn on the mic and start speaking.")} />
          </div>
        </section>
      </main>
      {chat && <aside className="fixed inset-x-3 top-[68px] bottom-[76px] z-30 flex min-h-0 min-w-0 flex-col gap-3 overflow-hidden rounded-2xl border border-slate-200 bg-white p-4 text-[#081a3c] shadow-2xl lg:static lg:z-auto lg:rounded-none lg:border-y-0 lg:border-r-0 lg:border-l lg:shadow-none">
        <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div><h2 className="font-bold">{t("Hỏi đáp sinh viên", "Student Q&A")}</h2><p className="text-sm text-slate-500">{session.title}</p></div>
          <button type="button" aria-label="Thu Chat" onClick={() => setChat(false)} className="rounded-lg border border-slate-200 p-1.5 text-slate-500"><ChevronRight size={17} /></button>
        </div>
        {qaError && <p className="text-sm text-red-700" role="alert">{t("Không tải được nhóm câu hỏi.", "Could not load the question groups.")} <button type="button" className="underline" onClick={() => setQaReload(value => value + 1)}>{t("Thử lại", "Retry")}</button></p>}
        {!qaError && !groups.length && <p className="text-sm text-slate-500">{t("Chưa có câu hỏi trong buổi này.", "No questions in this session yet.")}</p>}
        {groups.slice(0, 1).map((group, index) => {
          const id = group.representative_id;
          const answer = answers.find(item => item.representative_id === id);
          const members = new Set(group.questions.map(item => item.id));
          const people = [...new Map(authors.filter(item => item.studentName && members.has(item.clientId))
            .map(item => [item.studentEmail || item.studentName, item])).values()];
          return <article key={id} className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50 p-3 text-sm">
            <h3 className="font-bold">{t("Nhóm", "Group")} #{index + 1} · {group.total_count} {t("câu hỏi", "questions")}</h3>
            <p className="break-words">{group.representative_text}</p>
            {people.length > 0 && <ul className="text-xs text-slate-600">{people.map(person => <li key={person.studentEmail || person.studentName}>
              {person.studentName}{person.studentEmail && <span> ({person.studentEmail})</span>}
            </li>)}</ul>}
            {answer && <p className="rounded-lg bg-blue-50 p-2 text-blue-950">{answer.answer_text}</p>}
            <form onSubmit={event => void reply(event, group)} className="space-y-2">
              <textarea aria-label={t("Trả lời nhóm ", "Reply to group ") + (index + 1)} className={input + " bg-white"} rows={2} maxLength={10000}
                placeholder={t("Nhập câu trả lời 1–nhiều…", "Write one reply for the whole group…")} value={drafts[id] || ""} onChange={event => setDrafts(previous => ({ ...previous, [id]: event.target.value }))} />
              <RoomQuestionTranslation value={drafts[id] || ""} limit={10000} disabled={!!replying} bidirectional t={t}
                onApply={(source, translated) => setDrafts(previous => previous[id] === source ? { ...previous, [id]: translated } : previous)} />
              <button type="submit" className={primary + " w-full"} disabled={!!replying || !drafts[id]?.trim()}>
                {replying === id ? t("Đang gửi…", "Sending…") : t("Gửi câu trả lời 1–nhiều", "Send reply to the group")}
              </button>
            </form>
          </article>;
        })}
        {groups.length > 1 && <p className="text-xs text-slate-500">{t("Còn " + (groups.length - 1) + " nhóm câu hỏi trong Dashboard giảng viên.", (groups.length - 1) + " more question groups in the lecturer dashboard.")}</p>}
        <Link href={"/dashboard/teacher?session=" + encodeURIComponent(sid)} className="mt-auto text-sm text-blue-700 hover:underline">{t("Mở Dashboard Giảng Viên ↗", "Open lecturer dashboard ↗")}</Link>
      </aside>}
    </div>
    {(notice || media.problem) && <div role="status" className="flex items-center justify-between gap-2 bg-slate-800 px-4 py-1 text-sm text-amber-100">
      <span>{notice || t("Không thể mở hoặc nhận chia sẻ. Kiểm tra quyền trình duyệt và kết nối phòng.", "Could not open or receive the share. Check browser permissions and the room connection.")}</span>
      {notice && <button type="button" aria-label={t("Đóng thông báo", "Dismiss notice")} className="grid size-9 shrink-0 place-items-center rounded-lg hover:bg-slate-700" onClick={() => setNotice("")}><X size={16} /></button>}
    </div>}
    <footer className="relative flex min-h-16 shrink-0 items-center gap-1.5 overflow-x-auto overflow-y-hidden overscroll-x-contain border-t border-slate-800 bg-[#101b39] px-3 py-2.5 pb-[max(0.625rem,env(safe-area-inset-bottom))] [scrollbar-width:thin]">
      <div className="flex shrink-0 gap-1.5">
        <button type="button" className={control + " px-2"} aria-label={t("Slide trước", "Previous slide")} disabled={slides.page <= 1} onClick={() => void changeSlide(slides.page - 1)}><ChevronLeft size={15} /></button>
        <span className="my-auto text-sm"><span className={compactLabel}>Slide </span>{slides.total ? slides.page + "/" + slides.total : "—"}</span>
        <button type="button" className={control + " px-2"} aria-label={t("Slide tiếp theo", "Next slide")} disabled={slides.page >= slides.total} onClick={() => void changeSlide(slides.page + 1)}><ChevronRight size={15} /></button>
      </div>
      <div className="flex min-w-max flex-1 items-center justify-end gap-1.5">
        <button type="button" title="Mic STT" className={control + " " + compactControl + " aria-pressed:bg-emerald-700"} aria-pressed={mic} disabled={micBusy} onClick={() => void toggleMic()}><Mic size={15} /><span className={compactLabel}>Mic STT {mic ? t("Bật", "On") : t("Tắt", "Off")}</span></button>
        <button type="button" title={t("Sinh viên tham gia", "Students in the room")} className={control + " " + compactControl} onClick={() => { setParticipantsOpen(true); participants.current?.showModal(); }}><Users size={16} /><span className={compactLabel}>{t("Tham gia", "Participants")} ({participantCount})</span></button>
        {isOnline && <>
          <button type="button" title="Camera" className={primary + " " + compactControl} aria-pressed={cameraOn} disabled={!media.ready || (hasActiveShare && !cameraOn)} onClick={() => cameraOn ? media.stop() : void media.start("camera")}><Camera size={16} /><span className={compactLabel}>Camera</span></button>
          <button type="button" title={media.allowStudents ? t("Tắt quyền sinh viên chia sẻ", "Disable student sharing") : t("Cho phép sinh viên chia sẻ", "Allow students to share")} className={control + " " + compactControl + " bg-orange-600! hover:bg-orange-700!"} disabled={!media.ready}
            aria-pressed={media.allowStudents} onClick={() => media.grant(!media.allowStudents)}><Lock size={15} /><span className={compactLabel}>{media.allowStudents ? t("Tắt quyền SV share", "Disable student share") : t("Cho phép SV share", "Allow student share")}</span></button>
          <button type="button" title={t("Chia sẻ màn hình", "Share screen")} className={control + " " + compactControl} disabled={!media.ready || hasActiveShare} onClick={() => void media.start("screen")}><MonitorUp size={16} /><span className={compactLabel}>{t("Chia sẻ màn hình", "Share screen")}</span></button>
          <button type="button" title={t("Tắt chia sẻ", "Stop sharing")} className={control + " " + compactControl + " bg-red-600! hover:bg-red-700!"} disabled={!media.ready || !hasActiveShare} onClick={media.stop}><X size={16} /><span className={compactLabel}>{t("Tắt share", "Stop share")}</span></button>
        </>}
        <button type="button" title={t("Tải file làm học liệu (không đổi slide)", "Upload a file as session material (does not change the slide)")} className={control + " " + compactControl} disabled={sharingFile} onClick={() => fileInput.current?.click()}><FileUp size={16} /><span className={compactLabel}>{sharingFile ? t("Đang lưu…", "Saving…") : t("Học liệu", "Materials")}</span></button>
        <input ref={fileInput} type="file" accept=".pdf,.ppt,.pptx,.doc,.docx,.odt,.odp" hidden aria-label={t("Chọn file làm học liệu", "Choose a file as session material")} onChange={event => {
          const file = event.target.files?.[0]; event.target.value = ""; if (file) void saveMaterial(file);
        }} />
        <button type="button" title={t("Đổi file trình chiếu", "Change presented file")} className={primary + " " + compactControl} onClick={() => { setPresentOpen(true); presentDialog.current?.showModal(); }}><Presentation size={16} /><span className={compactLabel}>{t("Trình chiếu", "Present")}</span></button>
        <button type="button" title={t("Tạo câu hỏi nhanh", "Create quick question")} className={primary + " " + compactControl} onClick={() => quickDialog.current?.showModal()}><ListChecks size={16} /><span className={compactLabel}>{t("Tạo câu hỏi nhanh", "Create quick question")}</span></button>
        <button type="button" title={chat ? t("Thu Q&A", "Hide Q&A") : t("Mở Q&A", "Show Q&A")} className={(chat ? primary : control) + " " + compactControl} aria-expanded={chat} onClick={() => setChat(value => !value)}><MessageSquare size={16} /><span className={compactLabel}>{chat ? t("Thu Q&A", "Hide Q&A") : t("Mở Q&A", "Show Q&A")}</span></button>
        <button type="button" title={t("Bút tương tác", "Annotation pen")} className={control + " " + compactControl + " aria-pressed:bg-blue-700"} aria-pressed={pen} onClick={() => setPen(value => !value)}><PenTool size={16} /><span className={compactLabel}>{t("Bút", "Pen")}</span></button>
      </div>
      <button type="button" aria-label={t("Thoát phòng học", "Leave classroom")} title={t("Thoát phòng học", "Leave classroom")} className={primary + " " + compactControl + " shrink-0 bg-red-600! hover:bg-red-700!"} onClick={onExit}><X size={16} /><span className={compactLabel}>{t("Thoát", "Exit")}</span></button>
    </footer>
    <LecturerQuickPoll dialog={quickDialog} endpoint={quickPath}
      onPublish={() => { setPollReload(value => value + 1); setNotice(t("Đã phát câu hỏi nhanh.", "Quick question published.")); }} />
    <PresentFilesDialog dialog={presentDialog} open={presentOpen} onClosed={() => setPresentOpen(false)} sessionId={sid}
      onPresented={onPresented} canShareScreen={isOnline && media.ready && !hasActiveShare} onShareScreen={() => void media.start("screen")} />
    <ParticipantsDialog dialog={participants} open={participantsOpen} onClosed={() => setParticipantsOpen(false)}
      sessionId={sid} live={session.status === "live"}
      summary={isOnline
        ? (media.ready ? t(participantCount + " sinh viên đang kết nối trong room.", participantCount + " students connected to the room.") : t("Đang kết nối room để nhận số người tham gia.", "Connecting to the room to count participants."))
        : t(participantCount + " sinh viên đã được ghi nhận trong buổi học trực tiếp.", participantCount + " students recorded in this in-person session.")}
      detailHref={"/giangvien/classroom/" + encodeURIComponent(sid)} />
  </div>;
}
