/**
 * Địa chỉ backend AI (FastAPI) và phiên học hiện tại — gom về một chỗ thay vì viết cứng
 * `http://<host>:8000` ở nhiều file.
 *
 *  - NEXT_PUBLIC_AI_URL (tuỳ chọn): ví dụ http://192.168.1.9:8000. Mặc định dùng hostname
 *    đang mở trang với cổng 8000, để mở từ thiết bị khác trong mạng LAN vẫn gọi đúng máy chủ.
 *  - Phiên học lấy từ `?session=<id>` hoặc đường dẫn `/.../classroom/<id>`.
 */

export function aiHttp(): string {
  if (process.env.NEXT_PUBLIC_AI_URL) return process.env.NEXT_PUBLIC_AI_URL.replace(/\/$/, "");
  return typeof window !== "undefined"
    ? `http://${window.location.hostname}:8000`
    : "http://localhost:8000";
}

export function aiWs(): string {
  return aiHttp().replace(/^http/, "ws");
}

/** Chỉ gọi ở trình duyệt (trong effect/handler). */
export function currentSession(): string | null {
  if (typeof window === "undefined") return null;
  const fromQuery = new URLSearchParams(window.location.search).get("session");
  if (fromQuery) return fromQuery;
  const match = window.location.pathname.match(/\/classroom\/([^/]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}

type Param = string | number | boolean | null | undefined;

/** Thêm query vào URL, bỏ qua giá trị rỗng/null. */
export function withParams(url: string, params: Record<string, Param>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") query.set(key, String(value));
  }
  const qs = query.toString();
  return qs ? `${url}${url.includes("?") ? "&" : "?"}${qs}` : url;
}

/** URL REST của backend AI, tự gắn phiên hiện tại. */
export function aiUrl(path: string, session: string | null = currentSession()): string {
  return withParams(`${aiHttp()}${path}`, { session });
}

/** Header xác thực cho backend AI: cùng JWT Flask lưu ở localStorage("token"). */
export function aiAuthHeaders(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const token = window.localStorage.getItem("token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

// ---- Thông báo lỗi quyền vào phòng (dùng chung, hiển thị bởi components/shell/AiAccessNotice) ----

export type AiAccessNoticeCode = "missingSession" | "invalidSession" | "sessionClosed" | "sessionKicked" |
  "sessionNotFound" | "sessionForbidden" | "roleForbidden";

// Mã lỗi, không phải chữ hiển thị: AiAccessNotice dịch theo ngôn ngữ người dùng đang chọn.
const AI_ACCESS_MESSAGES: { [code in AiAccessNoticeCode]: code } = {
  missingSession: "missingSession",
  invalidSession: "invalidSession",
  sessionClosed: "sessionClosed",
  sessionKicked: "sessionKicked",
  sessionNotFound: "sessionNotFound",
  sessionForbidden: "sessionForbidden",
  roleForbidden: "roleForbidden",
};

// Route REST theo phòng (cần ?session=); /questions/aggregate và /translate chỉ cần token.
const ROOM_PATH = /^\/api\/v1\/(answers|slides|questions(?!\/aggregate))(\/|\?|$)/;

let aiAccessMessage: AiAccessNoticeCode | "" = "";
let redirectingToLogin = false;
const aiAccessListeners = new Set<() => void>();

function setAiAccessMessage(message: AiAccessNoticeCode | ""): void {
  if (message === aiAccessMessage) return;
  aiAccessMessage = message;
  aiAccessListeners.forEach((listener) => listener());
}

export function subscribeAiAccessMessage(listener: () => void): () => void {
  aiAccessListeners.add(listener);
  return () => {
    aiAccessListeners.delete(listener);
  };
}

export function getAiAccessMessage(): AiAccessNoticeCode | "" {
  return aiAccessMessage;
}

export function clearAiAccessMessage(): void {
  setAiAccessMessage("");
}

/** true nếu mã lỗi này là lỗi xác thực/quyền mà aiFetch đã tự báo cho người dùng. */
export function isAiAccessStatus(status: number): boolean {
  return status === 401 || status === 403 || status === 404 || status === 422;
}

async function reportAiAccessError(path: string, res: Response): Promise<void> {
  if (res.status === 401) {
    // Token hết hạn/bị thu hồi: xoá phiên đăng nhập và quay về trang đăng nhập.
    if (redirectingToLogin) return;
    redirectingToLogin = true;
    window.localStorage.removeItem("token");
    window.localStorage.removeItem("user");
    window.location.replace("/login?expired=1");
    return;
  }
  if (!ROOM_PATH.test(path)) return;

  let detail: unknown = null;
  try {
    detail = (await res.json())?.detail;
  } catch {
    /* không phải JSON */
  }
  const code = detail && typeof detail === "object" ? (detail as { code?: unknown }).code : undefined;

  if (res.status === 403) {
    if (code === "session_kicked") notifyKicked();
    setAiAccessMessage(
      code === "session_kicked"
        ? AI_ACCESS_MESSAGES.sessionKicked
        : code === "session_closed"
        ? AI_ACCESS_MESSAGES.sessionClosed
        : code === "role_forbidden"
          ? AI_ACCESS_MESSAGES.roleForbidden
          : AI_ACCESS_MESSAGES.sessionForbidden,
    );
  } else if (res.status === 404 && code === "session_not_found") {
    setAiAccessMessage(AI_ACCESS_MESSAGES.sessionNotFound);
  } else if (res.status === 422 && typeof detail === "string") {
    // detail là chuỗi khi do kiểm tra phiên (core/auth.py); lỗi dữ liệu của pydantic là mảng.
    setAiAccessMessage(currentSession() ? AI_ACCESS_MESSAGES.invalidSession : AI_ACCESS_MESSAGES.missingSession);
  }
}

/**
 * fetch() tới REST của backend AI: tự gắn ?session=<phiên hiện tại> và Authorization: Bearer.
 * Mọi lời gọi REST tới ai-service nên đi qua hàm này.
 * Lỗi 401/403/404/422 về phiên học được tự báo bằng thông báo tiếng Việt (401: về /login?expired=1);
 * Response vẫn được trả lại nguyên vẹn cho nơi gọi.
 */
export async function aiFetch(
  path: string,
  init: RequestInit = {},
  session: string | null = currentSession(),
): Promise<Response> {
  const headers = new Headers(init.headers);
  for (const [key, value] of Object.entries(aiAuthHeaders())) {
    if (!headers.has(key)) headers.set(key, value);
  }
  const res = await fetch(aiUrl(path, session), { ...init, headers });
  if (typeof window !== "undefined" && isAiAccessStatus(res.status)) {
    void reportAiAccessError(path, res.clone()).catch(() => {});
  }
  return res;
}

/** URL WebSocket của backend AI, tự gắn phiên hiện tại. */
export function aiWsUrl(path: string, extra: Record<string, Param> = {}): string {
  return withParams(`${aiWs()}${path}`, { session: currentSession(), ...extra });
}

/** WebSocket subprotocols carry the session credential without putting it in the URL. */
export function aiWsProtocols(): string[] {
  if (typeof window === "undefined") return ["classbridge.qa.v1"];
  const token = window.localStorage.getItem("token");
  return token
    ? ["classbridge.qa.v1", `classbridge.bearer.${token}`]
    : ["classbridge.qa.v1"];
}

/**
 * Mở WebSocket tới backend AI kèm JWT. Trình duyệt không gắn được header cho WebSocket nên token đi qua
 * subprotocol `classbridge.bearer.<jwt>` (không đặt token trong URL để khỏi lộ vào log).
 */
export function aiWebSocket(url: string): WebSocket {
  const protocols = ["classbridge.ws.v1"];
  if (typeof window !== "undefined") {
    const token = window.localStorage.getItem("token");
    if (token) protocols.push(`classbridge.bearer.${token}`);
  }
  return watchKick(new WebSocket(url, protocols));
}

// ---- Giảng viên mời sinh viên ra khỏi buổi học (docs/KE_HOACH_KICK.md) ----

/** Mã đóng WebSocket mà ai-service dùng khi sinh viên bị mời ra. */
export const WS_CLOSE_KICKED = 4003;
const KICK_EVENT = "classbridge:kicked";

/** Báo cho cả trang biết sinh viên vừa bị mời ra (từ WebSocket đóng 4003 hoặc REST 403 session_kicked). */
export function notifyKicked(reason: string | null = null): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<{ reason: string | null }>(KICK_EVENT, { detail: { reason } }));
}

export function subscribeKicked(listener: (reason: string | null) => void): () => void {
  if (typeof window === "undefined") return () => {};
  const handler = (event: Event) => listener((event as CustomEvent<{ reason: string | null }>).detail?.reason ?? null);
  window.addEventListener(KICK_EVENT, handler);
  return () => window.removeEventListener(KICK_EVENT, handler);
}

/** Gắn vào mọi WebSocket tới ai-service: đóng với mã 4003 nghĩa là bị mời ra khỏi buổi học. */
export function watchKick<T extends WebSocket>(socket: T): T {
  socket.addEventListener("close", (event) => {
    if (event.code === WS_CLOSE_KICKED) notifyKicked();
  });
  return socket;
}
