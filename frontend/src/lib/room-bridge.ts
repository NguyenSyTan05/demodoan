/**
 * Cầu nối giữa trang chính và phòng học của GIẢNG VIÊN khi phòng được giữ sống trong một khung (iframe) ở layout gốc
 * (xem components/room/RoomHost.tsx): giảng viên sang trang khác thì phòng thu thành cửa sổ nhỏ nổi và vẫn chạy
 * (micro, phụ đề, kênh slide không đứt).
 *
 * - Tắt tính năng: đặt NEXT_PUBLIC_ROOM_MINIMIZE=0 (rồi build lại) — phòng quay về chạy trực tiếp trong trang /room như cũ.
 * - Phòng trong khung chạy với địa chỉ /room?session=<id>&embed=1; mọi điều hướng ra ngoài phòng (liên kết, nút Thoát)
 *   được chuyển cho trang chính xử lý bằng postMessage (cùng nguồn gốc).
 */

export const ROOM_MINIMIZE_ENABLED = process.env.NEXT_PUBLIC_ROOM_MINIMIZE !== "0";

const SOURCE = "classbridge-room";

export type RoomMessage =
  | { source: typeof SOURCE; type: "navigate"; href: string }
  | { source: typeof SOURCE; type: "exit"; href: string }
  | { source: typeof SOURCE; type: "mic"; on: boolean }
  | { source: typeof SOURCE; type: "ended" };   // buổi học đã kết thúc (giảng viên bấm Kết thúc ở trang khác)

/** Thông điệp gửi đi (không kèm `source`, hàm gửi tự thêm). Omit phân phối qua từng kiểu để giữ nguyên các trường riêng. */
type Outgoing<T> = T extends unknown ? Omit<T, "source"> : never;

export function roomEmbedUrl(sessionId: string): string {
  return "/room?session=" + encodeURIComponent(sessionId) + "&embed=1";
}

/** Đang chạy bên trong khung của trang chính. */
export function isEmbeddedRoom(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.self !== window.top && new URLSearchParams(window.location.search).get("embed") === "1";
  } catch {
    return false; // không đọc được window.top (khác nguồn gốc): coi như không nhúng
  }
}

export function postToHost(message: Outgoing<RoomMessage>): void {
  try {
    window.parent.postMessage({ source: SOURCE, ...message }, window.location.origin);
  } catch { /* trang chính đã đóng */ }
}

/** Chỉ nhận thông điệp đúng định dạng của phòng học (đã kiểm origin ở nơi gọi). */
export function parseRoomMessage(data: unknown): RoomMessage | null {
  if (!data || typeof data !== "object") return null;
  const value = data as Record<string, unknown>;
  if (value.source !== SOURCE) return null;
  if ((value.type === "navigate" || value.type === "exit") && typeof value.href === "string") {
    const href = safeAppHref(value.href);
    return href ? { source: SOURCE, type: value.type, href } : null;
  }
  if (value.type === "mic" && typeof value.on === "boolean") return { source: SOURCE, type: "mic", on: value.on };
  if (value.type === "ended") return { source: SOURCE, type: "ended" };
  return null;
}

/** Đường dẫn nội bộ an toàn (cùng nguồn gốc, không phải javascript:/trang ngoài), hoặc null. */
export function safeAppHref(raw: string | null | undefined): string | null {
  if (!raw || raw.startsWith("#")) return null;
  try {
    const url = new URL(raw, window.location.origin);
    if (url.origin !== window.location.origin) return null;
    return url.pathname + url.search + url.hash;
  } catch {
    return null;
  }
}
