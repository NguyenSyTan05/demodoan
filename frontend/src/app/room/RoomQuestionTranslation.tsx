"use client";

import { useEffect, useRef, useState } from "react";
import { Languages } from "lucide-react";
import { aiFetch } from "@/lib/ai";

type Props = {
  value: string;
  limit: number;
  disabled: boolean;
  bidirectional?: boolean;
  t: (vi: string, en: string) => string;
  onApply: (source: string, translated: string) => void;
};

export default function RoomQuestionTranslation({ value, limit, disabled, bidirectional = false, t, onApply }: Props) {
  const request = useRef<AbortController | null>(null);
  const [working, setWorking] = useState(false);
  const [sourceLanguage, setSourceLanguage] = useState<"en" | "vi">("en");
  const [failure, setFailure] = useState("");
  const [previous, setPrevious] = useState<{ original: string; translated: string } | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  async function translate(sourceLanguage: "vi" | "en") {
    const source = value;
    if (!source.trim() || request.current || disabled) return;
    const controller = new AbortController();
    request.current = controller;
    let timedOut = false;
    const timer = window.setTimeout(() => { timedOut = true; controller.abort(); }, 60000);
    setWorking(true);
    setFailure("");
    try {
      const response = await aiFetch("/api/v1/translate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: source.trim(), source_lang: sourceLanguage }),
        signal: controller.signal,
      }, null);
      if (!response.ok) throw new Error("Translation unavailable");
      const data = await response.json();
      const translated = typeof data.translated_text === "string" ? data.translated_text.trim() : "";
      if (!translated || data.target_lang !== (sourceLanguage === "vi" ? "en" : "vi")) throw new Error("Unexpected translation");
      if (translated.length > limit) {
        setFailure(bidirectional
          ? t("Bản dịch quá dài. Hãy rút gọn câu trả lời.", "The translation is too long. Shorten your reply.")
          : t("Bản dịch quá dài. Hãy rút gọn câu hỏi.", "The translation is too long. Shorten your question."));
        return;
      }
      onApply(source, translated);
      setPrevious({ original: source, translated });
    } catch {
      if (!controller.signal.aborted || timedOut)
        setFailure(bidirectional
          ? t("Không dịch được câu trả lời. Nội dung bạn nhập vẫn được giữ.", "Could not translate the reply. Your draft is kept.")
          : t("Không dịch được câu hỏi. Nội dung bạn nhập vẫn được giữ.", "Could not translate the question. Your draft is kept."));
    } finally {
      window.clearTimeout(timer);
      request.current = null;
      if (!controller.signal.aborted || timedOut) setWorking(false);
    }
  }

  const translated = previous?.translated === value;
  const buttonClass = "inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2 py-1.5 text-blue-700 disabled:opacity-50";

  return <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
    {!translated && <>
      {bidirectional && <select aria-label={t("Chiều dịch", "Translation direction")}
        className={buttonClass + " bg-transparent"} value={sourceLanguage} disabled={disabled || working}
        onChange={event => setSourceLanguage(event.target.value === "vi" ? "vi" : "en")}>
        <option value="en">{t("Anh → Việt", "English → Vietnamese")}</option>
        <option value="vi">{t("Việt → Anh", "Vietnamese → English")}</option>
      </select>}
      <button type="button" disabled={disabled || working || !value.trim()}
        className={buttonClass} onClick={() => void translate(bidirectional ? sourceLanguage : "vi")}>
        <Languages size={15} aria-hidden="true" />
        {bidirectional ? t("Dịch", "Translate") : t("Dịch Việt → Anh", "Translate Vietnamese → English")}
      </button>
    </>}
    {translated && <button type="button" disabled={disabled || working}
      className={buttonClass} onClick={() => { onApply(value, previous.original); setPrevious(null); }}>
      {bidirectional ? t("Khôi phục bản gốc", "Restore original draft") : t("Dùng bản tiếng Việt", "Use Vietnamese draft")}
    </button>}
    {working && <span role="status">{t("Đang dịch…", "Translating…")}</span>}
    {failure && <p role="alert" className="w-full text-red-700">{failure}</p>}
  </div>;
}
