"use client";

import Link from "next/link";
import { openDialog } from "@/lib/compat";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, Bell, BookOpen, Eye, CalendarDays, ChevronLeft, FileText, Tag, House, LogOut, Menu, MessageSquare, MoreHorizontal, Settings, X } from "lucide-react";
import ChatbotWidget from "@/components/chatbot/ChatbotWidget";
import Header from "@/components/shell/header";
import sidebarStyles from "../giangvien/sidebar.module.css";
import { setAppLanguage, useAppLanguage } from "@/lib/language";
import type { AppNotification } from "@/services/notification.service";
import { isUrgentStudentNotification } from "./student-notification";
import api from "../../services/api";
import SchedulePage from "../giangvien/lichhoc/lichhoc";
import StudentKeywords from "./StudentKeywords";
import StudentMaterials from "./StudentMaterials";
import styles from "./studentDashboard.module.css";

export type StudentDetailItem = {
  id: string;
  kind: "CLASS";
  title: string;
  description: string | null;
  scheduleStatus: string | null;
  sessionStatus: string | null;
  deliveryMode: string | null;
  sessionId: string | null;
  entrySessionId?: string | null;
  startTime: string | null;
  endTime: string | null;
  classId: string;
  classCode: string;
  className: string;
  courseCode: string | null;
  lecturerName: string;
  courseName?: string | null;
  department?: string | null;
  semester?: string | null;
  academicYear?: string | null;
  classDescription?: string | null;
  roomName?: string | null;
  location?: string | null;
  actualStart?: string | null;
  actualEnd?: string | null;
};
type Item = StudentDetailItem;
type Dashboard = {
  items: Item[];
  materials?: { id: string; name: string; classId: string; sessionId: string | null }[];
  keywords?: { id: string; en: string; vi: string | null; definitionEn: string | null; definitionVi: string | null }[];
  attendance: { id: string; name: string; total: number; attended: number }[];
  responses: { id: string; vi: string; en: string; time: string; className: string; classId: string }[];
};
type Alert = { id: string; title: string; body: string; time: string; destination: string; item?: Item; href?: string; startsAt?: string | null };
type Preferences = { collapsed: boolean; read: string[]; dismissed: string[]; history: Alert[] };
const defaults: Preferences = { collapsed: false, read: [], dismissed: [], history: [] };
const soon = 15 * 60_000;
const home = "/sinhvien";
const classes = home + "/my-class";
const questionFeed = home + "/chat";
const responsesPage = home + "/responses";
const responseAnchor = (id: string) => "response-" + id;

function responsePreview(text: string) {
  const line = text.replace(/\s+/g, " ").trim();
  return line.length > 160 ? line.slice(0, 159).trimEnd() + "…" : line;
}
const materials = home + "/materials";
const schedule = home + "/schedule";
const keywords = home + "/keywords";
const timeZone = "Asia/Ho_Chi_Minh";

function status(item: Item, now: number) {
  if (item.sessionStatus === "LIVE") return item.deliveryMode === "OFFLINE" ? "offline" : item.deliveryMode === "ONLINE" ? "online" : "live";
  if (item.sessionStatus === "CANCELLED") return "cancelled";
  if (item.sessionStatus === "ENDED" || item.scheduleStatus === "COMPLETED") return "ended";
  if (item.endTime && Date.parse(item.endTime) <= now) return "ended";
  if (!item.startTime) return "scheduled";
  const remaining = Date.parse(item.startTime) - now;
  if (remaining <= 0) return "waiting";
  if (remaining <= soon) return "soon";
  return remaining <= 60 * 60_000 ? "upcoming" : "scheduled";
}

