"use client";

import React, { useEffect, useState } from "react";
import axios from "axios";
import {
  Users,
  BookOpen,
  MessageSquare,
  Layers,
  Clock,
  ThumbsUp,
  Activity,
  BarChart2,
  TrendingUp,
  CheckCircle2,
} from "lucide-react";

import { useAppLanguage } from "@/lib/language";
import { Link } from "@/lib/router-compat";
import api from "../../../services/api";
import styles from "./dashboard.module.css";

const COPY = {
  vi: {
    title: "Dashboard",
    subtitle: "Tổng quan hoạt động lớp học & Phân tích hiệu năng hệ thống ClassBridge",
    loadError: "Không thể tải dữ liệu dashboard. Hệ thống sẽ tự thử lại sau 1 phút.",
    totalStudents: "Số sinh viên",
    participating: "Sinh viên trong các lớp",
    totalQuestions: "Số câu hỏi",
    submissions: "Tổng lượt gửi",
    afterGrouping: "Sau khi gom nhóm",
    aiGroups: "Nhóm câu hỏi AI tổng hợp",
    groupStudents: "Số lượng sinh viên có câu hỏi trong mỗi nhóm",
    groupStudentsDescription: "Thống kê số sinh viên quan tâm theo từng nhóm câu hỏi đồng dạng",
    noGroups: "Chưa có nhóm câu hỏi trong các lớp.",
    answered: "Đã trả lời",
    pending: "Chờ phản hồi",
    students: "sinh viên",
    translationTime: "Thời gian xử lý dịch phụ đề",
    translationDescription: "Thời gian xử lý dịch được lưu trong cơ sở dữ liệu (mục tiêu: 1-3 giây)",
    average: "Trung bình",
    noData: "Chưa có dữ liệu",
    noTranslationData: "Chưa có dữ liệu xử lý dịch phụ đề.",
    target: "Ngưỡng tối ưu (3.0s)",
    engagement: "Sơ đồ mức độ tương tác",
    engagementDescription: "Tỷ lệ tham gia của sinh viên trong buổi học",
    high: "Tương tác cao",
    medium: "Tương tác trung bình",
    low: "Tương tác thấp",
    noEngagement: "Chưa có lượt tham gia để tính mức độ tương tác.",
    feedback: "Phản hồi bài giảng & hệ thống",
    feedbackDescription: "Đánh giá thực tế từ người dùng trực tiếp",
    noFeedback: "Chưa có phản hồi từ các buổi học.",
    lecturer: "Giảng viên",
    student: "Sinh viên",
  },
  en: {
    title: "Dashboard",
    subtitle: "Class activity overview and ClassBridge system performance",
    loadError: "Could not load dashboard data. It will retry automatically in a minute.",
    totalStudents: "Students",
    participating: "Students across your classes",
    totalQuestions: "Questions",
    submissions: "Total submissions",
    afterGrouping: "After grouping",
    aiGroups: "AI question groups",
    groupStudents: "Students with questions in each group",
    groupStudentsDescription: "Students interested in each related question group",
    noGroups: "There are no question groups in your classes yet.",
    answered: "Answered",
    pending: "Pending",
    students: "students",
    translationTime: "Caption translation processing time",
    translationDescription: "Translation processing time recorded in the database (target: 1-3 seconds)",
    average: "Average",
    noData: "No data yet",
    noTranslationData: "There is no caption translation data yet.",
    target: "Target threshold (3.0s)",
    engagement: "Student engagement",
    engagementDescription: "Student participation rate during class",
    high: "High engagement",
    medium: "Medium engagement",
    low: "Low engagement",
    noEngagement: "There is not enough participation data to calculate engagement.",
    feedback: "Lecture & system feedback",
    feedbackDescription: "Ratings submitted by users",
    noFeedback: "There is no feedback from class sessions yet.",
    lecturer: "Lecturer",
    student: "Student",
  },
} as const;

