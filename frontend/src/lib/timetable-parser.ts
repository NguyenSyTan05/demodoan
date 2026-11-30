export type ClassMode = "OFFLINE" | "ONLINE";

export type SlotDraft = {
  weekday: string;
  startTime: string;
  endTime: string;
  room: string;
  location: string;
  mode: ClassMode;
  /** Danh sách tuần hủy, ví dụ "9, 10, 18". */
  cancelledWeeks: string;
  lectureFile: File | null;
};

export type ExtraDraft = {
  date: string;
  startTime: string;
  endTime: string;
  room: string;
  location: string;
  mode: ClassMode;
  lectureFile: File | null;
};

export type ClassDraft = {
  key: string;
  courseCode: string;
  name: string;
  courseType: string;
  customCourseType: string;
  weekFrom: string;
  weekTo: string;
  description: string;
  slots: SlotDraft[];
  extras: ExtraDraft[];
};

export const COURSE_TYPES = ["LEC", "PRJ", "LAB", "SEM", "TUT", "OTHER"] as const;

export const WEEKDAY_CODES: Record<string, string> = {
  T2: "MO", T3: "TU", T4: "WE", T5: "TH", T6: "FR", T7: "SA", CN: "SU",
};
export const WEEKDAY_LABELS: Record<string, string> = {
  MO: "T2", TU: "T3", WE: "T4", TH: "T5", FR: "T6", SA: "T7", SU: "CN",
};

let counter = 0;
const nextKey = () => `draft-${Date.now()}-${counter++}`;

export const blankSlot = (): SlotDraft => ({
  weekday: "", startTime: "", endTime: "", room: "", location: "", mode: "OFFLINE",
  cancelledWeeks: "", lectureFile: null,
});

export const blankExtra = (): ExtraDraft => ({
  date: "", startTime: "", endTime: "", room: "", location: "", mode: "OFFLINE", lectureFile: null,
});

export const blankDraft = (): ClassDraft => ({
  key: nextKey(), courseCode: "", name: "", courseType: "LEC", customCourseType: "", weekFrom: "1", weekTo: "18",
  description: "", slots: [blankSlot()], extras: [],
});

const clean = (value: string) =>
  value
    .replace(/[\u00a0\u200b]/g, " ")
    .replace(/[–—−]/g, "-")
    .replace(/[ \t]+/g, " ")
    .trim();

const pad = (value: string | number) => String(value).padStart(2, "0");
const toTime = (hour: string, minute: string) => `${pad(hour)}:${minute}`;
const isOnline = (text: string) => /online|trực tuyến|zoom|teams|meet/i.test(text);

/** "T3: 09:15–11:15" -> các buổi trong tuần (chưa có phòng/địa điểm). */
export function parseSlotTimes(text: string) {
  const pattern =
    /(?<![A-Za-z])(T[2-7]|CN)\s*[:：]\s*(\d{1,2})\s*[:.hH]\s*(\d{2})\s*[-~]\s*(\d{1,2})\s*[:.hH]\s*(\d{2})/gi;
  return [...clean(text).matchAll(pattern)].map((m) => ({
    weekday: WEEKDAY_CODES[m[1].toUpperCase()],
    startTime: toTime(m[2], m[3]),
    endTime: toTime(m[4], m[5]),
  }));
}

/** "Tuần hủy: T5: Hủy 9, 10, 11" -> { TH: "9, 10, 11" }. */
export function parseCancelledWeeks(text: string) {
  const result: Record<string, string> = {};
  const pattern = /\b(T[2-7]|CN)\s*[:：]\s*Hủy\s*([\d\s,;.]+)/gi;
  for (const m of clean(text).matchAll(pattern)) {
    const weeks = (m[2].match(/\d+/g) ?? []).join(", ");
    if (weeks) result[WEEKDAY_CODES[m[1].toUpperCase()]] = weeks;
  }
  return result;
}

