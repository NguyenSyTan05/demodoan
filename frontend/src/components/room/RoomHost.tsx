"use client";

import { confirmDialog } from "@/lib/notify";
import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState,
  type PointerEvent, type ReactNode,
} from "react";
import { usePathname, useRouter } from "next/navigation";
import { Maximize2, Mic, MicOff, PhoneOff } from "lucide-react";
import { useAppLanguage } from "@/lib/language";
import { parseRoomMessage, roomEmbedUrl } from "@/lib/room-bridge";
import studentService from "@/services/student.service";

/**
 * Giữ phòng học của giảng viên "sống" khi sang trang khác (như Zoom thu nhỏ).
 * Phòng chạy trong một iframe nằm ở layout gốc nên KHÔNG bị gỡ khi đổi trang:
 *  - đang ở /room: iframe phủ kín màn hình (như trang phòng học bình thường);
 *  - ở trang khác: iframe thu thành cửa sổ nhỏ nổi (xem trước slide đang chạy), có nút Mở lại và Thoát buổi.
 * Chỉ một phòng tại một thời điểm. Đóng tab khi đang có buổi thì trình duyệt hỏi lại.
 */
type Active = { sessionId: string; role: "student" | "lecturer" };
type Host = { active: Active | null; open: (sessionId: string, role: Active["role"]) => void; close: () => void };

const HostContext = createContext<Host>({ active: null, open: () => {}, close: () => {} });
export const useRoomHost = () => useContext(HostContext);

const MINI_W = 320;
const MINI_H = 180;
const FRAME_W = 1280;   // kích thước thật của phòng khi thu nhỏ: thu bằng CSS để giữ nguyên bố cục máy tính
const FRAME_H = 720;
const POS_KEY = "classbridge.miniroom.position";

type Position = { x: number; y: number };

function clampToViewport(position: Position): Position {
  return {
    x: Math.min(Math.max(0, position.x), Math.max(0, window.innerWidth - MINI_W)),
    y: Math.min(Math.max(0, position.y), Math.max(0, window.innerHeight - MINI_H - 36)),
  };
}

