"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type RefObject } from "react";
import { UserX, X } from "lucide-react";
import {
  getSessionParticipants,
  kickParticipant,
  readmitParticipant,
  type SessionParticipant,
} from "@/services/session-participants.service";
import { control, primary } from "./LiveClassroomView";

const REFRESH_MS = 5000;
const REASON_MAX = 200;

const errorMessage = (error: unknown, fallback: string) =>
  (error as { response?: { data?: { message?: string } } })?.response?.data?.message || fallback;

/**
 * Hộp thoại "Sinh viên tham gia" của giảng viên: danh sách sinh viên đã vào buổi học, nút "Mời ra" (kèm lý do
 * tùy chọn) và "Cho vào lại". Chỉ tải và làm mới khi hộp thoại đang mở.
 */
export function ParticipantsDialog({ dialog, open, onClosed, sessionId, live, summary, detailHref }: {
  dialog: RefObject<HTMLDialogElement | null>;
  open: boolean;
  onClosed: () => void;
  sessionId: string;
  live: boolean;
  summary: string;
  detailHref: string;
}) {
  const [rows, setRows] = useState<SessionParticipant[] | null>(null);
  const [kickSupported, setKickSupported] = useState(true);
  const [error, setError] = useState("");
  const [asking, setAsking] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState("");

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const data = await getSessionParticipants(sessionId, signal);
      if (signal?.aborted) return;
      setRows(data.participants);
      setKickSupported(data.kickSupported);
      setError("");
    } catch (err) {
      if (!signal?.aborted) setError(errorMessage(err, "Không tải được danh sách sinh viên."));
    }
  }, [sessionId]);

  useEffect(() => {
    if (!open) return;
    const request = new AbortController();
    void load(request.signal);
    const timer = window.setInterval(() => void load(request.signal), REFRESH_MS);
    return () => { request.abort(); window.clearInterval(timer); };
  }, [open, load]);

  async function run(studentId: string, action: () => Promise<unknown>) {
    setBusy(studentId);
    setError("");
    try {
      await action();
      setAsking("");
      setReason("");
      await load();
    } catch (err) {
      setError(errorMessage(err, "Không thực hiện được lúc này."));
    } finally {
      setBusy("");
    }
  }

  const close = () => dialog.current?.close();

  return <dialog ref={dialog} onClose={() => { setAsking(""); setReason(""); onClosed(); }}
    aria-labelledby="participants-title"
    className="m-auto max-h-[85dvh] w-[min(92vw,460px)] overflow-y-auto rounded-2xl bg-white p-5 text-slate-900 backdrop:bg-slate-950/65">
    <div className="mb-3 flex items-center justify-between">
      <h2 id="participants-title" className="font-bold">Sinh viên tham gia</h2>
      <button type="button" aria-label="Đóng" className="min-h-9 min-w-9" onClick={close}><X size={18} /></button>
    </div>
    <p className="text-sm text-slate-600">{summary}</p>
    {error && <p role="alert" className="mt-2 rounded-lg bg-red-50 p-2 text-sm text-red-700">{error}</p>}
    {!kickSupported && live && <p className="mt-2 rounded-lg bg-amber-50 p-2 text-sm text-amber-800">
      Máy chủ chưa cập nhật cơ sở dữ liệu nên chưa dùng được nút &quot;Mời ra&quot;.</p>}

    {rows === null && !error && <p className="mt-3 text-sm text-slate-500">Đang tải danh sách…</p>}
    {rows?.length === 0 && <p className="mt-3 text-sm text-slate-500">Chưa có sinh viên nào vào buổi học này.</p>}

    <ul className="mt-3 grid gap-2">
      {rows?.map(student => {
        const status = student.kicked ? "Đã mời ra" : student.inRoom ? "Trong phòng" : "Đã rời";
        return <li key={student.id} className="rounded-xl border border-slate-200 p-2.5">
          <div className="flex items-center gap-3">
            {student.avatarUrl
              ? <img src={student.avatarUrl} alt="" className="size-9 shrink-0 rounded-full object-cover" />
              : <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-blue-100 text-sm font-bold text-blue-700">
                {student.fullName.trim().charAt(0).toUpperCase() || "?"}</span>}
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-semibold">{student.fullName}</div>
              <div className="truncate text-xs text-slate-500">
                {student.studentCode ? student.studentCode + " · " : ""}
                <span className={student.kicked ? "text-red-600" : student.inRoom ? "text-emerald-600" : ""}>{status}</span>
              </div>
            </div>
            {student.kicked
              ? <button type="button" disabled={busy === student.id}
                className="min-h-9 shrink-0 rounded-lg border border-slate-300 px-3 text-sm font-semibold disabled:opacity-60"
                onClick={() => void run(student.id, () => readmitParticipant(sessionId, student.id))}>Cho vào lại</button>
              : live && kickSupported && <button type="button" aria-label={"Mời " + student.fullName + " ra khỏi buổi học"}
                className="inline-flex min-h-9 shrink-0 items-center gap-1 rounded-lg border border-red-200 px-3 text-sm font-semibold text-red-700"
                onClick={() => { setAsking(student.id); setReason(""); }}><UserX size={15} />Mời ra</button>}
          </div>
          {student.kicked && student.kickReason && <p className="mt-1.5 text-xs text-slate-500">Lý do: {student.kickReason}</p>}
          {asking === student.id && <form className="mt-2 grid gap-2"
            onSubmit={event => { event.preventDefault(); void run(student.id, () => kickParticipant(sessionId, student.id, reason)); }}>
            <label className="text-xs text-slate-600" htmlFor={"kick-reason-" + student.id}>
              Lý do (không bắt buộc, chỉ sinh viên này nhìn thấy)</label>
            <input id={"kick-reason-" + student.id} value={reason} maxLength={REASON_MAX} autoFocus
              onChange={event => setReason(event.target.value)}
              className="min-h-10 rounded-lg border border-slate-300 px-3 text-sm" placeholder="Ví dụ: làm ảnh hưởng buổi học" />
            <div className="flex justify-end gap-2">
              <button type="button" className="min-h-9 rounded-lg border border-slate-200 px-3 text-sm" onClick={() => setAsking("")}>Hủy</button>
              <button type="submit" disabled={busy === student.id}
                className="min-h-9 rounded-lg bg-red-600 px-3 text-sm font-semibold text-white disabled:opacity-60">Xác nhận mời ra</button>
            </div>
          </form>}
        </li>;
      })}
    </ul>
    <Link href={detailHref} className={primary + " mt-4"}>Xem chi tiết buổi học</Link>
    <button type="button" className={control + " mt-2 w-full"} onClick={close}>Đóng</button>
  </dialog>;
}