export function parseWeekRange(text: string): { from: string; to: string } | null {
  const range = clean(text).match(/(?<![:\d])(\d{1,2})\s*-\s*(\d{1,2})(?![\d:])/);
  if (range) return { from: range[1], to: range[2] };
  const single = clean(text).match(/^\D*(\d{1,2})\D*$/);
  return single ? { from: single[1], to: single[1] } : null;
}

/** "04/10/2026: 07:00-10:15, P.216, Hòa Khánh Nam - Tòa Nhà G" (nhiều dòng) -> lịch bổ sung. */
export function parseExtraSessions(text: string): ExtraDraft[] {
  const source = clean(text);
  const header = /(\d{1,2})\/(\d{1,2})\/(\d{4})\s*[:：]?\s*(\d{1,2})\s*[:.hH]\s*(\d{2})\s*-\s*(\d{1,2})\s*[:.hH]\s*(\d{2})/g;
  const matches = [...source.matchAll(header)];
  return matches.map((m, index) => {
    const end = index + 1 < matches.length ? matches[index + 1].index : source.length;
    const rest = source
      .slice(m.index + m[0].length, end)
      .replace(/^[\s,;:]+/, "")
      .replace(/\s*\n\s*/g, " ")
      .trim();
    const [room = "", ...location] = rest.split(",").map((part) => part.trim());
    return {
      date: `${m[3]}-${pad(m[2])}-${pad(m[1])}`,
      startTime: toTime(m[4], m[5]),
      endTime: toTime(m[6], m[7]),
      room,
      location: location.join(", "),
      mode: isOnline(rest) ? "ONLINE" : "OFFLINE",
      lectureFile: null,
    };
  });
}

const lines = (text: string) =>
  text
    .split(/\r?\n/)
    .map((line) => clean(line))
    .filter(Boolean);

/** Gán danh sách dòng (phòng / địa điểm) cho từng buổi: một dòng dùng chung, nhiều dòng theo thứ tự. */
function pick(values: string[], index: number) {
  if (values.length === 0) return "";
  return values.length === 1 ? values[0] : (values[index] ?? values[values.length - 1]);
}

export type RawClassCells = {
  courseCode?: string;
  name?: string;
  courseType?: string;
  weeks?: string;
  time?: string;
  room?: string;
  location?: string;
  extra?: string;
};

/** Dựng một lớp từ các ô của một dòng trong bảng (Excel/CSV). */
export function draftFromCells(cells: RawClassCells): ClassDraft {
  const draft = blankDraft();
  draft.courseCode = clean(cells.courseCode ?? "");
  draft.name = clean(cells.name ?? "");
  const type = clean(cells.courseType ?? "").toUpperCase();
  draft.courseType = (COURSE_TYPES as readonly string[]).includes(type) ? type : type ? "OTHER" : "LEC";
  if (type && !(COURSE_TYPES as readonly string[]).includes(type)) draft.customCourseType = clean(cells.courseType ?? "");
  const weeks = parseWeekRange(cells.weeks ?? "");
  if (weeks) {
    draft.weekFrom = weeks.from;
    draft.weekTo = weeks.to;
  }
  const cancelled = parseCancelledWeeks(cells.time ?? "");
  const rooms = lines(cells.room ?? "");
  const locations = lines(cells.location ?? "");
  const slots = parseSlotTimes(cells.time ?? "").map((slot, index) => {
    const location = pick(locations, index);
    return {
      ...blankSlot(),
      ...slot,
      room: pick(rooms, index),
      location,
      mode: (isOnline(location) || isOnline(pick(rooms, index)) ? "ONLINE" : "OFFLINE") as ClassMode,
      cancelledWeeks: cancelled[slot.weekday] ?? "",
    };
  });
  draft.slots = slots;
  draft.extras = parseExtraSessions(cells.extra ?? "");
  if (slots.length === 0 && draft.extras.length === 0) draft.slots = [blankSlot()];
  return draft;
}

