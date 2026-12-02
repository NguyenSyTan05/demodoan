"use client";

import React, { useState, useRef, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import authService from '../../services/auth.service';
import { useStudentSession } from '../../page/sinhvien/useStudentSession';
import { useAppLanguage } from '../../lib/language';
import { useRoomHost } from '../../components/room/RoomHost';
import { isEmbeddedRoom, postToHost, ROOM_MINIMIZE_ENABLED, safeAppHref } from '../../lib/room-bridge';
/*
import {BookOpen, Captions, MessageSquare, Mic, MicOff, PhoneOff, Volume2, VolumeX} from "lucide-react";
import RoomDrawer from "@/components/room/RoomDrawer";
import SessionPolls from "@/components/learning/SessionPolls";
import useRoomAudio from "@/components/room/useRoomAudio";
import api from "@/services/api";
import QAToast from '../../components/room/QAToast/QAToast';
import Transcript from '../../components/room/Transcript/Transcript';
import { aiWsUrl, currentSession } from '../../lib/ai';

// react-pdf dùng window/document nên chỉ được tải ở trình duyệt (không render phía server)
const SlideViewer = dynamic(() => import('../../components/room/SlideViewer/SlideViewer'), { ssr: false });
const SlideFollower = dynamic(() => import('../../components/room/SlideFollower/SlideFollower'), { ssr: false });

import type { TranScript } from '../../types';
import styles from './page.module.css';
*/
import { aiWebSocket, aiWsUrl, currentSession } from '../../lib/ai';
import type { TranScript } from '../../types';
import LiveClassroomView from './LiveClassroomView';
import LecturerClassroomView from './LecturerClassroomView';

type SpeechLang = 'auto' | 'vi' | 'en';
type RoomRole = 'lecturer' | 'student';

const isStudentRole = (role?: string) => role === 'sinh_vien' || role === 'student';

// Tin nhắn từ backend (giao thức progressive, xem be/modules/live_translate/router.py)
interface FinalMsg { type: 'final'; segment_id: number; original_text: string; source_lang: 'en' | 'vi'; timestamp: string }
interface TranslationMsg { type: 'translation'; segment_id: number; translated_text: string; target_lang: 'en' | 'vi' }
interface ResultMsg { type: 'result'; segment_id: number; original_text: string; translated_text: string; source_lang: 'en' | 'vi'; timestamp: string }
interface HistoryMsg { type: 'history'; items: ResultMsg[] }

const PENDING = '…';

function RoomApp({ embedded }: { embedded: boolean }) {
/*
  const [chatOpen, setChatOpen] = useState(false);
  const [captions,setCaptions] = useState(true);
  const [micOn,setMicOn] = useState(false);
  const [micPending,setMicPending] = useState(false);
  const [audioError,setAudioError] = useState("");
  const [teacherInfo,setTeacherInfo] = useState<{title:string;status:string}|null>(null);
*/
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [speechLang, setSpeechLang] = useState<SpeechLang>('auto');
  const router = useRouter();
  const language = useAppLanguage();
  const t = (vi: string, en: string) => (language === 'vi' ? vi : en);
  // Cùng một giao diện máy tính /room cho cả hai vai trò: giảng viên phát, sinh viên chỉ xem/hỏi
  const [role, setRole] = useState<RoomRole | null>(null);
  const [userName, setUserName] = useState('');
  const student = useStudentSession(sessionId, role === 'student');
  const [lecturerRoomActive, setLecturerRoomActive] = useState(false);
  const roomActive = role === 'student' ? student.info?.status === 'LIVE' : role === 'lecturer' && lecturerRoomActive;
  const [, setAudioError] = useState("");

/*
  const isStudent = role === "student";
  const live = isStudent ? student.info?.status === "LIVE" : teacherInfo?.status === "live";
  const audio = useRoomAudio(sessionId, Boolean(live));
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    setSessionId(currentSession());
    setRole(isStudentRole(authService.getCurrentUser()?.role) ? "student" : "lecturer");
    setUserName(authService.getCurrentUser()?.full_name ?? "");
    return () => {mounted.current=false;};
*/
  useEffect(() => {
    const user = authService.getCurrentUser();
    // The room URL is available only in the browser.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSessionId(currentSession());
    setRole(isStudentRole(user?.role) ? 'student' : 'lecturer');
    setUserName(user?.full_name ?? '');
  }, []);
  const [enTrans, setEnTrans] = useState<TranScript[]>([]);
  const [vnTrans, setVnTrans] = useState<TranScript[]>([]);

  const streamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const isRecordingRef = useRef<boolean>(false);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const workletRef = useRef<AudioWorkletNode | null>(null);
  const speechLangRef = useRef<SpeechLang>('auto');

  // ---- Phụ đề song ngữ -------------------------------------------------
  const addLine = (setter: React.Dispatch<React.SetStateAction<TranScript[]>>, id: string, text: string, timestamp: string) =>
    setter((prev) => (prev.some((l) => l.id === id) ? prev : [...prev, { id, speaker: "Giảng viên", text, timestamp }]));
  const setLineText = (setter: React.Dispatch<React.SetStateAction<TranScript[]>>, id: string, text: string) =>
    setter((prev) => prev.map((l) => (l.id === id ? { ...l, text } : l)));

  const handleServerMessage = (data: FinalMsg | TranslationMsg | ResultMsg | HistoryMsg) => {
    if (data.type === 'history') {
      data.items.forEach(handleServerMessage);
      return;
    }
    if (data.type === 'final') {
      const id = `seg-${data.segment_id}`;
      const [src, dst] = data.source_lang === 'en' ? [setEnTrans, setVnTrans] : [setVnTrans, setEnTrans];
      addLine(src, id, data.original_text, data.timestamp);   // lời gốc hiện ngay
      addLine(dst, id, PENDING, data.timestamp);              // chỗ chờ bản dịch
    } else if (data.type === 'translation') {
      const id = `seg-${data.segment_id}`;
      setLineText(data.target_lang === 'vi' ? setVnTrans : setEnTrans, id, data.translated_text || PENDING);
    } else if (data.type === 'result') {
      const id = `seg-${data.segment_id}`;
      const [src, dst] = data.source_lang === 'en' ? [setEnTrans, setVnTrans] : [setVnTrans, setEnTrans];
      addLine(src, id, data.original_text, data.timestamp);
      addLine(dst, id, data.translated_text, data.timestamp);
    }
  };

  // ---- Ghi âm: AudioWorklet gửi PCM 16 kHz (100 ms/gói) -----------------
  const stopRecording = () => {
    isRecordingRef.current = false;
    workletRef.current?.disconnect();
    workletRef.current = null;
    audioCtxRef.current?.close().catch(() => {});
    audioCtxRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    // Báo backend nhận dạng nốt câu đang dở
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: "end" }));
    }
  };

  useEffect(() => {
    if (!roomActive) return;
    let isSubscribed = true;
    let ws: WebSocket | null = null;
    const base = process.env.NEXT_PUBLIC_WS_URL; // tương thích cấu hình cũ (đã gồm đường dẫn đầy đủ)
    const asStudent = isStudentRole(authService.getCurrentUser()?.role);
    // Sinh viên chỉ nhận phụ đề (viewer); giảng viên gửi PCM 16 kHz
    const params = asStudent
      ? { role: "viewer", progressive: 1 }
      : { role: "lecturer", fmt: "pcm32", progressive: 1, lang: speechLangRef.current };

    const connectTimer = setTimeout(() => {
      if (!isSubscribed) return;
      const url = base
        ? `${base}${base.includes('?') ? '&' : '?'}${new URLSearchParams({ ...(currentSession() ? { session: currentSession()! } : {}), ...Object.fromEntries(Object.entries(params).map(([k, v]) => [k, String(v)])) })}`
        : aiWsUrl("/api/v1/ws/live-translate", params);
      ws = aiWebSocket(url);

      ws.onopen = () => {
        if (isSubscribed) console.log("🟢 WebSocket Connected");
      };

      ws.onmessage = (event) => {
        if (!isSubscribed) return;
        try {
          handleServerMessage(JSON.parse(event.data));
        } catch (err) {
          console.warn("Lỗi phân tích WebSocket:", err);
        }
      };

      wsRef.current = ws;
    }, 0);

    return () => {
      isSubscribed = false;
      clearTimeout(connectTimer);
      stopRecording();
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        ws.close();
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roomActive]);

  const startRecording = async (): Promise<boolean> => {
    if (isRecordingRef.current) return true;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      streamRef.current = stream;
      const ctx = new AudioContext();
      audioCtxRef.current = ctx;
      await ctx.resume();
      await ctx.audioWorklet.addModule("/pcm-processor.js");
      const source = ctx.createMediaStreamSource(stream);
      const node = new AudioWorkletNode(ctx, "pcm-processor");
      node.port.onmessage = (event) => {
        if (event.data?.type === "pcm_data" && wsRef.current?.readyState === WebSocket.OPEN) {
          wsRef.current.send(event.data.buffer); // Float32 LE, 16 kHz, mono
        }
      };
      // Nối qua gain 0 để trình duyệt luôn kéo dữ liệu qua worklet mà không phát tiếng ra loa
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
      console.error("Lỗi Mic:", err);
      stopRecording();
      setAudioError("Chưa bật được mic. Hãy kiểm tra quyền micro của trình duyệt.");
      return false;
    }
  };

  const handleMicToggle = async (isMuted: boolean): Promise<boolean> => {
    if (isMuted) {
      stopRecording();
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
    if (lecturerRoomActive) wasActive.current = true;
    else if (wasActive.current && embedded) { wasActive.current = false; stopRecording(); postToHost({ type: 'ended' }); }
  }, [lecturerRoomActive, embedded]);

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
    speechLangRef.current = value;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ action: "set_language", language: value }));
    }
  };

