/**
 * Thông báo thống nhất trong ứng dụng, thay cho window.alert / window.confirm của trình duyệt
 * (hộp thoại "app.classbridgedtu.id.vn cho biết" gây khó hiểu và không đúng giao diện).
 *
 *   notify.error("Không thể lưu.");            // thanh thông báo nổi, tự ẩn
 *   notify.success("Đã lưu.");
 *   if (await confirmDialog({ message: "Xóa lớp này?", danger: true })) { ... }
 *
 * Hiển thị bởi <NotifyHost /> (đặt một lần ở layout gốc). Dùng được ở mọi nơi, kể cả ngoài component.
 */
export type NotifyKind = "success" | "error" | "info";
export type Toast = { id: number; kind: NotifyKind; message: string };
export type ConfirmRequest = {
  id: number;
  message: string;
  title?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
  resolve: (accepted: boolean) => void;
};
export type ConfirmOptions = Omit<ConfirmRequest, "id" | "resolve">;

type State = { toasts: Toast[]; confirms: ConfirmRequest[] };

let state: State = { toasts: [], confirms: [] };
let nextId = 1;
const listeners = new Set<() => void>();
const EMPTY: State = { toasts: [], confirms: [] };

function update(next: State) {
  state = next;
  listeners.forEach(listener => listener());
}

export function subscribeNotify(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}
export const getNotifyState = () => state;
export const getServerNotifyState = () => EMPTY;

export function dismissToast(id: number) {
  update({ ...state, toasts: state.toasts.filter(toast => toast.id !== id) });
}

function push(kind: NotifyKind, message: string) {
  const text = String(message || "").trim();
  if (!text) return;
  // Cùng một nội dung đang hiện thì không chồng thêm.
  if (state.toasts.some(toast => toast.kind === kind && toast.message === text)) return;
  const id = nextId++;
  update({ ...state, toasts: [...state.toasts.slice(-3), { id, kind, message: text }] });
  if (typeof window !== "undefined") window.setTimeout(() => dismissToast(id), kind === "error" ? 9000 : 5000);
}

export const notify = {
  success: (message: string) => push("success", message),
  error: (message: string) => push("error", message),
  info: (message: string) => push("info", message),
};

export function confirmDialog(options: ConfirmOptions | string): Promise<boolean> {
  const request = typeof options === "string" ? { message: options } : options;
  if (typeof window === "undefined") return Promise.resolve(false);
  return new Promise(resolve => {
    update({ ...state, confirms: [...state.confirms, { ...request, id: nextId++, resolve }] });
  });
}

export function settleConfirm(id: number, accepted: boolean) {
  const request = state.confirms.find(item => item.id === id);
  if (!request) return;
  update({ ...state, confirms: state.confirms.filter(item => item.id !== id) });
  request.resolve(accepted);
}

/** Lấy câu thông báo do máy chủ trả về (JSON `message`), nếu không có thì dùng câu mặc định; kèm gợi ý khi mất kết nối. */
export function apiErrorMessage(error: unknown, fallback: string, offline = "Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại."): string {
  const failure = error as { response?: { status?: number; data?: { message?: unknown; msg?: unknown } }; request?: unknown; code?: string };
  const body = failure?.response?.data;
  const message = typeof body?.message === "string" ? body.message : typeof body?.msg === "string" ? body.msg : "";
  if (message) return message;
  if (failure?.response?.status === 413) return "Tệp quá lớn (tối đa 20 MB).";
  if (failure?.response?.status === 401) return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.";
  if (failure?.response?.status === 403) return "Bạn không có quyền thực hiện thao tác này.";
  if (failure && !failure.response && failure.request) return offline;
  return fallback;
}
