"use client";

import { useEffect, useRef, useSyncExternalStore } from "react";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { useAppLanguage } from "@/lib/language";
import {
  dismissToast, getNotifyState, getServerNotifyState, settleConfirm, subscribeNotify,
  type ConfirmRequest, type NotifyKind,
} from "@/lib/notify";

const tone: Record<NotifyKind, string> = {
  success: "border-emerald-300 bg-emerald-50 text-emerald-900",
  error: "border-red-300 bg-red-50 text-red-900",
  info: "border-blue-300 bg-blue-50 text-blue-900",
};
const icon = { success: CheckCircle2, error: XCircle, info: Info } as const;

function ConfirmModal({ request, vi }: { request: ConfirmRequest; vi: boolean }) {
  const ok = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    ok.current?.focus();
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") settleConfirm(request.id, false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [request.id]);
  return <div className="fixed inset-0 z-[1000] grid place-items-center bg-slate-950/60 p-4" onMouseDown={event => { if (event.target === event.currentTarget) settleConfirm(request.id, false); }}>
    <div role="alertdialog" aria-modal="true" aria-labelledby={`confirm-${request.id}`} className="w-full max-w-md rounded-2xl bg-white p-6 text-slate-800 shadow-2xl">
      <div className="flex items-start gap-3">
        <span className={`grid size-10 shrink-0 place-items-center rounded-full ${request.danger ? "bg-red-100 text-red-600" : "bg-blue-100 text-blue-600"}`}><AlertTriangle size={20} /></span>
        <div>
          <h2 id={`confirm-${request.id}`} className="text-base font-semibold">{request.title || (vi ? "Xác nhận" : "Please confirm")}</h2>
          <p className="mt-1 text-sm leading-relaxed text-slate-600">{request.message}</p>
        </div>
      </div>
      <div className="mt-6 flex justify-end gap-2">
        <button type="button" className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium hover:bg-slate-50" onClick={() => settleConfirm(request.id, false)}>{request.cancelLabel || (vi ? "Hủy" : "Cancel")}</button>
        <button ref={ok} type="button" className={`rounded-lg px-4 py-2 text-sm font-semibold text-white ${request.danger ? "bg-red-600 hover:bg-red-700" : "bg-blue-600 hover:bg-blue-700"}`} onClick={() => settleConfirm(request.id, true)}>{request.confirmLabel || (vi ? "Đồng ý" : "OK")}</button>
      </div>
    </div>
  </div>;
}

/** Hiển thị thông báo nổi và hộp xác nhận của `lib/notify`. Đặt một lần ở layout gốc. */
export default function NotifyHost() {
  const vi = useAppLanguage() === "vi";
  const { toasts, confirms } = useSyncExternalStore(subscribeNotify, getNotifyState, getServerNotifyState);
  return <>
    <div className="pointer-events-none fixed inset-x-0 top-4 z-[1100] flex flex-col items-center gap-2 px-4" aria-live="polite">
      {toasts.map(toast => {
        const Icon = icon[toast.kind];
        return <div key={toast.id} role={toast.kind === "error" ? "alert" : "status"} className={`pointer-events-auto flex w-full max-w-md items-start gap-2 rounded-xl border px-4 py-3 text-sm shadow-lg ${tone[toast.kind]}`}>
          <Icon size={18} className="mt-0.5 shrink-0" />
          <span className="min-w-0 flex-1 break-words">{toast.message}</span>
          <button type="button" aria-label={vi ? "Đóng thông báo" : "Dismiss"} className="shrink-0 opacity-60 hover:opacity-100" onClick={() => dismissToast(toast.id)}><X size={16} /></button>
        </div>;
      })}
    </div>
    {confirms[0] && <ConfirmModal key={confirms[0].id} request={confirms[0]} vi={vi} />}
  </>;
}
