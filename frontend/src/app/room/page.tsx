"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import authService from "../../services/auth.service";
import { useStudentSession } from "../../page/sinhvien/useStudentSession";
import { aiWebSocket, aiWsUrl, currentSession } from "../../lib/ai";
import type { CaptionNotice, TranScript } from "../../types";
import LiveClassroomView from "./LiveClassroomView";
import LecturerClassroomView from "./LecturerClassroomView";
import StudentRoomExit from "./StudentRoomExit";
import { useAppLanguage } from '../../lib/language';
import { useRoomHost } from '../../components/room/RoomHost';
import { isEmbeddedRoom, postToHost, ROOM_MINIMIZE_ENABLED, safeAppHref } from '../../lib/room-bridge';

type SpeechLang = "auto" | "vi" | "en";
type RoomRole = "lecturer" | "student";

const isStudentRole = (role?: string) => role === "sinh_vien" || role === "student";

// Gửi mic giảng viên dạng PCM16 (fmt=pcm16): nửa băng thông của float32, Whisper không phân biệt được.
// Đổi ở đây chứ không trong pcm-processor.js: worklet cũ còn trong cache trình duyệt vẫn gửi float32 đúng như trước.
const toPcm16 = (buffer: ArrayBuffer): ArrayBuffer => {
  const input = new Float32Array(buffer);
  const out = new Int16Array(input.length);
  for (let i = 0; i < input.length; i++) {
    const s = Math.max(-1, Math.min(1, Number.isFinite(input[i]) ? input[i] : 0));
    out[i] = s < 0 ? Math.round(s * 32768) : Math.round(s * 32767);
  }
  return out.buffer;
};

interface FinalMsg {
  type: "final";
  segment_id: number;
  /** "Đời" phòng ở ai-service: đổi khi ai-service khởi động lại, segment_id đếm lại từ đầu. */
  epoch?: string;
  original_text: string;
  source_lang: "en" | "vi";
  timestamp: string;
  mono?: boolean;
  /** Giảng viên chọn VI/EN nhưng câu nói rõ ràng là ngôn ngữ này. */
  language_mismatch?: "en" | "vi";
  /** Mảnh TẠM của câu nói còn đang tiếp (bị cắt vì quá dài): chưa dịch, sẽ được thay bằng bản cuối. */
  provisional?: boolean;
  /** Bản cuối của câu nối: các mảnh tạm có số này bị thay (xoá), dòng `segment_id` giữ bản cuối. */
  replaces?: number[];
}
interface TranslationMsg {
  type: "translation";
  segment_id: number;
  /** "Đời" phòng ở ai-service: đổi khi ai-service khởi động lại, segment_id đếm lại từ đầu. */
  epoch?: string;
  translated_text: string;
  target_lang: "en" | "vi";
  mono?: boolean;
  translation_error?: boolean;
}
interface ResultMsg {
  type: "result";
  segment_id: number;
  /** "Đời" phòng ở ai-service: đổi khi ai-service khởi động lại, segment_id đếm lại từ đầu. */
  epoch?: string;
  original_text: string;
  translated_text: string | null;
  source_lang: "en" | "vi";
  timestamp: string;
  translation_error?: boolean;
}
/** Máy chủ phải bỏ câu vì nhận dạng không theo kịp. */
interface OverloadMsg {
  type: "overload";
  dropped: number;
}
interface HistoryMsg {
  type: "history";
  epoch?: string;
  items: ResultMsg[];
}