type DashboardData = {
  overview: {
    totalClasses: number;
    totalStudents: number;
    totalQuestions: number;
    afterGrouping: number;
    reductionRate: number;
  };
  questionGroups: {
    id: string;
    title: string;
    students: number;
    questionCount: number;
    lang: string;
    status: "answered" | "pending";
  }[];
  translationLatencyLogs: { time: string; latencyMs: number }[];
  averageLatencyMs: number | null;
  engagement: {
    score: number | null;
    breakdown: { category: string; percentage: number; color: string }[];
  };
  feedbackList: {
    id: string;
    role: string;
    author: string;
    comment: string;
    rating: number;
    time: string;
  }[];
};

const EMPTY_DASHBOARD: DashboardData = {
  overview: {
    totalClasses: 0,
    totalStudents: 0,
    totalQuestions: 0,
    afterGrouping: 0,
    reductionRate: 0,
  },
  questionGroups: [],
  translationLatencyLogs: [],
  averageLatencyMs: null,
  engagement: { score: null, breakdown: [] },
  feedbackList: [],
};

async function fetchDashboardData() {
  const response = await api.get<{ success: boolean; data: DashboardData }>(
    "/giang-vien/dashboard",
  );
  return response.data.data;
}

function getDashboardErrorStatus(error: unknown) {
  return axios.isAxiosError(error) ? error.response?.status ?? null : null;
}

const REFRESH_INTERVAL_MS = 60_000;

