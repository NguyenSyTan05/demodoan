"use client";

import { useRef, useState, type ChangeEvent } from "react";
import axios from "axios";
import * as XLSX from "xlsx";
import { Download, FileSpreadsheet, ImageIcon, Paperclip, PencilLine, Plus, Trash2, X } from "lucide-react";
import { localizeMessage, useAppLanguage, type LocalizedMessage } from "@/lib/language";
import { recognizeImageText } from "@/lib/ocr-image";
import {
  COURSE_TYPES,
  WEEKDAY_LABELS,
  blankDraft,
  blankExtra,
  blankSlot,
  draftsFromFreeText,
  draftsFromTable,
  type ClassDraft,
  type ExtraDraft,
  type SlotDraft,
} from "@/lib/timetable-parser";
import { createClassFromTimetable, localizedTimetableError, uploadLecture } from "@/services/class-timetable.service";
import styles from "./addclassmodal.module.css";

export type AddSource = "manual" | "file" | "image";

type Props = {
  initialSource: AddSource;
  onClose: () => void;
  /** Gọi sau khi có ít nhất một lớp được tạo để trang tải lại danh sách. */
  onCreated: () => void;
};

const LECTURE_FILE_TYPES = ".pdf,.ppt,.pptx,.doc,.docx,.odt,.odp";
const WEEKDAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"];

const COPY = {
  vi: {
    title: "Thêm lớp học",
    close: "Đóng",
    manual: "Thủ công",
    file: "File Excel / CSV",
    image: "Ảnh / văn bản",
    semesterStart: "Tuần 1 bắt đầu từ ngày",
    semesterEnd: "Ngày kết thúc dự kiến",
    semesterEndHint: "Có thể chỉnh sửa; tuần kết thúc được tính theo ngày này.",
    semesterHint: "Chọn ngày bất kỳ trong tuần học số 1 của học kỳ; hệ thống sẽ lấy thứ Hai của tuần đó.",
    fileHint: "Chọn file có các cột: Tên lớp, Tên môn, Loại hình, Tuần học, Thời gian, Phòng, Địa điểm, Lịch bổ sung — đúng như bảng đăng ký học phần.",
    chooseFile: "Chọn file",
    template: "Tải file mẫu",
    imageHint: "Chọn ảnh chụp bảng thời khóa biểu (càng rõ nét càng chính xác). Hệ thống đọc chữ trong ảnh rồi điền vào form; hãy kiểm tra lại trước khi lưu.",
    chooseImage: "Chọn ảnh",
    reading: "Đang đọc ảnh",
    pasteLabel: "Hoặc dán văn bản của bảng vào đây",
    parsePaste: "Phân tích văn bản",
    readOk: (n: number) => `Đã đọc được ${n} lớp. Hãy kiểm tra và chỉnh lại bên dưới.`,
    readNone: "Không nhận ra lớp nào. Hãy kiểm tra cấu trúc bảng hoặc nhập thủ công.",
    noHeader: "Không tìm thấy hàng tiêu đề (Tên lớp, Tên môn, Loại hình, Tuần học, ...).",
    readError: "Không đọc được file/ảnh. Vui lòng thử lại.",
    classTitle: "Lớp",
    courseCode: "Tên lớp (mã lớp)",
    courseName: "Tên môn",
    courseType: "Loại hình",
    other: "Khác",
    customCourseType: "Nhập mã loại hình",
    standardTypes: "Chọn loại hình có sẵn",
    weekFrom: "Từ tuần",
    weekTo: "Đến tuần",
    description: "Mô tả / ghi chú (không bắt buộc)",
    slots: "Lịch học hằng tuần",
    slot: "Buổi",
    weekday: "Thứ",
    start: "Bắt đầu",
    end: "Kết thúc",
    hour: "Giờ",
    minute: "Phút",
    room: "Phòng",
    location: "Địa điểm",
    mode: "Hình thức",
    offline: "Offline",
    online: "Online",
    cancelledWeeks: "Tuần hủy (vd: 9, 10)",
    addSlot: "Thêm buổi",
    extras: "Lịch bổ sung",
    extra: "Bổ sung",
    date: "Ngày",
    addExtra: "Thêm lịch bổ sung",
    lecture: "Bài giảng (không bắt buộc)",
    lectureHint: "Gắn vào buổi học đầu tiên của lịch này; có thể thêm cho các buổi khác trong “Lịch học & bài giảng”.",
    chooseLecture: "Chọn file bài giảng",
    remove: "Xóa",
    addClass: "Thêm lớp khác",
    cancel: "Hủy",
    create: (n: number) => (n > 1 ? `Tạo ${n} lớp` : "Tạo lớp học"),
    saving: "Đang tạo...",
    done: "Đã tạo",
    needSemester: "Vui lòng chọn ngày bắt đầu tuần 1 của học kỳ.",
    semesterStartTooOld: "Ngày bắt đầu tuần 1 không được trước ngày hiện tại quá 3 tháng.",
    needSemesterEnd: "Vui lòng chọn ngày kết thúc dự kiến.",
    invalidSemesterRange: "Ngày kết thúc phải từ ngày bắt đầu và trong giới hạn 60 tuần.",
    errCode: "Nhập tên lớp.",
    errName: "Nhập tên môn.",
    errWeeks: "Tuần học phải từ 1 đến 60 (tuần cuối ≥ tuần đầu).",
    errNoSession: "Thêm ít nhất một buổi học hoặc một lịch bổ sung.",
    errWeekday: "Vui lòng chọn thứ.",
    errDate: "Vui lòng chọn ngày.",
    errStart: "Vui lòng chọn giờ bắt đầu.",
    errEnd: "Giờ kết thúc phải sau giờ bắt đầu.",
    errDuplicate: (other: string) => `Trùng với ${other}.`,
    errCustomTypeRequired: "Vui lòng nhập mã loại hình khác.",
    errCustomType: "Mã loại hình khác tối đa 30 ký tự.",
    errCancelled: "Tuần hủy phải từ 1 đến 60.",
    errDescription: "Mô tả tối đa 2000 ký tự.",
    networkError: "Không kết nối được máy chủ. Kiểm tra kết nối và thử lại.",
    httpError: (status: number) => `Máy chủ trả về lỗi HTTP ${status}. Vui lòng liên hệ quản trị viên.`,
    saveError: "Không thể lưu lớp học.",
    uploadFailed: "Đã tạo lớp nhưng chưa tải được một số bài giảng; hãy thêm lại trong “Lịch học & bài giảng”.",
    locale: "vi-VN",
  },
  en: {
    title: "Add classes",
    close: "Close",
    manual: "Manual",
    file: "Excel / CSV file",
    image: "Image / text",
    semesterStart: "Week 1 starts on",
    semesterEnd: "Estimated end date",
    semesterEndHint: "Editable; the ending week is calculated from this date.",
    semesterHint: "Pick any day in week 1 of the term (the Monday of that week is used).",
    fileHint: "Choose a file with the columns: Class, Course, Type, Weeks, Time, Room, Location, Additional schedule — same as the registration table.",
    chooseFile: "Choose file",
    template: "Download template",
    imageHint: "Choose a photo of the timetable (the sharper the better). Text is read from the image and filled into the form; please review it before saving.",
    chooseImage: "Choose image",
    reading: "Reading image",
    pasteLabel: "Or paste the table text here",
    parsePaste: "Parse text",
    readOk: (n: number) => `Found ${n} class(es). Review and adjust them below.`,
    readNone: "No class recognised. Check the table structure or enter it manually.",
    noHeader: "Header row not found (Class, Course, Type, Weeks, ...).",
    readError: "Could not read the file/image. Please try again.",
    classTitle: "Class",
    courseCode: "Class name (code)",
    courseName: "Course name",
    courseType: "Type",
    other: "Other",
    customCourseType: "Enter type code",
    standardTypes: "Choose standard type",
    weekFrom: "From week",
    weekTo: "To week",
    description: "Description / notes (optional)",
    slots: "Weekly schedule",
    slot: "Session",
    weekday: "Day",
    start: "Start",
    end: "End",
    hour: "Hour",
    minute: "Minute",
    room: "Room",
    location: "Location",
    mode: "Mode",
    offline: "Offline",
    online: "Online",
    cancelledWeeks: "Cancelled weeks (e.g. 9, 10)",
    addSlot: "Add session",
    extras: "Additional sessions",
    extra: "Extra",
    date: "Date",
    addExtra: "Add additional session",
    lecture: "Lecture material (optional)",
    lectureHint: "Attached to the first session of this schedule; add more in “Schedule & materials”.",
    chooseLecture: "Choose lecture file",
    remove: "Remove",
    addClass: "Add another class",
    cancel: "Cancel",
    create: (n: number) => (n > 1 ? `Create ${n} classes` : "Create class"),
    saving: "Creating...",
    done: "Created",
    needSemester: "Please choose the start date of week 1.",
    semesterStartTooOld: "Week 1 cannot start more than 3 months before today.",
    needSemesterEnd: "Please choose an estimated end date.",
    invalidSemesterRange: "The end date must be on or after the start date and within the 60-week limit.",
    errCode: "Enter the class name.",
    errName: "Enter the course name.",
    errWeeks: "Weeks must be between 1 and 60 (ending week ≥ starting week).",
    errNoSession: "Add at least one session or one additional session.",
    errWeekday: "Please choose a day.",
    errDate: "Please choose a date.",
    errStart: "Please choose a start time.",
    errEnd: "The end time must be after the start time.",
    errDuplicate: (other: string) => `Conflicts with ${other}.`,
    errCustomTypeRequired: "Enter the other type code.",
    errCustomType: "Other type code must be at most 30 characters.",
    errCancelled: "Cancelled weeks must be between 1 and 60.",
    errDescription: "Description must be at most 2000 characters.",
    networkError: "Cannot connect to the server. Check your connection and try again.",
    httpError: (status: number) => `The server returned HTTP ${status}. Please contact an administrator.`,
    saveError: "Could not save the class.",
    uploadFailed: "Class created but some lectures failed to upload; add them again in “Schedule & materials”.",
    locale: "en-US",
  },
} as const;

