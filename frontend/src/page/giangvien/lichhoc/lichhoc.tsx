"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, LoaderCircle } from "lucide-react";
import { useAppLanguage } from "@/lib/language";
import { fetchSchedule, fetchStudentSchedule, sessionDetailsHref, type ScheduleItem } from "@/services/schedule.service";
import styles from "./lichhoc.module.css";

type View = "day" | "week" | "month";
type Mode = "all" | "ONLINE" | "OFFLINE";

const REFRESH_INTERVAL_MS = 60_000;
const MIN_HOUR = 6;
const MAX_HOUR = 20;

const COPY = {
  vi: {
    title: "Lịch dạy của tôi",
    subtitle: "Theo dõi buổi học theo ngày, tuần, tháng",
    all: "Tất cả",
    online: "Online",
    offline: "Offline",
    day: "Ngày",
    week: "Tuần",
    month: "Tháng",
    today: "Hôm nay",
    prev: "Trước",
    next: "Sau",
    time: "Giờ",
    weekdays: ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"],
    classLabel: "Lớp",
    room: "Phòng",
    mode: "Hình thức",
    instructor: "Giảng viên",
    details: "Chi tiết",
    empty: "Không có buổi học nào.",
    loading: "Đang tải lịch học...",
    error: "Không thể tải lịch học. Hệ thống sẽ tự thử lại sau 1 phút.",
    more: (n: number) => `+${n} nữa`,
    monthLabel: (m: number, y: number) => `Tháng ${m}/${y}`,
    locale: "vi-VN",
  },
  en: {
    title: "My teaching schedule",
    subtitle: "Follow your classes by day, week or month",
    all: "All",
    online: "Online",
    offline: "Offline",
    day: "Day",
    week: "Week",
    month: "Month",
    today: "Today",
    prev: "Previous",
    next: "Next",
    time: "Time",
    weekdays: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    classLabel: "Class",
    room: "Room",
    mode: "Mode",
    instructor: "Instructor",
    details: "Details",
    empty: "No classes scheduled.",
    loading: "Loading schedule...",
    error: "Could not load the schedule. It will retry automatically in a minute.",
    more: (n: number) => `+${n} more`,
    monthLabel: (m: number, y: number) =>
      `${new Intl.DateTimeFormat("en-US", { month: "long" }).format(new Date(y, m - 1, 1))} ${y}`,
    locale: "en-US",
  },
} as const;

const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const startOfWeek = (d: Date) => addDays(startOfDay(d), -((d.getDay() + 6) % 7));
const dayKey = (d: Date) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;

function computeRange(view: View, anchor: Date) {
  if (view === "day") return { start: startOfDay(anchor), end: addDays(anchor, 1) };
  if (view === "week") {
    const start = startOfWeek(anchor);
    return { start, end: addDays(start, 7) };
  }
  const start = startOfWeek(new Date(anchor.getFullYear(), anchor.getMonth(), 1));
  return { start, end: addDays(start, 42) };
}

function shiftAnchor(view: View, anchor: Date, direction: 1 | -1) {
  if (view === "day") return addDays(anchor, direction);
  if (view === "week") return addDays(anchor, 7 * direction);
  return new Date(anchor.getFullYear(), anchor.getMonth() + direction, 1);
}

