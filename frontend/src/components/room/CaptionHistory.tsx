"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowDown } from "lucide-react";
import type { TranScript } from "@/types";

type Props = {
  enTrans: TranScript[];
  vnTrans: TranScript[];
  showEn: boolean;
  showVi: boolean;
  /** Nhãn hiển thị; truyền sẵn để dùng chung cho giao diện giảng viên (chỉ tiếng Việt) và sinh viên (VI/EN). */
  labels: { enLabel: string; viLabel: string; empty: string; waitingVi: string; latest: string; region: string };
  /** Chiều cao tối đa của vùng cuộn (class Tailwind). */
  heightClass?: string;
};

const NEAR_BOTTOM_PX = 36;

/**
 * Cột phụ đề/dịch thuật cuộn được: giữ toàn bộ lịch sử của phiên để xem lại câu cũ.
 * Tự cuộn xuống câu mới nhất khi người xem đang ở cuối; nếu họ cuộn lên đọc lại thì KHÔNG giật xuống,
 * và hiện nút "Mới nhất" để quay về.
 */
export default function CaptionHistory({ enTrans, vnTrans, showEn, showVi, labels, heightClass = "max-h-44" }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const [behind, setBehind] = useState(false);

  const viById = new Map(vnTrans.map((item) => [item.id, item.text]));
  // Lấy đủ mọi id: bản tiếng Anh có thể đến trước bản dịch, hoặc ngược lại khi chỉ có một chiều.
  const ids = new Set<string>();
  const rows: { id: string; en?: string; vi?: string }[] = [];
  for (const item of enTrans) {
    ids.add(item.id);
    rows.push({ id: item.id, en: item.text, vi: viById.get(item.id) });
  }
  for (const item of vnTrans) {
    if (!ids.has(item.id)) rows.push({ id: item.id, vi: item.text });
  }

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    if (follow.current) el.scrollTop = el.scrollHeight;
    else setBehind(true);
  }, [enTrans, vnTrans]);

  function onScroll() {
    const el = box.current;
    if (!el) return;
    const atBottom = el.scrollHeight - el.clientHeight - el.scrollTop < NEAR_BOTTOM_PX;
    follow.current = atBottom;
    if (atBottom) setBehind(false);
  }

  function jumpToLatest() {
    const el = box.current;
    if (!el) return;
    follow.current = true;
    setBehind(false);
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }

  const visible = rows.filter((row) => (showEn && row.en) || (showVi && (row.vi || row.en)));

  return (
    <div className="relative">
      <div
        ref={box}
        role="log"
        aria-live="polite"
        aria-label={labels.region}
        tabIndex={0}
        onScroll={onScroll}
        className={`${heightClass} space-y-2 overflow-y-auto overscroll-contain pr-1 text-sm break-words focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400`}
      >
        {visible.length === 0 && <p className="text-slate-400">{labels.empty}</p>}
        {visible.map((row, index) => {
          const latest = index === visible.length - 1;
          return (
            <div key={row.id} className={`rounded-lg px-2 py-1 ${latest ? "bg-slate-800/70" : "opacity-85"}`}>
              {showEn && row.en && (
                <p><strong className="text-blue-300">{labels.enLabel}: </strong>{row.en}</p>
              )}
              {showVi && (
                <p className="text-emerald-300">
                  <strong>{labels.viLabel}: </strong>{row.vi ?? <span className="text-slate-500">{labels.waitingVi}</span>}
                </p>
              )}
            </div>
          );
        })}
      </div>
      {behind && (
        <button
          type="button"
          onClick={jumpToLatest}
          className="absolute right-2 bottom-2 inline-flex cursor-pointer items-center gap-1 rounded-full bg-[#1d63ed] px-3 py-1 text-xs font-semibold text-white shadow-lg"
        >
          <ArrowDown size={13} /> {labels.latest}
        </button>
      )}
    </div>
  );
}
