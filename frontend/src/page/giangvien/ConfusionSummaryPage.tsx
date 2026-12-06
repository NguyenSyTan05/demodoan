"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { BarChart3, CalendarDays, CheckCircle2, Clock3, Eye, MessagesSquare, RefreshCw, X } from "lucide-react";
import Link from "next/link";
import { useAppLanguage } from "@/lib/language";
import api from "@/services/api";
import styles from "./confusion-summary.module.css";
import qaStyles from "./lecturer-question-workspace.module.css";
import metricStyles from "./mobile-metrics.module.css";

const endpoint = "/giang-vien/dashboard/confusion";

type ClassInfo = { id: string; name: string; code: string; courseId: string | null; courseName: string | null; courseCode: string | null };
type Lesson = { id: string; title: string; classId: string; classCode: string; number: number };
type Count = { total: number; answered: number };
type Topic = Count & { id: string; title: string | null; cells: Record<string, Count> };
type HeatmapCell = { topic: string; session: string; side: "left" | "right"; pinned: boolean };
type Report = {
  classes: ClassInfo[]; selectedClassId: string | null; sessions: Lesson[]; visibleSessionIds: string[];
  topics: Topic[]; totals: Count & { unanswered: number; rate: number };
};
type Advice = {
  status: "ready" | "empty" | "unavailable" | "quota" | "processing" | "error" | "timeout";
  items: { topic: string; text: string }[]; retryAt?: string;
};
const zero = { total: 0, answered: 0 };

function heat(value: number) {
  return value === 0 ? 0 : value <= 3 ? 1 : value <= 6 ? 2 : value <= 10 ? 3 : 4;
}

function oppositePanelSide(button: HTMLButtonElement) {
  const viewport = button.closest("table")?.parentElement?.getBoundingClientRect();
  const cell = button.getBoundingClientRect();
  return viewport && cell.left + cell.width / 2 > viewport.left + viewport.width / 2 ? "left" : "right";
}

