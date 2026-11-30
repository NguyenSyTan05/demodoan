"use client";

import { useEffect, useState, type FormEvent, type RefObject } from "react";
import { Image as ImageIcon, ListChecks, X } from "lucide-react";
import { isAxiosError } from "axios";
import api from "@/services/api";
import { primary } from "./LiveClassroomView";

export type LecturerPoll = {
  id: string;
  question: string;
  questionType: string;
  isOpen: boolean;
  options: { id: string; text: string; hasImage: boolean; isCorrect: boolean; votes: number }[];
};
type Option = { text: string; imageDataUrl?: string; imageName?: string };

export function LecturerQuickPoll({ dialog, endpoint, onPublish }: {
  dialog: RefObject<HTMLDialogElement | null>; endpoint: string; onPublish: () => void;
}) {
  const [images, setImages] = useState(false);
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState<Option[]>(() => Array.from({ length: 4 }, () => ({ text: "" })));
  const [correct, setCorrect] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [reading, setReading] = useState(0);
  const [message, setMessage] = useState("");
  const field = "w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-sm text-slate-900 placeholder:text-slate-500";

  function updateOption(index: number, value: Partial<Option>) {
    setOptions(previous => previous.map((item, i) => i === index ? { ...item, ...value } : item));
  }

  function chooseImage(index: number, file?: File) {
    if (!file) return;
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type) || !file.size || file.size > 2 * 1024 * 1024) {
      setMessage("Chọn ảnh PNG, JPG hoặc WebP tối đa 2 MB.");
      return;
    }
    setMessage("");
    setReading(count => count + 1);
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") updateOption(index, { imageDataUrl: reader.result, imageName: file.name });
    };
    reader.onerror = () => setMessage("Không đọc được ảnh đã chọn.");
    reader.onloadend = () => setReading(count => count - 1);
    reader.readAsDataURL(file);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (saving || reading) return;
    if (!question.trim() || options.some(item => images ? !item.imageDataUrl : !item.text.trim())) {
      setMessage(images ? "Nhập câu hỏi và chọn đủ 4 ảnh." : "Nhập câu hỏi và đủ 4 đáp án.");
      return;
    }
    setMessage("");
    setSaving(true);
    try {
      await api.post(endpoint, {
        question: question.trim(), questionType: correct === null ? "POLL" : "MULTIPLE_CHOICE", replaceCurrent: true,
        options: options.map((item, index) => ({
          text: item.text.trim() || "Hình " + (index + 1),
          isCorrect: index === correct,
          ...(images ? { imageDataUrl: item.imageDataUrl, imageName: item.imageName } : {}),
        })),
      });
      dialog.current?.close();
      setQuestion("");
      setOptions(Array.from({ length: 4 }, () => ({ text: "" })));
      setCorrect(null);
      onPublish();
    } catch (error) {
      setMessage(isAxiosError<{ message?: string }>(error) ? error.response?.data?.message || "Không phát được câu hỏi." : "Không phát được câu hỏi.");
    } finally {
      setSaving(false);
    }
  }

  return <dialog ref={dialog} aria-labelledby="quick-poll-title"
    className="m-auto max-h-[92dvh] w-[min(92vw,670px)] overflow-y-auto rounded-[20px] bg-white p-5 text-[#081a3c] shadow-2xl backdrop:bg-slate-950/65"
    onCancel={event => { if (saving) event.preventDefault(); }}>
    <form noValidate onSubmit={submit}>
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 id="quick-poll-title" className="text-lg font-bold">Phát câu hỏi nhanh lên màn hình Share</h2>
        <button type="button" aria-label="Đóng" disabled={saving} onClick={() => dialog.current?.close()}><X size={18} /></button>
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {[false, true].map(mode => <button key={String(mode)} type="button" aria-pressed={images === mode} disabled={saving}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 p-2.5 text-sm aria-pressed:border-blue-600 aria-pressed:bg-blue-50"
          onClick={() => { setImages(mode); setMessage(""); }}>
          {mode ? <ImageIcon size={16} aria-hidden /> : <ListChecks size={16} aria-hidden />}
          {mode ? "Chọn hình ảnh (1, 2, 3, 4)" : "Đáp án nhanh (A, B, C, D)"}
        </button>)}
      </div>
      <label className="my-4 block text-sm font-medium">Nội dung câu hỏi
        <input className={field + " mt-1"} value={question} onChange={event => setQuestion(event.target.value)} maxLength={500} placeholder="Chọn đáp án đúng theo nội dung slide đang trình chiếu?" />
      </label>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        {options.map((option, index) => {
          const label = images ? "Hình " + (index + 1) : "Đáp án " + String.fromCharCode(65 + index);
          return <div key={index} className="min-w-0 text-sm">
            {images && <label className="mb-1 block font-medium">{label}
              <input className={field + " mt-1"} type="file" accept="image/png,image/jpeg,image/webp" onChange={event => chooseImage(index, event.target.files?.[0])} />
            </label>}
            {images && option.imageDataUrl && <div role="img" aria-label={option.imageName} className="mb-1 h-16 rounded-lg bg-slate-50 bg-contain bg-center bg-no-repeat"
              style={{ backgroundImage: "url(" + option.imageDataUrl + ")" }} />}
            <label className="block">{images ? "Chú thích " + label.toLowerCase() : label}
              <input className={field + " mt-1"} value={option.text} maxLength={200} onChange={event => updateOption(index, { text: event.target.value })} />
            </label>
          </div>;
        })}
      </div>
      <label className="my-3 block text-sm">Đáp án đúng
        <select className={field + " mt-1"} value={correct ?? ""} onChange={event => setCorrect(event.target.value ? Number(event.target.value) : null)}>
          <option value="">Không chấm đúng sai</option>
          {options.map((_, index) => <option key={index} value={index}>{images ? "Hình " + (index + 1) : String.fromCharCode(65 + index)}</option>)}
        </select>
      </label>
      {message && <p className="mb-2 text-sm text-red-700" role="alert">{message}</p>}
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 pt-3">
        <div className="flex gap-2">
          <button type="button" className="rounded-lg border border-slate-200 px-3 text-sm" disabled={saving} onClick={() => dialog.current?.close()}>Hủy</button>
          <button type="submit" className={primary} disabled={saving || reading > 0}>{saving ? "Đang phát…" : "Phát lên màn hình Share"}</button>
        </div>
      </div>
    </form>
  </dialog>;
}

