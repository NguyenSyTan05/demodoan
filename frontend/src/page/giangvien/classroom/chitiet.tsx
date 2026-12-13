"use client";

import { confirmDialog } from "@/lib/notify";
import axios from "axios";
import { useCallback, useEffect, useState, type ChangeEvent } from "react";
import { useNavigate } from "@/lib/router-compat";
import { useAppLanguage } from "@/lib/language";
import {
  Calendar,
  Clock,
  Users,
  HelpCircle,
  Square,
  AlertCircle,
  Loader2,
  CheckCircle2,
  ArrowLeft,
  Layers,
  MessageSquare,
  Upload,
} from "lucide-react";
import api from "../../../services/api";
import LessonMaterials from "@/components/learning/LessonMaterials";
import styles from "./chitiet.module.css";

type SessionStatus = "upcoming" | "live" | "ended";

type SessionDetails = {
  id: string;
  title: string;
  status: SessionStatus;
  joinCode: string;
  classCode: string;
  className: string;
  startsAt: string | null;
  endsAt: string | null;
  startedAt: string | null;
  endedAt: string | null;
  deliveryMode: "ONLINE" | "OFFLINE" | null;
  studentCount: number;
  totalQuestions: number;
  unansweredQuestions: number;
};

type SessionMaterial = {
  fileId: string;
  fileName: string;
  extension: string;
  mimeType: string | null;
  fileSize: number;
  firstSlide: {
    number: number;
    title: string | null;
    text: string | null;
    imageUrl: string | null;
  } | null;
  previewUrl: string | null;
};

type StudentQuestion = {
  id: string;
  question: string;
  answer: string | null;
  status: "PENDING" | "ANSWERED" | "CLOSED" | string;
  createdAt: string | null;
};

export type ChiTietPhienHocProps = {
  sessionId?: string;
  initialStatus?: SessionStatus;
  onBack?: () => void;
};

