"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAppLanguage } from "@/lib/language";
import { getStoredSession } from "@/lib/session";
import api from "@/services/api";
import ChatbotPanel from "./ChatbotPanel";
import { useAccountSettings } from "../settings/AccountSettings";
import "./chatbot.css";

/** Bong bóng chat (logo ClassBridge) cố định ở góc phải dưới; ẩn trên trang /chatbot. */
export default function ChatbotWidget({ raised = false }: { raised?: boolean }) {
  const language = useAppLanguage();
  const { preferences } = useAccountSettings();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [forwardedCount, setForwardedCount] = useState(0);
  const isChatbotPage = pathname === "/chatbot";
  const isLecturer = ["giang_vien", "lecturer"].includes(getStoredSession()?.user.role ?? "");

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  useEffect(() => {
    if (!isLecturer) {
      return;
    }
    let active = true;
    const refreshInbox = () => {
      void api.get<{ items: { status: string }[] }>("/chatbot/inbox")
        .then(({ data }) => {
          if (active) setForwardedCount((data.items ?? []).filter((item) => item.status !== "ANSWERED").length);
        })
        .catch(() => {
          // The next scheduled refresh retries a transient connection failure.
        });
    };
    const onVisible = () => {
      if (document.visibilityState === "visible") refreshInbox();
    };
    refreshInbox();
    const timer = window.setInterval(refreshInbox, 30_000);
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("online", refreshInbox);
    return () => {
      active = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("online", refreshInbox);
    };
  }, [isLecturer]);

  if (isChatbotPage) return null;

  const label = language === "en" ? "Open ClassBridge assistant" : "Mở trợ lý ClassBridge";
  const forwardedLabel = language === "vi" ? "ClassBot chuyển tiếp" : "Forwarded by ClassBot";
  const forwardedSummary = language === "vi" ? `${forwardedCount} câu hỏi cần phản hồi`
    : `${forwardedCount} ${forwardedCount === 1 ? "question needs" : "questions need"} a reply`;

  return (
    <div className={`cbot-widget ${raised ? "cbot-widget--raised" : ""}`}>
      {isLecturer && preferences.notifications && forwardedCount > 0 && (
        <Link className="cbot-forwarded-notice" href="/giangvien/qna?tab=bot">
          <strong>{forwardedLabel}</strong>
          <span>{forwardedSummary}</span>
        </Link>
      )}
      {open && <ChatbotPanel variant="popup" onClose={() => setOpen(false)} />}
      {!open && (
        <button
          type="button"
          className="cbot-bubble"
          onClick={() => setOpen(true)}
          aria-label={label}
          title={label}
        >
          <Image src="/classbridge-logo-transparent.png" alt="" width={44} height={44} />
          {isLecturer && preferences.notifications && forwardedCount > 0 && <span className="cbot-forwarded-badge" aria-label={`${forwardedLabel}. ${forwardedSummary}`}>{forwardedCount}</span>}
        </button>
      )}
    </div>
  );
}
