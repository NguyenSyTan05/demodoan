"use client";

import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { ChevronDown, ChevronUp, GripVertical, RotateCcw } from "lucide-react";
import { useAppLanguage } from "@/lib/language";

type Position = { x: number; y: number };

const STEP = 16;
const BIG_STEP = 64;
const storeKey = (key: string) => "classbridge.panel." + key;

function readStored(key: string): { fx: number; fy: number } | null {
  try {
    const raw = window.localStorage.getItem(storeKey(key));
    if (!raw) return null;
    const value = JSON.parse(raw) as { fx?: unknown; fy?: unknown };
    return typeof value.fx === "number" && typeof value.fy === "number" ? { fx: value.fx, fy: value.fy } : null;
  } catch { return null; }
}

function writeStored(key: string, value: { fx: number; fy: number } | null) {
  try {
    if (value) window.localStorage.setItem(storeKey(key), JSON.stringify(value));
    else window.localStorage.removeItem(storeKey(key));
  } catch { /* chế độ riêng tư hoặc chặn lưu trữ: bỏ qua, chỉ không nhớ vị trí */ }
}

/**
 * Khung nổi kéo được (chuột, cảm ứng, bàn phím) đặt trong một phần tử cha có `position: relative`.
 * - Mặc định nằm góc dưới bên trái (màn hình hẹp: phía trên) để không đè nút phóng to ở góc dưới bên phải; kéo ở tay nắm (hoặc nhấn phím mũi tên khi tay nắm đang được chọn, Shift = bước lớn).
 * - Trên khung cha nhỏ (điện thoại) khung bắt đầu ở dạng thu gọn.
 * - Không bao giờ ra ngoài khung cha: đổi cỡ cửa sổ/xoay màn hình thì tự kéo lại vào vùng nhìn.
 * - Nhớ vị trí (theo tỉ lệ khung cha) trong trình duyệt; nút "Đưa về vị trí mặc định"; nút thu gọn chỉ còn thanh tiêu đề.
 */
