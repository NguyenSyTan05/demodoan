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
