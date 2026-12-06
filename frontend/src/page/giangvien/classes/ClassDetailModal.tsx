"use client";

import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { Copy, LogIn, UserPlus, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { studentJoinPath } from "@/lib/class-join";
import { getLecturerClassDetail, uploadClassMaterial, type LecturerClassDetail } from "@/services/class-timetable.service";
import { useAppLanguage, type AppLanguage } from "@/lib/language";
import LessonMaterials from "@/components/learning/LessonMaterials";
import EditClassModal from "./EditClassModal";
import ClassRosterManager from "./ClassRosterManager";
import styles from "./class.module.css";
import detailStyles from "./class-detail.module.css";

const COPY = {
  vi: {
    title: "Chi tiết lớp học",
    addStudents: "Thêm sinh viên",
    enterClassroom: "Vào lớp",
    studentCount: (count: number | undefined) => `Sĩ số: ${count ?? "—"} sinh viên`,
    close: "Đóng",
    loadError: "Không thể tải chi tiết lớp học.",
    retry: "Thử lại",
    loading: "Đang tải chi tiết lớp học...",
    edit: "Chỉnh sửa lớp",
    qrTitle: "Mã QR tham gia lớp",
    joinCode: "Mã tham gia",
    joinLink: "Liên kết tham gia",
    copyLink: "Sao chép liên kết",
    copyCode: "Sao chép mã lớp",
    codeCopied: "Đã sao chép mã lớp.",
    copyCodeError: "Không thể sao chép mã lớp.",
    linkCopied: "Đã sao chép liên kết tham gia lớp.",
    copyLinkError: "Không thể sao chép. Bạn có thể sao chép trực tiếp từ liên kết.",
    classId: "ID lớp",
    qrHint: "Sinh viên quét mã bằng điện thoại, đăng nhập và xác nhận tham gia lớp.",
    qrLocalWarning: "Địa chỉ localhost không truy cập được từ điện thoại khác. Hãy mở ClassBridge bằng địa chỉ mà điện thoại truy cập được.",
    uploadClass: "Tải bài giảng lên cho lớp",
    uploadSession: "Tải bài giảng lên cho buổi học",
    uploading: "Đang tải bài giảng...",
    uploadSuccess: "Đã tải bài giảng lên.",
    uploadError: "Không thể tải bài giảng lên. Vui lòng thử lại.",
    invalidFile: "Chỉ hỗ trợ file PDF, PowerPoint, Word, ODT hoặc ODP.",
    emptyFile: "File tải lên đang trống.",
    largeFile: "Dung lượng file tối đa là 20 MB.",
    sessionFiles: "Bài giảng của buổi học",
    noSessionFiles: "Chưa có bài giảng cho buổi học này.",
    classInfo: "Thông tin lớp và môn học",
    classCode: "Mã lớp",
    className: "Tên lớp",
    courseName: "Tên môn",
    department: "Khoa / bộ môn",
    courseType: "Loại môn",
    semester: "Học kỳ",
    academicYear: "Năm học",
    status: "Trạng thái",
    created: "Ngày tạo",
    updated: "Cập nhật",
    classDescription: "Mô tả lớp",
    courseDescription: "Mô tả môn học",
    schedules: (count: number) => `Thời khóa biểu (${count})`,
    noSchedules: "Chưa có lịch học.",
    type: "Loại",
    start: "Bắt đầu",
    end: "Kết thúc",
    room: "Phòng",
    location: "Địa điểm",
    recurrence: "Lặp lại",
    meetingLink: "Liên kết họp",
    description: "Mô tả",
    sessions: (count: number) => `Buổi học (${count})`,
    noSessions: "Chưa có buổi học.",
    linkedSchedule: "Lịch liên kết",
    mode: "Hình thức",
    actualStart: "Bắt đầu thực tế",
    actualEnd: "Kết thúc thực tế",
    participants: "Lượt sinh viên tham gia",
    questions: "Câu hỏi",
    unanswered: "Chưa trả lời",
    slides: (count: number) => `Trang chiếu (${count})`,
    noSlides: "Chưa có trang chiếu.",
    session: "Buổi học",
    slideNumber: "Số trang",
    extractedText: "Nội dung trích xuất",
    transcripts: (count: number) => `Phụ đề và bản dịch (${count})`,
    noTranscripts: "Chưa có phụ đề hoặc bản ghi.",
    segment: (number: number) => `đoạn ${number}`,
    language: "Ngôn ngữ",
    source: "Nguồn",
    startSeconds: "Thời điểm bắt đầu (giây)",
    endSeconds: "Thời điểm kết thúc (giây)",
    originalText: "Nội dung gốc",
    translation: "Bản dịch",
    summaries: (count: number) => `Tóm tắt buổi học (${count})`,
    summaryTitle: "Tóm tắt buổi học",
    noSummaries: "Chưa có tóm tắt.",
    generatedStatus: "Trạng thái tạo",
    overview: "Tổng quan",
    lectureStructure: "Cấu trúc bài giảng",
    keyConcepts: "Khái niệm chính",
    vocabulary: "Từ vựng",
    examples: "Ví dụ",
    takeaways: "Điểm cần nhớ",
    clarification: "Nội dung cần làm rõ",
    questionsAndAnswers: (count: number) => `Câu hỏi và trả lời (${count})`,
    noQuestions: "Chưa có câu hỏi.",
    anonymous: "Ẩn danh",
    sentAt: "Thời gian gửi",
    slide: "Trang chiếu",
    question: "Câu hỏi",
    topic: "Chủ đề",
    groupSummary: "Tóm tắt nhóm câu hỏi",
    answerEn: "Trả lời (EN)",
    answerVi: "Trả lời (VI)",
    answerSource: "Nguồn trả lời",
    answeredAt: "Thời gian trả lời",
    quickChecks: (count: number) => `Kiểm tra nhanh (${count})`,
    noQuickChecks: "Chưa có câu hỏi kiểm tra nhanh.",
    questionType: "Loại câu hỏi",
    published: "Đã công bố",
    timeLimit: "Giới hạn thời gian (giây)",
    responseCount: "Đã trả lời",
    correctCount: "Trả lời đúng",
    openedAt: "Thời gian mở",
    closedAt: "Thời gian đóng",
    options: "Lựa chọn",
    payload: "Dữ liệu câu hỏi",
    members: (count: number) => `Thành viên đã tham gia lớp (${count})`,
    noMembers: "Chưa có thành viên.",
    joinedAt: "Ngày tham gia",
    joinedVia: "Tham gia qua",
    files: (count: number) => `Tài liệu (${count})`,
    noFiles: "Chưa có tài liệu được chia sẻ hoặc tải lên.",
    visibility: "Phạm vi",
    fileSize: (size: number) => `${size.toLocaleString("vi-VN")} byte`,
    fileSizeLabel: "Kích thước",
    uploadedAt: "Ngày tải lên",
    yes: "Có",
    no: "Không",
    page: (number: number) => `Trang ${number}`,
  },
  en: {
    title: "Class details",
    addStudents: "Add students",
    enterClassroom: "Enter classroom",
    studentCount: (count: number | undefined) => `Class size: ${count ?? "—"} ${count === 1 ? "student" : "students"}`,
    close: "Close",
    loadError: "Could not load class details.",
    retry: "Try again",
    loading: "Loading class details...",
    edit: "Edit class",
    qrTitle: "Class join QR code",
    joinCode: "Join code",
    joinLink: "Join link",
    copyLink: "Copy link",
    copyCode: "Copy class code",
    codeCopied: "Class code copied.",
    copyCodeError: "Could not copy the class code.",
    linkCopied: "Class join link copied.",
    copyLinkError: "Could not copy. You can copy the link directly.",
    classId: "Class ID",
    qrHint: "Students scan the code, sign in and confirm to join the class.",
    qrLocalWarning: "A localhost address cannot be accessed from another phone. Open ClassBridge using an address reachable by the phone.",
    uploadClass: "Upload lecture material for the class",
    uploadSession: "Upload lecture material for this session",
    uploading: "Uploading material...",
    uploadSuccess: "Lecture material uploaded.",
    uploadError: "Could not upload lecture material. Please try again.",
    invalidFile: "Only PDF, PowerPoint, Word, ODT or ODP files are supported.",
    emptyFile: "The uploaded file is empty.",
    largeFile: "The maximum file size is 20 MB.",
    sessionFiles: "Session lecture materials",
    noSessionFiles: "No lecture materials for this session.",
    classInfo: "Class and course information",
    classCode: "Class code",
    className: "Class name",
    courseName: "Course name",
    department: "Department",
    courseType: "Course type",
    semester: "Semester",
    academicYear: "Academic year",
    status: "Status",
    created: "Created",
    updated: "Last updated",
    classDescription: "Class description",
    courseDescription: "Course description",
    schedules: (count: number) => `Schedules (${count})`,
    noSchedules: "No schedules.",
    type: "Type",
    start: "Start",
    end: "End",
    room: "Room",
    location: "Location",
    recurrence: "Recurrence",
    meetingLink: "Meeting link",
    description: "Description",
    sessions: (count: number) => `Sessions (${count})`,
    noSessions: "No sessions.",
    linkedSchedule: "Linked schedule",
    mode: "Mode",
    actualStart: "Actual start",
    actualEnd: "Actual end",
    participants: "Student participations",
    questions: "Questions",
    unanswered: "Unanswered",
    slides: (count: number) => `Slides (${count})`,
    noSlides: "No slides.",
    session: "Session",
    slideNumber: "Slide number",
    extractedText: "Extracted content",
    transcripts: (count: number) => `Transcripts and translations (${count})`,
    noTranscripts: "No transcripts.",
    segment: (number: number) => `segment ${number}`,
    language: "Language",
    source: "Source",
    startSeconds: "Start time (seconds)",
    endSeconds: "End time (seconds)",
    originalText: "Original text",
    translation: "Translation",
    summaries: (count: number) => `Lesson summaries (${count})`,
    summaryTitle: "Lesson summary",
    noSummaries: "No summaries.",
    generatedStatus: "Generation status",
    overview: "Overview",
    lectureStructure: "Lecture structure",
    keyConcepts: "Key concepts",
    vocabulary: "Vocabulary",
    examples: "Examples",
    takeaways: "Key takeaways",
    clarification: "Further clarification",
    questionsAndAnswers: (count: number) => `Questions and answers (${count})`,
    noQuestions: "No questions.",
    anonymous: "Anonymous",
    sentAt: "Submitted",
    slide: "Slide",
    question: "Question",
    topic: "Topic",
    groupSummary: "Question group summary",
    answerEn: "Answer (EN)",
    answerVi: "Answer (VI)",
    answerSource: "Answer source",
    answeredAt: "Answered",
    quickChecks: (count: number) => `Quick checks (${count})`,
    noQuickChecks: "No quick-check questions.",
    questionType: "Question type",
    published: "Published",
    timeLimit: "Time limit (seconds)",
    responseCount: "Responses",
    correctCount: "Correct responses",
    openedAt: "Opened",
    closedAt: "Closed",
    options: "Options",
    payload: "Question data",
    members: (count: number) => `Students who joined the class (${count})`,
    noMembers: "No members.",
    joinedAt: "Joined",
    joinedVia: "Joined via",
    files: (count: number) => `Files (${count})`,
    noFiles: "No shared or uploaded files.",
    visibility: "Visibility",
    fileSize: (size: number) => `${size.toLocaleString("en-US")} bytes`,
    fileSizeLabel: "File size",
    uploadedAt: "Uploaded",
    yes: "Yes",
    no: "No",
    page: (number: number) => `Slide ${number}`,
  },
} as const;

const LABELS: Record<AppLanguage, Record<string, string>> = {
  vi: {
    ACTIVE: "Đang hoạt động", INACTIVE: "Ngừng hoạt động", ARCHIVED: "Đã lưu trữ",
    REMOVED: "Đã rời lớp", SCHEDULED: "Đã lên lịch", COMPLETED: "Hoàn thành",
    CANCELLED: "Đã hủy", LIVE: "Đang diễn ra", ENDED: "Đã kết thúc",
    ONLINE: "Trực tuyến", OFFLINE: "Trực tiếp", CLASS: "Lớp học",
    OTHER: "Khác", LECTURE: "Bài giảng",
    SLIDE: "Trang chiếu", AUDIO: "Âm thanh", TRANSCRIPT: "Phụ đề",
    SUMMARY_EXPORT: "Bản tóm tắt", PRIVATE: "Riêng tư", PUBLIC: "Công khai",
    CODE: "Mã lớp", QR: "Mã QR", ADMIN: "Quản trị", IMPORT: "Nhập danh sách",
    LEC: "Lý thuyết", LAB: "Thực hành", PRJ: "Đồ án",
    PENDING: "Chờ xử lý", PROCESSING: "Đang xử lý", FAILED: "Thất bại",
    STT: "Nhận dạng giọng nói", MANUAL: "Thủ công", IMPORTED: "Đã nhập",
    LECTURER: "Giảng viên", CHATBOT_ESCALATION: "Chuyển từ chatbot",
    EN: "Tiếng Anh", VI: "Tiếng Việt", MIXED: "Song ngữ",
  },
  en: {
    ACTIVE: "Active", INACTIVE: "Inactive", ARCHIVED: "Archived",
    REMOVED: "Removed", SCHEDULED: "Scheduled", COMPLETED: "Completed",
    CANCELLED: "Cancelled", LIVE: "Live", ENDED: "Ended",
    ONLINE: "Online", OFFLINE: "In person", CLASS: "Class",
    OTHER: "Other", LECTURE: "Lecture",
    SLIDE: "Slide", AUDIO: "Audio", TRANSCRIPT: "Transcript",
    SUMMARY_EXPORT: "Summary", PRIVATE: "Private", PUBLIC: "Public",
    CODE: "Class code", QR: "QR code", ADMIN: "Admin", IMPORT: "Import",
    LEC: "Lecture", LAB: "Lab", PRJ: "Project",
    PENDING: "Pending", PROCESSING: "Processing", FAILED: "Failed",
    STT: "Speech recognition", MANUAL: "Manual", IMPORTED: "Imported",
    LECTURER: "Lecturer", CHATBOT_ESCALATION: "Chatbot escalation",
    EN: "English", VI: "Vietnamese", MIXED: "Bilingual",
  },
};
const text = (value: string | null | undefined) => value || "—";
const jsonText = (value: unknown) =>
  value == null ? "—" : typeof value === "string" ? value : JSON.stringify(value, null, 2) ?? "—";

function Field({ name, value }: { name: string; value: string | number }) {
  return <div><dt>{name}</dt><dd>{value}</dd></div>;
}

function SessionFocus({sessionId}: {sessionId:string}) {
  const [open,setOpen] = useState(false);
  const language = useAppLanguage();
  return open ? <LessonMaterials teacher sessionId={sessionId}/> : <button type="button" onClick={()=>setOpen(true)}>{language==="vi"?"Xem và chỉnh sửa":"View and edit"}</button>;
}

export default function ClassDetailModal({ classId, studentCount, onClose, onSaved }: {
  classId: string; studentCount?: number; onClose: () => void; onSaved: () => void;
}) {
  const router = useRouter();
  const language = useAppLanguage();
  const t = COPY[language];
  const label = (value: string | null | undefined) =>
    value ? LABELS[language][value] || value : "—";
  const date = (value: string | null | undefined) =>
    value
      ? new Date(value).toLocaleString(language === "en" ? "en-US" : "vi-VN", {
          timeZone: "Asia/Ho_Chi_Minh",
        })
      : "—";
  const [detail, setDetail] = useState<LecturerClassDetail | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [editing, setEditing] = useState(false);
  const [rosterOpen, setRosterOpen] = useState(false);
  const rosterDialog = useRef<HTMLDialogElement>(null);
  const [origin, setOrigin] = useState("");
  const [copyStatus, setCopyStatus] = useState<{ value: string; kind: "code" | "link"; ok: boolean } | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState<{
    target: string; kind: "success" | "error" | "invalid" | "empty" | "large";
  } | null>(null);
  const [uploadTarget, setUploadTarget] = useState<string | null>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const joinUrl = detail && origin ? `${origin}${studentJoinPath(detail.class.classCode)}` : "";

  useEffect(() => {
    const previousFocus = document.activeElement as HTMLElement | null;
    closeRef.current?.focus();
    return () => previousFocus?.focus();
  }, []);

  useEffect(() => {
    let active = true;
    getLecturerClassDetail(classId).then((data) => {
      if (active) {
        setOrigin(window.location.origin);
        setDetail(data);
      }
    }).catch(() => {
      if (active) setError(true);
    });
    return () => { active = false; };
  }, [classId, attempt]);

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !editing && !rosterDialog.current?.open) onClose();
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [onClose, editing]);

  const copyJoinValue = async (value: string, kind: "code" | "link") => {
    try {
      await navigator.clipboard.writeText(value);
      setCopyStatus({ value, kind, ok: true });
    } catch {
      setCopyStatus({ value, kind, ok: false });
    }
  };

  const upload = async (event: ChangeEvent<HTMLInputElement>, sessionId?: string) => {
    const input = event.currentTarget;
    const file = input.files?.[0];
    input.value = "";
    if (!file || uploading) return;
    const target = sessionId ?? "class";
    setUploadMessage(null);
    if (!/\.(pdf|ppt|pptx|doc|docx|odt|odp)$/i.test(file.name)) {
      setUploadMessage({ target, kind: "invalid" });
      return;
    }
    if (!file.size) { setUploadMessage({ target, kind: "empty" }); return; }
    if (file.size > 20 * 1024 * 1024) { setUploadMessage({ target, kind: "large" }); return; }
    setUploadTarget(target);
    setUploading(true);
    try {
      await uploadClassMaterial(classId, file, sessionId);
      setUploadMessage({ target, kind: "success" });
      setError(false);
      setAttempt((n) => n + 1);
    } catch {
      setUploadMessage({ target, kind: "error" });
    } finally {
      setUploading(false);
    }
  };

  const fileInput = (title: string, sessionId?: string) => (
    <div>
    <label className={detailStyles.upload}>
      {title}
      <input type="file" accept=".pdf,.ppt,.pptx,.doc,.docx,.odt,.odp"
        disabled={uploading} onChange={(event) => void upload(event, sessionId)} />
    </label>
    {uploading && uploadTarget === (sessionId ?? "class") && <p role="status">{t.uploading}</p>}
    {uploadMessage?.target === (sessionId ?? "class") && <p role={uploadMessage.kind === "success" ? "status" : "alert"}>{
      uploadMessage.kind === "success" ? t.uploadSuccess :
      uploadMessage.kind === "invalid" ? t.invalidFile :
      uploadMessage.kind === "empty" ? t.emptyFile :
      uploadMessage.kind === "large" ? t.largeFile : t.uploadError
    }</p>}
    </div>
  );

  const enterClassroom = () => {
    const session = detail?.sessions.find((item) => item.status.toUpperCase() === "LIVE")
      ?? detail?.sessions.find((item) => item.status.toUpperCase() === "SCHEDULED");
    if (!session) {
      router.push("/giangvien/classroom");
      return;
    }
    if (session.status.toUpperCase() !== "LIVE") {
      router.push("/giangvien/classroom/" + encodeURIComponent(session.id));
      return;
    }
    router.push("/room?session=" + encodeURIComponent(session.id));
  };

  return (
    <>
    <div className={styles.modalOverlay}>
      <div className={`${styles.modalContent} ${detailStyles.modal}`} role="dialog" aria-modal="true" aria-labelledby="class-detail-title">
        <div className={styles.modalHeader}>
          <h2 id="class-detail-title">{t.title}</h2>
          <button ref={closeRef} type="button" className={styles.closeModalBtn} onClick={onClose} aria-label={t.close}><X size={18} /></button>
        </div>
        {detail && !error && (
          <div className={detailStyles.rosterActions}>
            <span aria-live="polite">{t.studentCount(studentCount)}</span>
            <div className={detailStyles.classroomActions}>
              <button type="button" className={styles.btnPrimary} onClick={enterClassroom}>
                <LogIn size={16} aria-hidden="true" /> {t.enterClassroom}
              </button>
              <button type="button" className={styles.btnPrimary} aria-haspopup="dialog" onClick={() => {
                rosterDialog.current?.showModal();
                setRosterOpen(true);
              }}>
                <UserPlus size={16} aria-hidden="true" /> {t.addStudents}
              </button>
            </div>
          </div>
        )}
        <div className={detailStyles.body}>
          {error ? (
            <div role="alert">{t.loadError}{" "}
              <button type="button" onClick={() => { setError(false); setAttempt((n) => n + 1); }}>{t.retry}</button>
            </div>
          ) : !detail ? <p>{t.loading}</p> : (
            <>
              {joinUrl && (
                <section className={detailStyles.qrSection}>
                  <h3>{t.qrTitle}</h3>
                  <QRCodeSVG value={joinUrl} size={180} marginSize={4} title={t.qrTitle} />
                  <dl className={detailStyles.joinDetails}>
                    <div>
                      <dt>{t.joinCode}</dt>
                      <dd className={detailStyles.joinLink}>
                        <span>{detail.class.classCode}</span>
                        <button type="button" className={detailStyles.copyButton} aria-label={t.copyCode} title={t.copyCode}
                          onClick={() => void copyJoinValue(detail.class.classCode, "code")}>
                          <Copy size={14} aria-hidden="true" />
                        </button>
                      </dd>
                      <p role="status">{copyStatus?.kind === "code" && copyStatus.value === detail.class.classCode &&
                        (copyStatus.ok ? t.codeCopied : t.copyCodeError)}</p>
                    </div>
                    <div>
                      <dt>{t.joinLink}</dt>
                      <dd className={detailStyles.joinLink}>
                        <a href={joinUrl}>{joinUrl}</a>
                        <button type="button" className={detailStyles.copyButton} onClick={() => void copyJoinValue(joinUrl, "link")} aria-label={t.copyLink} title={t.copyLink}>
                          <Copy size={14} aria-hidden="true" />
                        </button>
                      </dd>
                      <p role="status">
                        {copyStatus?.kind === "link" && copyStatus.value === joinUrl && (copyStatus.ok ? t.linkCopied : t.copyLinkError)}
                      </p>
                    </div>
                    <Field name={t.classId} value={classId} />
                  </dl>
                  <p>{t.qrHint}</p>
                  {["localhost", "127.0.0.1", "[::1]"].includes(new URL(origin).hostname) && (
                    <p role="status">{t.qrLocalWarning}</p>
                  )}
                </section>
              )}
              <section>
                <h3>{t.classInfo}</h3>
                <button type="button" onClick={() => setEditing(true)}>{t.edit}</button>
                <dl className={detailStyles.grid}>
                  <Field name={t.classCode} value={text(detail.class.courseCode || detail.class.name)} />
                  <Field name={t.className} value={detail.class.name} />
                  <Field name={t.courseName} value={text(detail.class.courseName)} />
                  <Field name={t.department} value={text(detail.class.courseDepartment)} />
                  <Field name={t.courseType} value={detail.class.courseType === "OTHER" ? text(detail.class.customCourseType) : label(detail.class.courseType)} />
                  <Field name={t.semester} value={text(detail.class.semester)} />
                  <Field name={t.academicYear} value={text(detail.class.academicYear)} />
                  <Field name={t.status} value={label(detail.class.status)} />
                  <Field name={t.created} value={date(detail.class.createdAt)} />
                  <Field name={t.updated} value={date(detail.class.updatedAt)} />
                  <Field name={t.classDescription} value={text(detail.class.description)} />
                  <Field name={t.courseDescription} value={text(detail.class.courseDescription)} />
                </dl>
              </section>
              <section>
                <h3>{t.schedules(detail.schedules.length)}</h3>
                {!detail.schedules.length && <p>{t.noSchedules}</p>}
                {detail.schedules.map((item) => (
                  <article className={detailStyles.card} key={item.id}>
                    <strong>{item.title}</strong>
                    <dl className={detailStyles.grid}>
                      <Field name={t.type} value={label(item.type)} /><Field name={t.status} value={label(item.status)} />
                      <Field name={t.start} value={date(item.startTime)} /><Field name={t.end} value={date(item.endTime)} />
                      <Field name={t.room} value={text(item.room)} /><Field name={t.location} value={text(item.location)} />
                      <Field name={t.recurrence} value={text(item.recurrence)} /><Field name={t.meetingLink} value={text(item.meetingUrl)} />
                      <Field name={t.description} value={text(item.description)} />
                    </dl>
                  </article>
                ))}
              </section>
              <section>
                <h3>{t.sessions(detail.sessions.length)}</h3>
                {!detail.sessions.length && <p>{t.noSessions}</p>}
                {detail.sessions.map((item) => (
                  <article className={detailStyles.card} key={item.id}>
                    <strong>{item.title}</strong>
                    <dl className={detailStyles.grid}>
                      <Field name={t.linkedSchedule} value={detail.schedules.find((s) => s.id === item.scheduleId)?.title || "—"} />
                      <Field name={t.status} value={label(item.status)} /><Field name={t.mode} value={label(item.mode)} />
                      <Field name={t.actualStart} value={date(item.startedAt)} /><Field name={t.actualEnd} value={date(item.endedAt)} />
                      <Field name={t.participants} value={item.studentCount} />
                      <Field name={t.questions} value={item.questionCount} /><Field name={t.unanswered} value={item.unansweredCount} />
                      <Field name={t.created} value={date(item.createdAt)} /><Field name={t.description} value={text(item.description)} />
                    </dl>
                    <h4>{t.sessionFiles}</h4>
                    {detail.files.filter((file) => file.sessionId === item.id && (file.category === "LECTURE" || file.category === "SLIDE")).length === 0
                      ? <p>{t.noSessionFiles}</p>
                      : <ul>{detail.files.filter((file) => file.sessionId === item.id && (file.category === "LECTURE" || file.category === "SLIDE")).map((file) => (
                        <li key={file.id}>{file.originalName || file.name}</li>
                      ))}</ul>}
                    {fileInput(t.uploadSession, item.id)}
                  </article>
                ))}
              </section>
              <section>
                <h3>{t.slides(detail.slides.length)}</h3>
                {!detail.slides.length && <p>{t.noSlides}</p>}
                {detail.slides.map((item) => (
                  <article className={detailStyles.card} key={item.id}>
                    <strong>{item.title || t.page(item.slideNumber)}</strong>
                    <dl className={detailStyles.grid}>
                      <Field name={t.session} value={detail.sessions.find((session) => session.id === item.sessionId)?.title || "—"} />
                      <Field name={t.slideNumber} value={item.slideNumber} />
                      <Field name={t.created} value={date(item.createdAt)} />
                      <Field name={t.extractedText} value={text(item.extractedText)} />
                    </dl>
                  </article>
                ))}
              </section>
              <section>
                <h3>{t.transcripts(detail.transcripts.length)}</h3>
                {!detail.transcripts.length && <p>{t.noTranscripts}</p>}
                {detail.transcripts.map((item) => (
                  <article className={detailStyles.card} key={item.id}>
                    <strong>{detail.sessions.find((session) => session.id === item.sessionId)?.title || t.session} — {t.segment(item.chunkIndex + 1)}</strong>
                    <dl className={detailStyles.grid}>
                      <Field name={t.language} value={label(item.language)} />
                      <Field name={t.source} value={label(item.sourceType)} />
                      <Field name={t.startSeconds} value={item.startSeconds == null ? "—" : String(item.startSeconds)} />
                      <Field name={t.endSeconds} value={item.endSeconds == null ? "—" : String(item.endSeconds)} />
                      <Field name={t.originalText} value={item.originalText} />
                      <Field name={t.translation} value={jsonText(item.translations)} />
                    </dl>
                  </article>
                ))}
              </section>
              <section>
                <h3>{language === "vi" ? "Trọng tâm bài giảng" : "Lesson highlights"}</h3>
                {detail.sessions.map(session => <details key={session.id}>
                  <summary>{session.title}</summary>
                  <SessionFocus sessionId={session.id}/>
                </details>)}
              </section>
              <section>
                <h3>{t.questionsAndAnswers(detail.questions.length)}</h3>
                {!detail.questions.length && <p>{t.noQuestions}</p>}
                {detail.questions.map((item) => (
                  <article className={detailStyles.card} key={item.id}>
                    <strong>{item.groupTitle || item.topicLabel || t.question}</strong>
                    <dl className={detailStyles.grid}>
                      <Field name={t.session} value={item.sessionTitle} />
                      <Field name={t.status} value={label(item.status)} />
                      <Field name={t.language} value={label(item.language)} />
                      <Field name={t.anonymous} value={item.isAnonymous ? t.yes : t.no} />
                      <Field name={t.sentAt} value={date(item.createdAt)} />
                      <Field name={t.slide} value={item.slideNumber == null ? "—" : `${item.slideNumber}${item.slideTitle ? ` — ${item.slideTitle}` : ""}`} />
                      <Field name={t.question} value={item.originalText} />
                      <Field name={t.translation} value={text(item.translatedText)} />
                      <Field name={t.topic} value={text(item.topicLabel)} />
                      <Field name={t.groupSummary} value={text(item.groupSummary)} />
                      <Field name={t.answerEn} value={text(item.answerEn)} />
                      <Field name={t.answerVi} value={text(item.answerVi)} />
                      <Field name={t.answerSource} value={label(item.answerSource)} />
                      <Field name={t.answeredAt} value={date(item.answeredAt)} />
                    </dl>
                  </article>
                ))}
              </section>
              <section>
                <h3>{t.quickChecks(detail.quickQuestions.length)}</h3>
                {!detail.quickQuestions.length && <p>{t.noQuickChecks}</p>}
                {detail.quickQuestions.map((item) => (
                  <article className={detailStyles.card} key={item.id}>
                    <strong>{item.questionText}</strong>
                    <dl className={detailStyles.grid}>
                      <Field name={t.session} value={item.sessionTitle} />
                      <Field name={t.questionType} value={label(item.questionType)} />
                      <Field name={t.published} value={item.isPublished ? t.yes : t.no} />
                      <Field name={t.timeLimit} value={item.timeLimitSeconds ?? "—"} />
                      <Field name={t.responseCount} value={item.responseCount} />
                      <Field name={t.correctCount} value={item.correctCount} />
                      <Field name={t.openedAt} value={date(item.openedAt)} />
                      <Field name={t.closedAt} value={date(item.closedAt)} />
                      <Field name={t.options} value={jsonText(item.options)} />
                      <Field name={t.payload} value={jsonText(item.payload)} />
                    </dl>
                  </article>
                ))}
              </section>
              <section>
                <h3>{t.members(detail.members.length)}</h3>
                {!detail.members.length && <p>{t.noMembers}</p>}
                {detail.members.map((item) => (
                  <article className={detailStyles.card} key={item.code}>
                    <strong>{item.name} — {item.code}</strong>
                    <dl className={detailStyles.grid}>
                      <Field name={t.status} value={label(item.status)} /><Field name={t.joinedAt} value={date(item.joinedAt)} />
                      <Field name={t.joinedVia} value={label(item.joinedVia)} />
                    </dl>
                  </article>
                ))}
              </section>
              <section>
                <h3>{t.files(detail.files.length)}</h3>
                {fileInput(t.uploadClass)}
                {!detail.files.length && <p>{t.noFiles}</p>}
                {detail.files.map((item) => (
                  <article className={detailStyles.card} key={item.id}>
                    <strong>{item.originalName || item.name}</strong>
                    <dl className={detailStyles.grid}>
                      <Field name={t.type} value={label(item.category)} /><Field name={t.visibility} value={label(item.visibility)} />
                      <Field name={t.session} value={detail.sessions.find((s) => s.id === item.sessionId)?.title || "—"} />
                      <Field name={t.fileSizeLabel} value={item.size == null ? "—" : t.fileSize(item.size)} />
                      <Field name={t.uploadedAt} value={date(item.uploadedAt)} />
                    </dl>
                  </article>
                ))}
              </section>
            </>
          )}
        </div>
      </div>
    </div>
    <dialog ref={rosterDialog} className={detailStyles.rosterDialog} aria-labelledby="roster-dialog-title"
      onClose={() => setRosterOpen(false)}>
      <div className={styles.modalHeader}>
        <h2 id="roster-dialog-title">{t.addStudents}</h2>
        <button type="button" className={styles.closeModalBtn} onClick={() => rosterDialog.current?.close()} aria-label={t.close}>
          <X size={18} />
        </button>
      </div>
      {rosterOpen && detail && (
        <div className={detailStyles.rosterBody}>
          <ClassRosterManager classId={classId} onStudentsChanged={onSaved} />
          {detail.members.length > 0 && (
            <details className={detailStyles.joinedMembers}>
              <summary>{t.members(detail.members.length)}</summary>
              {detail.members.map((item) => (
                <article className={detailStyles.card} key={item.code}>
                  <strong>{item.name} — {item.code}</strong>
                  <dl className={detailStyles.grid}>
                    <Field name={t.status} value={label(item.status)} />
                    <Field name={t.joinedAt} value={date(item.joinedAt)} />
                    <Field name={t.joinedVia} value={label(item.joinedVia)} />
                  </dl>
                </article>
              ))}
            </details>
          )}
        </div>
      )}
    </dialog>
    {editing && <EditClassModal
      classItem={{ id: classId }}
      onClose={() => setEditing(false)}
      onSaved={() => { setError(false); setAttempt((n) => n + 1); onSaved(); }}
    />}
    </>
  );
}
