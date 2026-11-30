import api from "./api";

export type LessonSummary = {
  id: string;
  sessionId: string;
  lessonTitle: string | null;
  detectedSubject: string | null;
  overview: string | null;
  lectureStructure: unknown;
  keyConcepts: unknown;
  vocabulary: unknown;
  examples: unknown;
  keyTakeaways: unknown;
  furtherClarification: unknown;
  generationStatus: "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";
  createdAt: string | null;
  updatedAt: string | null;
};

export async function fetchSessionSummaries(sessionId: string): Promise<LessonSummary[]> {
  const { data } = await api.get<{ summaries: LessonSummary[] }>(
    `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}/summaries`,
  );
  return data.summaries;
}