const HEADER_ALIASES: Record<keyof RawClassCells, string[]> = {
  courseCode: ["ten lop", "ma lop", "lop", "class", "class name", "class code"],
  name: ["ten mon", "mon hoc", "ten mon hoc", "course", "course name", "subject"],
  courseType: ["loai hinh", "loai", "type"],
  weeks: ["tuan hoc", "tuan", "weeks", "week"],
  time: ["thoi gian", "gio hoc", "time", "schedule time"],
  room: ["phong", "room"],
  location: ["dia diem", "co so", "location", "campus"],
  extra: ["lich bo sung", "bo sung", "extra", "additional"],
};

export const normalizeHeader = (value: unknown) =>
  String(value ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/gi, "d")
    .toLowerCase()
    .replace(/[^a-z0-9 ]/g, " ")
    .replace(/\s+/g, " ")
    .trim();

/** Đọc bảng (hàng đầu là tiêu đề như bảng đăng ký học phần). Trả về các lớp và số dòng bị bỏ qua. */
export function draftsFromTable(rows: unknown[][]) {
  const headerIndex = rows.slice(0, 10).findIndex((row) => {
    const recognised = row.filter((cell) =>
      Object.values(HEADER_ALIASES).some((aliases) => aliases.includes(normalizeHeader(cell))),
    );
    return recognised.length >= 3;
  });
  if (headerIndex < 0) return { drafts: [] as ClassDraft[], skipped: rows.length, headerFound: false };

  const columns = new Map<keyof RawClassCells, number>();
  rows[headerIndex].forEach((cell, index) => {
    const normalized = normalizeHeader(cell);
    (Object.keys(HEADER_ALIASES) as (keyof RawClassCells)[]).forEach((field) => {
      if (!columns.has(field) && HEADER_ALIASES[field].includes(normalized)) columns.set(field, index);
    });
  });

  const drafts: ClassDraft[] = [];
  let skipped = 0;
  for (const row of rows.slice(headerIndex + 1)) {
    if (row.every((cell) => String(cell ?? "").trim() === "")) continue;
    const cells: RawClassCells = {};
    columns.forEach((index, field) => {
      cells[field] = String(row[index] ?? "");
    });
    if (!cells.courseCode?.trim() && !cells.name?.trim()) {
      skipped += 1;
      continue;
    }
    drafts.push(draftFromCells(cells));
  }
  return { drafts, skipped, headerFound: true };
}

const CODE_PATTERN = /[A-Za-z]{2,4}(?:-[A-Za-z]{1,4})?\s\d{3}(?:\s[A-Za-z]{1,3})?/;

/** Văn bản tự do (kết quả OCR từ ảnh hoặc dán từ bảng): tách theo cột "Loại hình" (LEC/PRJ/LAB...). */
export function draftsFromFreeText(raw: string): ClassDraft[] {
  const all = raw.split(/\r?\n/).map((line) => line.replace(/[\u00a0\u200b]/g, " "));
  const typeLine = (line: string) => /\b(LEC|PRJ|LAB|SEM|TUT)\b/.test(line);
  const starts = all.flatMap((line, index) => (typeLine(line) ? [index] : []));
  return starts.map((start, i) => {
    const block = all.slice(start, i + 1 < starts.length ? starts[i + 1] : all.length).join("\n");
    const first = all[start];
    const typeMatch = first.match(/\b(LEC|PRJ|LAB|SEM|TUT)\b/)!;
    const before = clean(first.slice(0, typeMatch.index));
    const codeMatch = before.match(CODE_PATTERN);
    const code = codeMatch ? codeMatch[0] : before.split(" ")[0] ?? "";
    const name = clean(codeMatch ? before.replace(codeMatch[0], "") : before.slice(code.length));
    const draft = draftFromCells({
      courseCode: code,
      name,
      courseType: typeMatch[1],
      weeks: clean(first.slice((typeMatch.index ?? 0) + typeMatch[0].length)),
      time: block,
      extra: block,
    });
    return draft;
  });
}