export default function DashboardPage() {
  const language = useAppLanguage();
  const t = COPY[language];
  const [dashboard, setDashboard] = useState(EMPTY_DASHBOARD);
  const [loadErrorStatus, setLoadErrorStatus] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    const load = () =>
      fetchDashboardData()
        .then((data) => {
          if (!active) return;
          setDashboard(data);
          setLoadErrorStatus(null);
        })
        .catch((error: unknown) => {
          if (active) setLoadErrorStatus(getDashboardErrorStatus(error));
        });

    void load();
    // Tự cập nhật mỗi phút (bỏ qua khi tab đang ẩn) thay cho nút "Làm mới dữ liệu".
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, REFRESH_INTERVAL_MS);
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      active = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, []);

  return (
    <div className={styles.dashboardContainer}>
      {/* HEADER PAGE */}
      <div className={styles.header}>
        <div>
          <h1 className={styles.title}>{t.title}</h1>
          <p className={styles.subtitle}>{t.subtitle}</p>
        </div>
      </div>
      {loadErrorStatus !== null && (
        <p className={styles.cardSub} role="alert">
          {t.loadError}
          {loadErrorStatus ? ` (HTTP ${loadErrorStatus})` : ""}
        </p>
      )}

      {/* 1. CÁC CHỈ SỐ TỔNG QUAN (STAT CARDS) */}
      <div className={styles.statsGrid}>
        <Link to="/giangvien/classes" className={styles.statCard}>
          <div className={styles.statHeader}>
            <span className={styles.statLabel}>{language === "vi" ? "Tổng số lớp" : "Total classes"}</span>
            <span className={styles.statIcon} style={{background:"#eff6ff",color:"#2563eb"}}><BookOpen size={20} aria-hidden="true" /></span>
          </div>
          <div className={styles.statBody}><span className={styles.statNumber}>{dashboard.overview.totalClasses}</span></div>
        </Link>
        {/* Card 1: Số sinh viên */}
        <Link to="/giangvien/classes" className={styles.statCard}>
          <div className={styles.statHeader}>
            <span className={styles.statLabel}>{t.totalStudents}</span>
            <div
              className={styles.statIcon}
              style={{ background: "#eff6ff", color: "#2563eb" }}
            >
              <Users size={20} />
            </div>
          </div>
          <div className={styles.statBody}>
            <span className={styles.statNumber}>
              {dashboard.overview.totalStudents}
            </span>
            <span className={styles.statSubtext}>
              <Activity size={12} color="#16a34a" />               {t.participating}
            </span>
          </div>
        </Link>

        {/* Card 2: Số câu hỏi */}
        <Link to="/giangvien/qna" className={styles.statCard}>
          <div className={styles.statHeader}>
            <span className={styles.statLabel}>{t.totalQuestions}</span>
            <div
              className={styles.statIcon}
              style={{ background: "#f3e8ff", color: "#9333ea" }}
            >
              <MessageSquare size={20} />
            </div>
          </div>
          <div className={styles.statBody}>
            <span className={styles.statNumber}>
              {dashboard.overview.totalQuestions}
            </span>
            <span className={styles.statSubtext}>
              <TrendingUp size={12} color="#2563eb" /> {t.submissions}
            </span>
          </div>
        </Link>

        {/* Card 3: Sau khi gom nhóm */}
        <Link to="/giangvien/qna" className={styles.statCard}>
          <div className={styles.statHeader}>
            <span className={styles.statLabel}>{t.afterGrouping}</span>
            <div
              className={styles.statIcon}
              style={{ background: "#dcfce7", color: "#16a34a" }}
            >
              <Layers size={20} />
            </div>
          </div>
          <div className={styles.statBody}>
            <div className={styles.flexAlign}>
              <span className={styles.statNumber}>
                {dashboard.overview.afterGrouping}
              </span>
              <span className={styles.badgeHighlight}>
                -{dashboard.overview.reductionRate.toLocaleString("vi-VN", {
                  maximumFractionDigits: 1,
                })}%
              </span>
            </div>
            <span className={styles.statSubtext}>{t.aiGroups}</span>
          </div>
        </Link>
      </div>

      {/* 2. KHU VỰC BẢNG BIỂU VÀ PHÂN TÍCH */}
      <div className={styles.mainGrid}>
        {/* CỘT TRÁI: Nhóm câu hỏi & STT Latency */}
        <div className={styles.leftColumn}>
          {/* Biểu đồ / Danh sách số lượng sinh viên theo nhóm câu hỏi */}
          <div className={styles.card}>
            <div className={styles.cardHeader}>
              <div>
                <h3 className={styles.cardTitle}>
                  <BarChart2 size={18} className={styles.iconPrimary} /> {t.groupStudents}
                </h3>
                <p className={styles.cardSub}>
                  {t.groupStudentsDescription}
                </p>
              </div>
            </div>

            <div className={styles.groupsList}>
              {dashboard.questionGroups.length === 0 ? (
                <p className={styles.cardSub}>{t.noGroups}</p>
              ) : (
                dashboard.questionGroups.map((group) => {
                  const maxStudents = Math.max(
                    ...dashboard.questionGroups.map((item) => item.students),
                    1,
                  );
                  const percent = Math.min(
                    100,
                    Math.round((group.students / maxStudents) * 100),
                  );

                  return (
                    <div key={group.id} className={styles.groupItem}>
                      <div className={styles.groupMeta}>
                        <span className={styles.groupTitle}>&ldquo;{group.title}&rdquo;</span>
                        <div className={styles.groupTags}>
                          <span className={styles.langTag}>{group.lang}</span>
                          {group.status === "answered" ? (
                            <span className={styles.badgeAnswered}>
                              <CheckCircle2 size={12} /> {t.answered}
                            </span>
                          ) : (
                            <span className={styles.badgePending}>
                              {t.pending}
                            </span>
                          )}
                        </div>
                      </div>

                      <div className={styles.progressRow}>
                        <div className={styles.progressBarTrack}>
                          <div
                            className={styles.progressBarFill}
                            style={{ width: `${percent}%` }}
                          />
                        </div>
                        <span className={styles.studentCountText}>
                          <Users size={13} /> <strong>{group.students}</strong>{" "}
                          {t.students}
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Biểu đồ độ trễ chuyển đổi âm thành thành văn bản (STT Latency) */}
          <div className={styles.card}>
            <div className={styles.cardHeader}>
              <div>
                <h3 className={styles.cardTitle}>
                  <Clock size={18} className={styles.iconWarning} /> {t.translationTime}
                </h3>
                <p className={styles.cardSub}>
                  {t.translationDescription}
                </p>
              </div>
              <span className={styles.latencyStatusBadge}>
                {t.average}:{" "}
                {dashboard.averageLatencyMs === null
                  ? t.noData
                  : `${(dashboard.averageLatencyMs / 1000).toFixed(1)}s`}
              </span>
            </div>

            <div className={styles.latencyVisual}>
              <div className={styles.latencyGridBars}>
                {dashboard.translationLatencyLogs.length === 0 ? (
                  <p className={styles.cardSub}>{t.noTranslationData}</p>
                ) : dashboard.translationLatencyLogs.map((log, index) => {
                  const barHeight = Math.min(100, (log.latencyMs / 4000) * 100);
                  let barColor = "#2563eb";
                  if (log.latencyMs > 3000) barColor = "#dc2626";
                  else if (log.latencyMs > 2000) barColor = "#d97706";

                  return (
                    <div key={index} className={styles.latencyBarItem}>
                      <span className={styles.barValue}>
                        {(log.latencyMs / 1000).toFixed(1)}s
                      </span>
                      <div className={styles.barContainer}>
                        <div
                          className={styles.barFill}
                          style={{
                            height: `${barHeight}%`,
                            backgroundColor: barColor,
                          }}
                        />
                      </div>
                      <span className={styles.barTime}>{log.time}</span>
                    </div>
                  );
                })}
              </div>
              <div className={styles.targetLineGroup}>
                <span className={styles.targetLabel}>{t.target}</span>
              </div>
            </div>
          </div>
        </div>

        {/* CỘT PHẢI: Mức độ tương tác & Phản hồi */}
        <div className={styles.rightColumn}>
          {/* Sơ đồ mức độ tương tác của sinh viên */}
          <div className={styles.card}>
            <div className={styles.cardHeader}>
              <div>
                <h3 className={styles.cardTitle}>
                  <Activity size={18} className={styles.iconSuccess} /> {t.engagement}
                </h3>
                <p className={styles.cardSub}>
                  {t.engagementDescription}
                </p>
              </div>
            </div>

            <div className={styles.engagementGauge}>
              <div className={styles.scoreCircle}>
                <span className={styles.scoreNumber}>
                  {dashboard.engagement.score === null
                    ? "--"
                    : `${dashboard.engagement.score}%`}
                </span>
                <span className={styles.scoreLabel}>
                  {dashboard.engagement.score === null
                    ? t.noData
                    : dashboard.engagement.score >= 70
                      ? t.high
                      : dashboard.engagement.score >= 40
                        ? t.medium
                        : t.low}
                </span>
              </div>
            </div>

            <div className={styles.engagementList}>
              {dashboard.engagement.score === null ? (
                <p className={styles.cardSub}>
                  {t.noEngagement}
                </p>
              ) : dashboard.engagement.breakdown.map((item) => (
                <div key={item.category} className={styles.engagementRow}>
                  <div className={styles.flexBetween}>
                    <span className={styles.catName}>{item.category}</span>
                    <span className={styles.catPercent}>
                      {item.percentage}%
                    </span>
                  </div>
                  <div className={styles.miniBarTrack}>
                    <div
                      className={styles.miniBarFill}
                      style={{
                        width: `${item.percentage}%`,
                        backgroundColor: item.color,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Phản hồi đơn giản của sinh viên và giảng viên */}
          <div className={styles.card}>
            <div className={styles.cardHeader}>
              <div>
                <h3 className={styles.cardTitle}>
                  <ThumbsUp size={18} className={styles.iconPurple} /> {t.feedback}
                </h3>
                <p className={styles.cardSub}>
                  {t.feedbackDescription}
                </p>
              </div>
            </div>

            <div className={styles.feedbackList}>
              {dashboard.feedbackList.length === 0 ? (
                <p className={styles.cardSub}>{t.noFeedback}</p>
              ) : dashboard.feedbackList.map((fb) => (
                <div key={fb.id} className={styles.feedbackCard}>
                  <div className={styles.feedbackHeader}>
                    <div>
                      <span className={styles.authorName}>{fb.author}</span>
                      <span
                        className={
                          fb.role === "Giảng viên" || fb.role === "Lecturer"
                            ? styles.roleLecturer
                            : styles.roleStudent
                        }
                      >
                        {fb.role === "Giảng viên" || fb.role === "Lecturer"
                          ? t.lecturer
                          : fb.role === "Sinh viên" || fb.role === "Student"
                            ? t.student
                            : fb.role}
                      </span>
                    </div>
                    <span className={styles.feedbackTime}>{fb.time}</span>
                  </div>
                  <p className={styles.commentText}>&ldquo;{fb.comment}&rdquo;</p>
                  <div className={styles.ratingStars}>
                    {"★".repeat(fb.rating)}
                    {"☆".repeat(5 - fb.rating)}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