export default function SchedulePage({ onStudentDetails }: { onStudentDetails?: (item: ScheduleItem) => void } = {}) {
  const language = useAppLanguage();
  const t = COPY[language];
  const student = Boolean(onStudentDetails);
  const [view, setView] = useState<View>("week");
  const [mode, setMode] = useState<Mode>("all");
  const [anchor, setAnchor] = useState(() => startOfDay(new Date()));
  const [today] = useState(() => startOfDay(new Date()));
  const [now, setNow] = useState(() => Date.now());
  const [data, setData] = useState<{ key: string; items: ScheduleItem[] } | null>(null);
  const [failedKey, setFailedKey] = useState("");

  const range = useMemo(() => computeRange(view, anchor), [view, anchor]);
  const rangeKey = `${range.start.getTime()}-${range.end.getTime()}`;

  useEffect(() => {
    const controller = new AbortController();
    const active = () => !controller.signal.aborted;
    const load = () =>
      (student ? fetchStudentSchedule(range.start, range.end, controller.signal) : fetchSchedule(range.start, range.end))
        .then((items) => {
          if (!active()) return;
          setData({ key: rangeKey, items });
          setFailedKey("");
          setNow(Date.now());
        })
        .catch(() => {
          if (active()) setFailedKey(rangeKey);
        });
    void load();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, REFRESH_INTERVAL_MS);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [range, rangeKey, student]);

  const loading = data?.key !== rangeKey && failedKey !== rangeKey;
  const items = useMemo(
    () =>
      (data?.key === rangeKey ? data.items : []).filter(
        (item) => mode === "all" || item.deliveryMode === mode,
      ),
    [data, rangeKey, mode],
  );

  const byDay = useMemo(() => {
    const map = new Map<string, ScheduleItem[]>();
    for (const item of items) {
      const key = dayKey(new Date(item.startsAt));
      map.set(key, [...(map.get(key) ?? []), item]);
    }
    return map;
  }, [items]);

  const formatTime = (iso: string) =>
    new Intl.DateTimeFormat(t.locale, { hour: "2-digit", minute: "2-digit", hour12: false }).format(
      new Date(iso),
    );
  const formatDate = (d: Date, options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(t.locale, options).format(d);

  const rangeLabel =
    view === "day"
      ? formatDate(anchor, { weekday: "long", day: "2-digit", month: "2-digit", year: "numeric" })
      : view === "week"
        ? `${formatDate(range.start, { day: "2-digit", month: "2-digit" })} – ${formatDate(addDays(range.end, -1), { day: "2-digit", month: "2-digit", year: "numeric" })}`
        : t.monthLabel(anchor.getMonth() + 1, anchor.getFullYear());

  const modeBadge = (item: ScheduleItem) =>
    item.deliveryMode ? (
      <span className={item.deliveryMode === "ONLINE" ? styles.badgeOnline : styles.badgeOffline}>
        {item.deliveryMode === "ONLINE" ? t.online : t.offline}
      </span>
    ) : null;

  const detailsButton = (item: ScheduleItem) => {
    if (onStudentDetails) return (
      <button type="button" className={styles.detailsLink} onClick={() => onStudentDetails(item)}
        aria-label={`${t.details}: ${item.className}, ${formatTime(item.startsAt)}`}>
        {t.details}
      </button>
    );
    const href = sessionDetailsHref(item);
    if (!href) return null;
    return (
      <Link
        href={href}
        prefetch={false}
        className={styles.detailsLink}
        aria-label={`${t.details}: ${item.className}, ${formatTime(item.startsAt)}`}
      >
        {t.details}
      </Link>
    );
  };

  const isPast = (item: ScheduleItem) => new Date(item.endsAt).getTime() < now;

  const days = view === "week" ? Array.from({ length: 7 }, (_, i) => addDays(range.start, i)) : [anchor];
  const listDays = days.filter((d) => view === "day" || byDay.has(dayKey(d)));

  const hours = useMemo(() => {
    const starts = items.map((item) => new Date(item.startsAt).getHours());
    const first = Math.min(MIN_HOUR, ...starts);
    const last = Math.max(MAX_HOUR, ...starts);
    return Array.from({ length: last - first + 1 }, (_, i) => first + i);
  }, [items]);

  const renderListView = () => (
    <div className={styles.list}>
      {listDays.length === 0 && !loading && <p className={styles.state}>{t.empty}</p>}
      {listDays.map((d) => {
        const dayItems = byDay.get(dayKey(d)) ?? [];
        return (
          <section key={dayKey(d)}>
            <h2 className={`${styles.dateBar} ${dayKey(d) === dayKey(today) ? styles.dateBarToday : ""}`}>
              {formatDate(d, { weekday: "long", day: "2-digit", month: "2-digit", year: "numeric" })}
            </h2>
            {dayItems.length === 0 && !loading && <p className={styles.state}>{t.empty}</p>}
            {dayItems.map((item) => (
              <article key={item.id} className={`${styles.listCard} ${isPast(item) ? styles.past : ""}`}>
                <div className={styles.listTimes}>
                  <span>{formatTime(item.startsAt)}</span>
                  <i aria-hidden="true" />
                  <span>{formatTime(item.endsAt)}</span>
                </div>
                <div className={styles.listBody}>
                  <h3>{item.className}</h3>
                  <p>{t.classLabel}: {item.classCode}</p>
                  {item.roomName && <p>{t.room}: {item.roomName}</p>}
                  {item.deliveryMode && <p>{t.mode}: {modeBadge(item)}</p>}
                  {item.instructor && <p>{t.instructor}: {item.instructor}</p>}
                  {detailsButton(item)}
                </div>
              </article>
            ))}
          </section>
        );
      })}
    </div>
  );

  const renderWeekGrid = () => (
    <div className={styles.weekGrid} role="grid">
      <div className={styles.gridHead} role="row">
        <div className={styles.timeHead}>{t.time}</div>
        {days.map((d, i) => (
          <div
            key={dayKey(d)}
            className={`${styles.dayHead} ${dayKey(d) === dayKey(today) ? styles.dayHeadToday : ""}`}
            role="columnheader"
          >
            {t.weekdays[i]}
            <small>{formatDate(d, { day: "2-digit", month: "2-digit" })}</small>
          </div>
        ))}
      </div>
      {hours.map((hour) => (
        <div key={hour} className={styles.gridRow} role="row">
          <div className={styles.timeCell}>{String(hour).padStart(2, "0")}:00</div>
          {days.map((d) => (
            <div key={dayKey(d)} className={styles.gridCell} role="gridcell">
              {(byDay.get(dayKey(d)) ?? [])
                .filter((item) => new Date(item.startsAt).getHours() === hour)
                .map((item) => (
                  <article key={item.id} className={`${styles.gridCard} ${isPast(item) ? styles.past : ""}`}>
                    <span className={styles.cardTime}>
                      {formatTime(item.startsAt)} – {formatTime(item.endsAt)}
                    </span>
                    <strong>{item.className}</strong>
                    <span className={styles.cardMeta}>{item.classCode}</span>
                    {modeBadge(item)}
                    {detailsButton(item)}
                    {item.roomName && <span className={styles.cardMeta}>{item.roomName}</span>}
                  </article>
                ))}
            </div>
          ))}
        </div>
      ))}
    </div>
  );

  const renderMonth = () => {
    const cells = Array.from({ length: 42 }, (_, i) => addDays(range.start, i));
    return (
      <div className={styles.month}>
        {t.weekdays.map((name) => (
          <div key={name} className={styles.monthHead}>{name}</div>
        ))}
        {cells.map((d) => {
          const dayItems = byDay.get(dayKey(d)) ?? [];
          const outside = d.getMonth() !== anchor.getMonth();
          return (
            <button
              type="button"
              key={dayKey(d)}
              className={`${styles.monthCell} ${outside ? styles.monthOutside : ""} ${dayKey(d) === dayKey(today) ? styles.monthToday : ""}`}
              onClick={() => {
                setAnchor(d);
                setView("day");
              }}
            >
              <span className={styles.monthNumber}>{d.getDate()}</span>
              {dayItems.slice(0, 2).map((item) => (
                <span key={item.id} className={styles.monthChip}>
                  {formatTime(item.startsAt)} {item.className}
                </span>
              ))}
              {dayItems.length > 2 && <span className={styles.monthMore}>{t.more(dayItems.length - 2)}</span>}
              {dayItems.length > 0 && <span className={styles.monthDot}>{dayItems.length}</span>}
            </button>
          );
        })}
      </div>
    );
  };

  return (
    <section className={styles.page} data-student={student || undefined}>
      <header className={styles.header}>
        <h1>{student ? language === "vi" ? "Lịch học của tôi" : "My class schedule" : t.title}</h1>
        <p>{t.subtitle}</p>
      </header>

      <div className={styles.toolbar}>
        <div className={styles.pills} role="group" aria-label={t.mode}>
          {(["all", "ONLINE", "OFFLINE"] as Mode[]).map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={mode === value}
              className={mode === value ? styles.pillActive : styles.pill}
              onClick={() => setMode(value)}
            >
              {value === "all" ? t.all : value === "ONLINE" ? t.online : t.offline}
            </button>
          ))}
        </div>
        <div className={styles.pills} role="group">
          {(["day", "week", "month"] as View[]).map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={view === value}
              className={view === value ? styles.pillActive : styles.pill}
              onClick={() => setView(value)}
            >
              {t[value]}
            </button>
          ))}
        </div>
      </div>

      <div className={styles.nav}>
        <button type="button" className={styles.iconBtn} aria-label={t.prev} onClick={() => setAnchor((a) => shiftAnchor(view, a, -1))}>
          <ChevronLeft size={18} aria-hidden="true" />
        </button>
        <button type="button" className={styles.todayBtn} onClick={() => setAnchor(today)}>
          {t.today}
        </button>
        <button type="button" className={styles.iconBtn} aria-label={t.next} onClick={() => setAnchor((a) => shiftAnchor(view, a, 1))}>
          <ChevronRight size={18} aria-hidden="true" />
        </button>
        <span className={styles.rangeLabel}>{rangeLabel}</span>
        {loading && <LoaderCircle className={styles.spinner} size={16} aria-label={t.loading} />}
      </div>

      {failedKey === rangeKey && <p className={styles.error} role="alert">{t.error}</p>}

      {view === "month" ? (
        renderMonth()
      ) : view === "day" ? (
        renderListView()
      ) : (
        <>
          <div className={styles.onlyDesktop}>{renderWeekGrid()}</div>
          <div className={styles.onlyMobile}>{renderListView()}</div>
        </>
      )}
    </section>
  );
}