const PENDING = "…";
const MAX_LIVE_LINES = 300;
function RoomApp({ embedded }: { embedded: boolean }) {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [speechLang, setSpeechLang] = useState<SpeechLang>("auto");
  const router = useRouter();
  const language = useAppLanguage();
  const t = (vi: string, en: string) => (language === 'vi' ? vi : en);
  // Cùng một giao diện máy tính /room cho cả hai vai trò: giảng viên phát, sinh viên chỉ xem/hỏi
  const [role, setRole] = useState<RoomRole | null>(null);
  const [userName, setUserName] = useState("");
  const student = useStudentSession(sessionId, role === "student");
  const [lecturerRoomActive, setLecturerRoomActive] = useState(false);
  const roomActive =
    role === "student" ? !student.kicked && !student.ended && student.info?.status === "LIVE" : role === "lecturer" && lecturerRoomActive;
  const [, setAudioError] = useState("");
  const [captionNotice, setCaptionNotice] = useState<CaptionNotice | null>(null);

  useEffect(() => {
    const user = authService.getCurrentUser();
    setSessionId(currentSession());
    setRole(isStudentRole(user?.role) ? "student" : "lecturer");
    setUserName(user?.full_name ?? "");
  }, []);

  const [enTrans, setEnTrans] = useState<TranScript[]>([]);
  const [vnTrans, setVnTrans] = useState<TranScript[]>([]);

  const streamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const pendingPcmRef = useRef<ArrayBuffer[]>([]);
  const lastServerActivityRef = useRef<number>(Date.now());
  const isRecordingRef = useRef<boolean>(false);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const workletRef = useRef<AudioWorkletNode | null>(null);
  const recordingEpochRef = useRef(0);
  const stopPromiseRef = useRef<Promise<void> | null>(null);
  const flushRef = useRef<{
    node: AudioWorkletNode;
    socket: WebSocket | null;
    complete: () => void;
  } | null>(null);
  const speechLangRef = useRef<SpeechLang>("auto");
  const epochRef = useRef<string | null>(null);
  const generationRef = useRef(0);

  const trimLines = (list: TranScript[]) =>
    list.length > MAX_LIVE_LINES ? list.slice(list.length - MAX_LIVE_LINES) : list;

  type LinePatch = Pick<TranScript, "text"> & Partial<Pick<TranScript, "timestamp" | "original" | "failed">>;
  /** Thêm hoặc cập nhật một dòng theo id câu (seg-<n>); giữ timestamp cũ nếu bản cập nhật không có. */
  const upsertLine = (
    setter: React.Dispatch<React.SetStateAction<TranScript[]>>,
    id: string,
    patch: LinePatch,
  ) =>
    setter((prev) =>
      prev.some((l) => l.id === id)
        ? prev.map((l) => (l.id === id ? { ...l, ...patch, timestamp: patch.timestamp || l.timestamp } : l))
        : trimLines([...prev, { id, speaker: "Giảng viên", timestamp: "", ...patch }]),
    );

  const handleServerMessage = (data: FinalMsg | TranslationMsg | ResultMsg | HistoryMsg | OverloadMsg) => {
    if (data.type === "history") {
      // Đời phòng đổi (ai-service khởi động lại): lịch sử nạp từ DB thay cho các dòng cũ, tránh trùng số câu.
      if (data.epoch && epochRef.current && data.epoch !== epochRef.current) {
        setEnTrans([]);
        setVnTrans([]);
      }
      if (data.epoch) epochRef.current = data.epoch;
      data.items.forEach(handleServerMessage);
      return;
    }
    if (data.type === "overload") {
      setCaptionNotice({ kind: "overload", dropped: data.dropped });
      return;
    }
    if (data.epoch && data.epoch !== epochRef.current) {
      // Không có lịch sử để thay (Flask chưa nạp được): giữ dòng cũ nhưng đánh số câu mới ở "đời" khác.
      if (epochRef.current) generationRef.current += 1;
      epochRef.current = data.epoch;
    }
    const lineId = (segment: number) =>
      generationRef.current ? `seg-${generationRef.current}-${segment}` : `seg-${segment}`;
    const id = lineId(data.segment_id);
    if (data.type === "final") {
      if (data.replaces?.length) {
        // Bản cuối của câu nối: bỏ các dòng mảnh tạm (dòng của mảnh đầu được cập nhật ngay dưới đây).
        const gone = new Set(data.replaces.map(lineId));
        setEnTrans((prev) => prev.filter((l) => !gone.has(l.id)));
        setVnTrans((prev) => prev.filter((l) => !gone.has(l.id)));
      }
      const [src, dst] =
        data.source_lang === "en" ? [setEnTrans, setVnTrans] : [setVnTrans, setEnTrans];
      upsertLine(src, id, { text: data.original_text, timestamp: data.timestamp, original: true });
      if (!data.mono) upsertLine(dst, id, { text: PENDING, timestamp: data.timestamp, original: false });
      const spoken = data.language_mismatch;
      setCaptionNotice((prev) => spoken
        ? { kind: "mismatch", spoken }
        : prev?.kind === "mismatch" ? null : prev);
    } else if (data.type === "translation") {
      if (data.mono) return;
      const failed = !!data.translation_error || !data.translated_text;
      upsertLine(data.target_lang === "vi" ? setVnTrans : setEnTrans, id,
        { text: data.translated_text || "", failed, original: false });
    } else if (data.type === "result") {
      const [src, dst] =
        data.source_lang === "en" ? [setEnTrans, setVnTrans] : [setVnTrans, setEnTrans];
      upsertLine(src, id, { text: data.original_text, timestamp: data.timestamp, original: true });
      // Bản ghi lịch sử không có bản dịch = dịch lỗi lúc đó: vẫn giữ hàng, báo "không dịch được".
      upsertLine(dst, id, {
        text: data.translated_text || "", timestamp: data.timestamp, original: false,
        failed: !!data.translation_error || !data.translated_text,
      });
    }
  };

  const stopRecording = (): Promise<void> => {
    recordingEpochRef.current += 1;
    isRecordingRef.current = false;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (stopPromiseRef.current) return stopPromiseRef.current;
    const node = workletRef.current;
    const ctx = audioCtxRef.current;
    const socket = wsRef.current;
    const stopped = (async () => {
      try {
        if (node) {
          await new Promise<void>((resolve) => {
            // Context bị ngắt/lỗi có thể không trả lời; vẫn phải giải phóng mic.
            const timer = setTimeout(() => complete(), 1000);
            const complete = () => {
              clearTimeout(timer);
              if (flushRef.current?.node === node) flushRef.current = null;
              resolve();
            };
            flushRef.current = { node, socket, complete };
            try { node.port.postMessage({ type: "flush" }); }
            catch { complete(); }
          });
        }
        if (socket?.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ action: "end" }));
        }
      } finally {
        if (node) {
          node.port.onmessage = null;
          node.port.close();
          node.disconnect();
        }
        if (workletRef.current === node) workletRef.current = null;
        if (audioCtxRef.current === ctx) audioCtxRef.current = null;
        pendingPcmRef.current = [];
        await ctx?.close().catch(() => {});
      }
    })();
    stopPromiseRef.current = stopped;
    void stopped.finally(() => {
      if (stopPromiseRef.current === stopped) stopPromiseRef.current = null;
    }).catch(() => {});
    return stopped;
  };

  useEffect(() => {
    if (!roomActive) return;
    let isSubscribed = true;
    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let pingTimer: ReturnType<typeof setInterval> | null = null;
    const base = process.env.NEXT_PUBLIC_WS_URL;
    const asStudent = isStudentRole(authService.getCurrentUser()?.role);

    const connect = () => {
      if (!isSubscribed) return;
      const params = asStudent
        ? { role: "viewer", progressive: 1 }
        : { role: "lecturer", fmt: "pcm16", progressive: 1, lang: speechLangRef.current };
      const url = base
        ? `${base}${base.includes("?") ? "&" : "?"}${new URLSearchParams({
            ...(currentSession() ? { session: currentSession()! } : {}),
            ...Object.fromEntries(Object.entries(params).map(([k, v]) => [k, String(v)])),
          })}`
        : aiWsUrl("/api/v1/ws/live-translate", params);
      ws = aiWebSocket(url);

      ws.onopen = () => {
        if (!isSubscribed || ws?.readyState !== WebSocket.OPEN) return;
        lastServerActivityRef.current = Date.now();
        if (!asStudent) {
          ws.send(JSON.stringify({ action: "set_language", language: speechLangRef.current }));
          while (pendingPcmRef.current.length > 0 && ws.readyState === WebSocket.OPEN) {
            const buf = pendingPcmRef.current.shift();
            if (buf) ws.send(buf);
          }
        }
        if (pingTimer) clearInterval(pingTimer);
        pingTimer = setInterval(() => {
          if (ws?.readyState === WebSocket.OPEN) {
            if (Date.now() - lastServerActivityRef.current > 55000) {
              ws.close();
              return;
            }
            ws.send(JSON.stringify({ action: "ping" }));
          }
        }, 20000);
      };

      ws.onmessage = (event) => {
        if (!isSubscribed) return;
        lastServerActivityRef.current = Date.now();
        try {
          const parsed = JSON.parse(event.data);
          if (parsed?.type === "pong" || parsed?.type === "language_changed") return;
          handleServerMessage(parsed);
        } catch (err) {
          console.warn("Lỗi phân tích WebSocket:", err);
        }
      };

      ws.onclose = (event) => {
        if (pingTimer) {
          clearInterval(pingTimer);
          pingTimer = null;
        }
        if (!isSubscribed || event.code === 1008) return;
        reconnectTimer = setTimeout(connect, 600);
      };

      wsRef.current = ws;
    };

    const connectTimer = setTimeout(connect, 0);

    return () => {
      isSubscribed = false;
      clearTimeout(connectTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (pingTimer) clearInterval(pingTimer);
      void stopRecording().finally(() => {
        if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
          ws.close();
        }
        if (wsRef.current === ws) wsRef.current = null;
      }).catch(() => {});
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roomActive]);

  const startRecording = async (): Promise<boolean> => {
    const epoch = ++recordingEpochRef.current;
    if (stopPromiseRef.current) await stopPromiseRef.current;
    if (epoch !== recordingEpochRef.current) return false;
    if (isRecordingRef.current) return true;
    let stream: MediaStream | null = null;
    let ctx: AudioContext | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          // Bật lại 13/12/2026 (người dùng chọn): tắt thì giọng rõ dấu hơn nhưng nền ồn lọt vào (đo: giọng hơn nền 12-22 dB
          // khi tắt, 38 dB khi bật), từ đơn tiếng Anh dễ nghe nhầm. Phòng yên tĩnh có thể đặt lại false.
          noiseSuppression: true,
          autoGainControl: true,
          sampleRate: { ideal: 16000 },
        },
      });
      if (epoch !== recordingEpochRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return false;
      }
      let source: MediaStreamAudioSourceNode;
      try {
        ctx = new AudioContext({ sampleRate: 16000 });
        source = ctx.createMediaStreamSource(stream);
      } catch {
        ctx?.close().catch(() => {});
        ctx = new AudioContext();
        source = ctx.createMediaStreamSource(stream);
      }
      await ctx.audioWorklet.addModule("/pcm-processor.js");
      if (ctx.state === "suspended") {
        await ctx.resume();
      }
      if (epoch !== recordingEpochRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        await ctx.close().catch(() => {});
        return false;
      }
      const node = new AudioWorkletNode(ctx, "pcm-processor");
      node.port.onmessage = (event) => {
        if (workletRef.current !== node) return;
        if (event.data?.type === "flushed") {
          if (flushRef.current?.node === node) flushRef.current.complete();
          return;
        }
        if (event.data?.type !== "pcm_data") return;
        const socket = flushRef.current?.node === node ? flushRef.current.socket : wsRef.current;
        const pcm16 = toPcm16(event.data.buffer);
        if (socket?.readyState === WebSocket.OPEN) {
          socket.send(pcm16);
        } else if (isRecordingRef.current) {
          if (pendingPcmRef.current.length >= 100) {
            pendingPcmRef.current.shift();
          }
          pendingPcmRef.current.push(pcm16);
        }
      };
      const mute = ctx.createGain();
      mute.gain.value = 0;
      source.connect(node);
      node.connect(mute);
      mute.connect(ctx.destination);

      streamRef.current = stream;
      audioCtxRef.current = ctx;
      workletRef.current = node;
      isRecordingRef.current = true;
      return true;
    } catch (err) {
      stream?.getTracks().forEach((track) => track.stop());
      ctx?.close().catch(() => {});
      if (epoch !== recordingEpochRef.current) return false;
      console.error("Lỗi Mic:", err);
      await stopRecording();
      setAudioError("Chưa bật được mic. Hãy kiểm tra quyền micro của trình duyệt.");
      return false;
    }
  };

  const handleMicToggle = async (isMuted: boolean): Promise<boolean> => {
    if (isMuted) {
      await stopRecording();
      if (embedded) postToHost({ type: 'mic', on: false });
      return true;
    }
    const started = await startRecording();
    if (started && embedded) postToHost({ type: 'mic', on: true });
    return started;
  };

  // Buổi học kết thúc (ví dụ giảng viên bấm Kết thúc ở trang chi tiết): báo trang chính để đóng phòng, tắt mic.
  const wasActive = useRef(false);
  useEffect(() => {
    if (roomActive) wasActive.current = true;
    else if (wasActive.current && embedded) { wasActive.current = false; stopRecording(); postToHost({ type: 'ended' }); }
  }, [roomActive, embedded]);

  // Phòng chạy trong khung của trang chính: liên kết trong phòng (chi tiết buổi học, bảng giảng viên…) phải mở ở TRANG CHÍNH
  // (phòng thu nhỏ lại và vẫn chạy) chứ không tải trang đó bên trong khung.
  useEffect(() => {
    if (!embedded) return;
    const onClick = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const anchor = (event.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null;
      if (!anchor || (anchor.target && anchor.target !== '_self')) return;
      const href = safeAppHref(anchor.getAttribute('href'));
      if (!href) return;
      event.preventDefault();
      event.stopPropagation();
      postToHost({ type: 'navigate', href });
    };
    document.addEventListener('click', onClick, true);
    return () => document.removeEventListener('click', onClick, true);
  }, [embedded]);

  const changeSpeechLang = (value: SpeechLang) => {
    setSpeechLang(value);
    setCaptionNotice((prev) => (prev?.kind === "mismatch" ? null : prev));
    speechLangRef.current = value;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: "set_language", language: value }));
    }
  };
  if (role === null) return null;

  // Trong khung của trang chính: nhờ trang chính đóng phòng/chuyển trang; ngoài khung thì chuyển trang trực tiếp.
  const exitRoom = (href: string) => { if (embedded) postToHost({ type: 'exit', href }); else router.push(href); };
  const exitStudentRoom = async () => { await student.leave(); exitRoom("/sinhvien"); };

  const centered = (text: string, color = "#94a3b8", withButton = false) => (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: "column",
        gap: 16,
        alignItems: "center",
        justifyContent: "center",
        background: "#0b1120",
        color,
        padding: 24,
        textAlign: "center",
      }}
    >
      <p>{text}</p>
      {withButton && (
        <button
          onClick={exitStudentRoom}
          style={{
            background: "#2563eb",
            color: "#fff",
            border: "none",
            borderRadius: 6,
            padding: "10px 18px",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          {t('Về trang chủ sinh viên', 'Back to student home')}
        </button>
      )}
    </div>
  );

  // ---------------- Giao diện SINH VIÊN (máy tính) ----------------
  if (role === 'student') {
    if (!sessionId) return centered(t('Hãy vào phòng học từ trang chủ sinh viên (nhập mã lớp).', 'Enter the classroom from the student home page (enter a class code).'), '#94a3b8', true);
    if (student.kicked) return <StudentRoomExit kind="removed" reason={student.kicked.reason} t={t} onClose={exitStudentRoom} />;
    if (student.ended) return <StudentRoomExit kind="ended" t={t} onClose={exitStudentRoom}
      onQuestions={() => exitRoom('/sinhvien/chat?' + new URLSearchParams({
        sessionId, ...(student.ended?.classId ? { classId: student.ended.classId } : {}),
      }).toString())} />;
    if (student.loading) return centered(t('Đang vào lớp học...', 'Joining the classroom...'));
    if (student.error || !student.info) return centered(student.error || t('Không tìm thấy phiên học.', 'Session not found.'), '#fca5a5', true);

    return (
      <LiveClassroomView
        key={sessionId}
        info={student.info}
        userName={userName}
        enTrans={enTrans}
        vnTrans={vnTrans}
        onExit={exitStudentRoom}
        onMinimize={embedded ? () => postToHost({ type: 'navigate', href: '/sinhvien' }) : undefined}
      />
    );
  }

  // Trong khung của trang chính: thoát buổi thì nhờ trang chính đóng phòng rồi chuyển trang.
  const exitLecturerRoom = () => embedded ? postToHost({ type: 'exit', href: '/giangvien/classroom' }) : router.push('/giangvien/classroom');
  if (!sessionId) return <main className="grid min-h-dvh place-items-center bg-slate-950 p-8 text-center text-white">
    <div><p>{t('Hãy chọn một buổi học để mở phòng giảng viên.', 'Pick a session to open the lecturer classroom.')}</p>
      <button className="mt-3 rounded-lg bg-blue-600 px-4 py-2" type="button" onClick={exitLecturerRoom}>{t('Về danh sách buổi học', 'Back to sessions')}</button>
    </div>
  </main>;

  return (
    <LecturerClassroomView
      key={sessionId}
      sessionId={sessionId}
      enTrans={enTrans}
      vnTrans={vnTrans}
      captionNotice={captionNotice}
      onDismissCaptionNotice={() => setCaptionNotice(null)}
      speechLang={speechLang}
      onSpeechLang={changeSpeechLang}      onMic={handleMicToggle}
      onRoomStatus={setLecturerRoomActive}
      onExit={exitLecturerRoom}
    />
  );
}

/**
 * Điểm vào của /room. Giảng viên: phòng chạy trong khung ở layout gốc (RoomHostProvider) để giữ sống khi sang trang khác,
 * nên trang này chỉ báo cho khung mở đúng buổi và không vẽ gì. Sinh viên cũng chạy trong khung này (vai trò `student`). Trong khung (embed=1)
 * hoặc khi tắt NEXT_PUBLIC_ROOM_MINIMIZE thì chạy phòng trực tiếp như cũ.
 */
export default function RoomEntry() {
  const host = useRoomHost();
  const [mode, setMode] = useState<'pending' | 'embed' | 'host' | 'direct'>('pending');

  useEffect(() => {
    if (isEmbeddedRoom()) { setMode('embed'); return; }
    const user = authService.getCurrentUser();
    const session = currentSession();
    if (ROOM_MINIMIZE_ENABLED && user && session) {
      host.open(session, isStudentRole(user.role) ? 'student' : 'lecturer');
      setMode('host');
    } else {
      setMode('direct');
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (mode === 'pending' || mode === 'host') return null;
  return <RoomApp embedded={mode === 'embed'} />;
}
