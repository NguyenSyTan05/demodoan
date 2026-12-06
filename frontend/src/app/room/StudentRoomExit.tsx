"use client";

import { CircleCheck, CircleAlert, GraduationCap, LogOut } from "lucide-react";

type Props = {
  kind: "ended" | "removed";
  reason?: string | null;
  onClose: () => void;
  onQuestions?: () => void;
  t: (vi: string, en: string) => string;
};

export default function StudentRoomExit({ kind, reason, onClose, onQuestions, t }: Props) {
  const removed = kind === "removed";
  const Icon = removed ? LogOut : CircleCheck;
  return <main className="grid min-h-dvh place-items-center bg-[#101a2a] px-4 py-6 text-[#0b1b35]">
    <section aria-labelledby="student-room-exit-title"
      className="relative isolate grid w-full max-w-[26rem] gap-4 overflow-hidden rounded-2xl bg-white px-5 pb-7 pt-5 shadow-xl sm:px-6">
      <div className="flex items-center gap-1.5 text-sm font-bold">
        <GraduationCap aria-hidden="true" className="text-sky-600" size={20} />ClassBridge
      </div>
      <div className="grid min-w-0 justify-items-center gap-3 text-center">
        <span className={"grid size-14 place-items-center rounded-full ring-4 " +
          (removed ? "bg-red-100 text-red-600 ring-red-50" : "bg-blue-100 text-blue-600 ring-blue-50")}>
          <Icon size={27} aria-hidden="true" />
        </span>
        <h1 id="student-room-exit-title" className="max-w-[21rem] text-balance text-lg font-bold leading-snug sm:text-xl">
          {removed ? t("Bạn đã được giảng viên mời ra khỏi buổi học", "The lecturer removed you from this lesson")
            : t("Buổi học đã kết thúc", "The lesson has ended")}
        </h1>
        {!removed && <p className="text-sm leading-relaxed text-slate-600">
          {t("Giảng viên đã kết thúc buổi học.", "The lecturer ended the lesson.")}
        </p>}
        {removed && reason && <p className="flex max-w-full items-start gap-1.5 rounded-lg bg-red-50 px-3 py-2 text-sm leading-5 text-red-700">
          <CircleAlert size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
          <span className="min-w-0 wrap-anywhere"><strong>{t("Lý do", "Reason")}:</strong> {reason}</span>
        </p>}
        <button type="button" onClick={onClose}
          className="mt-1 min-h-10 max-w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-600">
          {removed ? t("Về trang chủ sinh viên", "Back to student home") : t("Đóng", "Close")}
        </button>
        {!removed && onQuestions && <button type="button" onClick={onQuestions} className="text-xs font-semibold text-blue-700 underline underline-offset-2">
          {t("Mở Hỏi đáp buổi học", "Open lesson Q&A")}
        </button>}
      </div>
      <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-0 -z-10 h-5 rounded-t-[50%] bg-blue-50" />
    </section>
  </main>;
}
