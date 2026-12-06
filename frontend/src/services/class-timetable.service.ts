import api from "./api";
import type { ClassDraft } from "@/lib/timetable-parser";
import type { ClassItem } from "@/page/giangvien/classes/classTypes";
import type { LocalizedMessage } from "@/lib/language";

export function localizedTimetableError(data: unknown, fallback: LocalizedMessage): LocalizedMessage {
  if (!data || typeof data !== "object") return fallback;
  const vi = "message" in data && typeof data.message === "string" ? data.message : fallback[0];
  const en = "message_en" in data && typeof data.message_en === "string" ? data.message_en : fallback[1];
  return [vi || fallback[0], en || fallback[1]];
}

export async function listLecturerClasses(signal?: AbortSignal): Promise<ClassItem[]> {
  const response = await api.get<{ classes: ClassItem[] }>("/auth/lecturer/classes", {
    signal,
    timeout: 15000,
  });
  if (!Array.isArray(response.data?.classes)) {
    throw new Error("Invalid class list response");
  }
  return response.data.classes;
}

type OptionalText = string | null;

export type LecturerClassDetail = {
  class: {
    classCode: string; name: string; description: OptionalText;
    semester: OptionalText; academicYear: OptionalText; status: string;
    createdAt: string; updatedAt: string; courseType: OptionalText;
    customCourseType: OptionalText; courseCode: OptionalText;
    courseName: OptionalText; courseDepartment: OptionalText; courseDescription: OptionalText;
  };
  schedules: {
    id: string; type: string; title: string; description: OptionalText;
    startTime: string; endTime: string; room: OptionalText; location: OptionalText;
    meetingUrl: OptionalText; recurrence: OptionalText; status: string;
  }[];
  sessions: {
    id: string; scheduleId: OptionalText; title: string; description: OptionalText;
    startedAt: OptionalText; endedAt: OptionalText; status: string;
    mode: OptionalText; createdAt: string; studentCount: number;
    questionCount: number; unansweredCount: number;
  }[];
  slides: {
    id: string; sessionId: string; slideNumber: number; title: OptionalText;
    extractedText: OptionalText; createdAt: string;
  }[];
  transcripts: {
    id: string; sessionId: string; chunkIndex: number;
    startSeconds: number | string | null; endSeconds: number | string | null;
    originalText: string; language: string; confidence: number | string | null;
    sourceType: string; createdAt: string;
    translations: { targetLanguage: string; translatedText: string; createdAt: string }[];
  }[];
  summaries: {
    id: string; sessionId: string; lessonTitle: OptionalText; detectedSubject: OptionalText;
    overview: OptionalText; lectureStructure: unknown; keyConcepts: unknown;
    vocabulary: unknown; examples: unknown; keyTakeaways: unknown;
    furtherClarification: unknown; generationStatus: string;
    createdAt: string; updatedAt: string;
  }[];
  questions: {
    id: string; sessionId: string; sessionTitle: string; originalText: string;
    translatedText: OptionalText; language: string; status: string; isAnonymous: boolean;
    createdAt: string; slideNumber: number | null; slideTitle: OptionalText;
    groupTitle: OptionalText; topicLabel: OptionalText; groupSummary: OptionalText;
    answerEn: OptionalText; answerVi: OptionalText; answerSource: OptionalText;
    answeredAt: OptionalText;
  }[];
  quickQuestions: {
    id: string; sessionId: string; sessionTitle: string; questionText: string;
    questionType: string; payload: unknown; timeLimitSeconds: number | null;
    isPublished: boolean; openedAt: OptionalText; closedAt: OptionalText;
    createdAt: string; responseCount: number; correctCount: number;
    options: { text: string; order: number; isCorrect: boolean }[];
  }[];
  members: { code: string; name: string; status: string; joinedAt: string; joinedVia: string }[];
  files: {
    id: string; sessionId: OptionalText; name: string; originalName: OptionalText;
    category: string; size: number | null; visibility: string; uploadedAt: string;
  }[];
};

export async function getLecturerClassDetail(classId: string): Promise<LecturerClassDetail> {
  const response = await api.get<LecturerClassDetail>(
    `/auth/lecturer/classes/${encodeURIComponent(classId)}/detail`,
  );
  return response.data;
}

export type CreatedSchedule = {
  scheduleId: string;
  sessionId: string;
  slotIndex: number | null;
  week: number | null;
  date: string;
};

export type CreatedClass = {
  id: string;
  classCode: string;
  sessionCount: number;
  scheduleIds: CreatedSchedule[];
};

const weekNumbers = (text: string) => (text.match(/\d+/g) ?? []).map(Number);

export async function createClassFromTimetable(
  draft: ClassDraft,
  semesterStart: string,
): Promise<CreatedClass> {
  const response = await api.post<CreatedClass>("/auth/lecturer/classes/timetable", {
    courseCode: draft.courseCode,
    name: draft.name,
    courseType: draft.courseType,
    customCourseType: draft.courseType === "OTHER" ? draft.customCourseType : "",
    description: draft.description,
    semesterStart,
    weekFrom: Number(draft.weekFrom),
    weekTo: Number(draft.weekTo),
    slots: draft.slots.map((slot) => ({
      weekday: slot.weekday,
      startTime: slot.startTime,
      endTime: slot.endTime,
      room: slot.room,
      location: slot.location,
      mode: slot.mode,
      cancelledWeeks: weekNumbers(slot.cancelledWeeks),
    })),
    extraSessions: draft.extras.map((extra) => ({
      date: extra.date,
      startTime: extra.startTime,
      endTime: extra.endTime,
      room: extra.room,
      location: extra.location,
      mode: extra.mode,
    })),
  });
  return response.data;
}

export async function uploadLecture(classId: string, scheduleId: string, file: File): Promise<void> {
  const form = new FormData();
  form.append("file", file);
  await api.post(
    `/auth/lecturer/classes/${encodeURIComponent(classId)}/sessions/${encodeURIComponent(scheduleId)}/upload-slides`,
    form,
    { headers: { "Content-Type": "multipart/form-data" } },
  );
}

export async function uploadClassMaterial(
  classId: string,
  file: File,
  sessionId?: string,
): Promise<void> {
  const form = new FormData();
  form.append("file", file);
  const base = `/auth/lecturer/classes/${encodeURIComponent(classId)}`;
  const endpoint = sessionId
    ? `${base}/session-materials/${encodeURIComponent(sessionId)}`
    : `${base}/materials`;
  await api.post(endpoint, form, { headers: { "Content-Type": "multipart/form-data" } });
}
