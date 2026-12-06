"use client";

import type { NotebookTerm } from "./VocabularyNotebook";

export type Language = "vi" | "en";
export type NodeKind = "point" | "definition" | "formula" | "example" | "remember" | "procedure" | "personal";
export type NotebookNode = {
  id: string; title: string; html: string; sourceId: string | null;
  kind: NodeKind; important: boolean; children: NotebookNode[];
};
export type Edition = { sections: NotebookNode[]; acknowledged: Record<string, string> };
export type Scope = {
  classId: string; classCode: string; className: string; courseId: string | null; courseName: string | null;
  sessionId: string | null; sessionTitle: string | null;
};
type Heading = { titleVi: string; titleEn: string };
type Point = Record<Language, string>;
export type Note = Scope & {
  id: string; fingerprint: string; generatedAt?: string | null; quote: string; kind: "document" | "transcript";
  fileId: string | null; fileName: string | null; extension: string | null; page: number | null;
  startSeconds: number | null; chunkIndex: number | null; terms: Pick<NotebookTerm, "id" | "en" | "vi">[];
  section: Heading & { subsections: (Heading & { items: (Point & {
    kind: Exclude<NodeKind,"personal">; support: Point[];
  })[] })[] };
};

export const blockLabels: Record<Exclude<NodeKind,"point">, Point> = {
  definition: {vi:"Định nghĩa", en:"Definition"},
  formula: {vi:"Công thức", en:"Formula"},
  example: {vi:"Ví dụ", en:"Example"},
  remember: {vi:"Cần ghi nhớ", en:"Remember"},
  procedure: {vi:"Quy trình", en:"Procedure"},
  personal: {vi:"Ghi chú cá nhân", en:"Personal note"},
};

export function sourceLocation(note: Note, language: Language) {
  if (note.kind === "transcript") {
    const seconds = note.startSeconds;
    const position = seconds === null ? (note.chunkIndex === null ? "" : `#${note.chunkIndex + 1}`)
      : `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
    return [language === "vi" ? "Lời giảng" : "Transcript", position].filter(Boolean).join(" · ");
  }
  const page = note.page === null ? "" : note.extension === "pdf" ? `${language === "vi" ? "Trang" : "Page"} ${note.page}`
    : note.extension === "pptx" || note.extension === "ppt" ? `Slide ${note.page}` : "";
  return [note.fileName, page].filter(Boolean).join(" · ");
}

export const escapeHtml = (value: string) => value.replace(/[&<>"']/g, char =>
  ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char] ?? char));

export function generatedEdition(notes: Note[], language: Language): Edition {
  const heading = (entry: Heading) => language === "vi" ? entry.titleVi : entry.titleEn;
  const sections: NotebookNode[] = [];
  const seen = new Set<string>();
  for (const note of notes) {
    const children = note.section.subsections.flatMap((sub, index) => {
      const items = [];
      for (const point of sub.items) {
        const signature = point[language].normalize("NFKC").toLocaleLowerCase().replace(/\s+/g," ").replace(/^[ .!?;:,]+|[ .!?;:,]+$/g,"");
        if (seen.has(signature)) continue;
        seen.add(signature);
        const text = escapeHtml(point[language]);
        const details = point.support.length ? `<ul>${point.support.map(p => `<li>${escapeHtml(p[language])}</li>`).join("")}</ul>` : "";
        const label = point.kind === "point" ? "" : `<strong>${blockLabels[point.kind][language]}</strong> · `;
        const body = point.kind === "formula" ? `<span data-formula="true">${text}</span>` : text;
        const content = `${label}${body}${details}`;
        items.push(point.kind === "point" ? `<ul><li>${content}</li></ul>` : `<blockquote data-note-kind="${point.kind}"><p>${content}</p></blockquote>`);
      }
      return items.length ? [{ id:`${note.id}-${index}`,title:heading(sub),html:items.join(""),sourceId:note.id,
        kind: "point" as const,important:false,children:[] }] : [];
    });
    if (children.length) sections.push({id:note.id,title:heading(note.section),html:"",sourceId:note.id,kind:"point",
      important:false,children});
  }
  return {sections,acknowledged:Object.fromEntries(notes.map(note=>[note.id,note.fingerprint??note.id]))};
}

export function transform(nodes: NotebookNode[], id: string, action: (siblings: NotebookNode[], index: number) => NotebookNode[]): NotebookNode[] {
  const index = nodes.findIndex(node=>node.id===id);
  return index >= 0 ? action(nodes,index) : nodes.map(node=>({...node,children:transform(node.children,id,action)}));
}

export function searchable(node: NotebookNode, query: string): boolean {
  return !query || (node.title+" "+node.html.replace(/<[^>]+>/g," ")).toLocaleLowerCase().includes(query)
    || node.children.some(child=>searchable(child,query));
}
