"use client";

import { useEffect, useRef } from "react";
import type { TranScript } from "@/types";
import { useAppLanguage } from "@/lib/language";

/** Thứ tự câu từ id "seg-<n>" hoặc "seg-<đời>-<n>" (ai-service khởi động lại thì số câu đếm lại, đời tăng):
 *  xếp theo đời rồi theo số câu; id khác xếp cuối theo thứ tự chèn. */
const segmentOrder = (id: string) => {
  const match = /^seg-(?:(\d+)-)?(\d+)$/.exec(id);
  return match ? Number(match[1] ?? 0) * 1e9 + Number(match[2]) : Number.MAX_SAFE_INTEGER;
};

/** Nội dung một ô phụ đề: đánh dấu lời gốc, và báo "không dịch được" thay vì để trống/"…". */
function CaptionText({ item, t }: { item?: TranScript; t: (vi: string, en: string) => string }) {
  if (!item) return null;
  if (item.failed) return <span className="italic text-amber-300">{t("(Không dịch được câu này)", "(Could not translate this line)")}</span>;
  return <>
    {item.original && <span className="mr-1.5 rounded bg-slate-700 px-1 py-px align-middle text-[10px] font-semibold uppercase tracking-wide text-slate-200"
      title={t("Lời gốc giảng viên nói", "What the lecturer said")}>{t("Gốc", "Original")}</span>}
    {item.text}
  </>;
}

/**
 * Khung chữ phụ đề giữ NGUYÊN kích thước như trước (chừng 2–3 dòng) nhưng có thanh cuộn: chứa toàn bộ các câu của phiên,
 * câu mới nhất ở dưới cùng. Tự trượt xuống câu mới khi đang ở cuối; cuộn lên đọc lại thì không bị kéo xuống.
 */
export default function CaptionScroll({ items, empty, className = "" }: { items: TranScript[]; empty: string; className?: string }) {
  const box = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const language = useAppLanguage();
  const t = (vi: string, en: string) => (language === "vi" ? vi : en);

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
        <p key={item.id} className={index === items.length - 1 ? "" : "opacity-70"}><CaptionText item={item} t={t} /></p>
      ))}
    </div>
  );
}

/**
 * Chế độ "Tất cả": hai cột EN | VI cạnh nhau, mỗi hàng là MỘT câu (lời gốc ở cột ngôn ngữ giảng viên nói, bản dịch ở cột kia,
 * thẳng hàng), nhưng chỉ có MỘT thanh cuộn chung cho cả hai bên nên cuộn là cả hai cùng chạy. Tiêu đề cột dính ở đầu khung.
 * Hàng xếp theo số thứ tự câu, kể cả câu chỉ có một cột (ví dụ dịch lỗi khi nạp lại lịch sử).
 */
export function CaptionScrollBoth({ enTrans, vnTrans, enLabel, viLabel, enBadge, viBadge, empty, className = "" }: {
  enTrans: TranScript[]; vnTrans: TranScript[]; enLabel: string; viLabel: string;
  enBadge?: string; viBadge?: string; empty: string; className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const language = useAppLanguage();
  const t = (vi: string, en: string) => (language === "vi" ? vi : en);
  const enById = new Map(enTrans.map((item) => [item.id, item]));
  const viById = new Map(vnTrans.map((item) => [item.id, item]));
  const ids = [...new Set([...enTrans.map((item) => item.id), ...vnTrans.map((item) => item.id)])];
  const firstSeen = new Map(ids.map((id, index) => [id, index]));
  const rows = ids
    .sort((a, b) => segmentOrder(a) - segmentOrder(b) || firstSeen.get(a)! - firstSeen.get(b)!)
    .map((id) => ({ id, en: enById.get(id), vi: viById.get(id) }));

  useEffect(() => {
    const el = box.current;
    if (el && follow.current) el.scrollTop = el.scrollHeight;
  }, [enTrans, vnTrans]);

  const cell = "min-w-0 rounded-xl bg-slate-900/50 px-2.5 py-1.5";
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
      className={`max-h-[min(8rem,26dvh)] max-lg:landscape:max-h-[46dvh] overflow-y-auto overscroll-contain pr-1 break-words focus:outline-none focus-visible:ring-1 focus-visible:ring-blue-400 ${className}`}
    >
      <div className="sticky top-0 z-10 grid grid-cols-2 gap-2 bg-[#121c35] pb-1">
        <div className={`${cell} flex items-center justify-between gap-2`}>
          <strong className="text-blue-300">{enLabel}</strong>{enBadge && <span className="shrink-0 text-xs text-blue-200">{enBadge}</span>}
        </div>
        <div className={`${cell} flex items-center justify-between gap-2`}>
          <strong className="text-emerald-300">{viLabel}</strong>{viBadge && <span className="shrink-0 text-xs text-emerald-300">{viBadge}</span>}
        </div>
      </div>
      {rows.length === 0 ? <p className="px-1 text-slate-400">{empty}</p> : rows.map((row, index) => (
        <div key={row.id} className={`grid grid-cols-2 gap-2 ${index ? "mt-1.5" : ""} ${index === rows.length - 1 ? "" : "opacity-70"}`}>
          <p className={`${cell} text-slate-100`}><CaptionText item={row.en} t={t} /></p>
          <p className={`${cell} text-slate-100`}><CaptionText item={row.vi} t={t} /></p>
        </div>
      ))}
    </div>
  );
}