export function LecturerPollStage({ poll, endpoint, onClose, closing }: { poll: LecturerPoll; endpoint: string; onClose: () => void; closing: boolean }) {
  const [images, setImages] = useState<Record<string, string>>({});
  const imageIds = poll.options.filter(option => option.hasImage).map(option => option.id).join(",");
  const path = endpoint + "/" + poll.id;

  useEffect(() => {
    const request = new AbortController();
    const urls: Record<string, string> = {};
    for (const id of imageIds.split(",").filter(Boolean)) {
      void api.get<Blob>(path + "/images/" + id, { responseType: "blob", signal: request.signal }).then(({ data }) => {
        if (request.signal.aborted) return;
        urls[id] = URL.createObjectURL(data);
        setImages({ ...urls });
      }).catch(() => {});
    }
    return () => { request.abort(); Object.values(urls).forEach(url => URL.revokeObjectURL(url)); };
  }, [path, imageIds]);

  return <section className="max-h-full overflow-auto rounded-[20px] border border-blue-700/55 bg-[#192133] p-4 text-white shadow-xl">
    <div className="mb-2 flex items-start gap-2">
      <div className="min-w-0 flex-1">
        <h2 className="text-xs font-bold text-blue-300">{imageIds ? "CÂU HỎI HÌNH ẢNH TRỰC TIẾP" : "CÂU HỎI NHANH"}</h2>
        <p className="my-1 text-sm font-semibold">{poll.question}</p>
      </div>
      <button type="button" className="rounded-full bg-white/10 p-1 hover:bg-white/20" disabled={closing}
        aria-label="Kết thúc câu hỏi nhanh" title="Kết thúc câu hỏi nhanh" onClick={onClose}><X size={15} /></button>
    </div>
    <div className="grid grid-cols-2 gap-2">
      {poll.options.map((option, index) => <div key={option.id}
        className={"min-w-0 rounded-xl border p-2 text-sm " + (option.isCorrect ? "border-emerald-400 bg-emerald-950/70" : "border-white/15 bg-white/5")}>
        {images[option.id] && <div role="img" aria-label={"Hình " + (index + 1)} className="mb-1 aspect-[2.35] rounded-md bg-white bg-contain bg-center bg-no-repeat"
          style={{ backgroundImage: "url(" + images[option.id] + ")" }} />}
        <div className="flex flex-wrap items-center justify-between gap-1 font-semibold">
          <span>{imageIds ? "Hình " + (index + 1) : String.fromCharCode(65 + index)}</span><span className="text-xs text-blue-300">{option.votes} phiếu</span>
        </div>
        <div className="break-words text-xs text-slate-300">{option.text}</div>
      </div>)}
    </div>
  </section>;
}
