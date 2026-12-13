"use client";

import { confirmDialog, notify } from "@/lib/notify";
import { useEffect, useRef, useState } from "react";
import axios from "axios";
import { useRouter } from "next/navigation";
import {
  BookOpen,
  Search,
  Plus,
  Edit,
  Trash2,
  Eye,
  FileSpreadsheet,
  Download,
  ImageIcon,
  Upload,
  MoreVertical,
} from "lucide-react";

import { useAppLanguage } from "@/lib/language";
import * as XLSX from "xlsx";
import api from "../../../services/api";
import authService from "@/services/auth.service";
import { listLecturerClasses } from "@/services/class-timetable.service";
import styles from "./class.module.css";
import AddClassModal, { downloadTemplate, type AddSource } from "./AddClassModal";
import ClassSessionsModal from "./ClassSessionsModal";
import ClassDetailModal from "./ClassDetailModal";
import EditClassModal from "./EditClassModal";
import type {
  ClassItem,
  ClassSessionItem,
} from "./classTypes";

const COPY = {
  vi: {
    title: "Lớp học",
    subtitle: "Quản lý các lớp học của bạn",
    export: "Xuất danh sách",
    addClass: "Thêm lớp",
    addManual: "Thêm lớp thủ công",
    addExcel: "Thêm lớp bằng file Excel / CSV",
    addImage: "Thêm lớp từ ảnh thời khóa biểu",
    template: "Tải file Excel mẫu",
    search: "Tìm kiếm tên lớp, mã lớp, mã môn...",
    searchLabel: "Tìm kiếm lớp",
    class: "Lớp",
    allClasses: "Tất cả lớp",
    filterAll: "Tất cả",
    selectAll: "Chọn tất cả lớp",
    classCode: "Mã lớp",
    className: "Tên môn học",
    schedule: "Thời gian",
    size: "Sĩ số",
    hours: "Tiến độ buổi học",
    actions: "Thao tác",
    loading: "Đang tải danh sách lớp...",
    loadError: "Máy chủ không trả về danh sách lớp.",
    classConnectionError: "Không kết nối được với API danh sách lớp.",
    classAccessError: "Tài khoản hiện tại không có quyền xem danh sách lớp.",
    classSessionError: "Phiên đăng nhập không còn hợp lệ.",
    retry: "Tải lại",
    signInAgain: "Đăng nhập lại",
    empty: "Chưa có lớp học nào.",
    hoursUnit: "giờ",
    selectClass: "Chọn lớp",
    details: "Xem chi tiết",
    edit: "Chỉnh sửa",
    scheduleMaterials: "Lịch học & bài giảng",
    delete: "Xóa lớp",
    deleteSelected: (count: number) => `Xóa ${count} lớp đã chọn`,
    deletingSelected: "Đang xóa...",
    selectedCount: (count: number) => `${count} lớp đã chọn`,
    deleteSelectedConfirm: (count: number) => `Bạn có chắc chắn muốn xóa ${count} lớp đã chọn không?`,
    deleteSelectedSuccess: (count: number) => `Đã xóa ${count} lớp.`,
    deleteSelectedError: (deleted: number, failedCodes: string) =>
      deleted > 0
        ? `Đã xóa ${deleted} lớp. Không thể xóa các lớp: ${failedCodes}.`
        : `Không thể xóa các lớp: ${failedCodes}.`,
    templateError: "Không thể tải file mẫu. Vui lòng thử lại.",
    noExport: "Không có lớp nào để xuất.",
    importError: "Không thể nhập file Excel. Hãy dùng file mẫu của hệ thống.",
    deleteConfirm: "Bạn có chắc chắn muốn xóa lớp học này không?",
    deleteError: "Không thể xóa lớp học. Vui lòng thử lại.",
    required: "Vui lòng điền đầy đủ thông tin bắt buộc (Mã môn học, Tên môn học, Số giờ học)!",
    updated: "Đã cập nhật lớp học.",
    missingClassId: "Đã tạo lớp học nhưng máy chủ không trả mã lớp để tải bài giảng lên. Bạn có thể tải file trong mục Lịch học & bài giảng.",
    uploadFailure: "Đã tạo lớp học, nhưng chưa tải được bài giảng cho: ",
    uploadLater: ". Bạn có thể tải lại trong mục Lịch học & bài giảng.",
    importSuccess: "Đã thêm lớp học và tải bài giảng lên.",
    sessionsFailure: "Đã tạo lớp học nhưng không thể tải danh sách buổi học để gắn bài giảng. Hãy tải file trong mục Lịch học & bài giảng.",
    created: "Đã thêm lớp học.",
    sessionListError: "Không thể tải danh sách buổi học.",
    slidesUploaded: "Đã tải bài giảng lên.",
    slideUploadError: "Không thể tải bài giảng lên.",
    sessionLabel: "Buổi",
    weekday: "Chủ nhật",
    noSchedule: "Chưa có lịch",
  },
  en: {
    title: "My Classes",
    subtitle: "Manage your classes",
    export: "Export list",
    addClass: "Add class",
    addManual: "Add class manually",
    addExcel: "Import classes from Excel / CSV",
    addImage: "Add classes from a timetable image",
    template: "Download Excel template",
    search: "Search class, class code, or course code...",
    searchLabel: "Search classes",
    class: "Class",
    allClasses: "All classes",
    filterAll: "All",
    selectAll: "Select all classes",
    classCode: "Class code",
    className: "Course name",
    schedule: "Schedule",
    size: "Students",
    hours: "Session progress",
    actions: "Actions",
    loading: "Loading classes...",
    loadError: "The server could not return the class list.",
    classConnectionError: "Could not connect to the class list API.",
    classAccessError: "This account does not have access to the class list.",
    classSessionError: "Your sign-in session is no longer valid.",
    retry: "Try again",
    signInAgain: "Sign in again",
    empty: "No classes yet.",
    hoursUnit: "hours",
    selectClass: "Select class",
    details: "View details",
    edit: "Edit",
    scheduleMaterials: "Schedule & lecture materials",
    delete: "Delete class",
    deleteSelected: (count: number) => `Delete ${count} selected classes`,
    deletingSelected: "Deleting...",
    selectedCount: (count: number) => `${count} classes selected`,
    deleteSelectedConfirm: (count: number) => `Are you sure you want to delete ${count} selected classes?`,
    deleteSelectedSuccess: (count: number) => `Deleted ${count} classes.`,
    deleteSelectedError: (deleted: number, failedCodes: string) =>
      deleted > 0
        ? `Deleted ${deleted} classes. Could not delete: ${failedCodes}.`
        : `Could not delete: ${failedCodes}.`,
    templateError: "Could not download the template. Please try again.",
    noExport: "There are no classes to export.",
    importError: "Could not import the Excel file. Please use the provided template.",
    deleteConfirm: "Are you sure you want to delete this class?",
    deleteError: "Could not delete the class. Please try again.",
    required: "Fill in all required fields (course code, course name, and class hours).",
    updated: "Class updated.",
    missingClassId: "The class was created, but the server did not return its ID for uploading materials. You can upload files under Schedule & lecture materials.",
    uploadFailure: "Class created, but materials could not be uploaded for: ",
    uploadLater: ". You can retry under Schedule & lecture materials.",
    importSuccess: "Class and lecture materials added.",
    sessionsFailure: "Class created, but sessions could not be loaded for attaching materials. Upload them later under Schedule & lecture materials.",
    created: "Class added.",
    sessionListError: "Could not load class sessions.",
    slidesUploaded: "Lecture materials uploaded.",
    slideUploadError: "Could not upload lecture materials.",
    sessionLabel: "Session",
    weekday: "Sunday",
    noSchedule: "No schedule",
  },
} as const;

