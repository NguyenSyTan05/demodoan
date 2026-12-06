"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Bell,
  CalendarClock,
  CircleHelp,

  MessageSquare,
  MessageSquareReply,
  Radio,
  Star,
  UserPlus,
  type LucideIcon,
} from "lucide-react";
import { useAppLanguage, type AppLanguage } from "@/lib/language";
import {
  fetchNotifications,
  type AppNotification,
  type NotificationType,
} from "@/services/notification.service";
import { useNotificationSound } from "../settings/useNotificationSound";
import "./notification-bell.css";

const POLL_INTERVAL_MS = 60_000;
const SEEN_STORAGE_PREFIX = "cb_seen_notifications:";

const ICONS: Record<NotificationType, LucideIcon> = {
  student_question: CircleHelp,
  student_message: MessageSquare,
  new_students: UserPlus,
  new_feedback: Star,
  class_soon: CalendarClock,
  class_live: Radio,
  new_answer: MessageSquareReply,
  lecturer_message: MessageSquare,
};

const COPY = {
  vi: {
    bell: "Thông báo",
    unread: (n: number) => `${n} thông báo chưa xem`,
    title: "Thông báo",
    empty: "Chưa có thông báo mới.",
    loadError: "Không tải được thông báo.",
    just: "vừa xong",
    minutesAgo: (n: number) => `${n} phút trước`,
    hoursAgo: (n: number) => `${n} giờ trước`,
    daysAgo: (n: number) => `${n} ngày trước`,
    inMinutes: (n: number) => `sau ${n} phút`,
    inHours: (n: number) => `sau ${n} giờ`,
    inDays: (n: number) => `sau ${n} ngày`,
  },
  en: {
    bell: "Notifications",
    unread: (n: number) => `${n} unread notifications`,
    title: "Notifications",
    empty: "No new notifications.",
    loadError: "Could not load notifications.",
    just: "just now",
    minutesAgo: (n: number) => `${n} min ago`,
    hoursAgo: (n: number) => `${n} h ago`,
    daysAgo: (n: number) => `${n} d ago`,
    inMinutes: (n: number) => `in ${n} min`,
    inHours: (n: number) => `in ${n} h`,
    inDays: (n: number) => `in ${n} d`,
  },
} as const;

function describe(item: AppNotification, language: AppLanguage) {
  const vi = language === "vi";
  const count = item.count ?? 1;
  const plural = count === 1 ? "" : "s";
  const place = [item.title, item.className].filter(Boolean).join(" · ");
  switch (item.type) {
    case "student_question":
      return { headline: vi ? `${count} câu hỏi mới từ sinh viên` : `${count} new student question${plural}`, detail: place };
    case "student_message":
      return { headline: vi ? `${count} tin nhắn mới từ sinh viên` : `${count} new student message${plural}`, detail: place };
    case "new_students":
      return { headline: vi ? `${count} sinh viên mới tham gia lớp` : `${count} new student${plural} joined`, detail: item.className ?? "" };
    case "new_feedback":
      return { headline: vi ? `${count} phản hồi mới về buổi học` : `${count} new session feedback response${plural}`, detail: place };
    case "class_soon":
      return { headline: vi ? "Lớp học sắp diễn ra" : "Class starting soon", detail: place };
    case "class_live":
      return { headline: vi ? "Lớp đang diễn ra — vào học ngay" : "Class is live — join now", detail: place };
    case "new_answer":
      return { headline: vi ? "Giảng viên đã trả lời câu hỏi của bạn" : "Your lecturer answered a question", detail: place };
    case "lecturer_message":
      return { headline: vi ? `${count} tin nhắn mới từ giảng viên` : `${count} new message${plural} from your lecturer`, detail: place };
  }
}

function relativeTime(iso: string | null | undefined, language: AppLanguage, now: number) {
  if (!iso) return "";
  const t = COPY[language];
  const diffMinutes = Math.round((new Date(iso).getTime() - now) / 60_000);
  const abs = Math.abs(diffMinutes);
  if (abs < 1) return t.just;
  const future = diffMinutes > 0;
  if (abs < 60) return future ? t.inMinutes(abs) : t.minutesAgo(abs);
  if (abs < 60 * 24) return future ? t.inHours(Math.round(abs / 60)) : t.hoursAgo(Math.round(abs / 60));
  return future ? t.inDays(Math.round(abs / 1440)) : t.daysAgo(Math.round(abs / 1440));
}