type Copy = (typeof COPY)[keyof typeof COPY];

const validTime = (value: string) => /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value);

function overlaps(a: { startTime: string; endTime: string }, b: { startTime: string; endTime: string }): boolean {
  return Boolean(validTime(a.startTime) && validTime(a.endTime) && validTime(b.startTime) && validTime(b.endTime) &&
    a.startTime < a.endTime && b.startTime < b.endTime && a.startTime < b.endTime && b.startTime < a.endTime);
}

type TimeInterval = { startTime: string; endTime: string };
const TIMES = Array.from({ length: 1440 }, (_, minute) =>
  `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`);

function shareActiveWeek(a: SlotDraft, b: SlotDraft, draft: ClassDraft): boolean {
  const from = Number(draft.weekFrom);
  const to = Number(draft.weekTo);
  if (!Number.isInteger(from) || !Number.isInteger(to) || from < 1 || to > 60 || from > to) return false;
  const cancelled = new Set([
    ...(a.cancelledWeeks.match(/\d+/g) ?? []).map(Number),
    ...(b.cancelledWeeks.match(/\d+/g) ?? []).map(Number),
  ]);
  for (let week = from; week <= to; week += 1) {
    if (!cancelled.has(week)) return true;
  }
  return false;
}

function slotOccursOnDate(slot: SlotDraft, draft: ClassDraft, semesterStart: string, date: string): boolean {
  const week = weekNumberForDate(semesterStart, date);
  const day = date ? new Date(`${date}T00:00:00Z`).getUTCDay() : NaN;
  return week >= 1 && week >= Number(draft.weekFrom) && week <= Number(draft.weekTo)
    && slot.weekday === WEEKDAYS[(day + 6) % 7]
    && !(slot.cancelledWeeks.match(/\d+/g) ?? []).map(Number).includes(week);
}

function slotConflicts(draft: ClassDraft, slot: SlotDraft, index: number, semesterStart: string): TimeInterval[] {
  if (!slot.weekday) return [];
  return [
    ...draft.slots.filter((other, i) =>
      i !== index && other.weekday === slot.weekday && shareActiveWeek(slot, other, draft)),
    ...draft.extras.filter((extra) => slotOccursOnDate(slot, draft, semesterStart, extra.date)),
  ];
}

function extraConflicts(draft: ClassDraft, extra: ExtraDraft, index: number, semesterStart: string): TimeInterval[] {
  if (!extra.date) return [];
  return [
    ...draft.extras.filter((other, i) => i !== index && other.date === extra.date),
    ...draft.slots.filter((slot) => slotOccursOnDate(slot, draft, semesterStart, extra.date)),
  ];
}

function slotLabel(t: Copy, index: number, slot: SlotDraft): string {
  const weekday = WEEKDAY_LABELS[slot.weekday] ?? slot.weekday;
  return `${t.slot} ${index + 1} (${weekday} ${slot.startTime}-${slot.endTime})`;
}