export default function FloatingPanel({ storageKey, title, actions, children, className = "" }: {
  storageKey: string;
  title: ReactNode;
  /** Nút bổ sung đặt cạnh nút thu gọn trên thanh tiêu đề (ví dụ nút đóng). */
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const language = useAppLanguage();
  const t = (vi: string, en: string) => language === "vi" ? vi : en;
  const [element, setElement] = useState<HTMLElement | null>(null);  // ref dạng hàm: tránh đọc ref khi render
  const [position, setPosition] = useState<Position | null>(null);   // null = vị trí mặc định (CSS)
  const [collapsed, setCollapsed] = useState(false);
  const [compact, setCompact] = useState(false);   // khung cha nhỏ: neo ở góc trên, bắt đầu thu gọn
  const drag = useRef<{ id: number; startX: number; startY: number; from: Position } | null>(null);

  const bounds = useCallback(() => {
    const parent = element?.offsetParent as HTMLElement | null;
    if (!element || !parent) return null;
    return { maxX: Math.max(0, parent.clientWidth - element.offsetWidth), maxY: Math.max(0, parent.clientHeight - element.offsetHeight) };
  }, [element]);

  const clamp = useCallback((value: Position): Position => {
    const limit = bounds();
    if (!limit) return value;
    return { x: Math.min(limit.maxX, Math.max(0, value.x)), y: Math.min(limit.maxY, Math.max(0, value.y)) };
  }, [bounds]);

  const save = useCallback((value: Position) => {
    const limit = bounds();
    if (limit) writeStored(storageKey, { fx: limit.maxX ? value.x / limit.maxX : 0, fy: limit.maxY ? value.y / limit.maxY : 0 });
  }, [bounds, storageKey]);

  // Khôi phục vị trí đã nhớ khi khung vừa gắn vào trang.
  useEffect(() => {
    if (!element) return;
    const stored = readStored(storageKey);
    const limit = bounds();
    if (stored && limit) setPosition({ x: Math.round(stored.fx * limit.maxX), y: Math.round(stored.fy * limit.maxY) });
    // Khung cha nhỏ (điện thoại): bắt đầu ở dạng thu gọn để không che slide và các nút phóng to; người dùng mở ra khi cần.
    const parent = element.offsetParent as HTMLElement | null;
    if (parent && (parent.clientHeight < 400 || parent.clientWidth < 520)) { setCompact(true); setCollapsed(true); }
  }, [element, storageKey, bounds]);

  // Đổi cỡ cửa sổ / cỡ khung / thu gọn: kéo lại vào vùng nhìn.
  useEffect(() => {
    if (!element) return;
    const reclamp = () => setPosition(previous => previous ? clamp(previous) : previous);
    window.addEventListener("resize", reclamp);
    const observer = new ResizeObserver(reclamp);
    observer.observe(element);
    if (element.offsetParent) observer.observe(element.offsetParent);
    return () => { window.removeEventListener("resize", reclamp); observer.disconnect(); };
  }, [element, clamp]);

  function current(): Position {
    const parent = element?.offsetParent as HTMLElement | null;
    if (!element || !parent) return { x: 0, y: 0 };
    const box = element.getBoundingClientRect();
    const parentBox = parent.getBoundingClientRect();
    return { x: box.left - parentBox.left, y: box.top - parentBox.top };
  }

  function onPointerDown(event: PointerEvent<HTMLElement>) {
    if (event.button !== 0 || (event.target as HTMLElement).closest("button:not([data-drag-handle]), a, input, select, textarea")) return;
    const from = position ?? current();
    drag.current = { id: event.pointerId, startX: event.clientX, startY: event.clientY, from };
    event.currentTarget.setPointerCapture(event.pointerId);
    setPosition(from);
  }

  function onPointerMove(event: PointerEvent<HTMLElement>) {
    const state = drag.current;
    if (!state || state.id !== event.pointerId) return;
    setPosition(clamp({ x: state.from.x + event.clientX - state.startX, y: state.from.y + event.clientY - state.startY }));
  }

  function endDrag(event: PointerEvent<HTMLElement>) {
    const state = drag.current;
    if (!state || state.id !== event.pointerId) return;
    drag.current = null;
    save(clamp({ x: state.from.x + event.clientX - state.startX, y: state.from.y + event.clientY - state.startY }));
  }

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const step = event.shiftKey ? BIG_STEP : STEP;
    const delta: Record<string, Position> = { ArrowLeft: { x: -step, y: 0 }, ArrowRight: { x: step, y: 0 }, ArrowUp: { x: 0, y: -step }, ArrowDown: { x: 0, y: step } };
    const move = delta[event.key];
    if (!move) return;
    event.preventDefault();
    const base = position ?? current();
    const next = clamp({ x: base.x + move.x, y: base.y + move.y });
    setPosition(next);
    save(next);
  }

  function reset() {
    setPosition(null);
    writeStored(storageKey, null);
  }

  const iconButton = "grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg text-white/80 hover:bg-white/15 hover:text-white";

  return <section ref={setElement} role="group" aria-label={typeof title === "string" ? title : undefined}
    style={position ? { left: position.x, top: position.y } : undefined}
    className={"absolute z-30 flex max-h-[calc(100%-1rem)] flex-col overflow-hidden rounded-[20px] border border-blue-700/55 bg-[#192133] text-white shadow-2xl " +
      (collapsed ? "w-auto max-w-[min(calc(100%-1.5rem),280px)] " : "w-[min(calc(100%-1.5rem),380px)] ") +
      (position ? "" : compact ? "top-3 left-3 " : "bottom-3 left-3 max-sm:top-3 max-sm:bottom-auto ") + className}>
    <div className="flex cursor-grab touch-none items-center gap-1 border-b border-white/10 px-2 py-1.5 select-none active:cursor-grabbing"
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={endDrag} onPointerCancel={endDrag}>
      <button type="button" data-drag-handle className={iconButton + " cursor-grab"} aria-label={t("Di chuyển khung (dùng phím mũi tên)", "Move panel (use the arrow keys)")}
        title={t("Kéo để di chuyển", "Drag to move")} onKeyDown={onKeyDown}><GripVertical size={16} /></button>
      <div className="min-w-0 flex-1 truncate text-xs font-bold text-blue-300">{title}</div>
      <button type="button" className={iconButton} aria-label={t("Đưa về vị trí mặc định", "Reset position")} title={t("Đưa về vị trí mặc định", "Reset position")}
        disabled={!position} onClick={reset}><RotateCcw size={14} /></button>
      <button type="button" className={iconButton} aria-expanded={!collapsed} aria-label={collapsed ? t("Mở rộng khung", "Expand panel") : t("Thu nhỏ khung", "Collapse panel")}
        onClick={() => setCollapsed(value => !value)}>{collapsed ? <ChevronDown size={16} /> : <ChevronUp size={16} />}</button>
      {actions}
    </div>
    {!collapsed && <div className="min-h-0 overflow-auto p-3">{children}</div>}
  </section>;
}