export function RoomHostProvider({ children }: { children: ReactNode }) {
  const language = useAppLanguage();
  const t = (vi: string, en: string) => language === "vi" ? vi : en;
  const router = useRouter();
  const pathname = usePathname() || "/";
  const onRoomRoute = pathname === "/room" || pathname.startsWith("/room/");
  const [active, setActive] = useState<Active | null>(null);
  const [micOn, setMicOn] = useState(false);
  const [position, setPosition] = useState<Position | null>(null);
  const frame = useRef<HTMLIFrameElement | null>(null);
  const drag = useRef<{ id: number; startX: number; startY: number; from: Position } | null>(null);

  const activeRef = useRef<Active | null>(null);
  useEffect(() => { activeRef.current = active; }, [active]);
  const [ended, setEnded] = useState(false);

  const open = useCallback((sessionId: string, role: Active["role"]) => {
    const current = activeRef.current;
    if (current && current.sessionId !== sessionId) {
      // Đang có một buổi khác: hỏi trước khi thoát buổi đó (mic và phụ đề của nó sẽ dừng). Từ chối thì quay lại buổi cũ.
      const vi = document.documentElement.lang !== "en";
      const message = vi ? "Đang có một buổi học khác đang mở. Thoát buổi đó và vào buổi mới?" : "Another session is already open. Leave it and join the new one?"; // i18n-ignore: đã chọn theo ngôn ngữ
      void confirmDialog({ message }).then(accepted => {
        if (!accepted) { router.replace("/room?session=" + encodeURIComponent(current.sessionId)); return; }
        setEnded(false);
        setMicOn(false);
        setActive({ sessionId, role });
      });
      return;
    }
    if (current?.sessionId === sessionId && current.role === role) return;
    setEnded(false);
    setMicOn(false);
    setActive({ sessionId, role });
  }, [router]);
  const close = useCallback(() => { setActive(null); setMicOn(false); setEnded(false); }, []);
  const host = useMemo<Host>(() => ({ active, open, close }), [active, open, close]);

  // Thông điệp từ phòng học trong iframe: điều hướng ra ngoài phòng, thoát buổi, trạng thái mic.
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (event.origin !== window.location.origin || event.source !== frame.current?.contentWindow) return;
      const message = parseRoomMessage(event.data);
      if (!message) return;
      if (message.type === "navigate") router.push(message.href);
      else if (message.type === "exit") { close(); router.push(message.href); }
      else if (message.type === "ended") setEnded(true);
      else setMicOn(message.on);
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [router, close]);

  // Đăng xuất (token bị xóa) thì đóng phòng.
  useEffect(() => {
    const onStorage = (event: StorageEvent) => { if (event.key === "token" && !event.newValue) close(); };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [close]);

  // Đang có buổi: đóng tab hoặc tải lại thì trình duyệt hỏi xác nhận (sẽ mất micro, phụ đề).
  useEffect(() => {
    if (!active) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [active]);

  // Khôi phục vị trí cửa sổ nhỏ đã nhớ; giữ trong khung nhìn khi đổi cỡ cửa sổ.
  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(POS_KEY);
      const stored = raw ? JSON.parse(raw) as Partial<Position> : null;
      if (stored && typeof stored.x === "number" && typeof stored.y === "number") setPosition(clampToViewport({ x: stored.x, y: stored.y }));
    } catch { /* không có hoặc bị chặn lưu trữ: dùng vị trí mặc định */ }
    const onResize = () => setPosition(previous => previous ? clampToViewport(previous) : previous);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // Buổi đã kết thúc: đang xem phòng thì giữ lại (phòng tự hiện thông báo kết thúc); rời khỏi /room thì đóng, không để cửa sổ nhỏ "ma".
  useEffect(() => {
    if (ended && !onRoomRoute) close();
  }, [ended, onRoomRoute, close]);

  const full = !!active && onRoomRoute;
  const mini = !!active && !onRoomRoute;

  function defaultPosition(): Position {
    return clampToViewport({ x: window.innerWidth - MINI_W - 16, y: window.innerHeight - MINI_H - 36 - 16 });
  }

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0 || (event.target as HTMLElement).closest("button")) return;
    const from = position ?? defaultPosition();
    drag.current = { id: event.pointerId, startX: event.clientX, startY: event.clientY, from };
    event.currentTarget.setPointerCapture(event.pointerId);
    setPosition(from);
  }
  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    const state = drag.current;
    if (!state || state.id !== event.pointerId) return;
    setPosition(clampToViewport({ x: state.from.x + event.clientX - state.startX, y: state.from.y + event.clientY - state.startY }));
  }
  function onPointerUp(event: PointerEvent<HTMLDivElement>) {
    const state = drag.current;
    if (!state || state.id !== event.pointerId) return;
    drag.current = null;
    const next = clampToViewport({ x: state.from.x + event.clientX - state.startX, y: state.from.y + event.clientY - state.startY });
    setPosition(next);
    try { window.localStorage.setItem(POS_KEY, JSON.stringify(next)); } catch { /* bỏ qua */ }
  }

  async function leave() {
    const message = active?.role === "student"
      ? t("Bạn có muốn rời buổi học?", "Leave the session?")
      : t("Thoát buổi học? Micro và phụ đề của phòng sẽ dừng.", "Leave the session? The room's microphone and captions will stop.");
    if (!(await confirmDialog({ message, danger: true }))) return;
    if (active?.role === "student") {
      const leaving = active;
      await studentService.leaveSession(leaving.sessionId).catch(() => {});
      if (activeRef.current !== leaving) return;
    }
    close();
  }

  const miniPosition = position ?? (typeof window !== "undefined" ? defaultPosition() : { x: 0, y: 0 });

  return <HostContext.Provider value={host}>
    {children}
    {active && <div data-room-host={full ? "full" : "mini"}
      className={full ? "fixed inset-0 z-[60] bg-[#0b132b]" : "fixed z-[60] overflow-hidden rounded-xl border border-blue-700/60 bg-[#0b132b] shadow-2xl"}
      style={full ? undefined : { left: miniPosition.x, top: miniPosition.y, width: MINI_W, height: MINI_H + 36 }}>
      {mini && <div className="flex h-9 cursor-grab touch-none items-center gap-1 bg-slate-900 px-2 text-xs text-white select-none active:cursor-grabbing"
        onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={onPointerUp}>
        <span className="flex min-w-0 flex-1 items-center gap-1.5 truncate font-semibold">
          <span aria-hidden className="size-2 shrink-0 animate-pulse rounded-full bg-emerald-400 motion-reduce:animate-none" />
          {t("Buổi học đang diễn ra", "Session in progress")}
          {active.role === "lecturer" && <span className="ml-1 inline-flex items-center gap-0.5 text-slate-300" title={micOn ? t("Mic STT đang bật", "STT mic on") : t("Mic STT đang tắt", "STT mic off")}>
            {micOn ? <Mic size={13} aria-label={t("Mic bật", "Mic on")} /> : <MicOff size={13} aria-label={t("Mic tắt", "Mic off")} />}
          </span>}
        </span>
        <button type="button" className="grid size-7 shrink-0 cursor-pointer place-items-center rounded-md hover:bg-slate-700"
          aria-label={t("Mở lại phòng học", "Reopen the classroom")} title={t("Mở lại phòng học", "Reopen the classroom")}
          onClick={() => router.push("/room?session=" + encodeURIComponent(active.sessionId))}><Maximize2 size={14} /></button>
        <button type="button" className="grid size-7 shrink-0 cursor-pointer place-items-center rounded-md bg-red-600 hover:bg-red-700"
          aria-label={t("Thoát buổi học", "Leave the session")} title={t("Thoát buổi học", "Leave the session")} onClick={leave}><PhoneOff size={14} /></button>
      </div>}
      <div className={full ? "h-full w-full" : "relative overflow-hidden"} style={full ? undefined : { width: MINI_W, height: MINI_H }}>
        <iframe ref={frame} key={active.sessionId} src={roomEmbedUrl(active.sessionId)}
          title={t("Phòng học trực tuyến", "Online classroom")}
          allow="microphone; camera; display-capture; fullscreen; autoplay; clipboard-write"
          allowFullScreen
          className="border-0 bg-[#0b132b]"
          style={full
            ? { width: "100%", height: "100%" }
            : { width: FRAME_W, height: FRAME_H, transform: `scale(${MINI_W / FRAME_W})`, transformOrigin: "top left", pointerEvents: "none" }} />
      </div>
    </div>}
  </HostContext.Provider>;
}