function extraLabel(t: Copy, index: number, extra: ExtraDraft): string {
  return `${t.extra} ${index + 1} (${extra.date} ${extra.startTime}-${extra.endTime})`;
}

function slotConflictMessage(
  draft: ClassDraft,
  slot: SlotDraft,
  index: number,
  semesterStart: string,
  t: Copy,
): string | null {
  if (!slot.weekday) return null;
  const otherSlotIndex = draft.slots.findIndex(
    (other, otherIndex) =>
      otherIndex !== index &&
      other.weekday === slot.weekday &&
      shareActiveWeek(slot, other, draft) &&
      overlaps(slot, other),
  );
  if (otherSlotIndex >= 0) {
    return t.errDuplicate(slotLabel(t, otherSlotIndex, draft.slots[otherSlotIndex]));
  }
  const otherExtraIndex = draft.extras.findIndex(
    (extra) =>
      slotOccursOnDate(slot, draft, semesterStart, extra.date) &&
      overlaps(slot, extra),
  );
  return otherExtraIndex >= 0
    ? t.errDuplicate(extraLabel(t, otherExtraIndex, draft.extras[otherExtraIndex]))
    : null;
}

function extraConflictMessage(
  draft: ClassDraft,
  extra: ExtraDraft,
  index: number,
  semesterStart: string,
  t: Copy,
): string | null {
  if (!extra.date) return null;
  const otherExtraIndex = draft.extras.findIndex(
    (other, otherIndex) =>
      otherIndex !== index && other.date === extra.date && overlaps(extra, other),
  );
  if (otherExtraIndex >= 0) {
    return t.errDuplicate(extraLabel(t, otherExtraIndex, draft.extras[otherExtraIndex]));
  }
  const otherSlotIndex = draft.slots.findIndex(
    (slot) =>
      slotOccursOnDate(slot, draft, semesterStart, extra.date) &&
      overlaps(extra, slot),
  );
  return otherSlotIndex >= 0
    ? t.errDuplicate(slotLabel(t, otherSlotIndex, draft.slots[otherSlotIndex]))
    : null;
}

function availableEnd(start: string, end: string, blocked: TimeInterval[]): boolean {
  return validTime(start) && validTime(end) && end > start
    && !blocked.some((other) => overlaps({ startTime: start, endTime: end }, other));
}

function availableStart(start: string, blocked: TimeInterval[]): boolean {
  return availableEnd(start, nextAvailableTime(start), blocked);
}

function validate(draft: ClassDraft, t: Copy, semesterStart: string): Record<string, string> {
  const errors: Record<string, string> = {};
  const set = (field: string, message: string) => { errors[`${draft.key}-${field}`] = message; };
  if (!draft.courseCode.trim()) set("courseCode", t.errCode);
  if (!draft.name.trim()) set("name", t.errName);
  const from = Number(draft.weekFrom);
  const to = Number(draft.weekTo);
  const weeksOk = (n: number) => Number.isInteger(n) && n >= 1 && n <= 60;
  if (!weeksOk(from)) set("weekFrom", t.errWeeks);
  if (!weeksOk(to) || (weeksOk(from) && to < from)) set("weekTo", t.errWeeks);
  if (draft.slots.length === 0 && draft.extras.length === 0) set("addSlot", t.errNoSession);
  if (draft.courseType === "OTHER") {
    if (!draft.customCourseType.trim()) set("customCourseType", t.errCustomTypeRequired);
    else if (draft.customCourseType.trim().length > 30) set("customCourseType", t.errCustomType);
  }
  draft.slots.forEach((slot, index) => {
    if (!slot.weekday) set(`slot-${index}-weekday`, t.errWeekday);
    if (!validTime(slot.startTime)) set(`slot-${index}-start`, t.errStart);
    if (!validTime(slot.endTime) || (slot.startTime && slot.endTime <= slot.startTime)) set(`slot-${index}-end`, t.errEnd);
    const conflict = slotConflictMessage(draft, slot, index, semesterStart, t);
    if (conflict) {
      set(`slot-${index}-start`, conflict);
      set(`slot-${index}-end`, conflict);
      set(`slot-${index}-weekday`, conflict);
    }
    if ((slot.cancelledWeeks.match(/\d+/g) ?? []).some((week) => !weeksOk(Number(week)))) {
      set(`slot-${index}-cancelled`, t.errCancelled);
    }
  });
  draft.extras.forEach((extra, index) => {
    if (!extra.date) set(`extra-${index}-date`, t.errDate);
    if (!validTime(extra.startTime)) set(`extra-${index}-start`, t.errStart);
    if (!validTime(extra.endTime) || (extra.startTime && extra.endTime <= extra.startTime)) set(`extra-${index}-end`, t.errEnd);
    const conflict = extraConflictMessage(draft, extra, index, semesterStart, t);
    if (conflict) {
      set(`extra-${index}-start`, conflict);
      set(`extra-${index}-end`, conflict);
      set(`extra-${index}-date`, conflict);
    }
  });
  if (draft.description.length > 2000) set("description", t.errDescription);
  return errors;
}

function endAfterTwoHours(start: string): string {
  const match = /^(\d{2}):(\d{2})$/.exec(start);
  if (!match) return "";
  const endMinutes = Number(match[1]) * 60 + Number(match[2]) + 120;
  if (endMinutes > 23 * 60 + 59) return "";
  return `${String(Math.floor(endMinutes / 60)).padStart(2, "0")}:${String(endMinutes % 60).padStart(2, "0")}`;
}

function nextAvailableTime(start: string): string {
  const match = /^(\d{2}):(\d{2})$/.exec(start);
  if (!match) return "";
  const nextMinute = Number(match[1]) * 60 + Number(match[2]) + 1;
  if (nextMinute > 23 * 60 + 59) return "";
  return `${String(Math.floor(nextMinute / 60)).padStart(2, "0")}:${String(nextMinute % 60).padStart(2, "0")}`;
}

function adjustedEnd(start: string, end: string, blocked: TimeInterval[]): string {
  if (!start) return "";
  if (availableEnd(start, end, blocked)) return end;
  const preferred = endAfterTwoHours(start) || "23:59";
  return TIMES.filter((time) => time <= preferred && availableEnd(start, time, blocked)).at(-1) || "";
}

