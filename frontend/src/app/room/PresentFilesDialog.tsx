"use client";

import { useCallback, useEffect, useRef, useState, type RefObject } from "react";
import { FileText, MonitorUp, Presentation, Upload, X } from "lucide-react";
import { aiFetch } from "@/lib/ai";
import { useAppLanguage } from "@/lib/language";
import api from "@/services/api";
import {
  listSessionFiles,
  previewPath,
  setPresentingFile,
  uploadSessionFile,
  type SessionFile,
} from "@/services/session-files.service";
import { control } from "./LiveClassroomView";

const MAX_BYTES = 20 * 1024 * 1024;

const errorMessage = (error: unknown) =>
  (error as { response?: { data?: { message?: string } } })?.response?.data?.message || "";

function formatSize(bytes: number) {
  if (bytes >= 1024 * 1024) return (bytes / 1024 / 1024).toFixed(1) + " MB";
  return Math.max(1, Math.round(bytes / 1024)) + " KB";
}

/**
 * Hộp thoại "Đổi file trình chiếu" của giảng viên: chọn một PDF đã tải lên để chiếu cho cả phòng, hoặc tải PDF mới
 * và chiếu ngay. Word/PowerPoint không chiếu được (trình duyệt chỉ vẽ PDF thành từng trang): dùng "Chia sẻ màn hình"
 * hoặc xuất sang PDF. Tải file làm học liệu (không đổi slide) nằm ở nút "Học liệu" riêng.
 */
