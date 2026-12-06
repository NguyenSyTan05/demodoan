"use client";

import { useEffect, useState } from "react";
import { BarChart3, Users } from "lucide-react";
import Link from "next/link";
import { useAppLanguage } from "@/lib/language";
import api from "../../services/api";
import styles from "./lecturer-summary.module.css";

type SummaryData = {
  overview: {
    totalClasses: number;
    totalStudents: number;
    totalQuestions: number;
    beforeGrouping: number;
    afterGrouping: number;
    reductionRate: number;
  };
  questionGroups: {
    id: string;
    title: string;
    students: number;
    questionCount: number;
    status: "answered" | "pending";
  }[];
};

const EMPTY: SummaryData = {
  overview: {
    totalClasses: 0,
    totalStudents: 0,
    totalQuestions: 0,
    beforeGrouping: 0,
    afterGrouping: 0,
    reductionRate: 0,
  },
  questionGroups: [],
};

const COPY = {
  vi: {
    title: "Tổng kết phiên học & Bản đồ nhiệt",
    description: "Tổng hợp mức độ quan tâm của sinh viên theo các nhóm câu hỏi.",
    classes: "Lớp học",
    students: "Sinh viên tham gia",
    questions: "Câu hỏi",
    groups: "Nhóm câu hỏi",
    heatmap: "Bản đồ nhiệt câu hỏi",
    group: "Nhóm",
    studentsInGroup: "Sinh viên quan tâm",
    count: "Câu hỏi",
    answered: "Đã trả lời",
    pending: "Chờ trả lời",
    empty: "Chưa có dữ liệu câu hỏi để tổng kết.",
    error: "Không thể tải dữ liệu tổng kết. Vui lòng thử lại sau.",
    loading: "Đang tải dữ liệu tổng kết...",
    confusionLink: "Xem điểm khó hiểu của buổi học →",
  },
  en: {
    title: "Session Summary & Heatmap",
    description: "Summarize student interest across question groups.",
    classes: "Classes",
    students: "Participating students",
    questions: "Questions",
    groups: "Question groups",
    heatmap: "Question heatmap",
    group: "Group",
    studentsInGroup: "Interested students",
    count: "Questions",
    answered: "Answered",
    pending: "Pending",
    empty: "There is no question data to summarize yet.",
    error: "Could not load summary data. Please try again later.",
    loading: "Loading summary...",
    confusionLink: "View lesson confusion points →",
  },
} as const;

export default function SessionSummaryPage() {
  const language = useAppLanguage();
  const t = COPY[language];
  const [data, setData] = useState<SummaryData>(EMPTY);
  const [loading, setLoading] = useState(true);
  const [hasError, setHasError] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .get<{ data: SummaryData }>("/giang-vien/dashboard")
      .then((response) => {
        if (active) setData(response.data.data);
      })
      .catch(() => {
        if (active) setHasError(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const metrics = [
    { label: t.classes, value: data.overview.totalClasses },
    { label: t.students, value: data.overview.totalStudents },
    { label: t.questions, value: data.overview.totalQuestions },
    { label: t.groups, value: data.overview.afterGrouping },
  ];
  const maxStudents = Math.max(1, ...data.questionGroups.map((item) => item.students));

  return (
    <section className={styles.page}>
      <header className={styles.header}>
        <BarChart3 size={24} aria-hidden="true" />
        <div>
          <h1>{t.title}</h1>
          <p>{t.description}</p>
          <p><Link href="/giangvien/summary/confusion">{t.confusionLink}</Link></p>
        </div>
      </header>

      {loading ? (
        <p className={styles.state} role="status">{t.loading}</p>
      ) : hasError ? (
        <p className={styles.error} role="alert">{t.error}</p>
      ) : (
        <>
          <div className={styles.metrics}>
            {metrics.map((metric, index) => (
              <article className={styles.metric} key={metric.label}>
                {index === 1 ? <Users size={18} aria-hidden="true" /> : <BarChart3 size={18} aria-hidden="true" />}
                <span>{metric.label}</span>
                <strong>{metric.value.toLocaleString(language === "vi" ? "vi-VN" : "en-US")}</strong>
              </article>
            ))}
          </div>
          <section className={styles.heatmap} aria-labelledby="lecturer-heatmap-title">
            <h2 id="lecturer-heatmap-title">{t.heatmap}</h2>
            {data.questionGroups.length === 0 ? (
              <p className={styles.state}>{t.empty}</p>
            ) : (
              <div className={styles.groupList}>
                {data.questionGroups.map((group) => {
                  const heat = Math.max(0.1, group.students / maxStudents);
                  return (
                    <article className={styles.groupRow} key={group.id}>
                      <div className={styles.groupTitle}>
                        <strong>{group.title}</strong>
                        <span>{group.status === "answered" ? t.answered : t.pending}</span>
                      </div>
                      <div
                        className={styles.heatCell}
                        style={{ backgroundColor: `rgba(49, 91, 232, ${0.12 + heat * 0.72})` }}
                        title={`${t.studentsInGroup}: ${group.students}`}
                      >
                        <Users size={15} aria-hidden="true" />
                        {group.students}
                      </div>
                      <span className={styles.questionCount}>
                        {group.questionCount} {t.count}
                      </span>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        </>
      )}
    </section>
  );
}
