"use client";

import { useEffect, useState, type FormEvent } from "react";
import api from "@/services/api";
import { BookOpen, ExternalLink, NotebookPen, Plus, X } from "lucide-react";
import { useStoredSession } from "@/lib/session";
import styles from "./vocabularyNotebook.module.css";

type Language = "vi" | "en";
type Translate = (vi: string, en: string) => string;
export type NotebookTerm = {
  id: string; en: string; vi: string | null;
  classId: string; classCode: string; className: string;
  courseId: string | null; courseName: string | null;
  sessionId: string | null; sessionTitle: string | null;
};
type Point = { id: string; text: string };
export type NotebookEntry = { term: NotebookTerm; points: Point[]; personal: string };
type NotebookContext = { example: string | null; sources: string[] };
type LoadNotebookContext = (term: NotebookTerm, signal: AbortSignal) => Promise<NotebookContext>;

const notebookKey = (term: NotebookTerm) => term.id + "/" + term.classId;
const newPoint = (text = ""): Point => ({ id: crypto.getRandomValues(new Uint32Array(4)).join("-"), text });
const base = "/learning/notebooks/personal";
const personalUrl = (term: NotebookTerm) => base + "/" + term.id;

function readOld(storageKey: string): NotebookEntry[] {
  try {
    const parsed = JSON.parse(localStorage.getItem(storageKey) || "[]");
    return Array.isArray(parsed) ? parsed.filter(entry => typeof entry?.term?.id === "string"
      && typeof entry.term.classId === "string" && typeof entry.personal === "string" && Array.isArray(entry.points)) : [];
  } catch {
    return [];
  }
}

export function useVocabularyNotebook() {
  const account = useStoredSession()?.user.email?.trim().toLowerCase();
  const [state, setState] = useState<{ account: string; entries: NotebookEntry[]; error: boolean }>();
  const [retry, setRetry] = useState(0);
  const entries = state?.account === account ? state?.entries ?? [] : [];

  useEffect(() => {
    if (!account) return;
    const request = new AbortController();
    const key = "classbridge:vocabulary-notebook:" + account;
    const load = async () => {
      const current = await api.get<{ items: NotebookEntry[] }>(base, { signal: request.signal });
      const previous = readOld(key);
      if (!previous.length || request.signal.aborted) return current.data.items;
      const saved = new Set(current.data.items.map(entry => notebookKey(entry.term)));
      for (const entry of previous) {
        if (request.signal.aborted) return current.data.items;
        if (!saved.has(notebookKey(entry.term))) {
          try {
            await api.put(personalUrl(entry.term), { points: entry.points, personal: entry.personal },
              { params: { classId: entry.term.classId, import: 1 }, signal: request.signal });
          } catch {
            if (request.signal.aborted) return current.data.items;
            // Keep the browser copy if an older note cannot be imported.
          }
        }
      }
      const latest = await api.get<{ items: NotebookEntry[] }>(base, { signal: request.signal });
      if (!request.signal.aborted) {
        const migrated = new Set(latest.data.items.map(entry => notebookKey(entry.term)));
        if (previous.every(entry => migrated.has(notebookKey(entry.term)))) {
          try { localStorage.removeItem(key); } catch { /* Server records are already stored. */ }
        }
      }
      return latest.data.items;
    };
    void load().then(items => {
      if (!request.signal.aborted) setState({ account, entries: items, error: false });
    }).catch(() => {
      if (!request.signal.aborted) setState({ account, entries: [], error: true });
    });
    return () => request.abort();
  }, [account, retry]);

  async function save(entry: NotebookEntry) {
    if (!account || state?.account !== account || state.error) return false;
    try {
      await api.put(personalUrl(entry.term), { points: entry.points, personal: entry.personal },
        { params: { classId: entry.term.classId } });
      setState(previous => {
        if (previous?.account !== account) return previous;
        const key = notebookKey(entry.term);
        return { ...previous, entries: [entry,...previous.entries.filter(item => notebookKey(item.term) !== key)] };
      });
      return true;
    } catch {
      return false;
    }
  }

  return {
    entries,
    loading: !!account && state?.account !== account,
    error: state?.account === account && !!state?.error,
    retry: () => setRetry(value => value + 1),
    has: (term: NotebookTerm) => entries.some(entry => notebookKey(entry.term) === notebookKey(term)),
    add: (term: NotebookTerm, explanation: string | null, language: Language) => {
      const sentences = explanation && typeof Intl.Segmenter === "function"
        ? Array.from(new Intl.Segmenter(language, { granularity: "sentence" }).segment(explanation), part => part.segment)
        : explanation?.split(/(?<=[.!?])\s+/) ?? [];
      const points = sentences.map(sentence => sentence.trim()).filter(Boolean).slice(0, 3).map(newPoint);
      const { id, en, vi, classId, className, classCode, courseId, courseName, sessionId, sessionTitle } = term;
      return save({ term: { id, en, vi, classId, className, classCode, courseId, courseName, sessionId, sessionTitle },
        points, personal: "" });
    },
    save,
    remove: async (entry: NotebookEntry) => {
      if (!account || state?.account !== account || state.error) return false;
      try {
        await api.delete(personalUrl(entry.term), { params: { classId: entry.term.classId } });
        setState(previous => previous?.account === account
          ? { ...previous, entries: previous.entries.filter(item => notebookKey(item.term) !== notebookKey(entry.term)) }
          : previous);
        return true;
      } catch {
        return false;
      }
    },
  };
}