const WEEKDAYS_EN: Record<string, string> = {
  "Thứ 2": "Monday",
  "Thứ 3": "Tuesday",
  "Thứ 4": "Wednesday",
  "Thứ 5": "Thursday",
  "Thứ 6": "Friday",
  "Thứ 7": "Saturday",
  "Chủ nhật": "Sunday",
};

const NO_SCHEDULE_FILTER = "__no_schedule__";

const completionPercentage = (cls: ClassItem) =>
  ((cls.totalOccurrences ?? 0) > 0
    ? ((cls.elapsedOccurrences ?? 0) / (cls.totalOccurrences ?? 1)) * 100
    : 0
  ).toFixed(2);

const displayClassCode = (cls: ClassItem) => cls.courseCode?.trim() || cls.name;

type ClassListError = {
  message: "loadError" | "classConnectionError" | "classAccessError" | "classSessionError";
  status?: number;
};

function getClassListError(error: unknown): ClassListError {
  if (!axios.isAxiosError(error)) return { message: "loadError" };

  const status = error.response?.status;
  if (status === 401 || status === 422) return { message: "classSessionError", status };
  if (status === 403) return { message: "classAccessError", status };
  if (!status) return { message: "classConnectionError" };
  return { message: "loadError", status };
}

export default function ClassManagement() {
  const router = useRouter();
  const language = useAppLanguage();
  const t = COPY[language];
  const formatScheduleLabel = (value: string) =>
    language === "en"
      ? value.replace(/Thứ [2-7]|Chủ nhật/g, (day) => WEEKDAYS_EN[day] ?? day)
      : value;
  const [classes, setClasses] = useState<ClassItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<ClassListError | null>(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [searchQuery, setSearchQuery] = useState("");
  const [classCodeFilter, setClassCodeFilter] = useState("all");
  const [courseNameFilter, setCourseNameFilter] = useState("all");
  const [scheduleFilter, setScheduleFilter] = useState("all");
  const [studentCountFilter, setStudentCountFilter] = useState("all");
  const [progressFilter, setProgressFilter] = useState("all");
  const [selectedClassIds, setSelectedClassIds] = useState<string[]>([]);
  const [isDeletingSelected, setIsDeletingSelected] = useState(false);
  const [openActionsClassId, setOpenActionsClassId] = useState<string | null>(
    null,
  );
  const [openActionsPosition, setOpenActionsPosition] = useState<{
    top: number;
    right: number;
  } | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listLecturerClasses(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setClasses(data);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setLoadError(getClassListError(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [loadAttempt]);

  useEffect(() => {
    if (!openActionsClassId) return undefined;
    const closeOnOutsideClick = (event: PointerEvent) => {
      const target = event.target;
      if (
        target instanceof Element &&
        target.closest("[data-class-actions]")?.getAttribute("data-class-actions") !==
          openActionsClassId
      ) {
        setOpenActionsClassId(null);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpenActionsClassId(null);
    };
    document.addEventListener("pointerdown", closeOnOutsideClick);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutsideClick);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [openActionsClassId]);

  const filteredClasses = classes.filter((cls) => {
    const query = searchQuery.trim().toLowerCase();
    const matchesSearch =
      !query ||
      [cls.name, cls.courseName, displayClassCode(cls), cls.description].some((value) =>
        value?.toLowerCase().includes(query),
      );
    const courseName = cls.courseName || cls.name;
    const schedule = cls.classTime?.trim() || NO_SCHEDULE_FILTER;
    const studentCount = cls.studentCount ?? 0;
    const progress = completionPercentage(cls);
    return (
      matchesSearch &&
      (classCodeFilter === "all" || displayClassCode(cls) === classCodeFilter) &&
      (courseNameFilter === "all" || courseName === courseNameFilter) &&
      (scheduleFilter === "all" || schedule === scheduleFilter) &&
      (studentCountFilter === "all" || String(studentCount) === studentCountFilter) &&
      (progressFilter === "all" || progress === progressFilter)
    );
  });
  const classCodeOptions = Array.from(new Set(classes.map(displayClassCode)))
    .sort((left, right) => left.localeCompare(right));
  const courseNameOptions = Array.from(
    new Set(classes.map((cls) => cls.courseName || cls.name)),
  ).sort((left, right) => left.localeCompare(right));
  const scheduleOptions = Array.from(
    new Set(classes.map((cls) => cls.classTime?.trim() || NO_SCHEDULE_FILTER)),
  ).sort((left, right) => left.localeCompare(right));
  const studentCountOptions = Array.from(
    new Set(classes.map((cls) => cls.studentCount ?? 0)),
  ).sort((left, right) => left - right);
  const progressOptions = Array.from(
    new Set(classes.map((cls) => completionPercentage(cls))),
  ).sort((left, right) => Number(left) - Number(right));
  const [isAddMenuOpen, setIsAddMenuOpen] = useState(false);
  const addMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isAddMenuOpen) return;
    const closeOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !addMenuRef.current?.contains(event.target)) {
        setIsAddMenuOpen(false);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setIsAddMenuOpen(false);
      addMenuRef.current?.querySelector("button")?.focus();
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [isAddMenuOpen]);
  const [createSource, setCreateSource] = useState<AddSource | null>(null);

  // State cho Modal CRUD (Thêm / Chỉnh sửa)
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingClass, setEditingClass] = useState<ClassItem | null>(null);
  const [detailClassId, setDetailClassId] = useState<string | null>(null);
  const detailClass = classes.find((cls) => cls.id === detailClassId);

  // State cho modal buổi học & upload bài giảng
  const [sessionsModal, setSessionsModal] = useState<{
    open: boolean;
    classId: string;
    className: string;
  }>({ open: false, classId: "", className: "" });
  const [classSessions, setClassSessions] = useState<ClassSessionItem[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [uploadingScheduleId, setUploadingScheduleId] = useState<string | null>(
    null,
  );

  const toggleClassSelection = (classId: string) => {
    setSelectedClassIds((selected) =>
      selected.includes(classId)
        ? selected.filter((id) => id !== classId)
        : [...selected, classId],
    );
  };

  const handleDownloadTemplate = () => {
    downloadTemplate();
    setIsAddMenuOpen(false);
  };

  const handleExportClasses = () => {
    const rowsToExport = selectedClassIds.length
      ? classes.filter((cls) => selectedClassIds.includes(cls.id))
      : filteredClasses;
    if (!rowsToExport.length) {
      notify.info(t.noExport);
      return;
    }
    const rows = rowsToExport.map((cls) => ({
      [t.classCode]: displayClassCode(cls),
      [t.className]: cls.courseName,
      [t.size]: cls.studentCount ?? 0,
      [t.schedule]: cls.classTime ?? "",
      [t.hours]: `${completionPercentage(cls)}%`,
      [language === "vi" ? "Số giờ đã học" : "Hours completed"]: cls.hoursLearned ?? "",
      [language === "vi" ? "Tổng số giờ" : "Total hours"]: cls.hours ?? "",
      [language === "vi" ? "Thời gian bắt đầu" : "Start time"]: cls.startTime ?? "",
      [language === "vi" ? "Thời gian kết thúc" : "End time"]: cls.endTime ?? "",
      [language === "vi" ? "Thứ trong tuần" : "Weekday"]:
        language === "en" ? WEEKDAYS_EN[cls.weekday ?? ""] ?? cls.weekday ?? "" : cls.weekday ?? "",
    }));
    const sheet = XLSX.utils.json_to_sheet(rows);
    const workbook = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(workbook, sheet, language === "vi" ? "Danh sach lop" : "Class list");
    XLSX.writeFile(workbook, language === "vi" ? "danh_sach_lop.xlsx" : "class_list.xlsx");
  };

  const reloadClasses = () => {
    setLoading(true);
    setLoadError(null);
    setLoadAttempt((attempt) => attempt + 1);
  };

  const signInAgain = () => {
    authService.logout();
    router.replace("/login");
  };

  // Xử lý mở Modal chỉnh sửa
  const handleOpenEditModal = (cls: ClassItem) => {
    setEditingClass(cls);
    setIsModalOpen(true);
  };

  // Xử lý Xóa lớp học (gọi API)
  const handleDeleteClass = async (id: string) => {
    if (isDeletingSelected) return;
    if (!(await confirmDialog({ message: t.deleteConfirm, danger: true }))) return;
    try {
      await api.delete(`/auth/lecturer/classes/${id}`);
      setClasses((current) => current.filter((c) => c.id !== id));
      setSelectedClassIds((selected) => selected.filter((selectedId) => selectedId !== id));
    } catch {
      notify.error(t.deleteError);
    }
  };

  const handleDeleteSelectedClasses = async () => {
    const selectedClasses = classes.filter((cls) => selectedClassIds.includes(cls.id));
    if (!selectedClasses.length || isDeletingSelected) return;
    if (!(await confirmDialog({ message: t.deleteSelectedConfirm(selectedClasses.length), danger: true }))) return;

    setIsDeletingSelected(true);
    const results = await Promise.allSettled(
      selectedClasses.map((cls) =>
        Promise.resolve().then(() => api.delete(`/auth/lecturer/classes/${cls.id}`)),
      ),
    );
    setIsDeletingSelected(false);

    const deletedIds = results.flatMap((result, index) =>
      result.status === "fulfilled" ? [selectedClasses[index].id] : [],
    );
    const failedClasses = results.flatMap((result, index) =>
      result.status === "rejected" ? [selectedClasses[index]] : [],
    );

    setClasses((current) => current.filter((cls) => !deletedIds.includes(cls.id)));
    setSelectedClassIds(failedClasses.map((cls) => cls.id));

    if (failedClasses.length) {
      notify.error(
        t.deleteSelectedError(
          deletedIds.length,
          failedClasses.map(displayClassCode).join(", "),
        ),
      );
      return;
    }
    notify.success(t.deleteSelectedSuccess(deletedIds.length));
  };

  // ===== Lịch học & bài giảng theo buổi =====
  const openSessionsModal = async (cls: ClassItem) => {
    setSessionsModal({ open: true, classId: cls.id, className: `${displayClassCode(cls)} - ${cls.name}` });
    setClassSessions([]);
    setSessionsLoading(true);
    try {
      const { data } = await api.get(
        `/auth/lecturer/classes/${cls.id}/sessions`,
      );
      setClassSessions(data.sessions ?? []);
    } catch {
      notify.error(t.sessionListError);
    } finally {
      setSessionsLoading(false);
    }
  };

  const closeSessionsModal = () => {
    setSessionsModal({ open: false, classId: "", className: "" });
    setClassSessions([]);
  };

  const handleUploadSlides = async (
    scheduleId: string,
    event: React.ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    setUploadingScheduleId(scheduleId);
    try {
      const { data } = await api.post(
        `/auth/lecturer/classes/${sessionsModal.classId}/sessions/${scheduleId}/upload-slides`,
        form,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      const uploadMessage =
        data.slides > 0
          ? `${t.slidesUploaded} (${data.slides} ${language === "vi" ? "trang" : "pages"})`
          : t.slidesUploaded;
      notify.success(uploadMessage);
      setClassSessions((current) =>
        current.map((session) =>
          session.id === scheduleId ? { ...session, hasSlides: true } : session,
        ),
      );
    } catch (error) {
      const serverMessage = axios.isAxiosError<{ message?: string }>(error) ? error.response?.data?.message : undefined;
      notify.error(serverMessage ? `${t.slideUploadError} ${serverMessage}` : t.slideUploadError);
    } finally {
      setUploadingScheduleId(null);
      event.target.value = "";
    }
  };

  return (
    <div className={styles.container}>
      {/* Tiêu đề trang & Nút thêm lớp học (+) */}
      <div className={styles.pageHeader}>
        <div>
          <h1 className={styles.pageTitle}>{t.title}</h1>
          <p className={styles.subTitle}>{t.subtitle}</p>
        </div>
        <div className={styles.pageHeaderActions}>
          <button
            type="button"
            className={styles.exportButton}
            onClick={handleExportClasses}
          >
            <Download size={17} /> {t.export}
          </button>
          <div className={styles.addMenuWrap} ref={addMenuRef}>
            <button
              type="button"
              className={styles.addIconButton}
              aria-label={t.addClass}
              aria-haspopup="menu"
              aria-expanded={isAddMenuOpen}
              onClick={() => setIsAddMenuOpen((open) => !open)}
            >
              <Plus size={20} />
            </button>
            {isAddMenuOpen && (
              <div className={styles.addMenu} role="menu">
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setIsAddMenuOpen(false);
                    setCreateSource("manual");
                  }}
                >
                  <Plus size={16} /> {t.addManual}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setIsAddMenuOpen(false);
                    setCreateSource("file");
                  }}
                >
                  <FileSpreadsheet size={16} /> {t.addExcel}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setIsAddMenuOpen(false);
                    setCreateSource("image");
                  }}
                >
                  <ImageIcon size={16} /> {t.addImage}
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={handleDownloadTemplate}
                >
                  <Download size={16} /> {t.template}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <div className={styles.tableToolbar}>
        <label className={styles.tableSearch}>
          <Search size={17} aria-hidden="true" />
          <input
            type="search"
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
            placeholder={t.search}
            aria-label={t.searchLabel}
          />
        </label>
        <div className={styles.classFilters}>
          <label className={styles.classFilter}>
            <span>{t.classCode}</span>
            <select value={classCodeFilter} onChange={(event) => setClassCodeFilter(event.target.value)}>
              <option value="all">{t.filterAll}</option>
              {classCodeOptions.map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
          </label>
          <label className={styles.classFilter}>
            <span>{t.className}</span>
            <select value={courseNameFilter} onChange={(event) => setCourseNameFilter(event.target.value)}>
              <option value="all">{t.filterAll}</option>
              {courseNameOptions.map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
          </label>
          <label className={styles.classFilter}>
            <span>{t.schedule}</span>
            <select value={scheduleFilter} onChange={(event) => setScheduleFilter(event.target.value)}>
              <option value="all">{t.filterAll}</option>
              {scheduleOptions.map((value) => (
                <option key={value} value={value}>
                  {value === NO_SCHEDULE_FILTER ? t.noSchedule : formatScheduleLabel(value)}
                </option>
              ))}
            </select>
          </label>
          <label className={styles.classFilter}>
            <span>{t.size}</span>
            <select value={studentCountFilter} onChange={(event) => setStudentCountFilter(event.target.value)}>
              <option value="all">{t.filterAll}</option>
              {studentCountOptions.map((value) => <option key={value} value={value}>{value}</option>)}
            </select>
          </label>
          <label className={styles.classFilter}>
            <span>{t.hours}</span>
            <select value={progressFilter} onChange={(event) => setProgressFilter(event.target.value)}>
              <option value="all">{t.filterAll}</option>
              {progressOptions.map((value) => <option key={value} value={value}>{value}%</option>)}
            </select>
          </label>
        </div>
      </div>

      {selectedClassIds.length > 0 && (
        <div className={styles.bulkActions}>
          <span>{t.selectedCount(selectedClassIds.length)}</span>
          <button
            type="button"
            className={styles.bulkDeleteButton}
            disabled={isDeletingSelected}
            onClick={() => void handleDeleteSelectedClasses()}
          >
            <Trash2 size={16} />
            {isDeletingSelected ? t.deletingSelected : t.deleteSelected(selectedClassIds.length)}
          </button>
        </div>
      )}

      <div className={styles.tableWrap}>
        <table className={styles.classTable}>
          <thead>
            <tr>
              <th className={styles.checkboxCell}>
                <input
                  type="checkbox"
                  aria-label={t.selectAll}
                  checked={
                    filteredClasses.length > 0 &&
                    filteredClasses.every((cls) =>
                      selectedClassIds.includes(cls.id),
                    )
                  }
                  disabled={isDeletingSelected}
                  onChange={() => {
                    const visibleIds = filteredClasses.map((cls) => cls.id);
                    const allVisibleSelected =
                      visibleIds.length > 0 &&
                      visibleIds.every((id) => selectedClassIds.includes(id));
                    setSelectedClassIds((selected) =>
                      allVisibleSelected
                        ? selected.filter((id) => !visibleIds.includes(id))
                        : [...new Set([...selected, ...visibleIds])],
                    );
                  }}
                />
              </th>
              <th>{t.classCode}</th>
              <th>{t.className}</th>
              <th>{t.schedule}</th>
              <th>{t.size}</th>
              <th>{t.hours}</th>
              <th className={styles.actionsCell}>{t.actions}</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td className={styles.tableEmpty} colSpan={7}>
                  <span>{t.loading}</span>
                </td>
              </tr>
            ) : loadError ? (
              <tr>
                <td className={styles.tableEmpty} colSpan={7}>
                  <div className={styles.tableLoadError} role="alert">
                    <span>{t[loadError.message]}{loadError.status && ` (HTTP ${loadError.status})`}</span>
                    {loadError.message === "classSessionError" ? (
                      <button type="button" onClick={signInAgain}>{t.signInAgain}</button>
                    ) : (
                      <button type="button" onClick={reloadClasses}>{t.retry}</button>
                    )}
                  </div>
                </td>
              </tr>
            ) : filteredClasses.length === 0 ? (
              <tr>
                <td className={styles.tableEmpty} colSpan={7}>
                  <BookOpen size={24} aria-hidden="true" />
                  <span>{t.empty}</span>
                </td>
              </tr>
            ) : (
              filteredClasses.map((cls) => (
                <tr
                  key={cls.id}
                  className={`${styles.classRow} ${selectedClassIds.includes(cls.id) ? styles.selectedRow : ""}`}
                  onClick={(event) => {
                    if (
                      event.target instanceof Element &&
                      event.target.closest("button, input, [data-class-actions-cell], [data-class-selection]")
                    ) return;
                    setOpenActionsClassId(null);
                    setDetailClassId(cls.id);
                  }}
                >
                  <td className={styles.checkboxCell} data-class-selection>
                    <input
                      type="checkbox"
                      aria-label={`Chọn lớp ${displayClassCode(cls)}`}
                      checked={selectedClassIds.includes(cls.id)}
                      disabled={isDeletingSelected}
                      onChange={() => toggleClassSelection(cls.id)}
                    />
                  </td>
                  <td className={styles.classCodeCell}>
                    <button
                      type="button"
                      className={styles.classCodeBadge}
                      aria-label={`${t.details}: ${displayClassCode(cls)}`}
                      onClick={() => {
                        setOpenActionsClassId(null);
                        setDetailClassId(cls.id);
                      }}
                    >
                      {displayClassCode(cls)}
                    </button>
                  </td>
                  <td className={styles.classNameColumn}>
                    <div className={styles.classNameCell}>{cls.courseName || cls.name}</div>
                    {cls.courseName && cls.name !== cls.courseName && (
                      <div className={styles.classDescriptionCell}>{cls.name}</div>
                    )}
                    {cls.description && (
                      <div className={styles.classDescriptionCell}>
                        {cls.description}
                      </div>
                    )}
                  </td>
                  <td className={styles.scheduleCardCell}>
                    <div className={styles.scheduleCell}>
                      {(cls.classTime?.split(" | ") ?? ["?"]).map((slot) => (
                        <span key={slot}>
                          {formatScheduleLabel(slot)}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className={styles.studentCountCell}>
                    {cls.studentCount ?? 0}
                  </td>
                  <td className={styles.hoursCardCell}>
                    <div className={styles.hoursProgressText}>
                      <span>
                        {cls.elapsedOccurrences ?? 0} / {cls.totalOccurrences ?? 0}
                      </span>
                      <span className={styles.hoursPercent}>
                        {completionPercentage(cls)}%
                      </span>
                    </div>
                  </td>
                  <td className={styles.actionsCell} data-class-actions-cell>
                    <div
                      className={styles.tableActionMenu}
                      data-class-actions={cls.id}
                    >
                      <button
                        type="button"
                        className={styles.actionBtn}
                        onClick={(event) => {
                          if (openActionsClassId === cls.id) {
                            setOpenActionsClassId(null);
                            return;
                          }
                          const bounds =
                            event.currentTarget.getBoundingClientRect();
                          const menuHeight = 190;
                          setOpenActionsPosition({
                            top:
                              bounds.bottom + menuHeight <= window.innerHeight
                                ? bounds.bottom + 6
                                : Math.max(8, bounds.top - menuHeight - 6),
                            right: window.innerWidth - bounds.right,
                          });
                          setOpenActionsClassId(cls.id);
                        }}
                        title={t.actions}
                        aria-label={`${t.actions} ${t.class.toLowerCase()} ${displayClassCode(cls)}`}
                        aria-haspopup="menu"
                        aria-expanded={openActionsClassId === cls.id}
                      >
                        <MoreVertical size={18} />
                      </button>
                      {openActionsClassId === cls.id && (
                        <div
                          className={styles.tableActionDropdown}
                          style={
                            openActionsPosition
                              ? {
                                  top: openActionsPosition.top,
                                  right: openActionsPosition.right,
                                }
                              : undefined
                          }
                          role="menu"
                        >
                          <button
                            type="button"
                            role="menuitem"
                            onClick={() => {
                              setOpenActionsClassId(null);
                              setDetailClassId(cls.id);
                            }}
                          >
                            <Eye size={16} /> {t.details}
                          </button>
                          <button
                            type="button"
                            role="menuitem"
                            onClick={() => {
                              setOpenActionsClassId(null);
                              handleOpenEditModal(cls);
                            }}
                          >
                            <Edit size={16} /> {t.edit}
                          </button>
                          <button
                            type="button"
                            role="menuitem"
                            onClick={() => {
                              setOpenActionsClassId(null);
                              void openSessionsModal(cls);
                            }}
                          >
                            <Upload size={16} /> {t.scheduleMaterials}
                          </button>
                          <button
                            type="button"
                            role="menuitem"
                            className={styles.tableActionDelete}
                            onClick={() => {
                              setOpenActionsClassId(null);
                              void handleDeleteClass(cls.id);
                            }}
                          >
                            <Trash2 size={16} /> {t.delete}
                          </button>
                        </div>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {detailClass && (
        <ClassDetailModal key={detailClass.id} classId={detailClass.id} studentCount={detailClass.studentCount}
          onClose={() => setDetailClassId(null)} onSaved={reloadClasses} />
      )}

      {isModalOpen && editingClass && (
        <EditClassModal
          classItem={editingClass}
          onClose={() => setIsModalOpen(false)}
          onSaved={reloadClasses}
        />
      )}

      {createSource && (
        <AddClassModal
          initialSource={createSource}
          onClose={() => setCreateSource(null)}
          onCreated={reloadClasses}
        />
      )}

      {sessionsModal.open && (
        <ClassSessionsModal
          className={sessionsModal.className}
          sessions={classSessions}
          loading={sessionsLoading}
          uploadingScheduleId={uploadingScheduleId}
          onClose={closeSessionsModal}
          onUpload={handleUploadSlides}
        />
      )}
    </div>
  );
}