export default function StudentDashboard({
  children, joinActions, account, showMyClasses, showQAPage, showSchedulePage, showKeywords, showResponses, materialFilter, onLogout, joinNotice, membershipVersion,
}: {
  children: (query: string, language: "vi" | "en", openDetails: (item: Item) => void) => ReactNode;
  joinActions: (language: "vi" | "en") => ReactNode;
  account: string;
  showMyClasses: boolean;
  showQAPage?: boolean;
  showSchedulePage?: boolean;
  showKeywords?: boolean;
  showResponses?: boolean;
  materialFilter?: { classId?: string; sessionId?: string };
  onLogout: () => void;
  joinNotice: string;
  membershipVersion: number;
}) {
  const isHome = !showQAPage && !showMyClasses && !showSchedulePage && !showKeywords && !showResponses && !materialFilter;
  const storageKey = "classbridge:student-home:" + account;
  const router = useRouter();
  const [prefs, setPrefs] = useState<Preferences>(defaults);
  const [prefsStorageKeyLoaded, setPrefsStorageKeyLoaded] = useState<string | null>(null);
  const [data, setData] = useState<Dashboard | null>(null);
  const [serverNotifications, setServerNotifications] = useState<AppNotification[]>([]);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [now, setNow] = useState(Date.now);
  const [query, setQuery] = useState("");
  const [bellOpen, setBellOpen] = useState(false);
  const bellButton = useRef<HTMLButtonElement>(null);
  const notificationList = useRef<HTMLElementTagNameMap["section"]>(null);
  const [moreOpen, setMoreOpen] = useState(false);
  const sectionDialog = useRef<HTMLDialogElement>(null);
  const [selected, setSelected] = useState<Item | null>(null);
  const [activeHash, setActiveHash] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const language = useAppLanguage();
  const t = (vi: string, en: string) => language === "vi" ? vi : en;

  useEffect(() => {
    if (!bellOpen) return;
    const closeOnOutsidePointer = (event: PointerEvent) => {
      const target = event.target;
      if (!(target instanceof Node)) return;
      if (bellButton.current?.contains(target) || notificationList.current?.contains(target)) return;
      setBellOpen(false);
    };
    document.addEventListener("pointerdown", closeOnOutsidePointer);
    return () => document.removeEventListener("pointerdown", closeOnOutsidePointer);
  }, [bellOpen]);

  useEffect(() => {
    let controller: AbortController | undefined;
    const load = async () => {
      if (controller) return;
      controller = new AbortController();
      const signal = controller.signal;
      const notifications = api.get<{ notifications: AppNotification[] }>("/notifications", { signal })
        .then(response => { if (!signal.aborted) setServerNotifications(response.data.notifications ?? []); })
        .catch(() => {});
      try {
        const response = await api.get<Dashboard>("/auth/student/classes/home", { signal });
        if (!signal.aborted) {
          setData(response.data);
          setError(false);
        }
      } catch {
        if (!signal.aborted) setError(true);
      } finally {
        await notifications;
        controller = undefined;
      }
    };
    void load();
    const refresh = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, 10_000);
    const clock = window.setInterval(() => setNow(Date.now()), 1000);
    const syncHash = () => { setActiveHash(window.location.hash); };
    syncHash();
    const refreshOnReturn = () => { if (document.visibilityState === "visible") void load(); };
    window.addEventListener("hashchange", syncHash);
    document.addEventListener("visibilitychange", refreshOnReturn);
    return () => {
      controller?.abort();
      window.clearInterval(refresh);
      window.clearInterval(clock);
      window.removeEventListener("hashchange", syncHash);
      document.removeEventListener("visibilitychange", refreshOnReturn);
    };
  }, [retry, membershipVersion]);

  useEffect(() => {
    let stored = defaults;
    try {
      const saved = localStorage.getItem(storageKey);
      if (saved) {
        stored = { ...defaults, ...JSON.parse(saved) };
        stored.history = stored.history.filter(alert =>
          alert.destination === "class_live" || alert.destination === "lecturer_message" ||
          alert.destination.startsWith("class-") || alert.destination.startsWith("response-"));
      }
    } catch {
      // Keep the dashboard usable when browser storage is unavailable or invalid.
    }
    const pending = window.setTimeout(() => {
      setPrefs(stored);
      setPrefsStorageKeyLoaded(storageKey);
    }, 0);
    return () => window.clearTimeout(pending);
  }, [storageKey]);

  const date = (value: string | null) => value
    ? new Intl.DateTimeFormat(t("vi-VN", "en-GB"), { dateStyle: "full", timeStyle: "short", timeZone }).format(new Date(value))
    : "—";
  const time = (value: string | null) => value
    ? new Intl.DateTimeFormat(t("vi-VN", "en-GB"), { hour: "2-digit", minute: "2-digit", timeZone }).format(new Date(value))
    : "—";
  const countdown = (item: Item) => {
    const seconds = Math.max(0, Math.ceil((Date.parse(item.startTime ?? "") - now) / 1000));
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor(seconds / 60) % 60;
    return hours
      ? `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`
      : `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
  };

  const labels = {
    online: "LIVE Online", offline: "LIVE Offline", live: "LIVE",
    cancelled: t("Đã hủy", "Cancelled"), ended: t("Đã kết thúc", "Ended"),
    waiting: t("Đến giờ · chờ giảng viên", "Due · waiting for lecturer"),
    soon: t("Sắp bắt đầu", "Starting soon"), upcoming: t("Sắp diễn ra", "Upcoming"),
    scheduled: t("Đã lên lịch", "Scheduled"),
  };
  const items = data?.items ?? [];
  const lessons = items.filter(item => item.kind === "CLASS").sort(
    (a, b) => Number(status(b, now) === "soon") - Number(status(a, now) === "soon")
      || (a.startTime ?? "").localeCompare(b.startTime ?? ""),
  );
  const matches = (item: Item) => [item.className, item.classCode, item.courseCode, item.lecturerName, item.title]
    .some(value => value?.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
  const dayKey = new Intl.DateTimeFormat("en-CA", { dateStyle: "short", timeZone });
  const today = dayKey.format(now);
  const todayLessons = lessons.filter(item =>
    item.sessionStatus === "LIVE" || (item.startTime && dayKey.format(new Date(item.startTime)) === today),
  );
  const visibleLessons = todayLessons.filter(matches);
  const canEnter = (item: Item) => item.sessionId && (
    item.sessionStatus === "LIVE" || (item.sessionStatus === "SCHEDULED" && !["cancelled", "ended"].includes(status(item, now)))
  );

  const number = (value: number) => data ? value : "—";

  const currentAlerts: Alert[] = [
    ...serverNotifications.flatMap((notification): Alert[] => {
      const titles = {
        class_live: t("Lớp đang diễn ra", "Class is live"),
        lecturer_message: t("Tin nhắn mới từ giảng viên", "New message from your lecturer"),
      };
      // Home already shows schedule reminders and the full text of lecturer answers.
      if (!notification.at || !(notification.type in titles)) return [];
      return [{
        id: notification.id, destination: notification.type, time: notification.at, href: notification.href,
        startsAt: notification.type === "class_live" ? notification.startsAt : undefined,
        title: titles[notification.type as keyof typeof titles],
        body: [notification.className, notification.title].filter(Boolean).join(" · "),
      }];
    }),
    ...(data?.items ?? []).filter(item => status(item, now) === "soon" && item.startTime).map(item => ({
      id: item.id + ":" + item.startTime,
      title: item.title,
      body: item.className,
      time: item.startTime!,
      startsAt: item.startTime,
      destination: "class-" + item.id,
      item,
    })),
    ...(data?.responses ?? []).map(answer => ({
      id: answer.id,
      title: t("Phản hồi từ giảng viên", "Lecturer response"),
      body: responsePreview(language === "vi" ? answer.vi || answer.en : answer.en || answer.vi),
      time: answer.time,
      destination: responseAnchor(answer.id),
    })),
  ];
  const alerts = [...currentAlerts, ...prefs.history.filter(previous => !currentAlerts.some(alert => alert.id === previous.id))]
    .sort((a, b) => Date.parse(b.time) - Date.parse(a.time));
  const unread = alerts.filter(alert => !prefs.read.includes(alert.id));
  const alertStart = (alert: Alert) => alert.startsAt ?? alert.item?.startTime;
  const hasScheduledStart = (alert: Alert) => Boolean(alertStart(alert));
  const isUrgent = (alert: Alert) => isUrgentStudentNotification(alertStart(alert), now);
  const floating = alerts.filter(alert => !prefs.dismissed.includes(alert.id)).sort((a, b) =>
    Number(isUrgent(b)) - Number(isUrgent(a))
      || Number(hasScheduledStart(b)) - Number(hasScheduledStart(a))
      || Number(b.destination.startsWith("response-")) - Number(a.destination.startsWith("response-")),
  );
  const urgentFloating = Boolean(floating[0] && isUrgent(floating[0]));
  const alertSignature = JSON.stringify(currentAlerts);
  useEffect(() => {
    const incoming = JSON.parse(alertSignature) as Alert[];
    if (incoming.length === 0) return;
    const pending = window.setTimeout(() => setPrefs(previous => {
      const next = [...incoming, ...previous.history.filter(alert => !incoming.some(item => item.id === alert.id))];
      return JSON.stringify(next) === JSON.stringify(previous.history) ? previous : { ...previous, history: next };
    }), 0);
    return () => window.clearTimeout(pending);
  }, [alertSignature]);
  useEffect(() => {
    if (prefsStorageKeyLoaded !== storageKey) return;
    try {
      localStorage.setItem(storageKey, JSON.stringify(prefs));
    } catch {
      // Keep the controls usable when browser storage is unavailable.
    }
  }, [prefs, prefsStorageKeyLoaded, storageKey]);
  useEffect(() => {
    if (!activeHash.startsWith("#response-")) return;
    if (isHome) router.replace(responsesPage + activeHash);
    else if (showResponses && data) document.getElementById(activeHash.slice(1))?.scrollIntoView();
  }, [activeHash, data, isHome, router, showResponses]);

  const markRead = (ids: string[]) => setPrefs(previous => ({
    ...previous, read: [...new Set([...previous.read, ...ids])],
  }));
  const materialHref = (item: Item) => {
    const filter = new URLSearchParams({ classId: item.classId });
    if (item.sessionId) filter.set("sessionId", item.sessionId);
    return materials + "?" + filter;
  };
  const open = (item: Item, showEndedDetails = false) => {
    if (!showEndedDetails && item.kind === "CLASS" && status(item, now) === "ended") {
      router.push(materialHref(item));
      return;
    }
    setSelected(item);
  };
  useEffect(() => {
    if (selected) openDialog(dialog.current);
  }, [selected]);
  const openAlert = (alert: Alert) => {
    markRead([alert.id]);
    setBellOpen(false);
    if (alert.href) {
      router.push(alert.href);
      return;
    }
    const item = data?.items.find(entry => alert.destination === "class-" + entry.id) ?? alert.item;
    if (item) open(item);
    else if (alert.destination.startsWith("response-")) router.push(responsesPage + "#" + alert.destination);
    else setBellOpen(true);
  };

  const sections = {
    materials: t("Tài liệu", "Materials"),
    schedule: t("Lịch học", "Schedule"), keywords: t("Từ khóa", "Keywords"), settings: t("Cài đặt", "Settings"),
  };
  const nav = [
    { href: home, label: t("Trang chủ", "Home"), icon: House },
    { href: questionFeed, label: "Chat", icon: MessageSquare },
    { href: classes, label: t("Lớp học", "Classes"), icon: BookOpen },
    { href: materials, label: sections.materials, icon: FileText },
    { href: schedule, label: sections.schedule, icon: CalendarDays },
    { href: keywords, label: sections.keywords, icon: Tag },
  ] as const;
  const renderNav = (desktop: boolean) => nav.map(({ label, icon: Icon, href }) => {
    const content = <><Icon size={20} /><span className={desktop ? sidebarStyles.navLabel : undefined}>{label}</span></>;
    const active = href === (showQAPage ? questionFeed : showMyClasses ? classes : showSchedulePage ? schedule : materialFilter ? materials : showKeywords ? keywords : home);
    return <Link key={href} className={desktop ? sidebarStyles.navItem + " " + styles.studentNavItem + (active ? " " + sidebarStyles.navItemActive : "") : undefined}
      href={href} title={label} aria-label={label} aria-current={active ? "page" : undefined}>{content}</Link>;
  });
  const renderAccountActions = (desktop: boolean) => {
    const settings = <button key="settings" type="button" className={desktop ? sidebarStyles.navItem + " " + styles.studentNavItem : undefined}
      title={sections.settings} aria-label={sections.settings} onClick={() => openDialog(sectionDialog.current)}>
      <Settings size={20} /><span className={desktop ? sidebarStyles.navLabel : undefined}>{sections.settings}</span>
    </button>;
    const logout = <button key="logout" type="button" className={desktop ? sidebarStyles.navItem + " " + sidebarStyles.navLogout + " " + styles.studentNavItem + " " + styles.studentNavLogout : undefined}
      title={t("Đăng xuất", "Sign out")} aria-label={t("Đăng xuất", "Sign out")} onClick={onLogout}>
      <LogOut size={20} /><span className={desktop ? sidebarStyles.navLabel : undefined}>{t("Đăng xuất", "Sign out")}</span>
    </button>;
    return <>{settings}{logout}</>;
  };
  const changeLanguage = () => setAppLanguage(language === "vi" ? "en" : "vi");
  const renderAlert = (alert: Alert) => (
    <button type="button" className={styles.alertContent} onClick={() => openAlert(alert)}>
      <strong>{alert.destination.startsWith("response-") ? t("Có phản hồi mới từ giảng viên", "New lecturer response") : alert.title}</strong>
      <span>{alert.body}</span><small>{date(alert.time)}</small>
    </button>
  );
  return (
    <div className={`${styles.page} ${showMyClasses ? styles.classesPage : ""}`} lang={language}>
      <Header onSearchChange={setQuery} onLogout={onLogout} notificationSlot={
        <div className={styles.notificationControl}>
          <button ref={bellButton} type="button" className={styles.bell} aria-label={t("Thông báo", "Notifications")} aria-expanded={bellOpen} onClick={() => setBellOpen(!bellOpen)}>
            <Bell size={20} />{unread.length > 0 && <span>{unread.length}</span>}
          </button>
          {!!floating.length && <aside className={styles.floating} aria-label={t("Thông báo nổi", "Alert reminders")} aria-live="polite">
            <article className={`${styles.floatingArticle} ${urgentFloating ? styles.urgentArticle : ""}`}>
              <span className={styles.alertIcon} aria-hidden="true">
                {urgentFloating ? <AlertTriangle size={17} /> : <Bell size={17} />}
              </span>
              {renderAlert(floating[0])}
              <button type="button" aria-label={t("Đóng thông báo", "Dismiss reminder")} onClick={() =>
                setPrefs(previous => ({ ...previous, dismissed: [...previous.dismissed, floating[0].id] }))}><X size={18} /></button>
            </article>
            {floating.length > 1 && <button type="button" onClick={() => setBellOpen(true)}>{t("Thông báo khác", "More notifications")} ({floating.length - 1})</button>}
          </aside>}
        </div>
      } />
        {bellOpen && <section ref={notificationList} className={styles.inbox} aria-label={t("Danh sách thông báo", "Notification list")}>
          <div className={styles.panelHeading}>
            <h2>{t("Thông báo", "Notifications")}</h2>
          </div>
          {!alerts.length && <p>{t("Chưa có thông báo.", "No notifications.")}</p>}
          {alerts.map(alert => <article key={alert.id} className={!prefs.read.includes(alert.id) ? styles.unread : undefined}>
            {renderAlert(alert)}
          </article>)}
        </section>}
      <div className={styles.body}>
        <aside className={`${styles.studentSidebar} ${sidebarStyles.sidebar} ${prefs.collapsed ? `${sidebarStyles.sidebarCollapsed} ${styles.studentSidebarCollapsed}` : ""}`}>
          <div className={`${sidebarStyles.sidebarHeaderToggle} ${styles.studentSidebarHeader}`}>
            {!prefs.collapsed && <span className={sidebarStyles.sidebarBrand}>ClassBridge</span>}
            <button type="button" className={sidebarStyles.sidebarCollapseToggle}
              aria-label={t("Đóng/mở menu", "Toggle sidebar")} aria-expanded={!prefs.collapsed}
              onClick={() => setPrefs(previous => ({ ...previous, collapsed: !previous.collapsed }))}>
              {prefs.collapsed ? <Menu size={20} /> : <ChevronLeft size={20} />}
            </button>
          </div>
          <nav className={sidebarStyles.navMenu} aria-label={t("Menu sinh viên", "Student navigation")}>{renderNav(true)}</nav>
          <div className={sidebarStyles.sidebarFooter}>{renderAccountActions(true)}</div>
        </aside>
        <main className={styles.main}>
          {showMyClasses && <div className={`${styles.intro} ${styles.classesIntro}`}>
            <div>
              <h1>{t("Lớp học của tôi", "My classes")}</h1>
              <p>{t("Ưu tiên lớp đang và sắp diễn ra. Bấm vào lớp để xem chi tiết trước khi vào phòng.", "Live and upcoming classes appear first. Open class details before entering a room.")}</p>
            </div>
            <div className={styles.joinAction}>{joinActions(language)}</div>
          </div>}
          {!showQAPage && !showMyClasses && !showSchedulePage && !showKeywords && !materialFilter && <div className={styles.intro}>
            <div>
              <h1>{t("Tham gia lớp học", "Join a class")}</h1>
              {!showMyClasses && !materialFilter && <p>{t("Theo dõi lớp học trực tiếp và tiến độ chuyên cần.", "Follow live classes and your attendance.")}</p>}
            </div>
            {!showMyClasses && !materialFilter && <div className={styles.joinAction}>{joinActions(language)}</div>}
          </div>}
          {(isHome || showResponses) && error && <p role="alert">{t("Không tải được dữ liệu mới.", "Could not refresh dashboard data.")}{" "}
            <button type="button" onClick={() => setRetry(retry + 1)}>{t("Thử lại", "Retry")}</button></p>}
          {(isHome || showResponses) && !data && !error && <p role="status">{t("Đang tải…", "Loading…")}</p>}
          {showQAPage || showMyClasses ? children(query, language, item => open(item, true)) : showSchedulePage ? (
            <SchedulePage onStudentDetails={item => open({
              id: item.id, kind: "CLASS", title: item.title, description: item.description,
              scheduleStatus: item.status, sessionStatus: item.sessionStatus, deliveryMode: item.deliveryMode,
              sessionId: item.sessionId, startTime: item.startsAt, endTime: item.endsAt,
              classId: item.classId, classCode: item.classCode, className: item.className,
              lecturerName: item.instructor, courseCode: null, roomName: item.roomName, location: item.location,
            }, true)} />
          ) : materialFilter ? (
            <StudentMaterials key={JSON.stringify(materialFilter)} language={language} filter={materialFilter} />
          ) : showKeywords ? (
            <StudentKeywords language={language} />
          ) : showResponses ? (
            <section aria-labelledby="student-responses-heading">
              <h1 id="student-responses-heading">{t("Phản hồi", "Responses")}</h1>
              {data && !data.responses.length && <p>{t("Chưa có phản hồi.", "No responses yet.")}</p>}
              {data?.responses.map(answer => (
                <article key={answer.id} id={responseAnchor(answer.id)} className={`${styles.panel} ${styles.responseDetail}`}>
                  <h2>{t("Phản hồi từ giảng viên", "Lecturer response")} · {answer.className}</h2>
                  <time dateTime={answer.time}>{date(answer.time)}</time>
                  <p>{language === "vi" ? answer.vi || answer.en : answer.en || answer.vi}</p>
                </article>
              ))}
            </section>
          ) : <>
            <div className={styles.stats}>
              <Link href={classes}><BookOpen /><strong>{t("Tổng số lớp", "Total classes")}</strong><b>{number(data?.attendance.length ?? 0)}</b></Link>
            </div>
            {joinNotice && <p role="status">{t("Đã tham gia lớp", "Joined class")} {joinNotice}</p>}
            <section className={styles.panel} aria-labelledby="today-heading">
              <div className={styles.panelHeading}>
                <h2 id="today-heading" className={styles.todayHeading}>{t("Lớp học hôm nay", "Today's classes")}</h2>
                <Link href={classes}>{t("Xem tất cả lớp", "View all classes")}</Link>
              </div>
              {data && visibleLessons.length === 0 ? <p>{todayLessons.length
                ? t("Không có lớp phù hợp.", "No matching classes.")
                : t("Hôm nay không có lịch học.", "No classes scheduled today.")}</p> : (
                <table className={styles.table}>
                  <thead><tr><th>{t("Lớp học", "Class")}</th><th>{t("Mã lớp", "Join code")}</th>
                    <th>{t("Trạng thái / Chi tiết", "Status / Details")}</th><th>{t("Thao tác", "Actions")}</th></tr></thead>
                  <tbody>{visibleLessons.map((item, index) => {
                    const state = status(item, now);
                    return <tr key={item.id} className={state === "soon" ? styles.soon : undefined}
                      onClick={() => open(item)}>
                      <td><strong>{index + 1}. {item.className}</strong><span>{item.courseCode ?? "—"} · {item.lecturerName}</span>
                        <span>{date(item.startTime)} – {time(item.endTime)}</span></td>
                      <td><span className={styles.mobileLabel}>{t("Mã lớp", "Join code")}</span><code>{item.classCode}</code></td>
                      <td><span className={styles.mobileLabel}>{t("Trạng thái", "Status")}</span><strong className={styles.badge} data-state={state}>{labels[state]}</strong>
                        {state === "soon" && <span>{countdown(item)}</span>}</td>
                      <td><div className={styles.rowActions}>
                        <button type="button" onClick={event => { event.stopPropagation(); open(item); }}>
                          <Eye size={16} />{t("Chi tiết", "Details")}</button>
                        {canEnter(item) && <Link href={"/room?session=" + encodeURIComponent(item.sessionId!)} onClick={event => event.stopPropagation()}>
                          {t("Vào phòng học", "Enter room")}
                        </Link>}
                      </div></td>
                    </tr>;
                  })}</tbody>
                </table>
              )}
            </section>
            {data && data.responses.length > 0 && (
              <section className={styles.panel} aria-labelledby="response-preview-heading">
                <h2 id="response-preview-heading">{t("Phản hồi", "Responses")}</h2>
                {data.responses.map(answer => (
                  <Link key={answer.id} className={styles.responseCard}
                    href={home + "/chat?" + new URLSearchParams({ classId: answer.classId, tab: "answered" })}>
                    <strong>{t("Phản hồi từ giảng viên", "Lecturer response")} · {answer.className}</strong>
                    <time dateTime={answer.time}>{date(answer.time)}</time>
                    <span className={styles.responsePreview}>{responsePreview(language === "vi" ? answer.vi || answer.en : answer.en || answer.vi)}</span>
                    <span className={styles.responseView}>{t("Xem phản hồi", "View response")}</span>
                  </Link>
                ))}
              </section>
            )}
          </>}
        </main>
      </div>
      <nav className={styles.bottom} aria-label={t("Điều hướng di động", "Mobile navigation")}
        onKeyDown={event => {
          if (event.key === "Escape" && moreOpen) {
            setMoreOpen(false);
            document.getElementById("student-mobile-more-toggle")?.focus();
          }
        }}>
        {renderNav(false).slice(0, 4)}
        <button id="student-mobile-more-toggle" type="button" aria-label={t("Thêm điều hướng", "More navigation")} aria-expanded={moreOpen}
          aria-controls="student-mobile-more" onClick={() => setMoreOpen(open => !open)}>
          <MoreHorizontal size={20} /><span>{t("Thêm", "More")}</span>
        </button>
        {moreOpen && <div id="student-mobile-more" className={styles.more}
          onClick={() => setMoreOpen(false)}>
          {renderNav(false).slice(4)}{renderAccountActions(false)}
        </div>}
      </nav>
            <dialog ref={sectionDialog} className={styles.dialog} aria-labelledby="student-section-heading">
        <div className={styles.panelHeading}>
          <h2 id="student-section-heading">{sections.settings}</h2>
          <button type="button" aria-label={t("Đóng", "Close")} onClick={() => sectionDialog.current?.close()}><X size={20} /></button>
        </div>
        <button type="button" onClick={changeLanguage}>{t("Ngôn ngữ: Tiếng Việt", "Language: English")}</button>
      </dialog>
      <dialog ref={dialog} className={`${styles.dialog} ${styles.classDetail}`} aria-labelledby="class-detail-heading"
        onClose={() => setSelected(null)}>
        {selected && <>
          <div className={styles.detailHeading}>
            <span className={styles.detailIcon}><BookOpen size={22} aria-hidden="true" /></span>
            <div>
              <h2 id="class-detail-heading">{selected.title}</h2>
              {selected.className !== selected.title && <p>{selected.className}</p>}
              <strong className={styles.badge} data-state={status(selected, now)}>{labels[status(selected, now)]}</strong>
            </div>
            <button type="button" aria-label={t("Đóng chi tiết", "Close details")} onClick={() => dialog.current?.close()}><X size={20} /></button>
          </div>
          <section className={styles.detailSection}>
            <h3>{t("Thông tin lớp và môn học", "Class and course information")}</h3>
            <dl className={styles.detailGrid}>
              <div><dt>{t("Mã lớp", "Join code")}</dt><dd><code>{selected.classCode}</code></dd></div>
              <div><dt>{t("Giảng viên", "Lecturer")}</dt><dd>{selected.lecturerName}</dd></div>
              <div><dt>{t("Môn học", "Course")}</dt><dd>{[selected.courseName, selected.courseCode].filter(Boolean).join(" · ") || "—"}</dd></div>
              {selected.department && <div><dt>{t("Khoa / Bộ môn", "Department")}</dt><dd>{selected.department}</dd></div>}
              {selected.semester && <div><dt>{t("Học kỳ", "Semester")}</dt><dd>{selected.semester}</dd></div>}
              {selected.academicYear && <div><dt>{t("Năm học", "Academic year")}</dt><dd>{selected.academicYear}</dd></div>}
            </dl>
            {selected.kind === "CLASS" && <div className={styles.detailDescription}>
              <h4>{t("Mô tả lớp", "Class description")}</h4>
              <p>{selected.classDescription?.trim() || t("Chưa có mô tả lớp.", "No class description.")}</p>
            </div>}
          </section>
          <section className={styles.detailSection}>
            <h3>{t("Lịch buổi học", "Session schedule")}</h3>
            <dl className={styles.detailGrid}>
              <div><dt>{t("Bắt đầu theo lịch", "Scheduled start")}</dt><dd>{date(selected.startTime)}</dd></div>
              <div><dt>{t("Kết thúc theo lịch", "Scheduled end")}</dt><dd>{date(selected.endTime)}</dd></div>
              {selected.roomName && <div><dt>{t("Phòng học", "Room")}</dt><dd>{selected.roomName}</dd></div>}
              {selected.location && <div><dt>{t("Địa điểm", "Location")}</dt><dd>{selected.location}</dd></div>}
              {selected.deliveryMode && <div><dt>{t("Hình thức", "Mode")}</dt><dd>{selected.deliveryMode === "ONLINE" ? "Online" : "Offline"}</dd></div>}
              {selected.actualStart && <div><dt>{t("Bắt đầu thực tế", "Actual start")}</dt><dd>{date(selected.actualStart)}</dd></div>}
              {selected.actualEnd && <div><dt>{t("Kết thúc thực tế", "Actual end")}</dt><dd>{date(selected.actualEnd)}</dd></div>}
            </dl>
            <div className={styles.detailDescription}>
              <h4>{t("Mô tả buổi học", "Session description")}</h4>
              <p>{selected.description?.trim() || t("Chưa có mô tả.", "No description.")}</p>
            </div>
          </section>
          {selected.kind === "CLASS" && <div className={styles.detailActions}>
            <Link href={materialHref(selected)} onClick={() => dialog.current?.close()}>{sections.materials}</Link>
            {(selected.entrySessionId || canEnter(selected)) ? <Link href={"/room?session=" + encodeURIComponent(canEnter(selected) ? selected.sessionId! : selected.entrySessionId!)} onClick={() => dialog.current?.close()}>
              {t("Vào phòng học", "Enter room")}
            </Link> : <button type="button" disabled title={t("Buổi học đã đóng hoặc chưa có phòng học.", "This session is closed or has no room.")}>
              {t("Vào phòng học", "Enter room")}
            </button>}
          </div>}
        </>}
      </dialog>
      <ChatbotWidget raised />
    </div>
  );
}
