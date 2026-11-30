const URGENT_NOTIFICATION_WINDOW_MS = 5 * 60_000;

export function isUrgentStudentNotification(startsAt: string | null | undefined, now: number): boolean {
  if (!startsAt) return false;
  const start = Date.parse(startsAt);
  const remaining = start - now;
  return Number.isFinite(start) && remaining >= 0 && remaining <= URGENT_NOTIFICATION_WINDOW_MS;
}
