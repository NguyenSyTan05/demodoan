"use client";

import { useCallback, useEffect, useState } from "react";
import { Maximize2, Minimize2, Minus, Plus, ScanSearch } from "lucide-react";
import { useAppLanguage } from "@/lib/language";

export const ZOOM_STEPS = [1, 1.25, 1.5, 2, 3] as const;

/**
 * Phóng to / thu nhỏ và toàn màn hình cho khung slide. Trạng thái chỉ nằm trong trình duyệt của từng người:
 * không gửi qua WebSocket và không lưu máy chủ, nên người này phóng to không làm đổi màn hình người khác.
 *
 * Toàn màn hình dùng Fullscreen API; trình duyệt không hỗ trợ (ví dụ Safari trên iPhone) thì chuyển sang
 * "toàn khung" bằng CSS (fixed, kín màn hình) để vẫn dùng được.
 *
 * Trả về `attach` (ref dạng hàm gắn vào khung) và `view` (trạng thái + hàm điều khiển) tách riêng để trình kiểm tra
 * của React không coi cả `view` là ref khi `attach` được đặt vào thuộc tính `ref`.
 */
export function useStageView(onNavigate?: (direction: -1 | 1) => void) {
  const [element, setElement] = useState<HTMLDivElement | null>(null);  // ref dạng hàm: tránh đọc ref trong lúc render
  const [zoomIndex, setZoomIndex] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const [pseudo, setPseudo] = useState(false);

  useEffect(() => {
    const onChange = () => { if (!document.fullscreenElement) setExpanded(value => pseudo ? value : false); };
    document.addEventListener("fullscreenchange", onChange);
    return () => document.removeEventListener("fullscreenchange", onChange);
  }, [pseudo]);

  useEffect(() => {
    if (!expanded) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && pseudo) { setExpanded(false); setPseudo(false); }
      else if (event.key === "ArrowRight" || event.key === "PageDown") onNavigate?.(1);
      else if (event.key === "ArrowLeft" || event.key === "PageUp") onNavigate?.(-1);
      else if (event.key === "+" || event.key === "=") setZoomIndex(value => Math.min(ZOOM_STEPS.length - 1, value + 1));
      else if (event.key === "-") setZoomIndex(value => Math.max(0, value - 1));
      else return;
      if (event.key !== "Escape") event.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [expanded, pseudo, onNavigate]);

  const toggleExpanded = useCallback(() => {
    if (expanded) {
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => {});
      setExpanded(false);
      setPseudo(false);
      return;
    }
    if (element?.requestFullscreen) {
      element.requestFullscreen().then(() => { setPseudo(false); setExpanded(true); })
        .catch(() => { setPseudo(true); setExpanded(true); });
    } else {
      setPseudo(true);
      setExpanded(true);
    }
  }, [expanded, element]);

  return { attach: setElement, view: {
    zoom: ZOOM_STEPS[zoomIndex] as number,
    expanded,
    /** Thêm vào className của khung slide. */
    frameClass: expanded ? (pseudo ? "fixed! inset-0! z-[70] h-dvh! max-h-none! w-screen rounded-none! bg-white" : "bg-white") : "",
    zoomIn: () => setZoomIndex(value => Math.min(ZOOM_STEPS.length - 1, value + 1)),
    zoomOut: () => setZoomIndex(value => Math.max(0, value - 1)),
    resetZoom: () => setZoomIndex(0),
    toggleExpanded,
    canZoomIn: zoomIndex < ZOOM_STEPS.length - 1,
    canZoomOut: zoomIndex > 0,
  } };
}

export type StageView = ReturnType<typeof useStageView>["view"];

const button = "grid size-9 shrink-0 cursor-pointer place-items-center rounded-lg text-white hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40";

export function StageControls({ view }: { view: StageView }) {
  const language = useAppLanguage();
  const t = (vi: string, en: string) => language === "vi" ? vi : en;
  return <div role="toolbar" aria-label={t("Phóng to / toàn màn hình", "Zoom and full screen")}
    className="absolute right-3 bottom-3 z-30 flex items-center gap-0.5 rounded-xl bg-slate-900/90 p-1 shadow-lg">
    <button type="button" className={button} aria-label={t("Thu nhỏ", "Zoom out")} disabled={!view.canZoomOut} onClick={view.zoomOut}><Minus size={16} /></button>
    <span className="min-w-11 text-center text-xs font-semibold text-white" aria-live="polite">{Math.round(view.zoom * 100)}%</span>
    <button type="button" className={button} aria-label={t("Phóng to", "Zoom in")} disabled={!view.canZoomIn} onClick={view.zoomIn}><Plus size={16} /></button>
    <button type="button" className={button} aria-label={t("Vừa khung", "Fit to frame")} disabled={view.zoom === 1} onClick={view.resetZoom}><ScanSearch size={16} /></button>
    <button type="button" className={button} aria-pressed={view.expanded}
      aria-label={view.expanded ? t("Thoát toàn màn hình", "Exit full screen") : t("Toàn màn hình", "Full screen")} onClick={view.toggleExpanded}>
      {view.expanded ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
    </button>
  </div>;
}