function storageKey() {
  try {
    const user = JSON.parse(localStorage.getItem("user") || "null");
    return `${SEEN_STORAGE_PREFIX}${user?.role ?? "user"}:${(user?.email ?? "").toLowerCase()}`;
  } catch {
    return `${SEEN_STORAGE_PREFIX}user:`;
  }
}

function readSeen(key: string): Set<string> {
  try {
    const parsed = JSON.parse(localStorage.getItem(key) || "[]");
    return new Set(Array.isArray(parsed) ? parsed.filter((id) => typeof id === "string") : []);
  } catch {
    return new Set();
  }
}

export default function NotificationBell() {
  const language = useAppLanguage();
  const t = COPY[language];
  const router = useRouter();
  const rootRef = useRef<HTMLDivElement>(null);
  const [incoming, setItems] = useState<AppNotification[] | null>(null);
  const [seen, setSeen] = useState<Set<string>>(new Set());
  const [highlight, setHighlight] = useState<Set<string>>(new Set());
  const [open, setOpen] = useState(false);
  const [failed, setFailed] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  const load = useCallback(async () => {
    try {
      const next = await fetchNotifications();
      const key = storageKey();
      const currentIds = new Set(next.map((item) => item.id));
      // Chỉ giữ id còn hiệu lực để danh sách đã xem không phình ra mãi.
      const kept = new Set([...readSeen(key)].filter((id) => currentIds.has(id)));
      localStorage.setItem(key, JSON.stringify([...kept]));
      setItems(next);
      setSeen(kept);
      setFailed(false);
      setNow(Date.now());
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    // Tải ngay khi mở trang rồi tự cập nhật mỗi phút / khi quay lại tab.
    const first = window.setTimeout(() => void load(), 0);
    const timer = window.setInterval(() => void load(), POLL_INTERVAL_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") void load();
    };
    window.addEventListener("chat-reply", load);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
      window.removeEventListener("chat-reply", load);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [load]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  useNotificationSound(incoming?.map(item => item.id) ?? null);
  const items = incoming ?? [];
  const unreadCount = items.filter((item) => !seen.has(item.id)).length;

  const markAllSeen = (list: AppNotification[]) => {
    const all = new Set(list.map((item) => item.id));
    localStorage.setItem(storageKey(), JSON.stringify([...all]));
    setSeen(all);
  };

  const toggle = () => {
    if (!open) {
      setHighlight(new Set(items.filter((item) => !seen.has(item.id)).map((item) => item.id)));
      markAllSeen(items);
      setNow(Date.now());
      void load();
    }
    setOpen((value) => !value);
  };

  const openItem = (item: AppNotification) => {
    setOpen(false);
    router.push(item.href);
  };

  return (
    <div className="nb-root" ref={rootRef}>
      <button
        type="button"
        className="nb-button"
        aria-label={unreadCount ? `${t.bell} — ${t.unread(unreadCount)}` : t.bell}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={toggle}
      >
        <Bell size={19} aria-hidden="true" />
        {unreadCount > 0 && (
          <span className="nb-badge" aria-hidden="true">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="nb-panel" role="dialog" aria-label={t.title}>
          <div className="nb-panel-head">{t.title}</div>
          {failed && items.length === 0 ? (
            <p className="nb-empty">{t.loadError}</p>
          ) : items.length === 0 ? (
            <p className="nb-empty">{t.empty}</p>
          ) : (
            <ul className="nb-list">
              {items.map((item) => {
                const Icon = ICONS[item.type];
                const { headline, detail } = describe(item, language);
                const when = relativeTime(item.startsAt ?? item.at, language, now);
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      className={`nb-item ${highlight.has(item.id) ? "nb-item--new" : ""}`}
                      onClick={() => openItem(item)}
                    >
                      <span className="nb-item-icon" aria-hidden="true">
                        <Icon size={16} />
                      </span>
                      <span className="nb-item-body">
                        <span className="nb-item-title">{headline}</span>
                        {detail && <span className="nb-item-detail">{detail}</span>}
                        {when && <span className="nb-item-time">{when}</span>}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