function NotebookCard({ entry, open, t, onOpen, onSave, onRemove, loadContext }: {
  entry: NotebookEntry; open: boolean; t: Translate; onOpen: (term: NotebookTerm) => void;
  onSave: (entry: NotebookEntry) => Promise<boolean>; onRemove: (entry: NotebookEntry) => Promise<boolean>;
  loadContext: LoadNotebookContext;
}) {
  const [draft, setDraft] = useState<NotebookEntry | null>(null);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [expanded, setExpanded] = useState(open);
  const [context, setContext] = useState<NotebookContext>();
  const draftPoints = draft?.points ?? [];
  const term = entry.term;

  useEffect(() => {
    if (!expanded) return;
    const request = new AbortController();
    void loadContext(term, request.signal).then(value => {
      if (!request.signal.aborted) setContext(value);
    }).catch(() => { if (!request.signal.aborted) setContext(undefined); });
    return () => request.abort();
  }, [expanded, loadContext, term]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || busy) return;
    setBusy(true);
    const points = draft.points.map(point => ({ ...point, text: point.text.trim() })).filter(point => point.text);
    if (await onSave({ ...draft, points, personal: draft.personal.trim() })) {
      setDraft(null);
      setError(false);
    } else setError(true);
    setBusy(false);
  }

  async function remove() {
    setBusy(true);
    if (!await onRemove(entry)) { setError(true); setBusy(false); }
  }

  return <details className={styles.card} open={expanded} onToggle={event => {
    if (!event.currentTarget.open) setContext(undefined);
    setExpanded(event.currentTarget.open);
  }}
    id={`notebook-${notebookKey(term)}`}>
    <summary><strong lang="en">{term.en}</strong>{term.vi && <span lang="vi">{term.vi}</span>}</summary>
    <div className={styles.cardBody}>
      {draft ? <form onSubmit={save} className={styles.editor}>
        <fieldset>
          <legend>{t("Ý chính", "Key points")}</legend>
          {draftPoints.map((point, index) => <div className={styles.pointRow} key={point.id}>
            <input aria-label={t(`Ý chính ${index + 1}`, `Key point ${index + 1}`)} value={point.text}
              onChange={event => {
                const text = event.target.value;
                setDraft({ ...draft, points: draftPoints.map(item => item.id === point.id ? { ...item, text } : item) });
              }} />
            <button className={styles.control} type="button" aria-label={t(`Xóa ý ${index + 1}`, `Remove point ${index + 1}`)}
              onClick={() => setDraft({ ...draft, points: draftPoints.filter(item => item.id !== point.id) })}><X size={16} /></button>
          </div>)}
          <button className={styles.control} type="button" onClick={() => setDraft({ ...draft, points: [...draftPoints, newPoint()] })}>
            <Plus size={16} />{t("Thêm ý", "Add point")}
          </button>
        </fieldset>
        <label className={styles.personal}>{t("Ghi chú của tôi", "My notes")}
          <textarea rows={3} value={draft.personal} onChange={event => setDraft({ ...draft, personal: event.target.value })} />
        </label>
        <div className={styles.actions}>
          <button className={styles.primary} type="submit">{t("Lưu ghi chú", "Save notes")}</button>
          <button className={styles.control} type="button" onClick={() => { setDraft(null); setError(false); }}>{t("Hủy", "Cancel")}</button>
        </div>
      </form> : <>
        <h4>{t("Ý chính", "Key points")}</h4>
        {entry.points.length ? <ul>{entry.points.map(point => <li key={point.id}>{point.text}</li>)}</ul>
          : <p className={styles.muted}>{t("Chưa có ý chính.", "No key points yet.")}</p>}
        {context?.example && <details className={styles.example}>
          <summary>{t("Ví dụ", "Example")}</summary><p>{context.example}</p>
        </details>}
        {!!context?.sources.length && <p className={styles.muted}>
          {t("Nguồn bài giảng", "Lecture sources")}{" · "}{context.sources.join(" / ")}
        </p>}
        {entry.personal && <div className={styles.personalNote}><h4>{t("Ghi chú của tôi", "My notes")}</h4><p>{entry.personal}</p></div>}
        <div className={styles.actions}>
          <button className={styles.control} type="button" onClick={() => { setError(false); setDraft(entry); }}>
            {t("Sửa ghi chú", "Edit notes")}
          </button>
          <button className={styles.control} type="button" onClick={() => onOpen(term)}>
            {t("Xem giải thích và nguồn", "View explanation and sources")}<ExternalLink size={14} />
          </button>
          <button className={styles.remove} type="button" disabled={busy} onClick={() => void remove()}>
            {t("Bỏ lưu", "Remove from notebook")}
          </button>
        </div>
      </>}
      {error && <p role="alert">{t("Không lưu được thay đổi trên trình duyệt này.", "Could not save changes.")}</p>}
    </div>
  </details>;
}

