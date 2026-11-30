export type CaptionLangFilter = "EN" | "VI" | "ALL";

export function getVisibleCaptionTracks(mode: CaptionLangFilter) {
  if (mode === "EN") return { showEn: true, showVi: false };
  if (mode === "VI") return { showEn: false, showVi: true };
  return { showEn: true, showVi: true };
}

export interface QuestionCluster {
  id: string;
  classCode: string;
  sessionId: string;
  title: string;
  questionCount: number;
  questions: { id: string; text: string; isOwn?: boolean }[];
  answer: { vi: string; en: string } | null;
  escalatedFromClassBot?: boolean;
}

export function filterInRoomClusters(clusters: QuestionCluster[], classCode: string, sessionId: string) {
  return clusters.filter(cluster =>
    cluster.classCode === classCode && cluster.sessionId === sessionId && !cluster.escalatedFromClassBot);
}
