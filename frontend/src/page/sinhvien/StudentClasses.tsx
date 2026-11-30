"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, Eye, MapPin, Search, Video } from "lucide-react";
import { normalizeText } from "@/lib/search-pages";
import { fetchStudentSchedule, type ScheduleItem } from "@/services/schedule.service";
import type { StudentDetailItem } from "./StudentDashboard";
import styles from "./studentClasses.module.css";

type Period = "all" | "day" | "week" | "month";
type Session = {
  id: string;
  title: string;
  startTime: string | null;
  endTime: string | null;
  roomName?: string | null;
  location?: string | null;
  deliveryMode?: string | null;
};
export type StudentClass = {
  id: string;
  code: string;
  name: string;
  lecturerId: string;
  lecturerName: string;
  description: string | null;
  semester: string | null;
  academicYear: string | null;
  courseName: string | null;
  courseCode: string | null;
  liveSession: (Session & { startedAt: string | null }) | null;
  nextSession: Session | null;
};

const zone = "Asia/Ho_Chi_Minh";
const timezoneOffset = 7 * 60 * 60_000;
const time = (value: string | null) => value ? Date.parse(value) : Number.POSITIVE_INFINITY;
const periods: Period[] = ["all", "day", "week", "month"];

function dateRange(period: Exclude<Period, "all">) {
  const local = new Date(Date.now() + timezoneOffset);
  const year = local.getUTCFullYear();
  const month = local.getUTCMonth();
  const day = local.getUTCDate();
  const monday = day - (local.getUTCDay() + 6) % 7;
  const midnight = (m: number, d: number) => new Date(Date.UTC(year, m, d) - timezoneOffset);
  if (period === "day") return { start: midnight(month, day), end: midnight(month, day + 1) };
  if (period === "week") return { start: midnight(month, monday), end: midnight(month, monday + 7) };
  return { start: midnight(month, 1), end: midnight(month + 1, 1) };
}

function detailsFor(item: StudentClass, now: number, scheduled?: ScheduleItem): StudentDetailItem {
  const live = item.liveSession;
  const session = live ?? item.nextSession;
  const metadata = {
    kind: "CLASS" as const, classId: item.id, classCode: item.code, className: item.name,
    lecturerName: item.lecturerName, courseName: item.courseName, courseCode: item.courseCode,
    semester: item.semester, academicYear: item.academicYear, classDescription: item.description,
    entrySessionId: live?.id ?? (item.nextSession && time(item.nextSession.endTime) > now ? item.nextSession.id : null),
  };
  if (scheduled) return {
    ...metadata, id: scheduled.id, title: scheduled.title, description: scheduled.description,
    scheduleStatus: scheduled.status, sessionStatus: scheduled.sessionStatus, sessionId: scheduled.sessionId,
    startTime: scheduled.startsAt, endTime: scheduled.endsAt,
    deliveryMode: scheduled.deliveryMode, roomName: scheduled.roomName, location: scheduled.location,
  };
  return {
    ...metadata, id: session?.id ?? item.id, title: session?.title ?? item.name, description: null,
    scheduleStatus: null, sessionStatus: live ? "LIVE" : session ? "SCHEDULED" : null,
    sessionId: session?.id ?? null, startTime: session?.startTime ?? live?.startedAt ?? null,
    endTime: session?.endTime ?? null, actualStart: live?.startedAt,
    deliveryMode: session?.deliveryMode ?? null, roomName: session?.roomName, location: session?.location,
  };
}

function state(item: StudentDetailItem, now: number) {
  if (item.sessionStatus === "LIVE") return "live";
  if (item.sessionStatus === "CANCELLED" || item.sessionStatus === "ENDED" ||
      item.scheduleStatus === "COMPLETED" || time(item.endTime) <= now) return "past";
  return time(item.startTime) - now <= 24 * 60 * 60_000 ? "soon" : "regular";
}

