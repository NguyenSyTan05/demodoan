"use client";

import { notify } from "@/lib/notify";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Bold, Code2, Highlighter, ImagePlus, Italic, Link, List, ListOrdered, Redo2, Sigma, Table2, Underline, Undo2 } from "lucide-react";
import { escapeHtml, type Language } from "./lectureNotebookModel";
import styles from "./lectureNotebook.module.css";

export default function NotebookRichText({html, language, label, onChange, onActivate, toolbarHost}: {
  html:string; language:Language; label:string; onChange:(html:string)=>void;
  onActivate:()=>void; toolbarHost:HTMLElement|null;
}) {
  const editor = useRef<HTMLDivElement>(null);
  const imageInput = useRef<HTMLInputElement>(null);
  const caret = useRef<Range|null>(null);
  const lastCode = useRef<{before:string;after:string}|null>(null);
  const [imageError, setImageError] = useState(false);
  const t = (vi:string, en:string) => language==="vi" ? vi : en;

  useEffect(() => {
    if (editor.current && editor.current.innerHTML !== html && document.activeElement !== editor.current) {
      editor.current.innerHTML = html;
    }
  }, [html]);

  function remember() {
    const selected = window.getSelection();
    if (selected?.rangeCount && editor.current?.contains(selected.anchorNode)) caret.current = selected.getRangeAt(0).cloneRange();
  }

  function command(name:string, value?:string) {
    const code = lastCode.current;
    const root = editor.current;
    const snapshot = name === "undo" && root?.innerHTML === code?.after ? code?.before
      : name === "redo" && root?.innerHTML === code?.before ? code?.after : undefined;
    if (root && snapshot !== undefined) {
      root.innerHTML = snapshot;
      caret.current = null;
      onChange(snapshot);
      root.focus();
      return;
    }
    const selected = window.getSelection();
    editor.current?.focus();
    if (selected && caret.current && editor.current?.contains(caret.current.commonAncestorContainer)) {
      selected.removeAllRanges();
      selected.addRange(caret.current);
    }
    document.execCommand(name,false,value);
    if (editor.current) onChange(editor.current.innerHTML);
    remember();
  }

  function insertCode() {
    remember();
    const root = editor.current;
    if (!root) return;
    const selected = caret.current?.toString().trim();
    const value = selected || window.prompt(t("Nhập đoạn code","Enter code"))?.trim();
    if (!value) return;
    const before = root.innerHTML;
    const block = document.createElement("pre");
    const code = document.createElement("code");
    code.textContent = value.slice(0,4000);
    block.append(code);
    let anchor:Node|null = caret.current?.endContainer ?? null;
    while (anchor && anchor !== root && anchor.parentNode !== root) anchor = anchor.parentNode;
    if (anchor && anchor !== root) root.insertBefore(block, anchor.nextSibling);
    else root.append(block);
    const paragraph = document.createElement("p");
    paragraph.append(document.createElement("br"));
    block.after(paragraph);
    const range = document.createRange();
    range.setStart(paragraph, 0);
    range.collapse(true);
    root.focus();
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
    remember();
    lastCode.current = {before,after:root.innerHTML};
    onChange(root.innerHTML);
  }

  const toolbar = <div className={styles.toolbar} role="toolbar" aria-label={t("Định dạng ghi chép","Note formatting")}>
      <button type="button" title={t("Hoàn tác","Undo")} aria-label={t("Hoàn tác","Undo")}
        onMouseDown={event=>event.preventDefault()} onClick={()=>command("undo")}><Undo2 size={16}/></button>
      <button type="button" title={t("Làm lại","Redo")} aria-label={t("Làm lại","Redo")}
        onMouseDown={event=>event.preventDefault()} onClick={()=>command("redo")}><Redo2 size={16}/></button>
      <select className={styles.paragraph} aria-label={t("Kiểu đoạn","Paragraph style")} defaultValue="" onPointerDown={remember}
        onChange={event=>{command("formatBlock",event.target.value);event.target.value="";}}>
        <option value="" disabled>{t("Đoạn văn","Paragraph")}</option>
        <option value="p">{t("Văn bản","Body")}</option>
        <option value="h3">{t("Tiêu đề","Heading")}</option>
        <option value="blockquote">{t("Trích dẫn","Quote")}</option>
      </select>
      {[
        ["bold",t("In đậm","Bold"),Bold],["italic",t("In nghiêng","Italic"),Italic],
        ["underline",t("Gạch chân","Underline"),Underline],["insertUnorderedList",t("Gạch đầu dòng","Bullets"),List],
        ["insertOrderedList",t("Danh sách đánh số","Numbered list"),ListOrdered],
      ].map(([cmd,title,Icon])=>{
        const Glyph = Icon as typeof Bold;
        return <button key={cmd as string} type="button" title={title as string} aria-label={title as string}
          onMouseDown={event=>event.preventDefault()} onClick={()=>command(cmd as string)}><Glyph size={16}/></button>;
      })}
      <label className={styles.color}>{t("Màu chữ","Text color")}
        <input type="color" defaultValue="#1554d1" onPointerDown={remember}
          onChange={event=>{command("styleWithCSS","true"); command("foreColor",event.target.value);}}/>
      </label>
      <button type="button" title={t("Tô sáng","Highlight")} aria-label={t("Tô sáng","Highlight")}
        onMouseDown={e=>e.preventDefault()} onClick={()=>command("hiliteColor","#ffe385")}><Highlighter size={16}/></button>
      <button type="button" title={t("Chèn liên kết","Insert link")} aria-label={t("Chèn liên kết","Insert link")}
        onMouseDown={e=>e.preventDefault()} onClick={()=>{
          remember();
          const value=window.prompt(t("Địa chỉ liên kết HTTPS","HTTPS link address"),"https://")?.trim();
          if (!value) return;
          try {
            const url=new URL(value);
            if (!["https:","http:","mailto:"].includes(url.protocol)) return;
            if (caret.current?.collapsed !== false) command("insertHTML",`<a href="${escapeHtml(url.href)}">${escapeHtml(value)}</a>`);
            else command("createLink",url.href);
          } catch { notify.error(t("Liên kết không hợp lệ.","Invalid link.")); }
        }}><Link size={16}/></button>
      <button type="button" title={t("Chèn đoạn code","Insert code")} aria-label={t("Chèn đoạn code","Insert code")}
        onMouseDown={e=>e.preventDefault()} onClick={insertCode}><Code2 size={16}/></button>
      <button type="button" title={t("Chèn công thức","Insert formula")} aria-label={t("Chèn công thức","Insert formula")}
        onMouseDown={e=>e.preventDefault()} onClick={()=>{
          remember();
          const formula=window.prompt(t("Nhập công thức, ví dụ x² + y² = r²","Enter a formula, e.g. x² + y² = r²"))?.trim();
          if (formula) command("insertHTML",`<code data-formula="true">${escapeHtml(formula.slice(0,500))}</code>&nbsp;`);
        }}><Sigma size={16}/></button>
      <button type="button" title={t("Chèn bảng","Insert table")} aria-label={t("Chèn bảng","Insert table")}
        onMouseDown={e=>e.preventDefault()} onClick={()=>{
          remember();
          const dimensions=window.prompt(t("Nhập số hàng và cột (1–8), ví dụ 2x3","Enter rows and columns (1–8), e.g. 2x3"),"2x2");
          const match=dimensions?.match(/^([1-8])\s*[x×]\s*([1-8])$/i);
          if (match) command("insertHTML","<table><tbody>"+("<tr>"+"<td><br></td>".repeat(Number(match[2]))+"</tr>").repeat(Number(match[1]))+"</tbody></table><p><br></p>");
        }}><Table2 size={16}/></button>
      <button type="button" title={t("Chèn ảnh","Insert image")} aria-label={t("Chèn ảnh","Insert image")}
        onMouseDown={e=>e.preventDefault()} onClick={()=>{remember(); imageInput.current?.click();}}><ImagePlus size={16}/></button>
      <input ref={imageInput} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={event=>{
        const file=event.target.files?.[0];
        event.target.value="";
        if (!file) return;
        if (!/^image\/(png|jpeg|webp)$/.test(file.type)||file.size>135000) {setImageError(true); return;}
        setImageError(false);
        const reader=new FileReader();
        reader.onload=()=>command("insertHTML",`<img src="${String(reader.result)}" alt="${escapeHtml(file.name.slice(0,200))}"><p><br></p>`);
        reader.onerror=()=>setImageError(true);
        reader.readAsDataURL(file);
      }}/>
    </div>;

  return <div className={styles.richEditor}>
    {toolbarHost && createPortal(toolbar, toolbarHost)}
    {imageError && <p role="alert">{t("Chọn ảnh PNG, JPG hoặc WebP tối đa 135 KB.","Use a PNG, JPG or WebP image up to 135 KB.")}</p>}
    <div ref={editor} className={styles.richBody} contentEditable suppressContentEditableWarning role="textbox"
      aria-label={label} aria-multiline data-empty={t("Viết ghi chép…","Write a note…")}
      onInput={event=>{onChange(event.currentTarget.innerHTML); remember();}}
      onFocus={onActivate} onKeyUp={remember} onPointerUp={remember} onBlur={remember} onDrop={event=>event.preventDefault()}
      onPaste={event=>{event.preventDefault(); remember(); command("insertText",event.clipboardData.getData("text/plain"));}}/>
  </div>;
}
