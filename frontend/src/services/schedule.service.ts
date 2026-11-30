import api from "./api";

export type ScheduleType = "CLASS" | "OTHER";

export type ScheduleItem = {
  id: string;
  type: ScheduleType;
  title: string;
  description: string;
  roomName: string;
  location?: string;
  meetingUrl: string;
  startsAt: string;
  endsAt: string;
  status: string;
  classId: string;
  classCode: string;
  className: string;
  instructor: string;
  sessionId: string | null;
  sessionStatus: string | null;
  deliveryMode: "ONLINE" | "OFFLINE" | null;
};

export async function fetchSchedule(
  start: Date,
  end: Date,
  types: ScheduleType[] = ["CLASS"],
): Promise<ScheduleItem[]> {
  const response = await api.get<{ items: ScheduleItem[] }>("/auth/lecturer/schedule", {
    params: { start: start.toISOString(), end: end.toISOString(), types: types.join(",") },
  });
  return response.data.items ?? [];
}

export async function fetchStudentSchedule(start: Date, end: Date, signal?: AbortSignal): Promise<ScheduleItem[]> {
  const response = await api.get<{ items: ScheduleItem[] }>("/auth/student/schedule", {
    params: { start: start.toISOString(), end: end.toISOString() },
    signal,
  });
  return response.data.items ?? [];
}

export function sessionDetailsHref(item: ScheduleItem): string | null {
  if (!item.sessionId) return null;
  const path = `/giangvien/classroom/${encodeURIComponent(item.sessionId)}`;
  switch (item.sessionStatus) {
    case "LIVE":
      return `${path}?status=live`;
    case "ENDED":
    case "CANCELLED":
      return `${path}?status=ended`;
    default:
      return `${path}?status=upcoming`;
  }
}