/*
  if(!role)return null;
  if(!sessionId || (isStudent && (student.loading || !student.info)))return <main className={styles.waiting}>
    <p>{!sessionId?"Hãy chọn một buổi học để vào phòng.":student.error || "Đang vào phòng học…"}</p>
    <Link href={isStudent?"/sinhvien":"/giangvien/classroom"}>Quay lại danh sách lớp</Link>
  </main>;
  const title=isStudent?student.info?.title:teacherInfo?.title;
  const materialHref=isStudent?"/sinhvien/tai-lieu?session="+sessionId:"/giangvien/classroom/"+sessionId;
  return <div className={styles.container}>
    <QAToast/>
    <header className={styles.roomHeader}><div><span className={styles.brand}>ClassBridge</span><strong>{title || "Phòng học trực tuyến"}</strong></div>
      <div><span>{userName}</span>{!isStudent&&<><select aria-label="Ngôn ngữ nói" value={speechLang} onChange={e=>changeSpeechLang(e.target.value as SpeechLang)}>
        <option value="auto">Tự nhận ngôn ngữ</option><option value="vi">Tiếng Việt</option><option value="en">English</option></select>
        <Link href={"/dashboard/teacher?session="+sessionId} target="_blank">Bảng giảng viên ↗</Link></>}</div>
    </header>
    {isStudent && student.info?.status==="SCHEDULED" && <p className={styles.notice}>Phòng chờ · Buổi học chưa bắt đầu.</p>}
    <main className={styles.mainContent}>
      <div className={styles.presentation}>
        <section className={styles.stage} aria-label="Slide đang trình chiếu">
          {isStudent?<SlideFollower/>:<SlideViewer/>}
          {live&&<SessionPolls key={sessionId} sessionId={sessionId} stage student={isStudent}/>}
        </section>
        {captions&&<div className={styles.captions}><div className={styles.captionTitle}><strong>Phụ đề trực tiếp</strong><Link href={materialHref} target="_blank">Ghi chép buổi học ↗</Link></div>
          <Transcript enTrans={enTrans} vnTrans={vnTrans}/></div>}
      </div>
      {chatOpen&&<RoomDrawer sessionId={sessionId} student={isStudent} live={Boolean(live)} close={()=>setChatOpen(false)}/>}
    </main>
    {audioError&&<p className={styles.notice} role="alert">{audioError}</p>}
    <footer className={styles.controls} aria-label="Điều khiển phòng học">
      <button onClick={()=>void toggleMic()} disabled={micPending || (!canUseMic&&!micOn)} aria-pressed={micOn}
        title={canUseMic?"Bật hoặc tắt micro":live?"Đang kết nối âm thanh":"Mic mở khi buổi học bắt đầu"}>
        {micOn?<Mic/>:<MicOff/>}{micPending?"Đang bật…":micOn?"Tắt mic":"Bật mic"}</button>
      <button aria-pressed={audio.listening} disabled={!live} onClick={()=>{void audio.toggleListening(!audio.listening).catch(()=>setAudioError("Không mở được loa."));}}>
        {audio.listening?<Volume2/>:<VolumeX/>}{audio.listening?"Tắt loa":"Bật loa"}</button>
      <button aria-pressed={captions} onClick={()=>setCaptions(!captions)}><Captions/>Phụ đề</button>
      <button aria-expanded={chatOpen} aria-controls="room-chat" onClick={()=>setChatOpen(!chatOpen)}><MessageSquare/>Chat</button>
      <Link href={materialHref} target="_blank"><BookOpen/>Tài liệu</Link>
      <button className={styles.leave} onClick={()=>router.push(isStudent?"/sinhvien":"/giangvien/classroom/"+sessionId)}><PhoneOff/>Rời lớp</button>
    </footer>
  </div>;
*/
  if (role === null) return null;

  const centered = (text: string, color = '#94a3b8', withButton = false) => (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', gap: 16, alignItems: 'center', justifyContent: 'center', background: '#0b1120', color, padding: 24, textAlign: 'center' }}>
      <p>{text}</p>
      {withButton && (
        <button
          onClick={() => router.push('/sinhvien')}
          style={{ background: '#2563eb', color: '#fff', border: 'none', borderRadius: 6, padding: '10px 18px', fontWeight: 600, cursor: 'pointer' }}
        >
          {t('Về trang chủ sinh viên', 'Back to student home')}
        </button>
      )}
    </div>
  );

  // ---------------- Giao diện SINH VIÊN (máy tính) ----------------
  if (role === 'student') {
    if (!sessionId) return centered(t('Hãy vào phòng học từ trang chủ sinh viên (nhập mã lớp).', 'Enter the classroom from the student home page (enter a class code).'), '#94a3b8', true);
    if (student.kicked) {
      return centered(
        t('Bạn đã được giảng viên mời ra khỏi buổi học này.', 'The lecturer has removed you from this session.') + (student.kicked.reason ? t(' Lý do: ', ' Reason: ') + student.kicked.reason : ''),
        '#fca5a5',
        true,
      );
    }
    if (student.loading) return centered(t('Đang vào lớp học...', 'Joining the classroom...'));
    if (student.error || !student.info) return centered(student.error || t('Không tìm thấy phiên học.', 'Session not found.'), '#fca5a5', true);

    return <LiveClassroomView key={sessionId} info={student.info} userName={userName} enTrans={enTrans} vnTrans={vnTrans}
      onExit={() => router.push('/sinhvien')} />;
  }

  // Trong khung của trang chính: thoát buổi thì nhờ trang chính đóng phòng rồi chuyển trang.
  const exitLecturerRoom = () => embedded ? postToHost({ type: 'exit', href: '/giangvien/classroom' }) : router.push('/giangvien/classroom');
  if (!sessionId) return <main className="grid min-h-dvh place-items-center bg-slate-950 p-8 text-center text-white">
    <div><p>{t('Hãy chọn một buổi học để mở phòng giảng viên.', 'Pick a session to open the lecturer classroom.')}</p>
      <button className="mt-3 rounded-lg bg-blue-600 px-4 py-2" type="button" onClick={exitLecturerRoom}>{t('Về danh sách buổi học', 'Back to sessions')}</button>
    </div>
  </main>;

  return <LecturerClassroomView key={sessionId} sessionId={sessionId} enTrans={enTrans} vnTrans={vnTrans}
    speechLang={speechLang} onSpeechLang={changeSpeechLang} onMic={handleMicToggle} onRoomStatus={setLecturerRoomActive} onExit={exitLecturerRoom} />;
}

/**
 * Điểm vào của /room. Giảng viên: phòng chạy trong khung ở layout gốc (RoomHostProvider) để giữ sống khi sang trang khác,
 * nên trang này chỉ báo cho khung mở đúng buổi và không vẽ gì. Trong khung (embed=1) và với sinh viên (hoặc khi tắt
 * NEXT_PUBLIC_ROOM_MINIMIZE) thì chạy phòng trực tiếp như cũ.
 */
export default function RoomEntry() {
  const host = useRoomHost();
  const [mode, setMode] = useState<'pending' | 'embed' | 'host' | 'direct'>('pending');

  useEffect(() => {
    if (isEmbeddedRoom()) { setMode('embed'); return; }
    const user = authService.getCurrentUser();
    const session = currentSession();
    if (ROOM_MINIMIZE_ENABLED && user && !isStudentRole(user.role) && session) {
      host.open(session);
      setMode('host');
    } else {
      setMode('direct');
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (mode === 'pending' || mode === 'host') return null;
  return <RoomApp embedded={mode === 'embed'} />;
}