export default function VocabularyNotebook({ entries, focus, language, filtered, onOpen, onSave, onRemove, loadContext, loading, error, retry }: {
  entries: NotebookEntry[]; focus: NotebookTerm | null; language: Language; filtered: boolean;
  onOpen: (term: NotebookTerm) => void; onSave: (entry: NotebookEntry) => Promise<boolean>; onRemove: (entry: NotebookEntry) => Promise<boolean>;
  loadContext: LoadNotebookContext; loading: boolean; error: boolean; retry: () => void;
}) {
  const t: Translate = (vi, en) => language === "vi" ? vi : en;
  const groups = new Map<string, { name: string; lessons: Map<string, NotebookEntry[]> }>();
  for (const entry of entries) {
    const term = entry.term;
    const key = term.courseId ?? term.classId;
    const group = groups.get(key) ?? { name: term.courseName || term.className, lessons: new Map() };
    const lessonKey = `${term.classId}/${term.sessionId ?? ""}`;
    const lesson = group.lessons.get(lessonKey) ?? [];
    lesson.push(entry);
    group.lessons.set(lessonKey, lesson);
    groups.set(key, group);
  }

  return <section id="keyword-notebook" className={styles.notebook} aria-label={t("Sổ tay", "Notebook")}>
    {loading && <p role="status">{t("Đang tải ghi chú cá nhân…", "Loading personal notes…")}</p>}
    {error && <p role="alert">{t("Không tải được ghi chú cá nhân.", "Could not load personal notes.")}{" "}
      <button type="button" className={styles.control} onClick={retry}>{t("Thử lại", "Retry")}</button>
    </p>}
    {!loading && !error && (!entries.length ? <p className={styles.empty}><NotebookPen size={20} />{filtered
      ? t("Không có ghi chú phù hợp với bộ lọc.", "No notes match these filters.")
      : t("Mở Giải thích sâu và chọn Lưu vào sổ tay để bắt đầu.", "Open an in-depth explanation and save the term to start.")}</p>
      : Array.from(groups, ([key, group]) => <section key={key} className={styles.group}>
        <h2><BookOpen size={18} />{group.name}</h2>
        {Array.from(group.lessons, ([lessonKey, lesson]) => <section className={styles.lesson} key={lessonKey}>
          <h3>{[lesson[0].term.classCode, lesson[0].term.sessionTitle].filter(Boolean).join(" · ")}</h3>
          {lesson.map(entry => <NotebookCard entry={entry} key={notebookKey(entry.term)}
            open={!!focus && notebookKey(focus) === notebookKey(entry.term)}
            t={t} onOpen={onOpen} onSave={onSave} onRemove={onRemove} loadContext={loadContext} />)}
        </section>)}
      </section>))}
  </section>;
}