export default function ChiTietPhienHoc({
  sessionId,
  initialStatus = "upcoming",
  onBack,
}: ChiTietPhienHocProps) {
  const navigate = useNavigate();
  const language = useAppLanguage();
  const copy = useCallback(
    (vi: string, en: string) => language === "en" ? en : vi,
    [language],
  );
  const [session, setSession] = useState<SessionDetails | null>(null);
  const [status, setStatus] = useState<SessionStatus>(initialStatus);
  const [currentTime, setCurrentTime] = useState(0);
  const [isPageLoading, setIsPageLoading] = useState(true);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [materialState, setMaterialState] = useState<{
    sessionId: string;
    material: SessionMaterial | null;
  } | null>(null);
  const [materialLoadedSessionId, setMaterialLoadedSessionId] = useState<
    string | null
  >(null);
  const [isUploadingMaterial, setIsUploadingMaterial] = useState(false);
  const [materialError, setMaterialError] = useState<string | null>(null);
  const [studentQuestions, setStudentQuestions] = useState<StudentQuestion[]>([]);
  const [questionsLoading, setQuestionsLoading] = useState(Boolean(sessionId));
  const [questionsError, setQuestionsError] = useState<string | null>(null);
  const [previewState, setPreviewState] = useState<{
    previewUrl: string;
    src: string;
  } | null>(null);
  const material =
    materialState && materialState.sessionId === sessionId ? materialState.material : null;
  const isMaterialLoading = Boolean(
    sessionId && materialLoadedSessionId !== sessionId,
  );
  const previewSrc = material?.previewUrl?.startsWith("/")
    ? previewState?.previewUrl === material.previewUrl
      ? previewState.src
      : ""
    : material?.previewUrl || "";

  useEffect(() => {
    let active = true;
    if (!sessionId) {
      return () => {
        active = false;
      };
    }

    api
      .get<{ session: SessionDetails }>(
        `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}`,
      )
      .then(({ data }) => {
        if (!active) return;
        setSession(data.session);
        setCurrentTime(Date.now());
        setStatus(data.session.status);
        setErrorMessage(null);
      })
      .catch((error: unknown) => {
        if (!active) return;
        const responseData = axios.isAxiosError<{ message?: string; msg?: string }>(
          error,
        )
          ? error.response?.data
          : undefined;
        setErrorMessage(
          responseData?.message ||
            responseData?.msg ||
            copy("Không thể tải thông tin phiên học.", "Could not load session details."),
        );
      })
      .finally(() => {
        if (active) setIsPageLoading(false);
      });

    return () => {
      active = false;
    };
  }, [copy, sessionId]);

  useEffect(() => {
    const timer = window.setInterval(() => setCurrentTime(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    let active = true;
    if (!sessionId) return () => {
      active = false;
    };
    api
      .get<{ material: SessionMaterial | null }>(
        `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}/materials`,
      )
      .then(({ data }) => {
        if (!active) return;
        setMaterialState({ sessionId, material: data.material });
        setMaterialError(null);
      })
      .catch((error: unknown) => {
        if (!active) return;
        const responseData = axios.isAxiosError<{ message?: string; msg?: string }>(
          error,
        )
          ? error.response?.data
          : undefined;
        setMaterialError(
          responseData?.message ||
            responseData?.msg ||
            copy("Không thể kiểm tra bài giảng của buổi học.", "Could not check the session presentation."),
        );
      })
      .finally(() => {
        if (active) setMaterialLoadedSessionId(sessionId);
      });

    return () => {
      active = false;
    };
  }, [copy, sessionId]);

  useEffect(() => {
    let active = true;
    if (!sessionId) {
      return () => {
        active = false;
      };
    }

    setQuestionsLoading(true);
    api
      .get<{ items: StudentQuestion[] }>(
        `/learning/sessions/${encodeURIComponent(sessionId)}/questions`,
      )
      .then(({ data }) => {
        if (!active) return;
        setStudentQuestions(data.items ?? []);
        setQuestionsError(null);
      })
      .catch((error: unknown) => {
        if (!active) return;
        const responseData = axios.isAxiosError<{ message?: string; msg?: string }>(error)
          ? error.response?.data
          : undefined;
        setQuestionsError(
          responseData?.message ||
            responseData?.msg ||
            copy("Không thể tải câu hỏi của sinh viên.", "Could not load student questions."),
        );
      })
      .finally(() => {
        if (active) setQuestionsLoading(false);
      });

    return () => {
      active = false;
    };
  }, [copy, sessionId]);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    const previewUrl = material?.previewUrl;
    if (!previewUrl?.startsWith("/")) {
      return () => {
        active = false;
      };
    }

    api
      .get(previewUrl, { responseType: "blob" })
      .then(({ data }) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(data);
        setPreviewState({ previewUrl, src: objectUrl });
      })
      .catch((error: unknown) => {
        if (!active) return;
        const responseData = axios.isAxiosError<{ message?: string; msg?: string }>(
          error,
        )
          ? error.response?.data
          : undefined;
        setMaterialError(
          responseData?.message ||
            responseData?.msg ||
            copy("Không thể mở trang đầu bài giảng.", "Could not open the first slide."),
        );
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [copy, material?.previewUrl]);

  const startsAt = session?.startsAt ? Date.parse(session.startsAt) : NaN;
  const endsAt = session?.endsAt ? Date.parse(session.endsAt) : NaN;
  const hasValidTimes = Number.isFinite(startsAt) && Number.isFinite(endsAt);
  const displayedStatus =
    status !== "ended" && session?.id === sessionId &&
    Number.isFinite(endsAt) && currentTime > 0 && endsAt <= currentTime
      ? "ended"
      : status;
  const canEnter =
    displayedStatus === "upcoming" && session?.id === sessionId &&
    hasValidTimes && endsAt > startsAt &&
    currentTime >= startsAt - 5 * 60 * 1000 && currentTime < endsAt;

  const formatDateTime = (value: string | null) =>
    value && Number.isFinite(Date.parse(value))
      ? new Intl.DateTimeFormat(language === "en" ? "en-US" : "vi-VN", {
          dateStyle: "medium",
          timeStyle: "short",
          hour12: false,
        }).format(new Date(value))
      : copy("Chưa có thời gian", "No time scheduled");

  const handleStartSession = async () => {
    if (!sessionId || !session?.deliveryMode || !canEnter || Date.now() >= endsAt) return;
    setIsLoading(true);
    setErrorMessage(null);

    try {
      const { data } = await api.post<{ session: SessionDetails }>(
        `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}/start`,
        { deliveryMode: session.deliveryMode },
      );
      setSession(data.session);
      setStatus(data.session.status);
      if (data.session.deliveryMode === "ONLINE" || data.session.deliveryMode === "OFFLINE") {
        navigate(`/room?session=${encodeURIComponent(sessionId)}`);
      } else {
        setErrorMessage(copy(
          "Buổi học chưa có hình thức. Vui lòng kiểm tra lịch học.",
          "The session has no delivery mode. Please check the schedule.",
        ));
      }
    } catch (error: unknown) {
      const responseData = axios.isAxiosError<{ message?: string; msg?: string }>(
        error,
      )
        ? error.response?.data
        : undefined;
      setErrorMessage(
        responseData?.message ||
          responseData?.msg ||
          copy("Không thể bắt đầu phiên học. Vui lòng thử lại.", "Could not start the session. Please try again."),
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleEndSession = async () => {
    if (
      !sessionId ||
      !(await confirmDialog({ message: copy("Bạn có chắc chắn muốn kết thúc phiên học này không?", "Are you sure you want to end this session?"), danger: true }))
    ) {
      return;
    }

    setIsLoading(true);
    setErrorMessage(null);
    try {
      const { data } = await api.post<{ session: SessionDetails }>(
        `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}/end`,
      );
      setSession(data.session);
      setStatus(data.session.status);
    } catch (error: unknown) {
      const responseData = axios.isAxiosError<{ message?: string; msg?: string }>(
        error,
      )
        ? error.response?.data
        : undefined;
      setErrorMessage(
        responseData?.message ||
          responseData?.msg ||
          copy("Không thể kết thúc phiên học. Vui lòng thử lại.", "Could not end the session. Please try again."),
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleMaterialUpload = async (
    event: ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !sessionId) return;
    if (
      !session || session.id !== sessionId || status === "ended" ||
      (Number.isFinite(endsAt) && Date.now() >= endsAt)
    ) {
      setMaterialError(copy(
        "Không thể tải bài giảng lên khi buổi học đã kết thúc.",
        "A presentation cannot be uploaded after the session has ended.",
      ));
      return;
    }

    const formData = new FormData();
    formData.append("file", file);
    setIsUploadingMaterial(true);
    setMaterialError(null);
    try {
      const { data } = await api.post<{ material: SessionMaterial }>(
        `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}/materials`,
        formData,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      setMaterialState({ sessionId, material: data.material });
    } catch (error: unknown) {
      const responseData = axios.isAxiosError<{ message?: string; msg?: string }>(
        error,
      )
        ? error.response?.data
        : undefined;
      setMaterialError(
        responseData?.message ||
          responseData?.msg ||
          copy("Không thể tải bài giảng lên. Vui lòng thử lại.", "Could not upload the presentation. Please try again."),
      );
    } finally {
      setIsUploadingMaterial(false);
    }
  };

  const openQuestionWorkspace = (view: "questions" | "groups" | "answers") => {
    if (!sessionId) return;
    navigate(
      `/giangvien/qna?session=${encodeURIComponent(sessionId)}&view=${view}`,
    );
  };

  const lectureMaterialCard = (
    <div className={styles.card}>
      <h3 className={styles.sectionHeading}>{copy("Bài giảng của buổi học", "Session presentation")}</h3>
      {isMaterialLoading ? (
        <p className={styles.materialStatus}>{copy("Đang kiểm tra bài giảng...", "Checking for a presentation...")}</p>
      ) : materialError && !material ? (
        <p className={styles.materialError} role="alert">{materialError}</p>
      ) : material ? (
        <div className={styles.materialContent}>
          <p className={styles.materialFileName}>{material.fileName}</p>
          <details>
            <summary className={styles.materialDetailsSummary}>
              {copy("Xem chi tiết bài giảng", "View presentation details")}
            </summary>
            {material.firstSlide?.imageUrl ? (
              <>
                <p className={styles.materialStatus}>{copy("Bản xem trước trang đầu", "First-slide preview")}</p>
                <img
                  className={styles.slidePreviewImage}
                  src={material.firstSlide.imageUrl}
                  alt={material.firstSlide.title || copy("Trang đầu bài giảng", "First presentation slide")}
                />
              </>
            ) : previewSrc ? (
              <>
                <p className={styles.materialStatus}>{copy("Bản xem trước PDF", "PDF preview")}</p>
                <iframe
                  className={styles.pdfPreview}
                  src={`${previewSrc}#page=1`}
                  title={`${copy("Bản xem trước PDF", "PDF preview")}: ${material.fileName}`}
                />
              </>
            ) : material.firstSlide?.text ? (
              <>
                <p className={styles.materialStatus}>{copy("Bản xem trước trang đầu", "First-slide preview")}</p>
                <div className={styles.slideTextPreview}>
                  <strong>{material.firstSlide.title || copy("Trang đầu", "First slide")}</strong>
                  <p>{material.firstSlide.text}</p>
                </div>
              </>
            ) : (
              <p className={styles.materialStatus}>
                {copy("Tài liệu đã được tải lên nhưng chưa có bản xem trước trang đầu.", "The file was uploaded, but a first-slide preview is not available.")}
              </p>
            )}
          </details>
        </div>
      ) : (
        <p className={styles.materialStatus}>
          {copy("Chưa có bài giảng cho buổi học này.", "No presentation has been added for this session.")}
        </p>
      )}
      {materialError && material && (
        <p className={styles.materialError} role="alert">{materialError}</p>
      )}
      {session && session.id === sessionId && displayedStatus !== "ended" && (
        <>
          <label
            className={`${styles.uploadMaterialButton} ${
              isUploadingMaterial || isMaterialLoading
                ? styles.uploadMaterialButtonDisabled
                : ""
            }`}
          >
            {isUploadingMaterial ? (
              <Loader2 size={16} className={styles.spinner} />
            ) : (
              <Upload size={16} />
            )}
            {isUploadingMaterial ? copy("Đang tải lên...", "Uploading...") : material ? copy("Tải bài giảng khác", "Upload another presentation") : copy("Tải bài giảng lên", "Upload presentation")}
            <input
              type="file"
              accept=".pdf,.ppt,.pptx,.doc,.docx,.odt,.odp"
              onChange={(event) => void handleMaterialUpload(event)}
              disabled={isUploadingMaterial || isMaterialLoading || !sessionId}
            />
          </label>
          <span className={styles.materialHint}>
            {copy("PDF, PowerPoint, Word, ODT hoặc ODP (tối đa 20 MB)", "PDF, PowerPoint, Word, ODT, or ODP (up to 20 MB)")}
          </span>
        </>
      )}
      {sessionId && <LessonMaterials key={sessionId} sessionId={sessionId} teacher/>}
    </div>
  );

  const studentQuestionsCard = (
    <section className={`${styles.card} ${styles.preClassQuestionsCard}`}>
      <div className={styles.preClassQuestionsHeader}>
        <div>
          <span className={styles.sectionEyebrow}>
            {copy("CHUẨN BỊ TRƯỚC BUỔI HỌC", "BEFORE CLASS")}
          </span>
          <h3 className={styles.sectionHeading}>
            {copy("Câu hỏi của sinh viên", "Student questions")}
          </h3>
          <p>
            {copy(
              "Xem trước các câu hỏi để chuẩn bị nội dung giải đáp.",
              "Review questions in advance to prepare your response.",
            )}
          </p>
        </div>
        <span className={styles.questionCountBadge}>{studentQuestions.length}</span>
      </div>

      {questionsLoading ? (
        <p className={styles.materialStatus}>
          {copy("Đang tải câu hỏi sinh viên...", "Loading student questions...")}
        </p>
      ) : questionsError ? (
        <p className={styles.materialError} role="alert">{questionsError}</p>
      ) : studentQuestions.length === 0 ? (
        <div className={styles.preClassEmpty}>
          <MessageSquare size={20} aria-hidden="true" />
          <span>{copy("Chưa có câu hỏi trước buổi học.", "No questions have been submitted yet.")}</span>
        </div>
      ) : (
        <div className={styles.preClassQuestionList}>
          {studentQuestions.map((question, index) => {
            const isAnswered = question.status === "ANSWERED" || Boolean(question.answer);
            return (
              <article className={styles.preClassQuestion} key={question.id}>
                <div className={styles.questionMeta}>
                  <span className={styles.questionOrdinal}>#{index + 1}</span>
                  <span className={isAnswered ? styles.answeredTag : styles.pendingTag}>
                    {isAnswered ? copy("Đã trả lời", "Answered") : copy("Chờ trả lời", "Awaiting answer")}
                  </span>
                  {question.createdAt && (
                    <time dateTime={question.createdAt}>
                      {new Intl.DateTimeFormat(language === "en" ? "en-US" : "vi-VN", {
                        hour: "2-digit",
                        minute: "2-digit",
                        hour12: false,
                      }).format(new Date(question.createdAt))}
                    </time>
                  )}
                </div>
                <p>{question.question}</p>
                {question.answer && (
                  <div className={styles.questionAnswer}>
                    <strong>{copy("Trả lời", "Answer")}</strong>
                    <span>{question.answer}</span>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );

  return (
    <div className={styles.container}>
      {/* Breadcrumb / Navigation */}
      <div className={styles.breadcrumbBar}>
        <button
          className={styles.backButton}
          onClick={onBack ?? (() => navigate("/giangvien/classroom"))}
        >
          <ArrowLeft size={16} /> {copy("Phòng học / Chi tiết phiên", "Classroom / Session details")}
        </button>
      </div>
      {isPageLoading && sessionId && (
        <div className={styles.card}>{copy("Đang tải thông tin phiên học...", "Loading session details...")}</div>
      )}
      {(!sessionId || errorMessage) && (
        <div className={styles.errorAlert} role="alert">
          <AlertCircle size={16} />{" "}
          {errorMessage || copy("Không có mã phiên học trong địa chỉ trang.", "No session ID was provided in the page address.")}
        </div>
      )}

      {/* Header Section */}
      <div className={styles.headerCard}>
        <div className={styles.headerInfo}>
          <div className={styles.metaRow}>
            <span className={styles.classBadge}>
              {session
                ? `${session.classCode} · ${session.className}`
                : copy("Đang tải lớp học", "Loading class")}
            </span>
            {displayedStatus === "upcoming" && (
              <span className={styles.badgeUpcoming}>{copy("Sắp diễn ra", "Upcoming")}</span>
            )}
            {displayedStatus === "live" && (
              <span className={styles.badgeLive}>
                <span className={styles.pulseDot} /> {copy("Đang diễn ra", "Live")}
              </span>
            )}
            {displayedStatus === "ended" && (
              <span className={styles.badgeEnded}>{copy("Đã kết thúc", "Ended")}</span>
            )}
            {session?.deliveryMode && (
              <span className={styles.classBadge}>
                {session.deliveryMode === "ONLINE" ? copy("Học online", "Online") : copy("Học offline", "Offline")}
              </span>
            )}
          </div>
          <h1 className={styles.sessionTitle}>
            {session?.title || copy("Phiên học", "Session")}
          </h1>
          <div className={styles.dateTimeRow}>
            <span>
              <Calendar size={14} /> {formatDateTime(session?.startsAt ?? null)}
            </span>
            <span>
              <Clock size={14} />{" "}
              {hasValidTimes
                ? `${new Intl.DateTimeFormat(language === "en" ? "en-US" : "vi-VN", {
                    hour: "2-digit",
                    minute: "2-digit",
                    hour12: false,
                  }).format(new Date(startsAt))}–${new Intl.DateTimeFormat(
                    language === "en" ? "en-US" : "vi-VN",
                    {
                      hour: "2-digit",
                      minute: "2-digit",
                      hour12: false,
                    },
                  ).format(new Date(endsAt))}`
                : copy("Chưa có giờ học", "No time scheduled")}
            </span>
          </div>
        </div>

        <div className={styles.headerActions}>
          {displayedStatus === "upcoming" && (
            <div className={styles.startOptions}>
              {canEnter && (
                <button
                  className={styles.btnPrimary}
                  onClick={() => void handleStartSession()}
                  disabled={isLoading || isPageLoading || !session?.deliveryMode}
                >
                  {isLoading ? (
                    <Loader2 size={16} className={styles.spinning} />
                  ) : null}
                  {copy("Vào học", "Enter class")}
                </button>
              )}
              {session && !session.deliveryMode && (
                <span role="alert">
                  {copy(
                    "Buổi học chưa có hình thức. Vui lòng chỉnh sửa lịch học trước khi vào lớp.",
                    "Set the session's delivery mode in the schedule before entering the class.",
                  )}
                </span>
              )}
            </div>
          )}
          {displayedStatus === "live" && (
            <div className={styles.startOptions}>
              {session && (
                <button
                  className={styles.btnPrimary}
                  onClick={() =>
                    window.open(
                      `/room?session=${encodeURIComponent(session.id)}`,
                      "_blank",
                    )
                  }
                >
                  {copy("Mở room giảng viên", "Open lecturer room")}
                </button>
              )}
              <button
                className={styles.btnDanger}
                onClick={() => void handleEndSession()}
                disabled={isLoading}
              >
                <Square size={16} /> {copy("Kết thúc phiên học", "End session")}
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Main Content theo từng trạng thái vòng đời phiên học */}
      {displayedStatus === "upcoming" ? (
        /* BƯỚC 1: TRANG THÁI TRƯỚC KHI BẮT ĐẦU */
        <div className={styles.gridUpcoming}>
          <div className={styles.preClassColumn}>
            <div className={styles.card}>
            <h3 className={styles.cardTitle}>{copy("Thông tin phiên học", "Session information")}</h3>
            <div className={styles.infoGrid}>
              <div className={styles.infoItem}>
                <span className={styles.infoLabel}>Session ID</span>
                <span className={styles.infoValue}>
                  {session?.id || sessionId || "—"}
                </span>
              </div>
              <div className={styles.infoItem}>
                <span className={styles.infoLabel}>{copy("Số sinh viên tham gia", "Students joined")}</span>
                <span className={styles.infoValue}>
                  {session?.studentCount ?? 0}
                </span>
              </div>
              <div className={styles.infoItem}>
                <span className={styles.infoLabel}>{copy("Tổng số câu hỏi", "Total questions")}</span>
                <span className={styles.infoValue}>
                  {session?.totalQuestions ?? 0}
                </span>
              </div>
            </div>
            </div>

            {studentQuestionsCard}
          </div>

          {lectureMaterialCard}
        </div>
      ) : (
        /* BƯỚC 4: SESSION DASHBOARD SAU KHI BẮT ĐẦU (LIVE)[cite: 1] */
        <div className={styles.dashboardContainer}>
          {/* Thẻ thống kê nhanh */}
          <div className={styles.metricsGrid}>
            <div className={styles.metricCard}>
              <div
                className={styles.metricIcon}
                style={{ background: "#eff6ff", color: "#2563eb" }}
              >
                <Users size={20} />
              </div>
              <div>
                <span className={styles.metricLabel}>{copy("Sinh viên tham gia", "Students joined")}</span>
                <span className={styles.metricValue}>
                  {session?.studentCount ?? 0}
                </span>
              </div>
            </div>
            <div className={styles.metricCard}>
              <div
                className={styles.metricIcon}
                style={{ background: "#f3e8ff", color: "#9333ea" }}
              >
                <MessageSquare size={20} />
              </div>
              <div>
                <span className={styles.metricLabel}>{copy("Tổng câu hỏi", "Total questions")}</span>
                <span className={styles.metricValue}>
                  {session?.totalQuestions ?? 0}
                </span>
              </div>
            </div>
            <div className={styles.metricCard}>
              <div
                className={styles.metricIcon}
                style={{ background: "#fef3c7", color: "#d97706" }}
              >
                <HelpCircle size={20} />
              </div>
              <div>
                <span className={styles.metricLabel}>{copy("Chưa trả lời", "Unanswered")}</span>
                <span className={styles.metricValue}>
                  {session?.unansweredQuestions ?? 0}
                </span>
              </div>
            </div>
          </div>

          {/* Khu vực điều hành phiên học */}
          <div className={styles.workspaceGrid}>
            <div className={styles.workspaceMain}>
              <div className={styles.card}>
                <h3 className={styles.sectionHeading}>{copy("Điều hành phiên học", "Session tools")}</h3>
                <div className={styles.toolsGrid}>
                  <div className={styles.toolItem}>
                    <div className={styles.toolHeader}>
                      <MessageSquare size={18} color="#2563eb" />
                      <h4>Anonymous Q&amp;A</h4>
                    </div>
                    <p>{copy("Theo dõi câu hỏi ẩn danh từ sinh viên.", "Review anonymous questions from students.")}</p>
                    <button
                      type="button"
                      className={styles.btnToolAction}
                      onClick={() => openQuestionWorkspace("questions")}
                    >
                      {copy("Mở Q&A", "Open Q&A")}
                    </button>
                  </div>

                  <div className={styles.toolItem}>
                    <div className={styles.toolHeader}>
                      <Layers size={18} color="#9333ea" />
                      <h4>{copy("Nhóm câu hỏi", "Question clusters")}</h4>
                    </div>
                    <p>{copy("Xem các câu hỏi tương đồng được AI gom nhóm.", "Review related questions grouped by AI.")}</p>
                    <button
                      type="button"
                      className={styles.btnToolAction}
                      onClick={() => openQuestionWorkspace("groups")}
                    >
                      {copy("Xem nhóm câu hỏi", "View question groups")}
                    </button>
                  </div>

                  <div className={styles.toolItem}>
                    <div className={styles.toolHeader}>
                      <CheckCircle2 size={18} color="#16a34a" />
                      <h4>{copy("Câu trả lời", "Answers")}</h4>
                    </div>
                    <p>
                      {copy("Trả lời câu hỏi đại diện và phân phối câu trả lời cho nhóm liên quan.", "Answer a representative question and share the answer with related groups.")}
                    </p>
                    <button
                      type="button"
                      className={styles.btnToolAction}
                      onClick={() => openQuestionWorkspace("answers")}
                    >
                      {copy("Quản lý trả lời", "Manage answers")}
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <div className={styles.workspaceSidebar}>
              {lectureMaterialCard}
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