export default function ConfusionSummaryPage() {
  const language = useAppLanguage();
  const t = (vi: string, en: string) => language === "vi" ? vi : en;
  const number = (value: number) => value.toLocaleString(language === "vi" ? "vi-VN" : "en-US");
  const [classId, setClassId] = useState("");
  const [courseId, setCourseId] = useState("");
  const [period, setPeriod] = useState("all");
  const [refresh, setRefresh] = useState(0);
  const [report, setReport] = useState<Report>();
  const [pending, setPending] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [activeCell, setActiveCell] = useState<HeatmapCell>();
  const [advice, setAdvice] = useState<Advice & { language: string }>();
  const [adviceRetry, setAdviceRetry] = useState(0);
  const heatmap = useRef<HTMLDivElement>(null);
  const cellPanel = useRef<HTMLElement>(null);
  const previewTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const sessions = report?.sessions ?? [];
  const selectedClass = classId;
  const selectedSession = period !== "all" && period !== "last5" ? period : undefined;
  const window = period === "last5" ? "last5" : "all";
  const activeReport = pending ? undefined : report;
  const loading = pending;

  const cancelPreview = useCallback(() => {
    clearTimeout(previewTimer.current);
    previewTimer.current = undefined;
  }, []);

  const closeCell = useCallback(() => {
    cancelPreview();
    setActiveCell(undefined);
  }, [cancelPreview]);

  useEffect(() => {
    function dismissOnOutsidePress(event: PointerEvent) {
      if (!(event.target instanceof Element) || cellPanel.current?.contains(event.target)) return;
      const cell = event.target.closest("button[data-heat]");
      if (cell && heatmap.current?.contains(cell)) return;
      closeCell();
    }
    document.addEventListener("pointerdown", dismissOnOutsidePress, true);
    return () => {
      document.removeEventListener("pointerdown", dismissOnOutsidePress, true);
      cancelPreview();
    };
  }, [cancelPreview, closeCell]);

  useEffect(() => {
    const controller = new AbortController();
    api.get<Report>(endpoint, {
      params: { classId: classId || undefined, courseId: courseId || undefined, session: selectedSession, window }, signal: controller.signal,
    }).then(({ data }) => {
      if (!controller.signal.aborted) setReport(data);
    }).catch(() => {
      if (!controller.signal.aborted) setLoadError(true);
    }).finally(() => {
      if (!controller.signal.aborted) setPending(false);
    });
    return () => controller.abort();
  }, [classId, courseId, selectedSession, window, refresh]);

  useEffect(() => {
    if (!activeReport?.totals.total) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const load = () => {
      void api.post<Advice>(endpoint + "/recommendations", undefined, {
        params: { classId: activeReport.selectedClassId || undefined, courseId: courseId || undefined,
          session: selectedSession, window, lang: language },
        signal: controller.signal, timeout: 95_000,
      }).then(({ data }) => {
        if (controller.signal.aborted) return;
        setAdvice({ ...data, language });
        if (data.retryAt) {
          const delay = Date.parse(data.retryAt) - Date.now();
          if (delay <= 120_000) timer = setTimeout(load, Math.max(5_000, delay));
        }
      }).catch(() => {
        if (!controller.signal.aborted) setAdvice({ status: "error", items: [], language });
      });
    };
    load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [activeReport, courseId, selectedSession, window, language, adviceRetry]);

  function resetFilters() {
    setLoadError(false);
    setPending(true);
    closeCell();
    setAdvice(undefined);
  }

  function selectClass(id: string) {
    if (id === selectedClass) return;
    resetFilters();
    setClassId(id);
    setPeriod("all");
  }

  function reload() {
    resetFilters();
    setRefresh(value => value + 1);
  }

  function previewCell(topic: string, session: string, button: HTMLButtonElement) {
    cancelPreview();
    if (activeCell?.topic === topic && activeCell.session === session) return;
    const next = { topic, session, side: activeCell?.side ?? oppositePanelSide(button), pinned: false };
    if (!activeCell) {
      setActiveCell(next);
      return;
    }
    // Ignore cells briefly crossed on the way from the selected cell to its detail link.
    previewTimer.current = setTimeout(() => setActiveCell(next), 180);
  }

  const classes = report?.classes ?? [];
  const courses = new Map(classes.flatMap(item => item.courseId && item.courseName
    ? [[item.courseId, item.courseCode ? `${item.courseName} (${item.courseCode})` : item.courseName] as const] : []));
  const shownClasses = classes.filter(item => !courseId || item.courseId === courseId);
  const columns = sessions.filter(lesson => activeReport?.visibleSessionIds.includes(lesson.id));
  const topics = activeReport?.topics ?? [];
  const topicTitle = (topic: Topic) => topic.title || (topic.id === "ungrouped"
    ? t("Chưa phân nhóm", "Ungrouped") : t("Nhóm chưa có tên", "Untitled group"));
  const lessonTitle = (lesson: Lesson) => t(`Buổi ${lesson.number}`, `Session ${lesson.number}`);
  const lessonLabel = (lesson: Lesson) => selectedClass ? lessonTitle(lesson) : `${lesson.classCode} · ${lessonTitle(lesson)}`;
  const chosenTopic = topics.find(topic => topic.id === activeCell?.topic);
  const chosenLesson = columns.find(lesson => lesson.id === activeCell?.session);
  const cell = chosenTopic && chosenLesson ? chosenTopic.cells[chosenLesson.id] || zero : null;
  const totals = activeReport?.totals;
  const effectiveAdvice: Advice = !totals?.total ? { status: "empty", items: [] }
    : advice?.language === language ? advice : { status: "processing", items: [] };
  const metrics = [
    { label: t("Tổng câu hỏi", "Total questions"), value: totals?.total, icon: MessagesSquare, status: "all" },
    { label: t("Đã trả lời", "Answered"), value: totals?.answered, icon: CheckCircle2, status: "answered" },
    { label: t("Chưa trả lời", "Unanswered"), value: totals?.unanswered, icon: Clock3, status: "pending" },
    { label: t("Tỷ lệ trả lời", "Answer rate"), value: totals?.rate, icon: BarChart3, status: "all", rate: true },
  ] as const;
  const questionFilters = {
    ...(selectedClass ? { classId: selectedClass } : {}),
    ...(courseId ? { courseId } : {}),
    ...(selectedSession ? { session: selectedSession } : {}),
    ...(window === "last5" ? { sessions: activeReport?.visibleSessionIds.join(",") ?? "" } : {}),
  };
  const levels = [
    ["0", t("Không có", "None")], ["1 – 3", t("Ít", "Few")], ["4 – 6", t("Trung bình", "Moderate")],
    ["7 – 10", t("Nhiều", "Many")], ["> 10", t("Rất nhiều", "Very many")],
  ];

  return <section className={styles.page}>
    <header className={`${styles.heading} ${qaStyles.intro}`}>
      <div><h1>{t("Tổng kết & Bản đồ nhiệt", "Session Summary & Heatmap")}</h1>
        <p>{t("Thống kê câu hỏi và xác định chủ đề sinh viên còn nhiều thắc mắc theo từng buổi học.",
          "Review student questions and identify which topics were asked about most in each session.")}</p></div>
    </header>

    <div className={styles.filters}>
      <label>{t("Môn học", "Course")}<select value={courseId} disabled={!classes.length} onChange={event => {
        resetFilters();
        setCourseId(event.target.value);
        setClassId("");
        setPeriod("all");
      }}><option value="">{t("Tất cả môn học", "All courses")}</option>
        {[...courses].map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>
      <label>{t("Lớp học", "Class")}<select value={selectedClass} disabled={!shownClasses.length}
        onChange={event => selectClass(event.target.value)}>
        <option value="">{t("Tất cả lớp học", "All classes")}</option>
        {shownClasses.map(item => <option key={item.id} value={item.id}>{item.code} · {item.name}</option>)}</select></label>
      <label>{t("Khoảng thời gian", "Time range")}<span className={styles.period}>
        <CalendarDays size={18} aria-hidden="true" /><select value={period} disabled={!sessions.length || loading}
          onChange={event => {
            resetFilters();
            setPeriod(event.target.value);
          }}>
          <option value="all">{t("Tất cả buổi học", "All sessions")}</option>
          <option value="last5">{t("5 buổi gần nhất", "Last 5 sessions")}</option>
          {sessions.map(lesson => <option key={lesson.id} value={lesson.id}>{lessonLabel(lesson)} · {lesson.title}</option>)}
        </select></span></label>
      <button type="button" onClick={reload} className={styles.primary} disabled={loading}>
        <RefreshCw size={18} aria-hidden="true" />{t("Cập nhật", "Refresh")}
      </button>
    </div>

    {loading && <p className={styles.state} role="status">{t("Đang tải dữ liệu tổng kết…", "Loading summary…")}</p>}
    {loadError && <p className={styles.state} role="alert">{t("Không thể tải dữ liệu. Hãy thử cập nhật lại.", "Could not load the report. Try refreshing.")}</p>}
    {activeReport && !loadError && <>
      <div className={`${styles.metrics} ${qaStyles.metrics} ${metricStyles.grid}`}>
        {metrics.map(({ label, value, icon: Icon, status, ...metric }, index) => {
          const cardClass = `${styles.metric} ${qaStyles.metricCard} ${metricStyles.card}`;
          const content = <>
            <Icon size={19} className={metricStyles.icon} aria-hidden="true" />
            <span className={metricStyles.label}>{label}</span>
            <strong className={metricStyles.value}>{number(value ?? 0)}{"rate" in metric && "%"}</strong>
          </>;
          return shownClasses.length ? <Link key={label}
            href={{ pathname: "/giangvien/qna", query: { ...questionFilters, ...(status === "all" ? {} : { status }) } }}
            data-tone={index} className={cardClass}>{content}</Link>
            : <div key={label} data-tone={index} className={cardClass}>{content}</div>;
        })}
      </div>
      <div className={styles.content}>
        <section className={styles.panel} aria-labelledby="heatmap-title">
          <header className={styles.panelHeading}>
            <h2 id="heatmap-title">{t("Bản đồ nhiệt câu hỏi theo chủ đề và buổi học", "Question heatmap by topic and session")}</h2>
            <p>{t("Xem chủ đề nào được hỏi nhiều và vào buổi học nào.", "See which topics attracted the most questions and in which sessions.")}</p>
          </header>
          {topics.length && columns.length ? <div className={styles.matrixLayout} ref={heatmap}
            onKeyDown={event => {
              if (event.key === "Escape") closeCell();
            }}>
            <div className={styles.scrollTable} tabIndex={0} role="region" aria-label={t("Bảng câu hỏi theo buổi học", "Questions by session table")}>
              <table className={styles.matrix}>
                <thead><tr><th scope="col">{t("Chủ đề", "Topic")}</th>
                  {columns.map(lesson => <th key={lesson.id} scope="col" title={lesson.title}>
                    {!selectedClass && <small className={styles.classCode}>{lesson.classCode}</small>}
                    {lessonTitle(lesson)}
                  </th>)}</tr></thead>
                <tbody>{topics.map(topic => <tr key={topic.id}><th scope="row" title={topicTitle(topic)}>{topicTitle(topic)}</th>
                  {columns.map(lesson => {
                    const count = topic.cells[lesson.id]?.total ?? 0;
                    const highlighted = activeCell?.topic === topic.id && activeCell.session === lesson.id;
                    const label = `${topicTitle(topic)} · ${lessonLabel(lesson)} · ${lesson.title} · ${number(count)} ${t("câu hỏi", "questions")}`;
                    return <td key={lesson.id}><button className={styles.cell} data-heat={heat(count)}
                      type="button" data-active={highlighted} aria-label={label}
                      aria-pressed={highlighted && activeCell?.pinned}
                      aria-controls={highlighted ? "heatmap-cell-details" : undefined}
                      onPointerEnter={event => {
                        if (event.pointerType === "mouse") previewCell(topic.id, lesson.id, event.currentTarget);
                      }}
                      onPointerLeave={cancelPreview}
                      onClick={event => {
                        cancelPreview();
                        setActiveCell({ topic: topic.id, session: lesson.id,
                          side: activeCell?.side ?? oppositePanelSide(event.currentTarget), pinned: true });
                      }}>{number(count)}</button></td>;
                  })}
                </tr>)}</tbody>
              </table>
            </div>
            {cell && chosenTopic && chosenLesson && <aside ref={cellPanel} id="heatmap-cell-details" className={styles.selection}
              data-side={activeCell?.side} aria-live="polite" onPointerEnter={cancelPreview}>
              <button type="button" className={styles.closeSelection} onClick={closeCell}
                aria-label={t("Đóng chi tiết ô", "Close cell details")}><X size={16} /></button>
              <span>{t("Đang chọn", "Selected")}</span>
              <h3>{topicTitle(chosenTopic)} · {lessonLabel(chosenLesson)}</h3>
              <p>{chosenLesson.title}</p>
              <strong><MessagesSquare size={17} />{number(cell.total)} {t("câu hỏi", "questions")}</strong>
              <span><CheckCircle2 size={15} className={styles.green} />{t("Đã trả lời", "Answered")} · {number(cell.answered)}</span>
              <span><Clock3 size={15} className={styles.amber} />{t("Chưa trả lời", "Unanswered")} · {number(cell.total - cell.answered)}</span>
              <Link className={styles.outline} href={{ pathname: "/giangvien/qna", query: {
                classId: chosenLesson.classId, session: chosenLesson.id, topic: chosenTopic.id,
              } }}><Eye size={16} />{t("Xem câu hỏi chi tiết", "View question details")}</Link>
            </aside>}
          </div> : <p className={styles.state}>{t("Chưa có câu hỏi trong phạm vi đã chọn.", "There are no questions for the selected filters.")}</p>}
          <div className={styles.legend}><div><strong>{t("Số câu hỏi", "Question count")}</strong></div>
            {levels.map(([range, label], index) => <div key={range}><i data-heat={index} aria-hidden="true" />
              <span><strong>{range}</strong><small>{label}</small></span></div>)}
          </div>
        </section>
        <aside className={styles.side}>
          <section className={styles.panel}>
            <header className={styles.panelHeading}>
              <h2>{t("Top chủ đề nhiều thắc mắc", "Most asked-about topics")}</h2></header>
            <ol className={styles.ranking}>
              {topics.filter(topic => !!topic.title).slice(0, 3).map((topic, index) =>
                <li key={topic.id}><Link href={{ pathname: "/giangvien/qna", query: { ...questionFilters, topic: topic.id } }}>
                  <span>{index + 1}</span><strong>{topicTitle(topic)}</strong>
                  <b>{number(topic.total)} {t("câu", "questions")}</b></Link></li>)}
            </ol>
            {!topics.some(topic => topic.title) && <p className={styles.state}>{t("Chưa có câu hỏi về nội dung bài học.", "No questions about lesson content yet.")}</p>}
          </section>
          <section className={styles.panel}>
            <header className={styles.panelHeading}>
              <h2>{t("Đề xuất của AI", "AI recommendations")}</h2></header>
            <div className={styles.advice} aria-live="polite">
              {effectiveAdvice.status === "ready" ? <ul>{effectiveAdvice.items.map(item =>
                <li key={`${item.topic}:${item.text}`}><strong>{item.topic}</strong><p>{item.text}</p></li>)}</ul> :
                <p>{effectiveAdvice.status === "empty" ? t("Chưa đủ dữ liệu chủ đề để đưa ra đề xuất.", "There is not enough topic data for recommendations.") :
                  effectiveAdvice.status === "unavailable" ? t("Dịch vụ đề xuất AI chưa sẵn sàng.", "The AI recommendation service is unavailable.") :
                  effectiveAdvice.status === "quota" ? t("Đang chờ hạn mức Gemini.", "Waiting for Gemini quota.") :
                  effectiveAdvice.status === "timeout" ? t("Gemini phản hồi quá lâu.", "Gemini took too long to respond.") :
                  effectiveAdvice.status === "error" ? t("Không thể tạo đề xuất lúc này.", "Could not generate recommendations.") :
                  t("Đang phân tích dữ liệu câu hỏi…", "Analyzing questions…")}</p>}
              {["error","timeout"].includes(effectiveAdvice.status) && <button className={styles.outline} type="button" onClick={() => {
                setAdvice(undefined);
                setAdviceRetry(value => value + 1);
              }}>{t("Thử lại", "Retry")}</button>}
            </div>
          </section>
        </aside>
      </div>
    </>}
  </section>;
}
