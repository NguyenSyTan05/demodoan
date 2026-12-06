"use client";

import { useSyncExternalStore } from "react";
import { clearAiAccessMessage, getAiAccessMessage, subscribeAiAccessMessage, type AiAccessNoticeCode } from "../../lib/ai";
import { localizeMessage, useAppLanguage, type LocalizedMessage } from "@/lib/language";

const messages: Record<AiAccessNoticeCode, LocalizedMessage> = {
  missingSession: ["Thiếu phiên học. Hãy vào phòng từ lớp học.", "Open the room from a class to select a session."],
  invalidSession: ["Mã phiên học không hợp lệ.", "The session ID is invalid."],
  sessionClosed: ["Phiên học đã kết thúc hoặc bị hủy.", "The session has ended or was cancelled."],
  sessionKicked: ["Bạn đã được giảng viên mời ra khỏi buổi học.", "Your lecturer removed you from this session."],
  sessionNotFound: ["Không tìm thấy phiên học.", "Session not found."],
  sessionForbidden: ["Bạn không có quyền vào phòng này.", "You do not have permission to join this classroom."],
  roleForbidden: ["Bạn không có quyền thực hiện thao tác này.", "You do not have permission to perform this action."],
};

/** Thông báo lỗi phiên học/quyền vào phòng do aiFetch (lib/ai.ts) báo lên. */
export default function AiAccessNotice() {
  const language = useAppLanguage();
  const message = useSyncExternalStore(subscribeAiAccessMessage, getAiAccessMessage, () => "" as const);
  if (!message) return null;
  return (
    <div
      role="alert"
      style={{
        position: "fixed", top: 12, left: "50%", transform: "translateX(-50%)", zIndex: 1000,
        maxWidth: "calc(100vw - 32px)", display: "flex", alignItems: "center", gap: 12,
        background: "#7f1d1d", color: "#fee2e2", border: "1px solid #ef4444", borderRadius: 8,
        padding: "10px 14px", fontSize: 14, boxShadow: "0 4px 16px rgba(0,0,0,0.4)",
      }}
    >
      <span>{localizeMessage(messages[message], language)}</span>
      <button
        type="button"
        onClick={clearAiAccessMessage}
        aria-label={language === "vi" ? "Đóng thông báo" : "Dismiss notification"}
        style={{ background: "transparent", border: "none", color: "#fecaca", fontSize: 18, cursor: "pointer", lineHeight: 1 }}
      >
        ×
      </button>
    </div>
  );
}