function TimeSelect({ value, isAvailable, onChange, fieldProps, disabled, label, t }: {
  value: string;
  isAvailable: (time: string) => boolean;
  onChange: (value: string) => void;
  fieldProps: ReturnType<typeof timeFieldProps>;
  disabled?: boolean;
  label: string;
  t: Copy;
}) {
  const hour = validTime(value) ? value.slice(0, 2) : "";
  const minute = validTime(value) ? value.slice(3) : "";
  const available = TIMES.filter(isAvailable);
  const availableHours = new Set(available.map((time) => time.slice(0, 2)));
  const hours = Array.from({ length: 24 }, (_, i) => String(i).padStart(2, "0"));
  const minutes = Array.from({ length: 60 }, (_, i) => String(i).padStart(2, "0"));
  const hourAvailable = (h: string) => availableHours.has(h);
  return (
    <span className={styles.timeSelect}>
      <select {...fieldProps} aria-label={`${label} - ${t.hour}`} disabled={disabled} value={hour} onChange={(e) => {
        const nextHour = e.target.value;
        if (!nextHour) return onChange("");
        const sameMinute = `${nextHour}:${minute}`;
        onChange(isAvailable(sameMinute) ? sameMinute : available.find((time) => time.startsWith(`${nextHour}:`)) ?? "");
      }}>
        <option value="">—</option>
        {hours.map((h) => <option key={h} value={h} disabled={!hourAvailable(h)}>{h}</option>)}
      </select>
      <span aria-hidden="true">:</span>
      <select {...fieldProps} aria-label={`${label} - ${t.minute}`} disabled={disabled || !hour} value={minute} onChange={(e) => {
        if (e.target.value) onChange(`${hour}:${e.target.value}`);
      }}>
        <option value="">—</option>
        {minutes.map((m) => <option key={m} value={m} disabled={!isAvailable(`${hour}:${m}`)}>{m}</option>)}
      </select>
    </span>
  );
}

function StartTimeSelect({ value, blocked, onChange, fieldProps, label, t }: {
  value: string;
  blocked: TimeInterval[];
  onChange: (value: string) => void;
  fieldProps: ReturnType<typeof timeFieldProps>;
  label: string;
  t: Copy;
}) {
  return <TimeSelect value={value} isAvailable={(time) => availableStart(time, blocked)} onChange={onChange} fieldProps={fieldProps} label={label} t={t} />;
}

function EndTimeSelect({ start, value, blocked, onChange, fieldProps, label, t }: {
  start: string;
  value: string;
  blocked: TimeInterval[];
  onChange: (value: string) => void;
  fieldProps: ReturnType<typeof timeFieldProps>;
  label: string;
  t: Copy;
}) {
  return <TimeSelect value={value} isAvailable={(time) => availableEnd(start, time, blocked)} onChange={onChange} fieldProps={fieldProps} disabled={!validTime(start)} label={label} t={t} />;
}

function timeFieldProps(id: string, errors: Record<string, string>) {
  return {
    "data-field": id,
    "aria-invalid": Boolean(errors[id]),
    "aria-describedby": errors[id] ? `${id}-error` : undefined,
  };
}

