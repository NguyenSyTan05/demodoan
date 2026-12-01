import api from "./api";

/** Sinh viên trong một buổi học, dành cho giảng viên phụ trách (docs/KE_HOACH_KICK.md). Không có email. */
export type SessionParticipant = {
  id: string;
  fullName: string;
  studentCode: string | null;
  avatarUrl: string | null;
  joinedAt: string | null;
  lastActiveAt: string | null;
  /** Đang ở trong phòng (đã vào, chưa rời, chưa bị mời ra). */
  inRoom: boolean;
  kicked: boolean;
  kickedAt: string | null;
  kickReason: string | null;
};

const base = (sessionId: string) => "/auth/lecturer/sessions/" + encodeURIComponent(sessionId) + "/participants";

export async function getSessionParticipants(sessionId: string, signal?: AbortSignal) {
  const { data } = await api.get<{ participants: SessionParticipant[]; kickSupported: boolean }>(base(sessionId), { signal });
  return data;
}

export async function kickParticipant(sessionId: string, studentId: string, reason: string) {
  const { data } = await api.post<{ success: boolean }>(
    base(sessionId) + "/" + encodeURIComponent(studentId) + "/kick",
    { reason: reason.trim() },
  );
  return data;
}

export async function readmitParticipant(sessionId: string, studentId: string) {
  const { data } = await api.post<{ success: boolean }>(
    base(sessionId) + "/" + encodeURIComponent(studentId) + "/readmit",
  );
  return data;
}
