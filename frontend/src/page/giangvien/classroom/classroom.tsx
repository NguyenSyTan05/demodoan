"use client";

import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "@/lib/router-compat";
import {
  ArrowUpRight,
  BookOpen,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Copy,
  ExternalLink,
  MapPin,
  Plus,
  QrCode,
  X,
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { useAppLanguage } from "@/lib/language";
import { studentJoinPath } from "@/lib/class-join";
import api from "../../../services/api";
import styles from "./classroom.module.css";

const COPY = {
  vi: {
    title: "Quản lý lớp học",
    subtitle: "Tạo lớp mới, quản lý từng buổi, tải slide và bật/tắt LIVE Online hoặc Offline.",
    addClass: "Thêm lớp học mới",
    loading: "Đang tải danh sách lớp...",
    loadError: "Không thể tải danh sách lớp. Vui lòng thử lại.",
    empty: "Không có buổi học trong khoảng thời gian này.",
    onlineMode: "Chế độ: Online",
    offlineMode: "Chế độ: Offline",
    modeMissing: "Chưa chọn chế độ",
    detailsQr: "Chi tiết / QR",
    openRoom: "Mở phòng giảng",
    slideCount: (ready: number, total: number) => ready + "/" + total + " buổi có Slide",
    noRoom: "Chưa có phòng học",
    copyCode: "Sao chép mã lớp",
    copied: "Đã sao chép",
    copyError: "Không thể sao chép mã lớp.",
    qrTitle: "Mã QR tham gia lớp",
    joinCode: "Mã lớp",
    joinLink: "Liên kết tham gia",
    openJoinLink: "Mở liên kết",
    live: "Đang diễn ra",
    startsIn: "Bắt đầu sau",
    upcoming: "Sắp diễn ra",
    later: "Lịch sau",
    day: "Ngày",
    week: "Tuần",
    month: "Tháng",
    today: "Hôm nay",
    previousPeriod: "Khoảng trước",
    nextPeriod: "Khoảng sau",
  },
  en: {
    title: "Classroom management",
    subtitle: "Create classes, manage sessions, upload slides, and control LIVE sessions.",
    addClass: "Add new class",
    loading: "Loading classes...",
    loadError: "Could not load classes. Please try again.",
    empty: "No sessions scheduled in this period.",
    onlineMode: "Mode: Online",
    offlineMode: "Mode: Offline",
    modeMissing: "Mode not set",
    detailsQr: "Details / QR",
    openRoom: "Open lecturer room",
    slideCount: (ready: number, total: number) => ready + "/" + total + " sessions with slides",
    noRoom: "No room set",
    copyCode: "Copy class code",
    copied: "Copied",
    copyError: "Could not copy the class code.",
    qrTitle: "Class join QR code",
    joinCode: "Class code",
    joinLink: "Join link",
    openJoinLink: "Open link",
    live: "Live now",
    startsIn: "Starts in",
    upcoming: "Upcoming",
    later: "Later schedule",
    day: "Day",
    week: "Week",
    month: "Month",
    today: "Today",
    previousPeriod: "Previous period",
    nextPeriod: "Next period",
  },
} as const;

type ClassroomSession = {
  id: string;
  classCode: string;
  className: string;
  courseCode: string;
  courseName: string;
  title: string;
  startsAt: string | null;
  endsAt: string | null;
  status: "live" | "upcoming";
  deliveryMode: "ONLINE" | "OFFLINE" | null;
  roomName: string;
  location: string;
  meetingUrl: string;
  hasSlides: boolean;
  questionCount: number;
  studentCount: number;
};

type ClassroomCard = {
  classCode: string;
  className: string;
  courseCode: string;
  courseName: string;
  sessions: ClassroomSession[];
  primarySession: ClassroomSession;
};

type ViewMode = "day" | "week" | "month";
type CardTone = "live" | "urgent" | "upcoming" | "later";

const startOfDay = (value: Date) =>
  new Date(value.getFullYear(), value.getMonth(), value.getDate());

const addDays = (value: Date, count: number) =>
  new Date(value.getFullYear(), value.getMonth(), value.getDate() + count);

const startOfWeek = (value: Date) =>
  addDays(startOfDay(value), -((value.getDay() + 6) % 7));

const dateKey = (value: Date) =>
  value.getFullYear() + "-" +
  String(value.getMonth() + 1).padStart(2, "0") + "-" +
  String(value.getDate()).padStart(2, "0");

const getRange = (view: ViewMode, anchor: Date) => {
  if (view === "day") {
    const start = startOfDay(anchor);
    return { start, end: addDays(start, 1) };
  }
  if (view === "week") {
    const start = startOfWeek(anchor);
    return { start, end: addDays(start, 7) };
  }
  const start = new Date(anchor.getFullYear(), anchor.getMonth(), 1);
  return { start, end: new Date(anchor.getFullYear(), anchor.getMonth() + 1, 1) };
};

const weekdayLabel = (value: string | null, language: "vi" | "en") => {
  if (!value) return "";
  return new Intl.DateTimeFormat(language === "vi" ? "vi-VN" : "en-US", {
    weekday: "long",
  }).format(new Date(value));
};

const formatTime = (value: string | null, language: "vi" | "en") =>
  value
    ? new Intl.DateTimeFormat(language === "vi" ? "vi-VN" : "en-US", {
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      }).format(new Date(value))
    : "";

const locationLabel = (session: ClassroomSession, fallback: string) => {
  const location = [session.roomName, session.location].filter(Boolean).join(" · ");
  if (location) return location;
  if (session.meetingUrl) {
    try {
      return new URL(session.meetingUrl).hostname;
    } catch {
      return session.meetingUrl;
    }
  }
  return fallback;
};

const formatCountdown = (milliseconds: number) => {
  const totalSeconds = Math.max(0, Math.ceil(milliseconds / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  return [hours, minutes, seconds]
    .map((value) => String(value).padStart(2, "0"))
    .join(":");
};

const getCardTone = (session: ClassroomSession, now: number): CardTone => {
  if (session.status === "live") return "live";
  if (!session.startsAt) return "later";
  const millisecondsUntilStart = Date.parse(session.startsAt) - now;
  if (millisecondsUntilStart > 0 && millisecondsUntilStart <= 10 * 60 * 1000) {
    return "urgent";
  }
  if (millisecondsUntilStart > 0 && millisecondsUntilStart <= 24 * 60 * 60 * 1000) {
    return "upcoming";
  }
  return "later";
};

export default function ClassroomPage() {
  const navigate = useNavigate();
  const language = useAppLanguage();
  const t = COPY[language];
  const [viewMode, setViewMode] = useState<ViewMode>("week");
  const [anchor, setAnchor] = useState(() => startOfDay(new Date()));
  const [sessions, setSessions] = useState<ClassroomSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [statusError, setStatusError] = useState("");
  const [qrCard, setQrCard] = useState<ClassroomCard | null>(null);
  const [qrUrl, setQrUrl] = useState("");
  const [copiedCode, setCopiedCode] = useState("");
  const [now, setNow] = useState(() => Date.now());

  const range = useMemo(() => getRange(viewMode, anchor), [viewMode, anchor]);
  const rangeLabel = useMemo(() => {
    const locale = language === "vi" ? "vi-VN" : "en-US";
    if (viewMode === "day") {
      return new Intl.DateTimeFormat(locale, {
        weekday: "long",
        day: "numeric",
        month: "long",
        year: "numeric",
      }).format(anchor);
    }
    if (viewMode === "week") {
      const formatDay = (value: Date) =>
        new Intl.DateTimeFormat(locale, { day: "2-digit", month: "2-digit" }).format(value);
      return formatDay(range.start) + " – " +
        new Intl.DateTimeFormat(locale, {
          day: "2-digit",
          month: "2-digit",
          year: "numeric",
        }).format(addDays(range.end, -1));
    }
    return new Intl.DateTimeFormat(locale, { month: "long", year: "numeric" }).format(anchor);
  }, [anchor, language, range, viewMode]);

  const shiftPeriod = (direction: -1 | 1) => {
    if (viewMode === "day") {
      setAnchor((current) => addDays(current, direction));
    } else if (viewMode === "week") {
      setAnchor((current) => addDays(current, direction * 7));
    } else {
      setAnchor((current) => new Date(current.getFullYear(), current.getMonth() + direction, 1));
    }
  };

  useEffect(() => {
    let active = true;
    setLoading(true);
    setLoadError(false);
    api
      .get<{ sessions?: ClassroomSession[] }>(
        "/auth/lecturer/dashboard/classroom-sessions",
        { params: { startDate: dateKey(range.start), endDate: dateKey(range.end) } },
      )
      .then(({ data }) => {
        if (active) setSessions(data.sessions ?? []);
      })
      .catch(() => {
        if (active) setLoadError(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [range]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const classCards = useMemo(() => {
    const rankByTone: Record<CardTone, number> = {
      live: 0,
      urgent: 1,
      upcoming: 2,
      later: 3,
    };
    const rank = (s: ClassroomSession) => rankByTone[getCardTone(s, now)];
    const distance = (s: ClassroomSession) => s.startsAt ? Math.abs(Date.parse(s.startsAt) - now) : Infinity;
    return sessions.filter(session => !session.endsAt || Date.parse(session.endsAt) > now)
      .sort((a, b) => rank(a) - rank(b) || distance(a) - distance(b)).map((session) => ({
      classCode: session.classCode,
      className: session.className,
      courseCode: session.courseCode,
      courseName: session.courseName,
      sessions: [session],
      primarySession: session,
    }));
  }, [now, sessions]);

  const openSessionDetails = (session: ClassroomSession) => {
    navigate(
      "/giangvien/classroom/" + encodeURIComponent(session.id) +
      "?status=" + encodeURIComponent(session.status),
    );
  };

  const openRoom = (session: ClassroomSession) => {
    navigate("/room?session=" + encodeURIComponent(session.id));
  };

  const copyClassCode = async (classCode: string) => {
    try {
      await navigator.clipboard.writeText(classCode);
      setCopiedCode(classCode);
      window.setTimeout(() => setCopiedCode(""), 1600);
    } catch {
      setStatusError(t.copyError);
    }
  };

  const showQr = (card: ClassroomCard) => {
    setQrCard(card);
    setQrUrl(window.location.origin + studentJoinPath(card.classCode));
  };

  return (
    <section className={styles.page}>
      <header className={styles.titleRow}>
        <div className={styles.heading}>
          <h1>{t.title}</h1>
          <p>{t.subtitle}</p>
        </div>
        <button
          type="button"
          className={styles.addButton}
          onClick={() => navigate("/giangvien/classes")}
        >
          <Plus size={17} aria-hidden="true" />
          {t.addClass}
        </button>
      </header>

      <div className={styles.viewToolbar}>
        <div className={styles.viewSwitch} role="group" aria-label={language === "vi" ? "Chế độ xem lịch" : "Calendar view"}>
          {(["day", "week", "month"] as const).map((mode) => (
            <button
              key={mode}
              type="button"
              className={viewMode === mode ? styles.activeViewButton : styles.viewButton}
              aria-pressed={viewMode === mode}
              onClick={() => setViewMode(mode)}
            >
              {t[mode]}
            </button>
          ))}
        </div>
        <div className={styles.dateNavigation}>
          <button
            type="button"
            aria-label={t.previousPeriod}
            title={t.previousPeriod}
            onClick={() => shiftPeriod(-1)}
          >
            <ChevronLeft size={17} />
          </button>
          <strong>{rangeLabel}</strong>
          <button
            type="button"
            aria-label={t.nextPeriod}
            title={t.nextPeriod}
            onClick={() => shiftPeriod(1)}
          >
            <ChevronRight size={17} />
          </button>
          <button
            type="button"
            className={styles.todayButton}
            onClick={() => setAnchor(startOfDay(new Date()))}
          >
            {t.today}
          </button>
        </div>
      </div>

      {statusError && (
        <p className={styles.actionError} role="alert">
          {statusError}
        </p>
      )}

      <div className={styles.classGrid} aria-live="polite">
        {loading ? (
          <p className={styles.sessionsMessage}>{t.loading}</p>
        ) : loadError ? (
          <p className={styles.sessionsMessage} role="alert">{t.loadError}</p>
        ) : classCards.length === 0 ? (
          <p className={styles.sessionsMessage}>{t.empty}</p>
        ) : (
          classCards.map((card) => {
            const session = card.primarySession;
            const cardTone = getCardTone(session, now);
            const slidesReady = card.sessions.filter((item) => item.hasSlides).length;
            const timeRange = session.startsAt
              ? formatTime(session.startsAt, language) +
                (session.endsAt ? "–" + formatTime(session.endsAt, language) : "")
              : "";
            const scheduleText = [
              weekdayLabel(session.startsAt, language),
              timeRange ? "(" + timeRange + ")" : "",
            ].filter(Boolean).join(" ");

            return (
              <article className={styles.classCard} data-tone={cardTone} key={session.id}
                onClick={(event) => {
                  if (event.target instanceof Element && !event.target.closest("button, a")) openSessionDetails(session);
                }}>
                <div className={styles.cardHeader}>
                  <div className={styles.cardIdentity}>
                    <span className={styles.courseCode}>
                      {card.courseCode || card.classCode}
                    </span>
                    <span className={styles.sessionState}>
                      {cardTone === "live"
                        ? t.live
                        : cardTone === "urgent"
                          ? t.startsIn
                          : cardTone === "upcoming"
                            ? t.upcoming
                            : t.later}
                    </span>
                    {cardTone === "urgent" && session.startsAt && (
                      <span
                        className={styles.countdown}
                        aria-label={`${t.startsIn} ${formatCountdown(Date.parse(session.startsAt) - now)}`}
                      >
                        <Clock3 size={12} aria-hidden="true" />
                        {formatCountdown(Date.parse(session.startsAt) - now)}
                      </span>
                    )}
                    <span className={styles.slideCount}>
                      <BookOpen size={12} aria-hidden="true" />
                      {t.slideCount(slidesReady, card.sessions.length)}
                    </span>
                  </div>
                  <button
                    type="button"
                    className={styles.classCodeButton}
                    aria-label={t.copyCode + ": " + card.classCode}
                    title={copiedCode === card.classCode ? t.copied : t.copyCode}
                    onClick={() => void copyClassCode(card.classCode)}
                  >
                    {card.classCode}
                    <Copy size={12} aria-hidden="true" />
                  </button>
                </div>

                <h2 className={styles.classTitle}>
                  <button type="button" onClick={() => openSessionDetails(session)}>{card.courseName || card.className}
                    {card.courseCode ? " (" + card.courseCode + ")" : ""}</button>
                </h2>

                <div className={styles.sessionInfo}>
                  <p>
                    <CalendarDays size={13} aria-hidden="true" />
                    <span>
                      {scheduleText || (language === "vi" ? "Chưa có lịch" : "Not scheduled")}
                    </span>
                  </p>
                  <p>
                    <MapPin size={13} aria-hidden="true" />
                    <span>{locationLabel(session, t.noRoom)}</span>
                  </p>
                </div>

                <div className={styles.cardFooter}>
                  <div className={styles.cardActions}>
                    <span
                      className={
                        session.deliveryMode === "ONLINE"
                          ? styles.modeOnline
                          : session.deliveryMode === "OFFLINE"
                            ? styles.modeOffline
                            : styles.modeMissing
                      }
                    >
                      {session.deliveryMode === "ONLINE"
                        ? t.onlineMode
                        : session.deliveryMode === "OFFLINE"
                          ? t.offlineMode
                          : t.modeMissing}
                    </span>

                    <button
                      type="button"
                      className={styles.qrButton}
                      onClick={() => showQr(card)}
                    >
                      <QrCode size={13} aria-hidden="true" />
                      {t.detailsQr}
                    </button>
                  </div>

                  <button
                    type="button"
                    className={styles.roomButton}
                    onClick={() => openRoom(session)}
                  >
                    {t.openRoom}
                    <ArrowUpRight size={14} aria-hidden="true" />
                  </button>
                </div>
              </article>
            );
          })
        )}
      </div>

      {qrCard && (
        <div
          className={styles.qrOverlay}
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setQrCard(null);
          }}
        >
          <section
            className={styles.qrDialog}
            role="dialog"
            aria-modal="true"
            aria-labelledby="classroom-qr-title"
          >
            <div className={styles.qrHeader}>
              <div>
                <h2 id="classroom-qr-title">{t.qrTitle}</h2>
                <p>
                  {qrCard.courseName || qrCard.className}
                  {qrCard.courseCode ? " (" + qrCard.courseCode + ")" : ""}
                </p>
              </div>
              <button
                type="button"
                className={styles.closeQr}
                aria-label={language === "vi" ? "Đóng" : "Close"}
                onClick={() => setQrCard(null)}
              >
                <X size={18} />
              </button>
            </div>
            <div className={styles.qrCode}>
              <QRCodeSVG value={qrUrl} size={184} marginSize={4} title={t.qrTitle} />
            </div>
            <div className={styles.qrCodeValue}>
              <span>{t.joinCode}</span>
              <strong>{qrCard.classCode}</strong>
              <button
                type="button"
                aria-label={t.copyCode}
                onClick={() => void copyClassCode(qrCard.classCode)}
              >
                <Copy size={14} />
              </button>
            </div>
            <a
              className={styles.joinLink}
              href={qrUrl}
              target="_blank"
              rel="noreferrer"
            >
              <span>{t.joinLink}</span>
              <strong>{qrUrl}</strong>
              <ExternalLink size={14} aria-hidden="true" />
              <span className={styles.srOnly}>{t.openJoinLink}</span>
            </a>
          </section>
        </div>
      )}
    </section>
  );
}