export default function StudentClasses({ classes, loading, error, query, language, onDetails, onRetry, membershipVersion, initialClassId }: {
  classes: StudentClass[];
  loading: boolean;
  error: boolean;
  query: string;
  language: "vi" | "en";
  onDetails: (item: StudentDetailItem) => void;
  onRetry: () => void;
  membershipVersion: number;
  initialClassId?: string;
}) {
  const t = (vi: string, en: string) => language === "vi" ? vi : en;
  const [search, setSearch] = useState("");
  const [classFilter, setClassFilter] = useState(initialClassId ?? "");
  const [lecturer, setLecturer] = useState("");
  const [period, setPeriod] = useState<Period>("all");
  const [schedule, setSchedule] = useState<{ period: Period; items: ScheduleItem[] | null }>();
  const [now, setNow] = useState(Date.now);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (period === "all") {
      const timer = window.setInterval(() => setNow(Date.now()), 10_000);
      return () => window.clearInterval(timer);
    }
    const controller = new AbortController();
    const refresh = async () => {
      const { start, end } = dateRange(period);
      try {
        const items = await fetchStudentSchedule(start, end, controller.signal);
        if (!controller.signal.aborted) setSchedule({ period, items });
      } catch {
        if (!controller.signal.aborted) setSchedule({ period, items: null });
      }
      if (!controller.signal.aborted) setNow(Date.now());
    };
    void refresh();
    const timer = window.setInterval(refresh, 10_000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [period, retry, membershipVersion]);

  const scheduleLoaded = schedule?.period === period;
  const byClass = new Map<string, ScheduleItem>();
  const priority = (entry: ScheduleItem) => entry.sessionStatus === "LIVE" ? 0 : Date.parse(entry.endsAt) > now ? 1 : 2;
  if (period !== "all" && scheduleLoaded) {
    for (const item of schedule.items ?? []) {
      const previous = byClass.get(item.classId);
      if (!previous || priority(item) < priority(previous) ||
          (priority(item) === 2 && priority(previous) === 2 && Date.parse(item.startsAt) > Date.parse(previous.startsAt))) {
        byClass.set(item.classId, item);
      }
    }
  }
  const instructorKey = (item: StudentClass) => item.lecturerId || item.lecturerName;
  const lecturers = new Map(classes.map(item => [instructorKey(item), item.lecturerName]));
  const searchTerms = normalizeText(search.trim() || query).split(/\s+/).filter(Boolean);
  const results = classes.filter(item =>
    (!classFilter || item.id === classFilter) && (!lecturer || instructorKey(item) === lecturer) &&
    (period === "all" || byClass.has(item.id)) &&
    searchTerms.every(term => normalizeText(`${item.name} ${item.code} ${item.lecturerName} ${item.courseName ?? ""} ${item.courseCode ?? ""}`).includes(term)),
  ).map(item => detailsFor(item, now, byClass.get(item.id)));
  results.sort((a, b) =>
    Number(b.sessionStatus === "LIVE") - Number(a.sessionStatus === "LIVE") ||
    (state(a, now) === "past" ? 1 : 0) - (state(b, now) === "past" ? 1 : 0) ||
    (time(a.startTime) === time(b.startTime) ? 0 : time(a.startTime) - time(b.startTime)),
  );
  const locale = language === "vi" ? "vi-VN" : "en-GB";
  const hour = new Intl.DateTimeFormat(locale, { timeZone: zone, hour: "2-digit", minute: "2-digit", hour12: false });
  const day = new Intl.DateTimeFormat(locale, { timeZone: zone, weekday: "short" });
  const calendarDate = new Intl.DateTimeFormat(locale, { timeZone: zone, dateStyle: "short" });
  const dateLabel = (start: string, end: string | null) => {
    const date = new Date(start);
    const dayLabel = calendarDate.format(date) === calendarDate.format(now) ? t("Hôm nay", "Today") : day.format(date);
    return `${dayLabel} · ${hour.format(date)}${end ? `–${hour.format(new Date(end))}` : ""}`;
  };
  const labels = { all: t("Tất cả", "All"), day: t("Ngày", "Day"), week: t("Tuần", "Week"), month: t("Tháng", "Month") };
  const scheduleError = period !== "all" && scheduleLoaded && schedule.items === null;
  const busy = loading || (period !== "all" && !scheduleLoaded);

  return (
    <section className={styles.page} aria-label={t("Danh sách lớp học", "Class list")}>
      <div className={styles.filters}>
        <div className={styles.fields}>
          <label className={styles.search}>
            <Search size={16} aria-hidden="true" />
            <input type="search" aria-label={t("Tìm lớp học", "Search classes")}
              placeholder={t("Tìm lớp học, mã lớp, giảng viên…", "Search class, code or lecturer…")}
              value={search} onChange={event => setSearch(event.target.value)} />
          </label>
          <select aria-label={t("Lớp học", "Class")} value={classFilter} onChange={event => setClassFilter(event.target.value)}>
            <option value="">{t("Tất cả lớp", "All classes")}</option>
            {classes.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
          <select aria-label={t("Giảng viên", "Lecturer")} value={lecturer} onChange={event => setLecturer(event.target.value)}>
            <option value="">{t("Tất cả giảng viên", "All lecturers")}</option>
            {Array.from(lecturers, ([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </div>
        <div className={styles.periods} role="group" aria-label={t("Khoảng thời gian", "Time period")}>
          {periods.map(value => <button type="button" key={value} aria-pressed={value === period}
            onClick={() => { if (value !== period) { setSchedule(undefined); setPeriod(value); } }}>{labels[value]}</button>)}
        </div>
      </div>
      {busy && <p className={styles.message} role="status">{t("Đang tải lớp học…", "Loading classes…")}</p>}
      {(error || scheduleError) && <p className={styles.message} role="alert">
        {error ? t("Không tải được danh sách lớp.", "Could not load classes.")
          : t("Không tải được lịch học trong khoảng đã chọn.", "Could not load the schedule for the selected period.")}
        {" "}<button type="button" onClick={() => { if (error) onRetry(); if (scheduleError) setRetry(value => value + 1); }}>
          {t("Thử lại", "Retry")}
        </button>
      </p>}
      {!busy && !error && !scheduleError && !results.length && <p className={styles.message} role="status">
        {classes.length ? t("Không có lớp phù hợp với bộ lọc.", "No classes match the filters.")
          : t("Bạn chưa tham gia lớp nào. Dùng mã lớp hoặc mã QR để tham gia.", "Enter a class code or scan its QR code to join a class.")}
      </p>}
      <div className={styles.grid}>
        {results.map(item => {
          const currentState = state(item, now);
          const offline = item.deliveryMode === "OFFLINE";
          const mode = offline ? "Offline" : item.deliveryMode === "ONLINE" ? "Online" : "";
          const ModeIcon = offline ? MapPin : Video;
          const enter = item.sessionId && (item.sessionStatus === "LIVE" || (item.sessionStatus === "SCHEDULED" && currentState !== "past"));
          return (
            <article key={item.classId} className={styles.card} data-state={currentState} data-mode={item.deliveryMode ?? undefined}
              onClick={event => {
                if (!(event.target instanceof Element) || !event.target.closest("button,a")) onDetails(item);
              }}>
              <div className={styles.cardTop}>
                <span className={styles.code}>{item.classCode}</span>
                {currentState === "live" && <span className={styles.badge}>{t("Đang diễn ra", "Live")}</span>}
                {currentState === "soon" && <span className={styles.badge}>{t("Sắp diễn ra", "Upcoming")}</span>}
                {item.startTime && <time dateTime={item.startTime} className={styles.time}>{dateLabel(item.startTime, item.endTime)}</time>}
              </div>
              <h2><button type="button" onClick={() => onDetails(item)}>{item.className}</button></h2>
              <p className={styles.meta}>{[item.lecturerName, item.roomName, item.location].filter(Boolean).join(" · ")}</p>
              <div className={styles.cardBottom}>
                {mode && <span className={styles.mode}><ModeIcon size={15} aria-hidden="true" />{mode}</span>}
                <div className={styles.actions}>
                  <button type="button" onClick={() => onDetails(item)}><Eye size={15} aria-hidden="true" />{t("Xem chi tiết", "View details")}</button>
                  {enter && <Link href={`/room?session=${encodeURIComponent(item.sessionId!)}`}>
                    {t("Vào phòng học", "Enter room")}<ArrowUpRight size={15} aria-hidden="true" />
                  </Link>}
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
