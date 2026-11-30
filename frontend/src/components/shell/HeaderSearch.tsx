"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { LuLoaderCircle, LuSearch } from "react-icons/lu";
import { useAppLanguage } from "@/lib/language";
import { normalizeText, pagesForRole } from "@/lib/search-pages";
import { searchEverything, type SearchResult, type SearchResultType } from "@/services/search.service";
import "./header.css";
import "./header-search.css";

const DEBOUNCE_MS = 250;
const MIN_REMOTE_LENGTH = 2;
const TYPE_ORDER: SearchResultType[] = [
  "page", "class", "session", "student", "lecturer", "question", "answer", "material",
];
const TYPE_LABEL: Record<SearchResultType, { vi: string; en: string }> = {
  page: { vi: "Trang", en: "Pages" },
  class: { vi: "Lớp học", en: "Classes" },
  session: { vi: "Buổi học", en: "Sessions" },
  student: { vi: "Sinh viên", en: "Students" },
  lecturer: { vi: "Giảng viên", en: "Lecturers" },
  question: { vi: "Câu hỏi", en: "Questions" },
  answer: { vi: "Câu trả lời", en: "Answers" },
  material: { vi: "Tài liệu", en: "Materials" },
};

type Props = { role?: string; onQueryChange?: (query: string) => void };

export default function HeaderSearch({ role, onQueryChange }: Props) {
  const language = useAppLanguage();
  const isEnglish = language === "en";
  const router = useRouter();
  const rootRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState("");
  const [remote, setRemote] = useState<SearchResult[]>([]);
  const [remoteQuery, setRemoteQuery] = useState("");
  const [failedQuery, setFailedQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  const trimmed = query.trim();
  const wantsRemote = trimmed.length >= MIN_REMOTE_LENGTH;
  const loading = wantsRemote && remoteQuery !== trimmed && failedQuery !== trimmed;

  useEffect(() => {
    if (!wantsRemote) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      searchEverything(trimmed, controller.signal)
        .then((results) => {
          setRemote(results);
          setRemoteQuery(trimmed);
        })
        .catch(() => {
          if (!controller.signal.aborted) {
            setRemote([]);
            setFailedQuery(trimmed);
          }
        });
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [trimmed, wantsRemote]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [open]);

  const results = useMemo<SearchResult[]>(() => {
    if (!trimmed) return [];
    const needle = normalizeText(trimmed);
    const pages = pagesForRole(role)
      .filter((page) => normalizeText(`${page.label.vi} ${page.label.en} ${page.keywords}`).includes(needle))
      .map<SearchResult>((page) => ({
        type: "page",
        id: `page:${page.href}`,
        title: page.label[language],
        subtitle: page.href,
        href: page.href,
      }));
    const fromServer = remoteQuery === trimmed ? remote : [];
    const merged = [...pages, ...fromServer];
    return TYPE_ORDER.flatMap((type) => merged.filter((item) => item.type === type));
  }, [trimmed, role, language, remote, remoteQuery]);

  const select = (item: SearchResult) => {
    setOpen(false);
    setQuery("");
    onQueryChange?.("");
    setRemote([]);
    setActiveIndex(-1);
    router.push(item.href);
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") {
      setOpen(false);
      return;
    }
    if (!results.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      setOpen(true);
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActiveIndex((index) => (index + step + results.length) % results.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      select(results[activeIndex >= 0 ? activeIndex : 0]);
    }
  };

  const showPanel = open && trimmed.length > 0;
  const placeholder = isEnglish
    ? "Search classes, sessions, questions, materials..."
    : "Tìm lớp học, buổi học, câu hỏi, tài liệu...";
  const listId = "header-search-results";

  return (
    <div className="app-header-search-wrap" ref={rootRef}>
      <label className="app-header-search">
        <LuSearch size={17} aria-hidden="true" />
        <input
          type="search"
          role="combobox"
          aria-expanded={showPanel}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={activeIndex >= 0 ? `${listId}-${activeIndex}` : undefined}
          autoComplete="off"
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            onQueryChange?.(event.target.value);
            setActiveIndex(-1);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          aria-label={isEnglish ? "Search" : "Tìm kiếm"}
        />
        {loading && <LuLoaderCircle className="hs-spinner" size={16} aria-hidden="true" />}
      </label>

      {showPanel && (
        <div className="hs-panel">
          {results.length === 0 ? (
            <p className="hs-empty" role="status">
              {loading
                ? isEnglish ? "Searching..." : "Đang tìm..."
                : failedQuery === trimmed
                  ? isEnglish ? "Search is unavailable right now." : "Không thể tìm kiếm lúc này."
                  : isEnglish ? "No results found." : "Không tìm thấy kết quả."}
            </p>
          ) : (
            <ul className="hs-list" id={listId} role="listbox">
              {results.map((item, index) => {
                const heading = index === 0 || results[index - 1].type !== item.type;
                return (
                  <li key={item.id} role="presentation">
                    {heading && <div className="hs-group">{TYPE_LABEL[item.type][language]}</div>}
                    <button
                      type="button"
                      id={`${listId}-${index}`}
                      role="option"
                      aria-selected={index === activeIndex}
                      className={`hs-item ${index === activeIndex ? "hs-item--active" : ""}`}
                      onMouseEnter={() => setActiveIndex(index)}
                      onClick={() => select(item)}
                    >
                      <span className="hs-item-title">{item.title}</span>
                      {item.subtitle && <span className="hs-item-sub">{item.subtitle}</span>}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
