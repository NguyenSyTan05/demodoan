"use client";

import { confirmDialog } from "@/lib/notify";
import axios from "axios";
import {
  ArrowLeft,
  ChevronDown,
  CircleHelp,
  Expand,
  Loader2,
  MessageSquareText,
  Mic,
  MicOff,
  Presentation,
  Users,
  X,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "@/lib/router-compat";
import { useAppLanguage } from "@/lib/language";
import api from "../../../services/api";
import styles from "./offline.module.css";

type SessionStatus = "upcoming" | "live" | "ended";
type LanguageDirection = "vi-en" | "en-vi";

type OfflineSession = {
  id: string;
  title: string;
  status: SessionStatus;
  deliveryMode: "ONLINE" | "OFFLINE" | null;
  classCode: string;
  className: string;
  studentCount: number;
  totalQuestions: number;
  unansweredQuestions: number;
};

type SessionMaterial = {
  fileId: string;
  fileName: string;
  extension: string;
  firstSlide: {
    number: number;
    title: string | null;
    text: string | null;
    imageUrl: string | null;
  } | null;
  previewUrl: string | null;
};

const errorMessage = (error: unknown, fallback: string) => {
  const responseData = axios.isAxiosError<{ message?: string; msg?: string }>(
    error,
  )
    ? error.response?.data
    : undefined;
  return responseData?.message || responseData?.msg || fallback;
};

export default function OfflineClassroomPage() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const language = useAppLanguage();
  const copy = useCallback(
    (vi: string, en: string) => language === "en" ? en : vi,
    [language],
  );
  const [session, setSession] = useState<OfflineSession | null>(null);
  const [material, setMaterial] = useState<SessionMaterial | null>(null);
  const [previewSrc, setPreviewSrc] = useState("");
  const [isLoading, setIsLoading] = useState(Boolean(sessionId));
  const [pageError, setPageError] = useState("");
  const [languageDirection, setLanguageDirection] =
    useState<LanguageDirection>("vi-en");
  const [showBilingual, setShowBilingual] = useState(false);
  const [showExitMenu, setShowExitMenu] = useState(false);
  const [isEndingSession, setIsEndingSession] = useState(false);
  const [presentationError, setPresentationError] = useState("");

  const openRecordingRoom = () => navigate(`/room?session=${encodeURIComponent(sessionId || "")}`);

  const startPresentation = async () => {
    const slideCanvas = document.querySelector<HTMLElement>(
      `.${styles.slideCanvas}`,
    );
    if (!slideCanvas?.requestFullscreen) {
      setPresentationError(copy("Trình duyệt này không hỗ trợ trình chiếu toàn màn hình.", "This browser does not support full-screen presentation."));
      return;
    }
    try {
      await slideCanvas.requestFullscreen();
      setPresentationError("");
    } catch {
      setPresentationError(copy("Không thể bật chế độ trình chiếu toàn màn hình.", "Could not enable full-screen presentation."));
    }
  };

  const loadSession = useCallback(async () => {
    if (!sessionId) return;
    try {
      const { data } = await api.get<{ session: OfflineSession }>(
        `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}`,
      );
      setSession(data.session);
      setPageError("");
    } catch (error: unknown) {
      setPageError(errorMessage(error, copy("Không thể tải thông tin buổi học.", "Could not load class session details.")));
    } finally {
      setIsLoading(false);
    }
  }, [copy, sessionId]);

  useEffect(() => {
    if (!sessionId) return;
    const initialLoad = window.setTimeout(() => void loadSession(), 0);
    const timer = window.setInterval(() => void loadSession(), 15000);
    return () => {
      window.clearTimeout(initialLoad);
      window.clearInterval(timer);
    };
  }, [loadSession, sessionId]);

  useEffect(() => {
    let active = true;
    if (!sessionId) {
      return () => {
        active = false;
      };
    }

    api
      .get<{ material: SessionMaterial | null }>(
        `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}/materials`,
      )
      .then(({ data }) => {
        if (active) setMaterial(data.material);
      })
      .catch((error: unknown) => {
        if (active) {
          setPageError(
            errorMessage(error, copy("Không thể tải bài giảng của buổi học.", "Could not load the session presentation.")),
          );
        }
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
        setPreviewSrc(objectUrl);
      })
      .catch((error: unknown) => {
        if (active) {
          setPageError(
            errorMessage(error, copy("Không thể mở trang đầu bài giảng.", "Could not open the first slide.")),
          );
        }
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [copy, material?.previewUrl]);

  const handleEndSession = async () => {
    if (
      !sessionId ||
      !(await confirmDialog({ message: copy("Kết thúc buổi học sẽ ngắt phiên của cả lớp. Tiếp tục?", "Ending this class will disconnect everyone. Continue?"), danger: true }))
    ) {
      return;
    }
    setIsEndingSession(true);
    try {
      await api.post(
        `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}/end`,
      );
      navigate("/giangvien/classroom", { replace: true });
    } catch (error: unknown) {
      setPageError(errorMessage(error, copy("Không thể kết thúc buổi học.", "Could not end the class.")));
      setIsEndingSession(false);
    }
  };

  const renderedPreview = material?.firstSlide?.imageUrl ? (
    <img
      className={styles.slideImage}
      src={material.firstSlide.imageUrl}
      alt={material.firstSlide.title || "Slide bài giảng"}
    />
  ) : previewSrc ? (
    <iframe
      className={styles.slidePdf}
      src={`${previewSrc}#page=1&toolbar=0&navpanes=0`}
      title={`Slide bài giảng: ${material?.fileName || ""}`}
    />
  ) : material?.firstSlide?.text ? (
    <div className={styles.slideText}>
      <h2>{material.firstSlide.title || "Bài giảng"}</h2>
      <p>{material.firstSlide.text}</p>
    </div>
  ) : (
    <div className={styles.emptySlide}>
      <Presentation size={56} />
      <strong>
        {material
          ? copy("Tài liệu chưa có bản xem trước", "No preview is available for this file")
          : copy("Chưa có bài giảng cho buổi học này", "No presentation has been added for this session")}
      </strong>
      <span>
        {material?.fileName || copy("Thêm file bài giảng từ trang chi tiết buổi học.", "Add a presentation from the session details page.")}
      </span>
    </div>
  );

  return (
    <main className={styles.page}>
      <header className={styles.topBar}>
        <button
          type="button"
          className={styles.backButton}
          onClick={() =>
            navigate(`/giangvien/classroom/${encodeURIComponent(sessionId || "")}`)
          }
        >
          <ArrowLeft size={17} />
          <span>{copy("Rời phòng học", "Leave classroom")}</span>
        </button>
        <div className={styles.sessionIdentity}>
          <span className={styles.liveDot} />
          <span>{session?.classCode || copy("Phòng học offline", "Offline classroom")}</span>
          <span className={styles.identityDivider}>/</span>
          <strong>{session?.title || copy("Đang tải buổi học...", "Loading session...")}</strong>
        </div>
        <div className={styles.topRight}>
          <span className={styles.modeBadge}>{copy("Học offline", "Offline")}</span>
          <button
            type="button"
            className={styles.languageSelect}
            onClick={() => setShowBilingual((visible) => !visible)}
            aria-expanded={showBilingual}
          >
            {showBilingual ? copy("Tắt song ngữ", "Hide subtitles") : copy("Bật song ngữ", "Show subtitles")}
          </button>
        </div>
      </header>

      {(!sessionId || pageError) && (
        <div className={styles.pageError} role="alert">
          {!sessionId ? copy("Không có mã phiên học trong địa chỉ trang.", "No session ID was provided in the page address.") : pageError}
          <button type="button" onClick={() => setPageError("")} aria-label={copy("Đóng", "Close")}>
            <X size={16} />
          </button>
        </div>
      )}
      {presentationError && (
        <div className={styles.pageError} role="alert">
          {presentationError}
          <button
            type="button"
            onClick={() => setPresentationError("")}
            aria-label={copy("Đóng", "Close")}
          >
            <X size={16} />
          </button>
        </div>
      )}
      <section className={styles.classroom}>
        <div className={styles.presentationPanel}>
          <div className={styles.presentationToolbar}>
            <span className={styles.presentationTitle}>
              {material?.fileName || "Bài giảng"}
            </span>
            <div className={styles.presentationActions}>
              <span className={styles.slideCount}>
                {material?.firstSlide?.number
                  ? `Slide ${material.firstSlide.number}`
                  : material
                    ? copy("Trang 1", "Page 1")
                    : copy("Chưa có slide", "No slides")}
              </span>
              <button
                type="button"
                className={styles.presentButton}
                onClick={() => void startPresentation()}
                title={copy("Chỉ trình chiếu slide; nhấn Esc để thoát", "Present slides only; press Esc to exit")}
                aria-label={copy("Trình chiếu riêng slide toàn màn hình", "Present slides full screen")}
              >
                <Expand size={16} />
                <span>{copy("Trình chiếu", "Present")}</span>
              </button>
            </div>
          </div>
          <div className={styles.slideCanvas}>
            {isLoading ? (
              <div className={styles.loadingState}>
                <Loader2 className={styles.spinner} size={28} />
                <span>{copy("Đang tải phòng học...", "Loading classroom...")}</span>
              </div>
            ) : (
              renderedPreview
            )}
          </div>
          {showBilingual && (
            <section className={styles.subtitlePanel} aria-live="polite">
              <div className={styles.subtitleHeading}>
                <span className={styles.subtitleLiveDot} />
                <strong>{copy("Phụ đề song ngữ", "Bilingual subtitles")}</strong>
                <button
                  type="button"
                  className={styles.directionButton}
                  onClick={() =>
                    setLanguageDirection((current) =>
                      current === "vi-en" ? "en-vi" : "vi-en",
                    )
                  }
                >
                  {languageDirection === "vi-en" ? "VI → EN" : "EN → VI"}
                  <ChevronDown size={14} />
                </button>
              </div>
              <div className={styles.bilingualText}>
                <div>
                  <strong>
                    {languageDirection === "vi-en" ? copy("Tiếng Việt", "Vietnamese") : "English"}
                  </strong>
                  <p>
                    {copy("Phụ đề gốc sẽ hiển thị tại đây khi tích hợp dịch vụ giọng nói.", "Original captions will appear here when speech services are integrated.")}
                  </p>
                </div>
                <div>
                  <strong>
                    {languageDirection === "vi-en" ? "English" : copy("Tiếng Việt", "Vietnamese")}
                  </strong>
                  <p>
                    {copy("Bản dịch sẽ hiển thị tại đây khi tích hợp dịch vụ giọng nói.", "Translated captions will appear here when speech services are integrated.")}
                  </p>
                </div>
              </div>
            </section>
          )}
        </div>

        <aside className={styles.sidePanel}>
          <div className={styles.sidePanelHeader}>
            <div>
              <span className={styles.eyebrow}>{copy("PHÒNG HỌC", "CLASSROOM")}</span>
              <h1>{session?.className || copy("Lớp học", "Class")}</h1>
            </div>
            <span className={styles.statusBadge}>
              <span className={styles.liveDot} />
              {session?.status === "live"
                ? copy("Đang diễn ra", "Live")
                : session?.status === "upcoming"
                  ? copy("Sắp diễn ra", "Upcoming")
                  : session?.status === "ended"
                    ? copy("Đã kết thúc", "Ended")
                    : copy("Đang tải", "Loading")}
            </span>
          </div>
          <button
            type="button"
            className={styles.micSetupButton}
            disabled={!sessionId || session?.status !== "live"}
            onClick={openRecordingRoom}
          >
            <Mic size={17} />
            {copy("Mở phòng thu âm bài giảng", "Open lecture recording room")}
          </button>
          <div className={styles.privacyNote}>
            <MicOff size={15} />
            {copy("Bật mic trong phòng thu để ghi lại lời giảng cho buổi học này.", "Turn on the microphone in the room to transcribe this lecture.")}
          </div>
          {material && (
            <div className={styles.materialInfo}>
              <Presentation size={17} />
              <span>{material.fileName}</span>
            </div>
          )}
        </aside>
      </section>

      <footer className={styles.controlBar}>
        <div className={styles.controlGroup}>
          <button
            type="button"
            className={styles.chatButton}
            onClick={() =>
              navigate(
                `/giangvien/classroom/${encodeURIComponent(sessionId || "")}/chat`,
              )
            }
            aria-label={copy("Mở chat của buổi học", "Open session chat")}
          >
            <MessageSquareText size={19} />
            <span>{copy("Chat", "Chat")}</span>
          </button>
          <button
            type="button"
            className={styles.controlButton}
            disabled={!sessionId || session?.status !== "live"}
            onClick={openRecordingRoom}
            aria-label={copy("Microphone", "Microphone")}
          >
            <Mic size={20} />
            <span>Mic</span>
          </button>
        </div>
        <div className={styles.controlDivider} />
        <div className={styles.controlGroup}>
          <div className={styles.statItem}>
            <Users size={20} />
            <span className={styles.statValue}>
              {session?.studentCount ?? 0}
            </span>
            <span>{copy("Sinh viên", "Students")}</span>
          </div>
          <div className={styles.statItem}>
            <MessageSquareText size={20} />
            <span className={styles.statValue}>
              {session?.totalQuestions ?? 0}
            </span>
            <span>{copy("Câu hỏi", "Questions")}</span>
          </div>
          <div className={styles.statItem}>
            <CircleHelp size={20} />
            <span className={styles.statValue}>
              {session?.unansweredQuestions ?? 0}
            </span>
            <span>{copy("Chưa trả lời", "Unanswered")}</span>
          </div>
        </div>
        <div className={styles.controlDivider} />
        <div className={styles.controlGroup}>
          <div className={styles.exitContainer}>
            <button
              type="button"
              className={styles.exitButton}
              onClick={() => setShowExitMenu((visible) => !visible)}
              aria-expanded={showExitMenu}
            >
              {copy("Thoát", "Exit")} <ChevronDown size={15} />
            </button>
            {showExitMenu && (
              <div className={styles.exitMenu}>
                <button
                  type="button"
                  onClick={() => void handleEndSession()}
                  disabled={isEndingSession}
                >
                  {isEndingSession ? (
                    <Loader2 size={16} className={styles.spinner} />
                  ) : (
                    <X size={16} />
                  )}
                  {copy("Kết thúc lớp học", "End class")}
                </button>
                <button
                  type="button"
                  onClick={() =>
                    navigate(
                      `/giangvien/classroom/${encodeURIComponent(sessionId || "")}`,
                    )
                  }
                >
                  <ArrowLeft size={16} />
                  {copy("Rời khỏi lớp học", "Leave class")}
                </button>
              </div>
            )}
          </div>
        </div>
      </footer>

    </main>
  );
}
