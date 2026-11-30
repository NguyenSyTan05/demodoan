/**
 * Cầu nối tương thích cho trình duyệt cũ (điện thoại đời cũ không cập nhật được hệ điều hành, Safari/Chrome WebView cũ).
 * Những API dưới đây chỉ có từ Safari 15.4 / Chrome 92–103; thiếu chúng thì trang vào lớp bị lỗi trắng hoặc hộp thoại không mở.
 */

/** Phần tử cuối của mảng (thay `array.at(-1)`, thiếu ở Safari < 15.4, Chrome < 92). */
export function last<T>(items: readonly T[] | null | undefined): T | undefined {
  return items && items.length ? items[items.length - 1] : undefined;
}

/** Tín hiệu hủy sau `ms` mili giây (thay `AbortSignal.timeout`, thiếu ở Safari < 16, Chrome < 103). */
export function timeoutSignal(ms: number): AbortSignal {
  if (typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function") return AbortSignal.timeout(ms);
  const controller = new AbortController();
  setTimeout(() => controller.abort(), ms);
  return controller.signal;
}

/**
 * Mở hộp thoại: dùng `showModal()` nếu trình duyệt hỗ trợ `<dialog>`, nếu không thì đặt thuộc tính `open`
 * (hiện được, mất nền mờ và khóa tiêu điểm nhưng vẫn dùng được thay vì không mở).
 */
export function openDialog(dialog: HTMLDialogElement | null | undefined): void {
  if (!dialog || dialog.open) return;
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}

/** Đóng hộp thoại, kể cả khi trình duyệt không có `close()`. */
export function closeDialog(dialog: HTMLDialogElement | null | undefined): void {
  if (!dialog || !dialog.open) return;
  if (typeof dialog.close === "function") dialog.close();
  else dialog.removeAttribute("open");
}