function dateInputValue(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function minimumWeekOneDate(): string {
  const today = new Date();
  const targetMonth = new Date(today.getFullYear(), today.getMonth() - 3, 1);
  const lastDay = new Date(targetMonth.getFullYear(), targetMonth.getMonth() + 1, 0).getDate();
  targetMonth.setDate(Math.min(today.getDate(), lastDay));
  return dateInputValue(targetMonth);
}

function mondayOf(date: string): string {
  if (!date) return "";
  const day = new Date(`${date}T00:00:00Z`);
  if (Number.isNaN(day.getTime())) return "";
  day.setUTCDate(day.getUTCDate() - ((day.getUTCDay() + 6) % 7));
  return day.toISOString().slice(0, 10);
}

function weekNumberForDate(start: string, end: string): number {
  const monday = mondayOf(start);
  if (!monday || !end) return 0;
  const startDay = new Date(`${monday}T00:00:00Z`).getTime();
  const endDay = new Date(`${end}T00:00:00Z`).getTime();
  if (!Number.isFinite(endDay) || endDay < startDay) return 0;
  return Math.floor((endDay - startDay) / (7 * 24 * 60 * 60 * 1000)) + 1;
}

function dateForWeek(start: string, week: number): string {
  const monday = mondayOf(start);
  if (!monday || !Number.isInteger(week) || week < 1 || week > 60) return "";
  const date = new Date(`${monday}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + week * 7 - 1);
  return date.toISOString().slice(0, 10);
}

function estimatedEnd(start: string, drafts: ClassDraft[]): string {
  if (!start) return "";
  const weeks = drafts.map((draft) => Number(draft.weekTo)).filter((week) => Number.isInteger(week) && week >= 1 && week <= 60);
  if (!weeks.length) return "";
  return dateForWeek(start, Math.max(...weeks));
}

export function downloadTemplate() {
  const rows = [
    ["Tên lớp", "Tên môn", "Loại hình", "Tuần học", "Thời gian", "Phòng", "Địa điểm", "Lịch bổ sung"],
    [
      "CMU-IS 482 CIS", "Business Value & Relationship Management", "LEC", "1-18",
      "T3: 09:15-11:15\nT5: 09:15-11:15\nTuần hủy:\nT5: Hủy 9, 10",
      "1001A\n1001A", "254 Nguyễn Văn Linh\n254 Nguyễn Văn Linh", "",
    ],
    [
      "DTE-CS 231 C", "Asia Community with IT", "LEC", "1-16",
      "T2: 15:15-17:15\nTuần hủy:\nT2: Hủy 13, 14",
      "305", "Hòa Khánh Nam - Tòa Nhà G",
      "05/10/2026: 15:15-17:15, P.211, Hòa Khánh Nam - Tòa Nhà G\n02/11/2026: 15:15-17:15, P.401, Hòa Khánh Nam - Tòa Nhà G",
    ],
  ];
  const sheet = XLSX.utils.aoa_to_sheet(rows);
  sheet["!cols"] = [16, 36, 10, 10, 30, 12, 30, 50].map((wch) => ({ wch }));
  const book = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(book, sheet, "Lop hoc");
  XLSX.writeFile(book, "mau_import_lop.xlsx");
}

export default function AddClassModal({ initialSource, onClose, onCreated }: Props) {
  const language = useAppLanguage();
  const t = COPY[language];
  const [source, setSource] = useState<AddSource>(initialSource);
  const [semesterStart, setSemesterStart] = useState("");
  const [semesterEnd, setSemesterEnd] = useState("");
  const [semesterEndManuallyEdited, setSemesterEndManuallyEdited] = useState(false);
  const [drafts, setDrafts] = useState<ClassDraft[]>(() => [blankDraft()]);
  const [info, setInfo] = useState("");
  const [reading, setReading] = useState<number | null>(null);
  const [pasted, setPasted] = useState("");
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<Record<string, LocalizedMessage>>({});
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [created, setCreated] = useState<Set<string>>(new Set());
  const modalRef = useRef<HTMLDivElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const imageInput = useRef<HTMLInputElement>(null);

  const patchDraft = (key: string, change: Partial<ClassDraft>) =>
    setDrafts((list) => list.map((d) => (d.key === key ? { ...d, ...change } : d)));
  const updateWeekTo = (key: string, weekTo: string) => {
    const updated = drafts.map((draft) => draft.key === key ? { ...draft, weekTo } : draft);
    setDrafts(updated);
    const end = estimatedEnd(semesterStart, updated);
    if (weekNumberForDate(semesterStart, semesterEnd) !== weekNumberForDate(semesterStart, end)) setSemesterEnd(end);
  };
  const updateWeekFrom = (key: string, weekFrom: string) => {
    const updated = drafts.map((draft) => {
      if (draft.key !== key) return draft;
      return {
        ...draft,
        weekFrom,
        weekTo: Number(draft.weekTo) < Number(weekFrom) ? weekFrom : draft.weekTo,
      };
    });
    setDrafts(updated);
    const end = estimatedEnd(semesterStart, updated);
    if (weekNumberForDate(semesterStart, semesterEnd) !== weekNumberForDate(semesterStart, end)) setSemesterEnd(end);
  };
  const updateSemesterStart = (value: string) => {
    setSemesterStart(value);
    setSemesterEndManuallyEdited(false);
    setSemesterEnd(estimatedEnd(value, drafts));
  };
  const updateSemesterEnd = (value: string) => {
    setSemesterEnd(value);
    setSemesterEndManuallyEdited(true);
    const week = weekNumberForDate(semesterStart, value);
    if (week >= 1 && week <= 60) {
      setDrafts((list) => list.map((draft) => ({ ...draft, weekTo: String(week) })));
    }
  };
  const patchSlot = (key: string, index: number, change: Partial<SlotDraft>) =>
    setDrafts((list) =>
      list.map((d) =>
        d.key === key ? { ...d, slots: d.slots.map((s, i) => (i === index ? { ...s, ...change } : s)) } : d,
      ),
    );
  const patchExtra = (key: string, index: number, change: Partial<ExtraDraft>) =>
    setDrafts((list) =>
      list.map((d) =>
        d.key === key ? { ...d, extras: d.extras.map((x, i) => (i === index ? { ...x, ...change } : x)) } : d,
      ),
    );

  const applyImported = (imported: ClassDraft[]) => {
    setInfo(imported.length ? t.readOk(imported.length) : t.readNone);
    if (imported.length) {
      setDrafts(imported);
      const end = estimatedEnd(semesterStart, imported);
      if (!semesterEndManuallyEdited || weekNumberForDate(semesterStart, end) > weekNumberForDate(semesterStart, semesterEnd)) {
        setSemesterEnd(end);
      }
      setErrors({});
      setFieldErrors({});
      setCreated(new Set());
    }
  };

  const onFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      const book = XLSX.read(await file.arrayBuffer(), { type: "array" });
      const sheet = book.Sheets[book.SheetNames[0]];
      const rows = XLSX.utils.sheet_to_json<unknown[]>(sheet, { header: 1, raw: false, defval: "" });
      const result = draftsFromTable(rows);
      if (!result.headerFound) {
        setInfo(t.noHeader);
        return;
      }
      applyImported(result.drafts);
    } catch {
      setInfo(t.readError);
    }
  };

  const onImage = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setReading(0);
    setInfo("");
    try {
      const text = await recognizeImageText(file, setReading);
      setPasted(text);
      applyImported(draftsFromFreeText(text));
    } catch {
      setInfo(t.readError);
    } finally {
      setReading(null);
    }
  };

  const submit = async () => {
    if (saving) return;
    const pending = drafts.filter((d) => !created.has(d.key));
    const nextErrors: Record<string, LocalizedMessage> = {};
    const nextFieldErrors: Record<string, string> = {};
    if (!semesterStart) nextFieldErrors.semesterStart = t.needSemester;
    else if (semesterStart < minimumWeekOneDate()) nextFieldErrors.semesterStart = t.semesterStartTooOld;
    if (!semesterEnd) nextFieldErrors.semesterEnd = t.needSemesterEnd;
    const totalWeeks = weekNumberForDate(semesterStart, semesterEnd);
    if (semesterStart && semesterEnd && (semesterEnd < semesterStart || totalWeeks < 1 || totalWeeks > 60)) {
      nextFieldErrors.semesterEnd = t.invalidSemesterRange;
    }
    for (const draft of pending) {
      const draftErrors = validate(draft, t, semesterStart);
      if (Number(draft.weekTo) > totalWeeks) draftErrors[`${draft.key}-weekTo`] = t.errWeeks;
      Object.assign(nextFieldErrors, draftErrors);
    }
    setErrors(nextErrors);
    setFieldErrors(nextFieldErrors);
    setInfo("");
    const firstError = Object.keys(nextFieldErrors)[0];
    if (firstError) {
      modalRef.current?.querySelector<HTMLElement>(`[data-field="${firstError}"]`)?.focus();
      return;
    }

    setSaving(true);
    const done = new Set(created);
    let uploadProblem = false;
    for (const draft of pending) {
      try {
        const result = await createClassFromTimetable(draft, semesterStart);
        done.add(draft.key);
        const usedExtras = new Set<string>();
        const uploads: Promise<void>[] = [];
        draft.slots.forEach((slot, index) => {
          const target = result.scheduleIds.find((s) => s.slotIndex === index);
          if (slot.lectureFile && target) uploads.push(uploadLecture(result.id, target.scheduleId, slot.lectureFile));
          else if (slot.lectureFile) uploadProblem = true;
        });
        draft.extras.forEach((extra) => {
          const target = result.scheduleIds.find(
            (s) => s.slotIndex === null && s.date === extra.date && !usedExtras.has(s.scheduleId),
          );
          if (!extra.lectureFile) return;
          if (!target) { uploadProblem = true; return; }
          usedExtras.add(target.scheduleId);
          uploads.push(uploadLecture(result.id, target.scheduleId, extra.lectureFile));
        });
        const outcomes = await Promise.allSettled(uploads);
        if (outcomes.some((o) => o.status === "rejected")) uploadProblem = true;
      } catch (error) {
        const requestError = axios.isAxiosError(error) ? error : null;
        const status = requestError?.response?.status;
        const fallback: LocalizedMessage = status ? [COPY.vi.httpError(status), COPY.en.httpError(status)]
          : requestError?.request ? [COPY.vi.networkError, COPY.en.networkError]
            : [COPY.vi.saveError, COPY.en.saveError];
        nextErrors[draft.key] = localizedTimetableError(requestError?.response?.data, fallback);
      }
    }
    setSaving(false);
    setErrors({ ...nextErrors });
    setCreated(done);
    if (done.size > 0) onCreated();
    if (uploadProblem) setInfo(t.uploadFailed);
    if (drafts.every((d) => done.has(d.key)) && !uploadProblem) onClose();
  };

  const remaining = drafts.filter((d) => !created.has(d.key));
  const displayedSemesterEnd = semesterEnd;
  const availableWeeks = weekNumberForDate(semesterStart, displayedSemesterEnd);
  const weekOptionCount = 60;
  const liveErrors: Record<string, string> = {};
  if (!semesterStart) liveErrors.semesterStart = t.needSemester;
  else if (semesterStart < minimumWeekOneDate()) liveErrors.semesterStart = t.semesterStartTooOld;
  if (!semesterEnd) liveErrors.semesterEnd = t.needSemesterEnd;
  else if (semesterStart && (semesterEnd < semesterStart || availableWeeks < 1 || availableWeeks > 60)) {
    liveErrors.semesterEnd = t.invalidSemesterRange;
  }
  drafts.forEach((draft) => {
    Object.assign(liveErrors, validate(draft, t, semesterStart));
    if (Number(draft.weekTo) > availableWeeks) {
      liveErrors[`${draft.key}-weekTo`] = t.errWeeks;
    }
    if (!(COURSE_TYPES as readonly string[]).includes(draft.courseType)) {
      liveErrors[`${draft.key}-courseType`] = t.errCustomTypeRequired;
    }
    draft.slots.forEach((slot, index) => {
      if (!validTime(slot.startTime)) liveErrors[`${draft.key}-slot-${index}-end`] = t.errEnd;
    });
    draft.extras.forEach((extra, index) => {
      if (!validTime(extra.startTime)) liveErrors[`${draft.key}-extra-${index}-end`] = t.errEnd;
    });
  });
  const visibleErrors = Object.fromEntries(
    Object.keys(fieldErrors).filter((id) => liveErrors[id]).map((id) => [id, liveErrors[id]]),
  );
  const field = (id: string) => timeFieldProps(id, visibleErrors);
  const requiredField = (id: string) => ({
    ...field(id),
    required: true,
    "aria-invalid": Boolean(liveErrors[id]),
    "data-valid": !liveErrors[id],
  });
  const fieldError = (id: string) => visibleErrors[id] && <small id={`${id}-error`} className={styles.fieldError}>{visibleErrors[id]}</small>;
  const requiredLabel = (label: string) => <span>{label} <span className={styles.requiredMark} aria-hidden="true">*</span></span>;

  const slotRow = (draft: ClassDraft, slot: SlotDraft, index: number) => {
    const blocked = slotConflicts(draft, slot, index, semesterStart);
    return (
    <div key={index} className={styles.row}>
      <span className={styles.rowTitle}>{t.slot} {index + 1}</span>
      <label>
        {requiredLabel(t.weekday)}
        <select {...requiredField(`${draft.key}-slot-${index}-weekday`)} value={slot.weekday} onChange={(e) => patchSlot(draft.key, index, { weekday: e.target.value })}>
          <option value="">—</option>
          {WEEKDAYS.map((code) => (
            <option key={code} value={code}>{WEEKDAY_LABELS[code]}</option>
          ))}
        </select>
        {fieldError(`${draft.key}-slot-${index}-weekday`)}
      </label>
      <label className={styles.timeField}>
        {requiredLabel(t.start)}
        <StartTimeSelect t={t} label={t.start} fieldProps={requiredField(`${draft.key}-slot-${index}-start`)} value={slot.startTime} blocked={blocked} onChange={(value) => patchSlot(draft.key, index, { startTime: value, endTime: adjustedEnd(value, slot.endTime, blocked) })} />
        {fieldError(`${draft.key}-slot-${index}-start`)}
      </label>
      <label className={styles.timeField}>
        {requiredLabel(t.end)}
        <EndTimeSelect t={t} label={t.end} fieldProps={requiredField(`${draft.key}-slot-${index}-end`)} start={slot.startTime} value={slot.endTime} blocked={blocked} onChange={(value) => patchSlot(draft.key, index, { endTime: value })} />
        {fieldError(`${draft.key}-slot-${index}-end`)}
      </label>
      <label>
        {t.room}
        <input maxLength={100} value={slot.room} onChange={(e) => patchSlot(draft.key, index, { room: e.target.value })} />
      </label>
      <label className={styles.grow}>
        {t.location}
        <input maxLength={200} value={slot.location} onChange={(e) => patchSlot(draft.key, index, { location: e.target.value })} />
      </label>
      <label>
        {t.mode}
        <select value={slot.mode} onChange={(e) => patchSlot(draft.key, index, { mode: e.target.value as SlotDraft["mode"] })}>
          <option value="OFFLINE">{t.offline}</option>
          <option value="ONLINE">{t.online}</option>
        </select>
      </label>
      <label>
        {t.cancelledWeeks}
        <input {...field(`${draft.key}-slot-${index}-cancelled`)} inputMode="numeric" value={slot.cancelledWeeks} onChange={(e) => patchSlot(draft.key, index, { cancelledWeeks: e.target.value.replace(/[^\d,\s]/g, "") })} />
        {fieldError(`${draft.key}-slot-${index}-cancelled`)}
      </label>
      <LectureField
        t={t}
        file={slot.lectureFile}
        onChange={(file) => patchSlot(draft.key, index, { lectureFile: file })}
      />
      <button
        type="button"
        className={styles.iconButton}
        aria-label={t.remove}
        title={t.remove}
        onClick={() => patchDraft(draft.key, { slots: draft.slots.filter((_, i) => i !== index) })}
      >
        <Trash2 size={16} aria-hidden="true" />
      </button>
    </div>
    );
  };

  const extraRow = (draft: ClassDraft, extra: ExtraDraft, index: number) => {
    const blocked = extraConflicts(draft, extra, index, semesterStart);
    return (
    <div key={index} className={styles.row}>
      <span className={styles.rowTitle}>{t.extra} {index + 1}</span>
      <label>
        {requiredLabel(t.date)}
        <input {...requiredField(`${draft.key}-extra-${index}-date`)} type="date" value={extra.date} onChange={(e) => patchExtra(draft.key, index, { date: e.target.value })} />
        {fieldError(`${draft.key}-extra-${index}-date`)}
      </label>
      <label className={styles.timeField}>
        {requiredLabel(t.start)}
        <StartTimeSelect t={t} label={t.start} fieldProps={requiredField(`${draft.key}-extra-${index}-start`)} value={extra.startTime} blocked={blocked} onChange={(value) => patchExtra(draft.key, index, { startTime: value, endTime: adjustedEnd(value, extra.endTime, blocked) })} />
        {fieldError(`${draft.key}-extra-${index}-start`)}
      </label>
      <label className={styles.timeField}>
        {requiredLabel(t.end)}
        <EndTimeSelect t={t} label={t.end} fieldProps={requiredField(`${draft.key}-extra-${index}-end`)} start={extra.startTime} value={extra.endTime} blocked={blocked} onChange={(value) => patchExtra(draft.key, index, { endTime: value })} />
        {fieldError(`${draft.key}-extra-${index}-end`)}
      </label>
      <label>
        {t.room}
        <input maxLength={100} value={extra.room} onChange={(e) => patchExtra(draft.key, index, { room: e.target.value })} />
      </label>
      <label className={styles.grow}>
        {t.location}
        <input maxLength={200} value={extra.location} onChange={(e) => patchExtra(draft.key, index, { location: e.target.value })} />
      </label>
      <label>
        {t.mode}
        <select value={extra.mode} onChange={(e) => patchExtra(draft.key, index, { mode: e.target.value as ExtraDraft["mode"] })}>
          <option value="OFFLINE">{t.offline}</option>
          <option value="ONLINE">{t.online}</option>
        </select>
      </label>
      <LectureField
        t={t}
        file={extra.lectureFile}
        onChange={(file) => patchExtra(draft.key, index, { lectureFile: file })}
      />
      <button
        type="button"
        className={styles.iconButton}
        aria-label={t.remove}
        title={t.remove}
        onClick={() => patchDraft(draft.key, { extras: draft.extras.filter((_, i) => i !== index) })}
      >
        <Trash2 size={16} aria-hidden="true" />
      </button>
    </div>
    );
  };

  return (
    <div className={styles.overlay} role="presentation">
      <div
        ref={modalRef}
        className={styles.modal}
        role="dialog"
        aria-modal="true"
        aria-label={t.title}
        onChangeCapture={(event) => {
          const target = event.target;
          if (!(target instanceof HTMLElement)) return;
          const id = target.dataset.field;
          if (id) setFieldErrors((previous) => {
            const idsToClear = [
              id,
              ...(id === "semesterStart" ? ["semesterEnd"] : []),
              ...(id.endsWith("-start") ? [`${id.slice(0, -6)}-end`] : []),
            ];
            if (idsToClear.every((fieldId) => !previous[fieldId])) return previous;
            const next = { ...previous };
            idsToClear.forEach((fieldId) => delete next[fieldId]);
            return next;
          });
        }}
      >
        <header className={styles.header}>
          <h2>{t.title}</h2>
          <button type="button" className={styles.iconButton} onClick={onClose} aria-label={t.close}>
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className={styles.body}>
          <div className={styles.tabs} role="tablist">
            {([
              ["manual", t.manual, PencilLine],
              ["file", t.file, FileSpreadsheet],
              ["image", t.image, ImageIcon],
            ] as const).map(([value, label, Icon]) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={source === value}
                className={source === value ? styles.tabActive : styles.tab}
                onClick={() => setSource(value)}
              >
                <Icon size={16} aria-hidden="true" /> {label}
              </button>
            ))}
          </div>

          <div className={styles.dateFields}>
            <label className={styles.semester}>
              {requiredLabel(t.semesterStart)}
              <input {...requiredField("semesterStart")} type="date" min={minimumWeekOneDate()} value={semesterStart} onChange={(e) => updateSemesterStart(e.target.value)} />
              {fieldError("semesterStart")}
              <small>{t.semesterHint}</small>
            </label>
            <label className={styles.semester}>
              {requiredLabel(t.semesterEnd)}
              <input {...requiredField("semesterEnd")} type="date" min={semesterStart || undefined} max={dateForWeek(semesterStart, 60) || undefined} value={displayedSemesterEnd} onChange={(e) => updateSemesterEnd(e.target.value)} />
              {fieldError("semesterEnd")}
              <small>{t.semesterEndHint}</small>
            </label>
          </div>

          {source === "file" && (
            <div className={styles.importBox}>
              <p>{t.fileHint}</p>
              <div className={styles.importActions}>
                <button type="button" className={styles.primary} onClick={() => fileInput.current?.click()}>
                  <FileSpreadsheet size={16} aria-hidden="true" /> {t.chooseFile}
                </button>
                <button type="button" className={styles.secondary} onClick={downloadTemplate}>
                  <Download size={16} aria-hidden="true" /> {t.template}
                </button>
                <input ref={fileInput} type="file" accept=".xlsx,.xls,.csv" hidden onChange={onFile} />
              </div>
            </div>
          )}

          {source === "image" && (
            <div className={styles.importBox}>
              <p>{t.imageHint}</p>
              <div className={styles.importActions}>
                <button type="button" className={styles.primary} disabled={reading !== null} onClick={() => imageInput.current?.click()}>
                  <ImageIcon size={16} aria-hidden="true" />{" "}
                  {reading === null ? t.chooseImage : `${t.reading} ${Math.round(reading * 100)}%`}
                </button>
                <input ref={imageInput} type="file" accept="image/*" hidden onChange={onImage} />
              </div>
              <label className={styles.paste}>
                {t.pasteLabel}
                <textarea rows={4} value={pasted} onChange={(e) => setPasted(e.target.value)} />
              </label>
              <button type="button" className={styles.secondary} disabled={!pasted.trim()} onClick={() => applyImported(draftsFromFreeText(pasted))}>
                {t.parsePaste}
              </button>
            </div>
          )}

          {info && <p className={styles.info} role="status">{info}</p>}

          {drafts.map((draft, draftIndex) => {
            const isDone = created.has(draft.key);
            return (
              <section key={draft.key} className={`${styles.card} ${isDone ? styles.cardDone : ""}`}>
                <div className={styles.cardHead}>
                  <h3>{t.classTitle} {draftIndex + 1}{draft.courseCode && draft.name ? ` · ${draft.courseCode} - ${draft.name}` : draft.courseCode ? ` · ${draft.courseCode}` : draft.name ? ` · ${draft.name}` : ""}</h3>
                  {isDone ? (
                    <span className={styles.doneBadge}>{t.done}</span>
                  ) : (
                    drafts.length > 1 && (
                      <button
                        type="button"
                        className={styles.iconButton}
                        aria-label={t.remove}
                        title={t.remove}
                        onClick={() => setDrafts((list) => list.filter((d) => d.key !== draft.key))}
                      >
                        <Trash2 size={16} aria-hidden="true" />
                      </button>
                    )
                  )}
                </div>

                {!isDone && (
                  <>
                    <div className={styles.grid}>
                      <label>
                        {requiredLabel(t.courseCode)}
                        <input {...requiredField(`${draft.key}-courseCode`)} maxLength={30} value={draft.courseCode} onChange={(e) => patchDraft(draft.key, { courseCode: e.target.value })} />
                        {fieldError(`${draft.key}-courseCode`)}
                      </label>
                      <label className={styles.span2}>
                        {requiredLabel(t.courseName)}
                        <input {...requiredField(`${draft.key}-name`)} maxLength={150} value={draft.name} onChange={(e) => patchDraft(draft.key, { name: e.target.value })} />
                        {fieldError(`${draft.key}-name`)}
                      </label>
                      <div className={styles.typeField}>
                        <label>
                          {requiredLabel(t.courseType)}
                          {draft.courseType === "OTHER" ? (
                            <>
                              <input {...requiredField(`${draft.key}-customCourseType`)} placeholder={t.customCourseType} maxLength={30} value={draft.customCourseType} onChange={(e) => patchDraft(draft.key, { customCourseType: e.target.value })} />
                              {fieldError(`${draft.key}-customCourseType`)}
                            </>
                          ) : (
                            <select {...requiredField(`${draft.key}-courseType`)} value={draft.courseType} onChange={(e) => patchDraft(draft.key, { courseType: e.target.value })}>
                              {COURSE_TYPES.map((type) => (
                                <option key={type} value={type}>{type === "OTHER" ? t.other : type}</option>
                              ))}
                            </select>
                          )}
                        </label>
                        {draft.courseType === "OTHER" && (
                          <button type="button" className={styles.link} onClick={() => patchDraft(draft.key, { courseType: "LEC" })}>
                            {t.standardTypes}
                          </button>
                        )}
                      </div>
                      <label>
                        {requiredLabel(t.weekFrom)}
                        <select {...requiredField(`${draft.key}-weekFrom`)} value={draft.weekFrom} onChange={(e) => updateWeekFrom(draft.key, e.target.value)}>
                          {Number(draft.weekFrom) > weekOptionCount && <option value={draft.weekFrom} disabled>{draft.weekFrom}</option>}
                          {Array.from({ length: weekOptionCount }, (_, index) => index + 1).map((week) => <option key={week} value={week}>{week}</option>)}
                        </select>
                        {fieldError(`${draft.key}-weekFrom`)}
                      </label>
                      <label>
                        {requiredLabel(t.weekTo)}
                        <select {...requiredField(`${draft.key}-weekTo`)} value={draft.weekTo} onChange={(e) => updateWeekTo(draft.key, e.target.value)}>
                          {Number(draft.weekTo) > weekOptionCount && <option value={draft.weekTo} disabled>{draft.weekTo}</option>}
                          {Array.from({ length: weekOptionCount }, (_, index) => index + 1).map((week) => <option key={week} value={week} disabled={week < Number(draft.weekFrom)}>{week}</option>)}
                        </select>
                        {fieldError(`${draft.key}-weekTo`)}
                      </label>
                    </div>

                    <h4>{t.slots}</h4>
                    {draft.slots.map((slot, index) => slotRow(draft, slot, index))}
                    <button {...field(`${draft.key}-addSlot`)} type="button" className={styles.link} onClick={() => patchDraft(draft.key, { slots: [...draft.slots, blankSlot()] })}>
                      <Plus size={14} aria-hidden="true" /> {t.addSlot}
                    </button>
                    {fieldError(`${draft.key}-addSlot`)}

                    <h4>{t.extras}</h4>
                    {draft.extras.map((extra, index) => extraRow(draft, extra, index))}
                    <button type="button" className={styles.link} onClick={() => patchDraft(draft.key, { extras: [...draft.extras, blankExtra()] })}>
                      <Plus size={14} aria-hidden="true" /> {t.addExtra}
                    </button>

                    <label className={styles.paste}>
                      {t.description}
                      <textarea {...field(`${draft.key}-description`)} rows={2} maxLength={2000} value={draft.description} onChange={(e) => patchDraft(draft.key, { description: e.target.value })} />
                      {fieldError(`${draft.key}-description`)}
                    </label>
                  </>
                )}
                {errors[draft.key] && <p className={styles.error} role="alert">{localizeMessage(errors[draft.key], language)}</p>}
              </section>
            );
          })}

          <button
            type="button"
            className={styles.link}
            onClick={() => setDrafts((list) => [
              ...list,
              { ...blankDraft(), weekTo: String(availableWeeks >= 1 && availableWeeks <= 60 ? availableWeeks : 18) },
            ])}
          >
            <Plus size={14} aria-hidden="true" /> {t.addClass}
          </button>
        </div>

        <footer className={styles.footer}>
          <button type="button" className={styles.secondary} onClick={onClose}>{t.cancel}</button>
          <button type="button" className={styles.primary} disabled={saving || remaining.length === 0} onClick={() => void submit()}>
            {saving ? t.saving : t.create(remaining.length)}
          </button>
        </footer>
      </div>
    </div>
  );
}

function LectureField({
  t,
  file,
  onChange,
}: {
  t: Copy;
  file: File | null;
  onChange: (file: File | null) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className={styles.lecture} title={t.lectureHint}>
      <span>{t.lecture}</span>
      <div>
        <button type="button" className={styles.secondary} onClick={() => input.current?.click()}>
          <Paperclip size={14} aria-hidden="true" /> {file ? file.name : t.chooseLecture}
        </button>
        {file && (
          <button type="button" className={styles.iconButton} aria-label={t.remove} onClick={() => onChange(null)}>
            <X size={14} aria-hidden="true" />
          </button>
        )}
      </div>
      <input
        ref={input}
        type="file"
        accept={LECTURE_FILE_TYPES}
        hidden
        onChange={(e) => {
          onChange(e.target.files?.[0] ?? null);
          e.target.value = "";
        }}
      />
    </div>
  );
}
