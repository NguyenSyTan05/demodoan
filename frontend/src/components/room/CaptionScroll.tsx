"use client";

import { useEffect, useRef } from "react";
import type { TranScript } from "@/types";

/**
 * Khung chữ phụ đề giữ NGUYÊN kích thước như trước (chừng 2–3 dòng) nhưng có thanh cuộn: chứa toàn bộ các câu của phiên,
 * câu mới nhất ở dưới cùng. Tự trượt xuống câu mới khi đang ở cuối; cuộn lên đọc lại thì không bị kéo xuống.
 */
export default function CaptionScroll({ items, empty, className = "" }: { items: TranScript[]; empty: string; className?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const follow = useRef(true);

  useEffect(() => {
    const el = box.current;
    if (el && follow.current) el.scrollTop = el.scrollHeight;
  }, [items]);

  return (
    <div
      ref={box}
      role="log"
      aria-live="polite"
      tabIndex={0}
      onScroll={() => {
        const el = box.current;
        if (el) follow.current = el.scrollHeight - el.clientHeight - el.scrollTop < 24;
      }}
      className={`max-h-14 overflow-y-auto overscroll-contain pr-1 break-words focus:outline-none focus-visible:ring-1 focus-visible:ring-blue-400 ${className}`}
    >
      {items.length === 0 ? empty : items.map((item, index) => (
        <p key={item.id} className={index === items.length - 1 ? "" : "opacity-70"}>{item.text}</p>
      ))}
    </div>
  );
}

/**
 * Chế độ "Tất cả": MỘT khung cuộn chung, mỗi câu gồm dòng EN rồi dòng VI ngay bên dưới (không tách thành hai cột riêng),
 * để cuộn một lần là đọc được cả bản gốc lẫn bản dịch của cùng một câu.
 */
export function CaptionScrollBoth({ enTrans, vnTrans, enLabel, viLabel, empty, className = "" }: {
  enTrans: TranScript[]; vnTrans: TranScript[]; enLabel: string; viLabel: string; empty: string; className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const viById = new Map(vnTrans.map((item) => [item.id, item.text]));
  const known = new Set(enTrans.map((item) => item.id));
  const rows: { id: string; en?: string; vi?: string }[] = [
    ...enTrans.map((item) => ({ id: item.id, en: item.text, vi: viById.get(item.id) })),
    ...vnTrans.filter((item) => !known.has(item.id)).map((item) => ({ id: item.id, vi: item.text })),
  ];

  useEffect(() => {
    const el = box.current;
    if (el && follow.current) el.scrollTop = el.scrollHeight;
  }, [enTrans, vnTrans]);

  return (
    <div
      ref={box}
      role="log"
      aria-live="polite"
      tabIndex={0}
      onScroll={() => {
        const el = box.current;
        if (el) follow.current = el.scrollHeight - el.clientHeight - el.scrollTop < 24;
      }}
      className={`max-h-24 overflow-y-auto overscroll-contain pr-1 break-words focus:outline-none focus-visible:ring-1 focus-visible:ring-blue-400 ${className}`}
    >
      {rows.length === 0 ? empty : rows.map((row, index) => (
        <div key={row.id} className={`${index === rows.length - 1 ? "" : "opacity-70"} ${index ? "mt-1.5" : ""}`}>
          {row.en && <p><strong className="text-blue-300">{enLabel}: </strong>{row.en}</p>}
          {row.vi && <p className="text-emerald-300"><strong>{viLabel}: </strong>{row.vi}</p>}
        </div>
      ))}
    </div>
  );
}