export function PresentFilesDialog({ dialog, open, onClosed, sessionId, onPresented, canShareScreen, onShareScreen }: {
  dialog: RefObject<HTMLDialogElement | null>;
  open: boolean;
  onClosed: () => void;
  sessionId: string;
  /** Đã chiếu xong một file cho cả phòng. */
  onPresented: (fileId: string, fileName: string) => void;
  canShareScreen: boolean;
  onShareScreen: () => void;
}) {
  const language = useAppLanguage();
  const t = (vi: string, en: string) => language === "vi" ? vi : en;
  const [files, setFiles] = useState<SessionFile[] | null>(null);
  const [supported, setSupported] = useState(true);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState<{ kind: "error" | "ok"; text: string } | null>(null);
  const upload = useRef<HTMLInputElement>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const data = await listSessionFiles(sessionId, signal);
      if (signal?.aborted) return;
      setFiles(data.files);
      setSupported(data.presentSupported);
    } catch {
      if (!signal?.aborted) setMessage({ kind: "error", text: t("Không tải được danh sách file của buổi học.", "Could not load this session's files.") });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId, language]);

  useEffect(() => {
    if (!open) return;
    const request = new AbortController();
    void load(request.signal);
    return () => request.abort();
  }, [open, load]);

  /** Đẩy PDF của buổi sang ai-service để cả phòng chiếu, rồi ghi nhớ file đang chiếu. */
  async function present(file: { id: string; fileName: string }, alreadyMarked = false) {
    const { data: blob } = await api.get<Blob>(previewPath(file.id), { responseType: "blob" });
    const response = await aiFetch("/api/v1/slides/file", {
      method: "POST",
      headers: { "Content-Type": "application/pdf", "X-Filename": encodeURIComponent(file.fileName) },
      body: blob,
    }, sessionId);
    if (!response.ok) {
      let detail = "";
      try { detail = ((await response.json()) as { detail?: string }).detail ?? ""; } catch { /* không có nội dung JSON */ }
      throw new Error(detail || "present_failed");
    }
    if (!alreadyMarked) {
      try { await setPresentingFile(sessionId, file.id); } catch { /* chưa áp migration 011: vẫn chiếu được, chỉ không nhớ sau khi tải lại */ }
    }
    onPresented(file.id, file.fileName);
  }

  async function presentExisting(file: SessionFile) {
    if (busy) return;
    setBusy(file.id);
    setMessage(null);
    try {
      await present(file);
      setMessage({ kind: "ok", text: t("Đang chiếu: ", "Now presenting: ") + file.fileName });
      await load();
    } catch (error) {
      setMessage({ kind: "error", text: t("Không chiếu được file này", "Could not present this file") + (error instanceof Error && error.message !== "present_failed" ? ": " + error.message : ".") });
    } finally {
      setBusy("");
    }
  }

  async function uploadAndPresent(file: File) {
    if (busy) return;
    if (!/\.pdf$/i.test(file.name) || file.size > MAX_BYTES) {
      setMessage({ kind: "error", text: t("Chọn file PDF tối đa 20 MB. Word/PowerPoint: hãy xuất sang PDF hoặc dùng Chia sẻ màn hình.",
        "Choose a PDF up to 20 MB. For Word/PowerPoint, export to PDF or use Share screen.") });
      return;
    }
    setBusy("upload");
    setMessage(null);
    try {
      const uploaded = await uploadSessionFile(sessionId, file, true);
      await present({ id: uploaded.fileId, fileName: uploaded.fileName }, uploaded.presenting);
      setMessage({ kind: "ok", text: t("Đang chiếu: ", "Now presenting: ") + uploaded.fileName });
      await load();
    } catch (error) {
      setMessage({ kind: "error", text: errorMessage(error) || t("Không tải lên và chiếu được file.", "Could not upload and present the file.") });
    } finally {
      setBusy("");
    }
  }

  const close = () => dialog.current?.close();

  return <dialog ref={dialog} onClose={() => { setMessage(null); onClosed(); }} aria-labelledby="present-title"
    className="m-auto max-h-[88dvh] w-[min(94vw,520px)] overflow-y-auto rounded-2xl bg-white p-5 text-slate-900 backdrop:bg-slate-950/65">
    <div className="mb-3 flex items-center justify-between">
      <h2 id="present-title" className="flex items-center gap-2 font-bold"><Presentation size={18} aria-hidden />{t("Đổi file trình chiếu", "Change presented file")}</h2>
      <button type="button" aria-label={t("Đóng", "Close")} className="grid min-h-9 min-w-9 place-items-center" onClick={close}><X size={18} /></button>
    </div>
    <p className="text-sm text-slate-600">{t("Chọn một file PDF để chiếu cho cả phòng. Sinh viên sẽ tự chuyển sang file mới ở trang 1.",
      "Pick a PDF to show the whole room. Students switch to the new file at page 1.")}</p>

    {message && <p role={message.kind === "error" ? "alert" : "status"}
      className={"mt-3 rounded-lg p-2 text-sm " + (message.kind === "error" ? "bg-red-50 text-red-700" : "bg-emerald-50 text-emerald-800")}>{message.text}</p>}
    {!supported && <p className="mt-2 rounded-lg bg-amber-50 p-2 text-sm text-amber-800">
      {t("Máy chủ chưa cập nhật CSDL nên chưa nhớ được file đang chiếu sau khi tải lại trang.", "The server database is not updated yet, so the presented file is not remembered after a page reload.")}</p>}

    {files === null && !message && <p className="mt-3 text-sm text-slate-500">{t("Đang tải danh sách…", "Loading…")}</p>}
    {files?.length === 0 && <p className="mt-3 text-sm text-slate-500">{t("Buổi học này chưa có file nào.", "This session has no files yet.")}</p>}

    <ul className="mt-3 grid gap-2">
      {files?.map(file => <li key={file.id} className={"rounded-xl border p-2.5 " + (file.presenting ? "border-blue-500 bg-blue-50" : "border-slate-200")}>
        <div className="flex items-center gap-3">
          <FileText size={20} aria-hidden className="shrink-0 text-slate-500" />
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-semibold">{file.fileName}</div>
            <div className="truncate text-xs text-slate-500">
              {file.extension.toUpperCase()} · {formatSize(file.fileSize)}
              {file.presenting && <span className="ml-1.5 font-semibold text-blue-700">· {t("Đang chiếu", "Presenting")}</span>}
            </div>
          </div>
          {file.presentable
            ? <button type="button" disabled={!!busy || file.presenting}
              className="min-h-9 shrink-0 rounded-lg bg-[#1d63ed] px-3 text-sm font-semibold text-white disabled:opacity-50"
              onClick={() => void presentExisting(file)}>
              {busy === file.id ? t("Đang chiếu…", "Presenting…") : file.presenting ? t("Đang chiếu", "Presenting") : t("Chiếu", "Present")}</button>
            : <span className="shrink-0 text-xs text-slate-500">{t("Không chiếu được", "Cannot present")}</span>}
        </div>
        {!file.presentable && <p className="mt-1.5 text-xs text-slate-500">
          {t("Chỉ trình chiếu được PDF. Với file này hãy xuất sang PDF rồi tải lên, hoặc mở file trên máy và dùng Chia sẻ màn hình.",
            "Only PDFs can be presented. Export this file to PDF and upload it, or open it on your computer and use Share screen.")}</p>}
      </li>)}
    </ul>

    <div className="mt-4 grid gap-2">
      <button type="button" disabled={!!busy} className={control + " w-full"} onClick={() => upload.current?.click()}>
        <Upload size={16} aria-hidden />{busy === "upload" ? t("Đang tải lên và chiếu…", "Uploading and presenting…") : t("Tải PDF mới và chiếu ngay", "Upload a new PDF and present")}</button>
      <input ref={upload} type="file" accept=".pdf,application/pdf" hidden aria-label={t("Chọn PDF để chiếu", "Choose a PDF to present")}
        onChange={event => { const file = event.target.files?.[0]; event.target.value = ""; if (file) void uploadAndPresent(file); }} />
      <button type="button" disabled={!canShareScreen} className={control + " w-full"}
        onClick={() => { close(); onShareScreen(); }}>
        <MonitorUp size={16} aria-hidden />{t("Chia sẻ màn hình (cho Word, PowerPoint…)", "Share screen (for Word, PowerPoint…)")}</button>
      {!canShareScreen && <p className="text-xs text-slate-500">{t("Chia sẻ màn hình chỉ dùng được ở buổi học online khi phòng đã kết nối và chưa có ai đang chia sẻ.",
        "Share screen is only available in online sessions when the room is connected and nobody else is sharing.")}</p>}
    </div>
  </dialog>;
}
