"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import Image from "next/image";
import { useRouter } from "next/navigation";
import { LuMaximize2, LuSend, LuX } from "react-icons/lu";
import { useAppLanguage } from "@/lib/language";
import { getStoredSession } from "@/lib/session";
import {
  fetchChatbotSuggestions,
  sendChatbotMessage,
  type ChatbotAction,
} from "@/services/chatbot.service";
import StudentCourseChat from "./StudentCourseChat";
import "./chatbot.css";

type ChatMessage = {
  id: number;
  from: "bot" | "user";
  text: string;
  actions?: ChatbotAction[];
};

const HISTORY_KEY = "cb_chatbot_history";
const MAX_HISTORY = 40;
const MAX_LENGTH = 500;

const COPY = {
  vi: {
    title: "Trợ lý ClassBridge",
    subtitle: "Hỏi cách dùng hệ thống",
    greeting: "Xin chào! Mình có thể giúp bạn dùng ClassBridge. Hãy chọn một gợi ý hoặc nhập câu hỏi.",
    placeholder: "Nhập câu hỏi...",
    send: "Gửi",
    close: "Đóng trợ lý",
    expand: "Mở trang trợ lý",
    thinking: "Đang trả lời...",
    error: "Không thể kết nối trợ lý. Vui lòng thử lại.",
  },
  en: {
    title: "ClassBridge assistant",
    subtitle: "Ask how to use the system",
    greeting: "Hello! I can help you use ClassBridge. Pick a suggestion or type your question.",
    placeholder: "Type your question...",
    send: "Send",
    close: "Close assistant",
    expand: "Open assistant page",
    thinking: "Replying...",
    error: "Could not reach the assistant. Please try again.",
  },
} as const;

function loadHistory(): ChatMessage[] {
  try {
    const parsed = JSON.parse(sessionStorage.getItem(HISTORY_KEY) || "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

type Props = { variant: "popup" | "page"; onClose?: () => void };

export default function ChatbotPanel({ variant, onClose }: Props) {
  const language = useAppLanguage();
  const t = COPY[language];
  const router = useRouter();
  const role = getStoredSession()?.user.role;
  const student = role === "sinh_vien" || role === "student";
  const [messages, setMessages] = useState<ChatMessage[]>(() => student ? [] : loadHistory());
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const nextId = useRef(messages.reduce((max, message) => Math.max(max, message.id), 0) + 1);

  useEffect(() => {
    let active = true;
    if (student) return;
    fetchChatbotSuggestions(language)
      .then((list) => {
        if (active) setSuggestions(list);
      })
      .catch(() => {
        if (active) setSuggestions([]);
      });
    return () => {
      active = false;
    };
  }, [language, student]);

  useEffect(() => {
    if (student) return;
    sessionStorage.setItem(HISTORY_KEY, JSON.stringify(messages.slice(-MAX_HISTORY)));
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages, busy, student]);

  const ask = async (raw: string) => {
    const text = raw.trim().slice(0, MAX_LENGTH);
    if (!text || busy) return;
    const base = nextId.current;
    nextId.current += 2;
    setMessages((list) => [...list, { id: base, from: "user", text }]);
    setDraft("");
    setBusy(true);
    setFailed(false);
    try {
      const answer = await sendChatbotMessage(text, language);
      setMessages((list) => [
        ...list,
        { id: base + 1, from: "bot", text: answer.reply, actions: answer.actions },
      ]);
      setSuggestions(answer.suggestions);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void ask(draft);
  };

  const go = (href: string) => {
    onClose?.();
    router.push(href);
  };

  return (
    <section className={`cbot-panel cbot-panel--${variant}`} aria-label={t.title}>
      <header className="cbot-head">
        <span className="cbot-avatar" aria-hidden="true">
          <Image src="/classbridge-logo-transparent.png" alt="" width={30} height={30} />
        </span>
        <div className="cbot-head-text">
          <strong>{t.title}</strong>
          <span>{student ? (language === "vi" ? "Hỏi đáp theo học liệu của lớp" : "Ask about your course materials") : t.subtitle}</span>
        </div>
        {variant === "popup" && (
          <>
            <button type="button" className="cbot-icon-btn" onClick={() => go("/chatbot")} aria-label={t.expand} title={t.expand}>
              <LuMaximize2 size={16} aria-hidden="true" />
            </button>
            <button type="button" className="cbot-icon-btn" onClick={onClose} aria-label={t.close} title={t.close}>
              <LuX size={18} aria-hidden="true" />
            </button>
          </>
        )}
      </header>

      {student ? <StudentCourseChat/> : <><div className="cbot-body" aria-live="polite">
        <div className="cbot-msg cbot-msg--bot">{t.greeting}</div>
        {messages.map((message) => (
          <div key={message.id} className={`cbot-msg cbot-msg--${message.from}`}>
            {message.text}
            {message.actions && message.actions.length > 0 && (
              <div className="cbot-actions">
                {message.actions.map((action) => (
                  <button key={action.href} type="button" onClick={() => go(action.href)}>
                    {action.label}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
        {busy && <div className="cbot-msg cbot-msg--bot cbot-msg--typing">{t.thinking}</div>}
        {failed && <div className="cbot-msg cbot-msg--error" role="alert">{t.error}</div>}
        <div ref={endRef} />
      </div>

      {suggestions.length > 0 && (
        <div className="cbot-suggestions">
          {suggestions.map((suggestion) => (
            <button key={suggestion} type="button" disabled={busy} onClick={() => void ask(suggestion)}>
              {suggestion}
            </button>
          ))}
        </div>
      )}

      <form className="cbot-form" onSubmit={onSubmit}>
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          placeholder={t.placeholder}
          maxLength={MAX_LENGTH}
          aria-label={t.placeholder}
        />
        <button type="submit" disabled={busy || !draft.trim()} aria-label={t.send} title={t.send}>
          <LuSend size={17} aria-hidden="true" />
        </button>
      </form></>}
    </section>
  );
}
