"use client";

import { useEffect, useRef, type PointerEvent } from "react";
import { Eraser } from "lucide-react";

/** Một nét bút: màu + chuỗi "x,y x,y …" theo khung trang slide chuẩn hóa 0..1000 (không phụ thuộc kích thước hay mức phóng to). */
export type Stroke = { color: string; points: string };

export const PEN_COLORS = { blue: "#2563eb", yellow: "#facc15" } as const;
const MAX_POINTS = 5500; // dưới giới hạn 6000 điểm mỗi trang của ai-service

const lineProps = (stroke: Stroke) => ({
  stroke: stroke.color,
  opacity: stroke.color === PEN_COLORS.yellow ? 0.5 : 1,
  vectorEffect: "non-scaling-stroke" as const,
  strokeWidth: stroke.color === PEN_COLORS.yellow ? 10 : 3,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  fill: "none",
});

const pointCount = (strokes: Stroke[]) => strokes.reduce((total, stroke) => total + stroke.points.split(" ").length, 0);

/** Lớp chỉ xem: nét bút của giảng viên hiện trên trang slide (không bắt chuột để không cản thao tác bên dưới). */
export function PenDisplay({ strokes, label }: { strokes: Stroke[]; label: string }) {
  if (!strokes.length) return null;
  return <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" role="img" aria-label={label}
    className="pointer-events-none absolute inset-0 z-10 h-full w-full">
    {strokes.map((stroke, i) => <polyline key={i} points={stroke.points} {...lineProps(stroke)} />)}
  </svg>;
}

/** Lớp vẽ của giảng viên (điều khiển từ ngoài): `onStrokes(danh sách mới, đã_xong_nét)`. */
export function PenDrawLayer({ strokes, onStrokes, color, label }: {
  strokes: Stroke[]; onStrokes: (next: Stroke[], final: boolean) => void; color: string; label: string;
}) {
  const pointer = useRef<number | null>(null);
  const live = useRef<Stroke[]>(strokes);
  useEffect(() => { live.current = strokes; });

  function point(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const x = Math.min(1000, Math.max(0, (event.clientX - box.left) / box.width * 1000));
    const y = Math.min(1000, Math.max(0, (event.clientY - box.top) / box.height * 1000));
    return x.toFixed(1) + "," + y.toFixed(1);
  }

  return <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-label={label}
    className="absolute inset-0 z-10 h-full w-full cursor-crosshair touch-none"
    onPointerDown={event => {
      if (pointCount(live.current) >= MAX_POINTS || live.current.length >= 290) return; // đầy: yêu cầu xóa bớt
      pointer.current = event.pointerId;
      event.currentTarget.setPointerCapture(event.pointerId);
      onStrokes([...live.current, { color, points: point(event) }], false);
    }}
    onPointerMove={event => {
      if (pointer.current !== event.pointerId || pointCount(live.current) >= MAX_POINTS) return;
      const next = point(event);
      const all = live.current;
      onStrokes(all.map((stroke, i) => i + 1 === all.length ? { ...stroke, points: stroke.points + " " + next } : stroke), false);
    }}
    onPointerUp={event => {
      if (pointer.current !== event.pointerId) return;
      pointer.current = null;
      onStrokes(live.current, true);
    }}
    onPointerCancel={() => { if (pointer.current !== null) { pointer.current = null; onStrokes(live.current, true); } }}>
    <rect width="1000" height="1000" fill="transparent" />
    {strokes.map((stroke, i) => <polyline key={i} points={stroke.points} {...lineProps(stroke)} />)}
  </svg>;
}

export function PenToolbar({ color, onColor, onClear, t }: {
  color: string; onColor: (value: string) => void; onClear: () => void; t: (vi: string, en: string) => string;
}) {
  return <div className="absolute top-3 right-3 z-30 flex items-center gap-2 rounded-xl bg-slate-900 p-2 text-white">
    <button type="button" className="size-5 cursor-pointer rounded-full bg-blue-600 aria-pressed:ring-2" aria-label={t("Bút xanh", "Blue pen")}
      aria-pressed={color === PEN_COLORS.blue} onClick={() => onColor(PEN_COLORS.blue)} />
    <button type="button" className="size-5 cursor-pointer rounded-full bg-yellow-400 aria-pressed:ring-2" aria-label={t("Bút vàng", "Yellow pen")}
      aria-pressed={color === PEN_COLORS.yellow} onClick={() => onColor(PEN_COLORS.yellow)} />
    <button type="button" className="cursor-pointer" aria-label={t("Xóa nét vẽ của trang này", "Clear this page's drawing")} onClick={onClear}><Eraser size={17} /></button>
  </div>;
}
