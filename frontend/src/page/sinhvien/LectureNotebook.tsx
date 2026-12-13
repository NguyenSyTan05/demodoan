"use client";

import { last } from "@/lib/compat";
import { confirmDialog } from "@/lib/notify";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, BookOpen, Check, ChevronDown, ChevronRight, Ellipsis, FileText, GraduationCap, Headphones, Link2, Pencil, Plus, Redo2, Star, Timer, Trash2, Undo2, X } from "lucide-react";
import api from "@/services/api";
import type { NotebookTerm } from "./VocabularyNotebook";
import NotebookRichText from "./NotebookRichText";
import { blockLabels, generatedEdition, searchable, sourceLocation, transform,
  type Edition, type Language, type NodeKind, type Note, type NotebookNode, type Scope } from "./lectureNotebookModel";
import LearningProcessingStatus, { type LearningProcessing } from "./LearningProcessingStatus";
import styles from "./lectureNotebook.module.css";

type NotebookOperation = "save" | "draft" | "cancel" | "restore";

type Results = {items:Note[];total:number;pageSize:number;processing:LearningProcessing};
type Filters = {courseId:string;classId:string;sessionId:string;q:string};
type Workspace = {scope:Scope;original:Note[];saved:Edition|null;draft:Edition|null;
  revision:number;updatedAt:string|null;processing:LearningProcessing;limited:boolean;terms:Note["terms"];readOnly?:boolean};

type Props = {filters:Filters;language:Language;onOpen:(term:NotebookTerm)=>void;onDirtyChange:(dirty:boolean)=>void;
  selectedScope?:Scope};

async function loadWorkspace(scope: Scope, endpoint: string, signal: AbortSignal): Promise<Workspace> {
  const params = { classId: scope.classId, sessionId: scope.sessionId || undefined };
  try {
    return (await api.get<Workspace>(endpoint, { params, signal })).data;
  } catch (error) {
    if ((error as { response?: { status?: number } }).response?.status !== 404 || signal.aborted) throw error;
  }

  // The existing learning API can still display class-authorized notes on deployments without personal editions.
  const getPage = async (page: number) =>
    (await api.get<Results>("/learning/notebooks", { params: { ...params, page }, signal })).data;
  const first = await getPage(1);
  const pageCount = Math.max(1, Math.ceil(first.total / Math.max(first.pageSize, 1)));
  const original = [...first.items];
  for (let page = 2; page <= pageCount; page++) original.push(...(await getPage(page)).items);
  const matching = original.filter(note => note.sessionId === scope.sessionId);
  return {
    scope, original: matching, terms: [], revision: 0, updatedAt: null, saved: null, draft: null,
    processing: first.processing, limited: false, readOnly: true,
  };
}

function Source({note, language}: {note:Note;language:Language}) {
  const [state,setState]=useState<"idle"|"loading"|"error">("idle");
  const vi=language==="vi";
  async function download() {
    setState("loading");
    try {
      const {data}=await api.get<Blob>(`/learning/notebooks/sources/${note.id}/file`,{responseType:"blob"});
      const href=URL.createObjectURL(data);
      const anchor=document.createElement("a");
      anchor.href=href;
      anchor.download=note.fileName||"ClassBridge";
      anchor.click();
      setTimeout(()=>URL.revokeObjectURL(href),1000);
      setState("idle");
    } catch {setState("error");}
  }
  const detail = sourceLocation(note,language);
  const caption = note.kind==="transcript" ? detail : note.page && ["ppt","pptx"].includes(note.extension??"")
    ? `Slide ${note.page}` : note.page && note.extension==="pdf" ? `PDF · ${vi?"Trang":"Page"} ${note.page}`
    : ["doc","docx"].includes(note.extension??"") ? "Word" : detail;
  return <details className={styles.source}>
    <summary title={detail}><Link2 size={15} aria-hidden="true"/>{caption}</summary>
    {detail!==caption&&<p className={styles.sourceDescription}>{detail}</p>}
    <blockquote>{note.quote}</blockquote>
    {note.fileId&&<button type="button" disabled={state==="loading"} onClick={()=>void download()}>
      {state==="loading"?(vi?"Đang tải…":"Downloading…"):(vi?"Tải file gốc":"Download source")}</button>}
    {state==="error"&&<p role="alert">{vi?"Không tải được nguồn.":"Could not download source."}</p>}
  </details>;
}

function vocabularyMatcher(terms: Note["terms"]) {
  const lookup = new Map<string, Note["terms"][number]>();
  for (const term of terms) {
    for (const name of [term.en, term.vi]) {
      const label = name?.trim().toLowerCase();
      if (label && !lookup.has(label)) lookup.set(label, term);
    }
  }
  const alternatives = [...lookup.keys()].sort((a,b) => b.length-a.length)
    .map(label => label.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")).join("|");
  return {lookup, pattern: alternatives ? new RegExp(`(?<![\\p{L}\\p{N}_])(?:${alternatives})(?![\\p{L}\\p{N}_])`,"giu") : null,
    byId: new Map(terms.map(term => [term.id,term]))};
}

function NotebookText({html, scope, matcher, onOpen}: {html:string;scope:Scope;
  matcher:ReturnType<typeof vocabularyMatcher>;onOpen:(term:NotebookTerm)=>void}) {
  const root=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const box=root.current;
    if (!box) return;
    box.innerHTML=html;
    const {lookup, pattern} = matcher;
    if (!pattern) return;
    const walker=document.createTreeWalker(box,NodeFilter.SHOW_TEXT);
    const textNodes:Text[]=[];
    while (walker.nextNode()) textNodes.push(walker.currentNode as Text);
    for (const node of textNodes) {
      if (node.parentElement?.closest("a")) continue;
      let offset=0;
      const fragment=document.createDocumentFragment();
      for (const match of node.data.matchAll(pattern)) {
        const term=lookup.get(match[0].toLowerCase());
        if (!term) continue;
        fragment.append(node.data.slice(offset,match.index));
        const button=document.createElement("button");
        button.type="button";
        button.dataset.notebookTerm=term.id;
        button.textContent=match[0];
        fragment.append(button);
        offset=match.index+match[0].length;
      }
      if (offset) {fragment.append(node.data.slice(offset));node.replaceWith(fragment);}
    }
  },[html,matcher]);
  return <div ref={root} className={styles.richBody} onClick={event=>{
    const button=(event.target as HTMLElement).closest<HTMLButtonElement>("button[data-notebook-term]");
    const term=matcher.byId.get(button?.dataset.notebookTerm || "");
    if (term) onOpen({...scope,...term,vi:term.vi ?? null});
  }}/>;
}

function LessonEdition({scope,language,query,onOpen,onDirtyChange}: {
  scope:Scope;language:Language;query:string;onOpen:Props["onOpen"];onDirtyChange:Props["onDirtyChange"];
}) {
  const t=(vi:string,en:string)=>language==="vi"?vi:en;
  const [data,setData]=useState<Workspace>();
  const [loadError,setLoadError]=useState(false);
  const [reload,setReload]=useState(0);
  const [edition,setEdition]=useState<Edition|null>(null);
  const [past,setPast]=useState<Edition[]>([]);
  const [future,setFuture]=useState<Edition[]>([]);
  const [active,setActive]=useState("");
  const [editorId,setEditorId]=useState("");
  const [toolbarHost,setToolbarHost]=useState<HTMLDivElement|null>(null);
  const [mobileOutline,setMobileOutline]=useState(false);
  const [outlineExpanded,setOutlineExpanded]=useState<Record<string,boolean>>({});
  const [expanded,setExpanded]=useState<Record<string,boolean>>({});
  const [menu,setMenu]=useState("");
  const [menuPosition,setMenuPosition]=useState({left:0,top:0});
  const menuAnchor=useRef<{element:HTMLButtonElement;height:number}|null>(null);
  const [status,setStatus]=useState<"idle"|"saving"|"draft"|"saved"|"cancelled"|"restored"|"error"|"conflict">("idle");
  const revision=useRef(0);
  const inFlight=useRef(false);
  const lastDraft=useRef<Edition|null>(null);
  const endpoint=`/learning/notebooks/workspace/${scope.classId}`;
  const lesson=scope.sessionId||undefined;
  const editing=edition!==null;
  const editingRef=useRef(false);
  useEffect(()=>{editingRef.current=editing;},[editing]);

  useEffect(()=>{
    onDirtyChange(editing);
    if (!editing) return;
    const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue="";};
    let bypass=false;
    const leave=(e:MouseEvent)=>{
      if (bypass||e.defaultPrevented||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey) return;
      const link=(e.target as Element)?.closest<HTMLAnchorElement>('a[href]');
      if (link&&link.target!=="_blank"&&link.origin===location.origin&&link.pathname!==location.pathname
        ) {
        e.preventDefault();e.stopImmediatePropagation();
        void confirmDialog({message:language==="vi"?"Bạn đang chỉnh sửa sổ tay. Rời trang?":"You are editing the notebook. Leave this page?"})
          .then(ok=>{if(ok){bypass=true;try{link.click();}finally{bypass=false;}}});
      }
    };
    window.addEventListener("beforeunload",warn);
    document.addEventListener("click",leave,true);
    return ()=>{window.removeEventListener("beforeunload",warn);document.removeEventListener("click",leave,true);onDirtyChange(false);};
  },[editing,language,onDirtyChange]);

  useEffect(()=>{
    const controller=new AbortController();
    let timer:ReturnType<typeof setTimeout>;
    const load=async()=>{
      if (document.hidden) {
        timer=setTimeout(load,60000);
        return;
      }
      let interval=60000;
      try {
        const next=await loadWorkspace(scope,endpoint,controller.signal);
        if (controller.signal.aborted) return;

        if (!inFlight.current && next.revision>=revision.current) {
          if (editingRef.current && next.revision>revision.current) {
            setStatus("conflict");
          } else {
            revision.current=next.revision;
            setData(next);
          }
        }
        setLoadError(false);
        if (next.processing.processing) interval=15000;
      } catch {
        if (!controller.signal.aborted) setLoadError(true);
      } finally {
        if (!controller.signal.aborted) timer=setTimeout(load,interval);
      }
    };
    void load();
    return ()=>{controller.abort();clearTimeout(timer);};
  },[endpoint,scope,reload]);

  async function write(operation:NotebookOperation,value?:Edition) {
    if (inFlight.current || !data || data.readOnly) return;
    inFlight.current=true;
    setStatus("saving");
    try {
      const {data:reply}=await api.put<{revision:number}>(endpoint,{operation,edition:value,revision:revision.current},
        {params:{sessionId:lesson}});
      revision.current=reply.revision;
      if (operation==="draft") {
        lastDraft.current=value??null;
        setStatus("draft");
      } else {
        setEdition(null);setPast([]);setFuture([]);lastDraft.current=null;
        setStatus(operation==="cancel"?"cancelled":operation==="restore"?"restored":"saved");
      }
      setData(current=>current&&({...current,revision:reply.revision,
        draft:operation==="draft"?value??null:null,
        saved:operation==="save"?value??null:operation==="restore"?null:current.saved}));
    } catch (error) {
      const response=(error as {response?:{status?:number}}).response;
      setStatus(response?.status===409?"conflict":"error");
    } finally {inFlight.current=false;}
  }
  const writeRef=useRef(write);
  useEffect(()=>{writeRef.current=write;});
  useEffect(()=>{
    if (!edition||edition===lastDraft.current||status==="saving"||status==="conflict"||status==="error") return;
    const timer=setTimeout(()=>void writeRef.current("draft",edition),1200);
    return ()=>clearTimeout(timer);
  },[edition,status]);

  function positionMenu() {
    const anchor=menuAnchor.current;
    if (!anchor?.element.isConnected) return;
    const rect=anchor.element.getBoundingClientRect();
    const menuWidth=180;
    const top=rect.bottom+anchor.height<=window.innerHeight ? rect.bottom+4 : rect.top-anchor.height-4;
    setMenuPosition({
      left:Math.max(8,Math.min(rect.left,window.innerWidth-menuWidth-8)),
      top:Math.max(8,Math.min(top,window.innerHeight-anchor.height-8)),
    });
  }

  useEffect(() => {
    if (!menu) return;
    const closeOutside = (event: PointerEvent) => {
      if (event.target instanceof Element && !event.target.closest("[data-notebook-menu]")) setMenu("");
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenu("");
    };
    document.addEventListener("pointerdown", closeOutside);
    const alignOnScroll = (event: Event) => {
      if (!(event.target instanceof Element) || !event.target.closest("[data-notebook-menu]")) positionMenu();
    };
    document.addEventListener("keydown", closeOnEscape);
    window.addEventListener("scroll", alignOnScroll, true);
    return () => {
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("keydown", closeOnEscape);
      window.removeEventListener("scroll", alignOnScroll, true);
    };
  }, [menu]);

  const matcher=useMemo(()=>vocabularyMatcher(data?.terms ?? []),[data?.terms]);

  if (!data) return loadError?<p role="alert">{t("Không tải được sổ tay.","Could not load notebook.")}{" "}
    <button type="button" onClick={()=>setReload(n=>n+1)}>{t("Thử lại","Retry")}</button></p>
    :<p role="status">{t("Đang tải sổ tay…","Loading notebook…")}</p>;

  const canEdit=!data.readOnly;
  const notes=new Map(data.original.map(note=>[note.id,note]));
  const baseline=generatedEdition(data.original,language);
  const displayed=edition??data.saved??baseline;
  const newSources=Object.entries(baseline.acknowledged).filter(([id,hash])=>displayed.acknowledged[id]!==hash);
  const filtered=displayed.sections.filter(node=>searchable(node,query.trim().toLocaleLowerCase()));
  const activeId = active || filtered[0]?.id;
  const activeRoot = filtered.find(node => node.id === activeId || node.children.some(child => child.id === activeId)) || filtered[0];
  const sourceFiles=new Set(data.original.flatMap(note=>note.fileId?[note.fileId]:[])).size;
  const refPages = new Set(data.original.flatMap(note =>
    note.fileId && note.page !== null && ["ppt","pptx","pdf"].includes(note.extension ?? "")
      ? [`${note.fileId}:${note.page}`] : [])).size;
  const updatedAt = data.updatedAt || data.original.reduce<string|null>((latest, note) =>
    note.generatedAt && (!latest || Date.parse(note.generatedAt) > Date.parse(latest)) ? note.generatedAt : latest, null);
  const transcriptCount=new Set(data.original.filter(note=>note.kind==="transcript")
    .map(note=>note.startSeconds??note.chunkIndex??note.id)).size;

  function begin() {
    const initial=data?.draft??displayed;
    lastDraft.current=data?.draft??initial;
    setEdition(initial);setStatus("idle");setPast([]);setFuture([]);
  }
  function update(next:Edition, keepHistory=true) {
    if (keepHistory) {setPast(list=>[...list.slice(-24),displayed]);setFuture([]);}
    if (!keepHistory) {
      setPast([]);setFuture([]);
    }
    setEdition(next);
    if (status==="error") setStatus("idle");
  }
  function change(node:NotebookNode, fields:Partial<NotebookNode>, keepHistory=true) {
    update({...displayed,sections:transform(displayed.sections,node.id,(siblings,index)=>
      siblings.map((item,i)=>i===index?{...item,...fields}:item))},keepHistory);
  }
  function go(id:string,parent?:string) {
    setActive(id);
    setEditorId(id);
    setOutlineExpanded(old=>({...old,[parent??id]:true}));
    setExpanded(old=>({...old,[id]:true,...(parent?{[parent]:true}:{})}));
    requestAnimationFrame(()=>document.getElementById(`notebook-${id}`)?.scrollIntoView({block:"start",behavior:"smooth"}));
  }
  function add(parent?:NotebookNode,kind:NodeKind="point") {
    const title=window.prompt(t("Tên mục","Section name"),kind==="personal"?blockLabels.personal[language]:"")?.trim().slice(0,180);
    if (!title) return;
    const id=crypto.randomUUID();
    const node:NotebookNode={id,title,html:"",sourceId:null,kind,important:false,children:[]};
    if (!editing) {lastDraft.current=displayed;setStatus("idle");}
    if (parent) change(parent,{children:[...parent.children,node]});
    else update({...displayed,sections:[...displayed.sections,node]});
    go(id,parent?.id);
  }
  function reorder(node:NotebookNode,direction:number) {
    update({...displayed,sections:transform(displayed.sections,node.id,(siblings,index)=>{
      const shift=index+direction;
      if (shift<0||shift>=siblings.length) return siblings;
      const reordered=[...siblings];
      [reordered[index],reordered[shift]]=[reordered[shift],reordered[index]];
      return reordered;
    })});
  }
  function acceptUpdates() {
    const changes=new Map(newSources);
    const additions=baseline.sections.filter(node=>node.sourceId&&changes.has(node.sourceId)).map(node=>{
      if (!displayed.acknowledged[node.id]) return node;
      const version=changes.get(node.id)?.slice(0,12);
      return {...node,id:`${node.id}-${version}`,children:node.children.map(child=>({...child,id:`${child.id}-${version}`}))};
    });
    update({sections:[...displayed.sections,...additions],acknowledged:{...displayed.acknowledged,...Object.fromEntries(newSources)}});
  }
  function openSectionMenu(element: HTMLButtonElement, id: string, parentId?: string) {
    menuAnchor.current = { element, height: parentId ? 187 : 225 };
    positionMenu();
    if (parentId) setOutlineExpanded(old => ({ ...old, [parentId]: true }));
    setMenu(value => value === id ? "" : id);
  }
  function actions(node:NotebookNode,nested:boolean,index:number,count:number) {
    if (!canEdit) return null;
    const parent = nested ? displayed.sections.find(section=>section.children.some(child=>child.id===node.id)) : undefined;
    return <div className={styles.menuWrap} data-notebook-menu>
      <button type="button" aria-label={t("Thao tác mục","Section actions")+": "+node.title} aria-expanded={menu===node.id}
        onClick={event=>openSectionMenu(event.currentTarget,node.id,parent?.id)}><Ellipsis size={17}/></button>
      {menu===node.id&&<div className={styles.menu} style={menuPosition}>
        <button type="button" onClick={()=>{
          setMenu("");
          const title=window.prompt(t("Đổi tên","Rename"),node.title)?.trim().slice(0,180);
          if(title)change(node,{title});
        }}><Pencil size={15}/>{t("Đổi tên","Rename")}</button>
        {!nested&&<button type="button" onClick={()=>{setMenu("");add(node);}}><Plus size={15}/>{t("Thêm mục con","Add subsection")}</button>}
        <button type="button" disabled={index===0} onClick={()=>{setMenu("");reorder(node,-1);}}><ArrowUp size={15}/>{t("Di chuyển lên","Move up")}</button>
        <button type="button" disabled={index===count-1} onClick={()=>{setMenu("");reorder(node,1);}}><ArrowDown size={15}/>{t("Di chuyển xuống","Move down")}</button>
        <button type="button" onClick={()=>{setMenu("");change(node,{important:!node.important});}}>
          <Star size={15}/>{node.important?t("Bỏ đánh dấu quan trọng","Unmark important"):t("Đánh dấu quan trọng","Mark important")}</button>
        <button type="button" className={styles.danger} onClick={()=>{
          setMenu("");
          void confirmDialog({message:t("Xóa mục và các mục con?","Delete this section and its subsections?"),danger:true}).then(ok=>{
            if(ok)update({...displayed,sections:transform(displayed.sections,node.id,(siblings,i)=>siblings.filter((_,j)=>i!==j))});
          });
        }}>
          <Trash2 size={15}/>{t("Xóa","Delete")}</button>
      </div>}
    </div>;
  }
  const focusedEditor =
    activeRoot?.children.some(child=>child.id===editorId) || (activeRoot?.id===editorId && !!activeRoot.html)
      ? editorId : activeRoot?.children[0]?.id??activeRoot?.id;
  const editActions = editing && <div className={styles.editActions}>
    <div ref={setToolbarHost} className={styles.toolbarHost}/>
    <button className={styles.primary} type="button" disabled={status==="saving"||status==="conflict"}
      onClick={()=>void write("save",displayed)}><Check size={16}/>{t("Lưu","Save")}</button>
    <button type="button" disabled={status==="saving"} onClick={()=>{void confirmDialog({message:
      t("Bỏ thay đổi chưa lưu?","Discard unsaved changes?"),danger:true}).then(ok=>{if(ok)void write("cancel");});}}><X size={16}/>{t("Hủy","Cancel")}</button>
  </div>;

  function renderNode(node:NotebookNode,number:string,nested=false) {
    const note=node.sourceId?notes.get(node.sourceId):undefined;
    const open = expanded[node.id] ?? (nested || activeRoot?.id === node.id);
    const current = activeId === node.id || activeRoot?.id === node.id;
    return <article id={`notebook-${node.id}`} key={node.id} className={`${styles.section} ${nested?styles.subsection:""}`} data-kind={node.kind} data-selected={current}>
      <h4><button type="button" aria-expanded={open} onClick={()=>{
        setActive(node.id);setExpanded(old=>({...old,[node.id]:!open}));
      }}>
        <ChevronDown size={18}/><span><b>{number}.</b> {node.title}</span>{node.important&&<span className={styles.important}>★</span>}
      </button></h4>
      {open&&<div className={styles.sectionBody}>
        {!nested&&editing&&current&&editActions}
        {note&&!nested&&<Source note={note} language={language}/>}
        {node.kind!=="point"&&<strong className={styles.kind}>{blockLabels[node.kind][language]}</strong>}
        {editing&&(nested||node.html||!node.children.length)?<NotebookRichText html={node.html} language={language}
          label={node.title} toolbarHost={focusedEditor===node.id?toolbarHost:null}
          onActivate={()=>{setEditorId(node.id);setActive(node.id);}}
          onChange={html=>{if(html!==node.html)change(node,{html},false);}}/>
          :node.html?<NotebookText html={node.html} scope={scope} matcher={note?.terms.length ? vocabularyMatcher(note.terms) : matcher} onOpen={onOpen}/>:null}
        {node.children.map((child,index)=>renderNode(child,`${number}.${index+1}`,true))}
      </div>}
    </article>;
  }

  return <div className={styles.workspace}>
    <aside className={styles.contents} data-mobile-open={mobileOutline} aria-label={t("Mục lục sổ tay","Notebook contents")}>
      <div className={styles.contentsHeader}><h3><BookOpen size={19}/>{t("Mục lục sổ tay","Notebook contents")}</h3>
        <button type="button" className={styles.mobileOutlineToggle} aria-expanded={mobileOutline}
          aria-label={mobileOutline?t("Thu gọn mục lục","Collapse contents"):t("Mở mục lục","Expand contents")}
          onClick={()=>setMobileOutline(value=>!value)}><ChevronDown size={16}/></button>
        {canEdit&&<button type="button" onClick={()=>add()} disabled={status==="saving"}><Plus size={16}/>{t("Thêm mục","Add section")}</button>}</div>
      <ol>{filtered.map(node=>{
        const index=displayed.sections.indexOf(node);
        const outlineOpen=outlineExpanded[node.id]??(activeRoot?.id===node.id||query.length>0);
        return <li key={node.id}><div className={styles.tocRow} data-active={activeRoot?.id===node.id}>
          {node.children.length>0
            ? <button type="button" className={styles.tocCaret} aria-expanded={outlineOpen}
              aria-label={`${outlineOpen?t("Thu gọn mục con","Collapse subsections"):t("Mở mục con","Expand subsections")}: ${node.title}`}
              onClick={()=>setOutlineExpanded(old=>({...old,[node.id]:!outlineOpen}))}><ChevronRight size={16} aria-hidden="true"/></button>
            : <span className={styles.tocCaretPlaceholder}/>}
          <button type="button" className={styles.tocTarget} onClick={()=>go(node.id)}><span>{index+1}. {node.title}</span></button>
          {actions(node,false,index,displayed.sections.length)}
        </div>
        {!!node.children.length&&outlineOpen&&<ol>{node.children.map((child,i)=><li key={child.id}><div className={styles.tocRow} data-active={activeId===child.id}>
          <button type="button" className={styles.tocTarget} onClick={()=>go(child.id,node.id)}><span>{index+1}.{i+1} {child.title}</span></button>
          {actions(child,true,i,node.children.length)}
        </div></li>)}</ol>}</li>;
      })}</ol>
      {!filtered.length&&<p className={styles.outlineEmpty}>{t("Chưa có mục hiển thị.","No sections to display.")}</p>}
    </aside>
    <div className={styles.paper}>
      <header className={styles.banner}>
        <div className={styles.bannerIcon} aria-hidden="true"><BookOpen size={38} strokeWidth={1.7}/></div>
        <div className={styles.bannerText}>
          <span><GraduationCap size={16} aria-hidden="true"/>{scope.courseName||scope.className}</span>
          <h2>{scope.sessionTitle||scope.className}</h2>
          <small>
            <span><FileText size={15} aria-hidden="true"/>{t("Tài liệu","Files")}: {sourceFiles}
              {refPages>0&&` · ${refPages} ${t("trang/slide có nguồn","cited pages/slides")}`}</span>
            <span><Headphones size={15} aria-hidden="true"/>Transcript: {transcriptCount}</span>
            {updatedAt&&<span><Timer size={15} aria-hidden="true"/>{t("Cập nhật","Updated")}{" "}
              {new Date(updatedAt).toLocaleDateString(language==="vi"?"vi-VN":"en-GB")}</span>}
          </small>
        </div>
        {canEdit&&<div className={styles.controls}>
          {!editing&&<button type="button" className={styles.edit} onClick={()=>{begin();if(activeRoot)setExpanded(old=>({...old,[activeRoot.id]:true}));}}><Pencil size={16}/>
            {data.draft?t("Tiếp tục bản nháp","Resume draft"):t("Chỉnh sửa","Edit")}</button>}
          <details className={styles.more}><summary aria-label={t("Thao tác sổ tay","Notebook actions")}><Ellipsis size={18}/></summary>
            <div className={styles.bannerMenu}>{editing&&<>
    <button type="button" disabled={!past.length} title={t("Hoàn tác mục","Undo section")} aria-label={t("Hoàn tác mục","Undo section")}
      onClick={()=>{setFuture(list=>[displayed,...list]);setEdition(last(past)??null);setPast(list=>list.slice(0,-1));}}><Undo2 size={17}/>{t("Hoàn tác mục","Undo section")}</button>
    <button type="button" disabled={!future.length} title={t("Làm lại mục","Redo section")} aria-label={t("Làm lại mục","Redo section")}
      onClick={()=>{setPast(list=>[...list,displayed]);setEdition(future[0]);setFuture(list=>list.slice(1));}}><Redo2 size={17}/>{t("Làm lại mục","Redo section")}</button>
            </>}<button type="button" disabled={status==="saving"} onClick={()=>add(undefined,"personal")}>{t("Thêm ghi chú cá nhân","Add personal note")}</button>
            <button type="button" disabled={status==="saving"||status==="conflict"||(!data.saved&&!data.draft&&!editing)}
              onClick={()=>{void confirmDialog({message:t("Khôi phục bản AI và xóa bản cá nhân của buổi này?","Restore AI original and remove your personal edition for this lesson?"),danger:true}).then(ok=>{if(ok)void write("restore");});}}>
              {t("Khôi phục bản AI","Restore AI original")}</button></div>
          </details>
        </div>}
      </header>
      {data.readOnly&&<p className={styles.readOnly} role="status">
          {t("Đang xem ghi chép gốc. Máy chủ chưa hỗ trợ lưu sổ tay cá nhân.",
            "Viewing the original notes. Personal notebook storage is unavailable on the server.")}</p>}
      {editing&&(!activeRoot||(expanded[activeRoot.id]===false))&&editActions}
      {status!=="idle"&&<div className={styles.feedback} role={status==="error"||status==="conflict"?"alert":"status"}>
        {status==="saving"?t("Đang lưu…","Saving…"):status==="draft"?t("Đã tự lưu bản nháp.","Draft saved.")
          :status==="saved"?t("Đã lưu sổ tay.","Notebook saved.")
          :status==="cancelled"?t("Đã bỏ thay đổi chưa lưu.","Unsaved changes discarded.")
          :status==="restored"?t("Đã khôi phục bản AI.","AI original restored."):status==="conflict"?t("Một thiết bị khác đã cập nhật sổ tay. Bản đang sửa chưa ghi đè dữ liệu.","Another device updated this notebook. Your edits have not overwritten it.")
          :t("Không lưu được sổ tay. Hãy thử lại.","Could not save the notebook. Try again.")}
        {status==="conflict"&&<button type="button" onClick={()=>{void confirmDialog({message:t("Tải bản mới và bỏ thay đổi trên màn hình này?","Reload the latest version and discard edits on this screen?"),danger:true}).then(ok=>{
          if(ok){setEdition(null);setStatus("idle");setReload(n=>n+1);}
        });}}>{t("Tải bản mới","Reload latest")}</button>}
      </div>}
      {loadError&&<p role="alert">{t("Không cập nhật được dữ liệu.","Could not refresh.")}{" "}<button type="button" onClick={()=>setReload(n=>n+1)}>{t("Thử lại","Retry")}</button></p>}
      <LearningProcessingStatus status={data.processing} t={t} />
      {data.limited&&<p role="status">{t("Buổi học vượt giới hạn hiển thị ghi chép.","This lesson exceeds the notebook display limit.")}</p>}
      {(edition||data.saved)&&newSources.length>0&&<div className={styles.feedback} role="status">
        {t("AI có ghi chép mới hoặc đã cập nhật.","AI notes have been added or updated.")}{" "}
        <button type="button" disabled={status==="saving"} onClick={acceptUpdates}>{t("Thêm vào bản cá nhân","Add to my edition")}</button>
      </div>}
      {!filtered.length&&!data.processing.processing&&<p className={styles.feedback}>{query?t("Không tìm thấy nội dung phù hợp.","No matching content.")
        :t("Chưa có ghi chép cho buổi học này.","This lesson has no notes yet.")}</p>}
      {filtered.map(node=>renderNode(node,String(displayed.sections.indexOf(node)+1)))}
    </div>
  </div>;
}

const scopeKey=(scope:Scope)=>scope.classId+"/"+(scope.sessionId??"");
export default function LectureNotebook({filters, language, onOpen,onDirtyChange,selectedScope}:Props) {
  const t=(vi:string,en:string)=>language==="vi"?vi:en;
  const [scope,setScope]=useState<Scope>();
  const [result,setResult]=useState<Results>();
  const [error,setError]=useState(false);
  const [dirty,setDirty]=useState(false);
  const [page,setPage]=useState(1);
  const [retry,setRetry]=useState(0);
  const {courseId,classId,sessionId,q}=filters;
  const handleDirty = useCallback((value:boolean)=>{
    setDirty(value);
    onDirtyChange(value);
  },[onDirtyChange]);
  useEffect(()=>{
    const abort=new AbortController();
    let timer:ReturnType<typeof setTimeout>;
    const load=async()=>{
      if (document.hidden) {
        timer=setTimeout(load,60000);
        return;
      }
      let interval=60000;
      try {
        const {data}=await api.get<Results>("/learning/notebooks",{params:{
          courseId:courseId||undefined,classId:classId||undefined,sessionId:sessionId||undefined,page},signal:abort.signal});
        if(abort.signal.aborted)return;
        setResult(data);setError(false);
        setScope(previous=>previous??(selectedScope?.sessionId?selectedScope:data.items[0]??selectedScope));
        if(data.processing.processing)interval=15000;
      } catch {
        if(!abort.signal.aborted)setError(true);
      } finally {
        if(!abort.signal.aborted)timer=setTimeout(load,interval);
      }
    };
    void load();
    return ()=>{abort.abort();clearTimeout(timer);};
  },[courseId,classId,sessionId,selectedScope,page,retry]);
  const scopes=new Map<string,Scope>();
  for(const item of result?.items??[])scopes.set(scopeKey(item),item);
  const openedScope=scope??selectedScope;
  if(scope)scopes.set(scopeKey(scope),scope);
  if(selectedScope)scopes.set(scopeKey(selectedScope),selectedScope);
  return <section className={styles.notebook} aria-label={t("Ghi chép bài giảng","Lecture notebook")}>
    {error&&<p role="alert">{t("Không tải được danh sách sổ tay.","Could not load notebooks.")}{" "}
      <button type="button" onClick={()=>setRetry(n=>n+1)}>{t("Thử lại","Retry")}</button></p>}
    {!result&&!error&&<p role="status">{t("Đang tải ghi chép…","Loading notes…")}</p>}
    {scopes.size>1&&<label className={styles.scopeSelect}>{t("Sổ tay đang mở","Open notebook")}{" "}
      <select value={openedScope?scopeKey(openedScope):""} onChange={event=>{
        const next=event.target.value;
        if(!dirty){setScope(scopes.get(next));return;}
        void confirmDialog({message:t("Bạn đang sửa sổ tay. Chuyển buổi học?","You are editing. Switch lessons?")}).then(ok=>{if(ok)setScope(scopes.get(next));});
      }}>{[...scopes].map(([key,item])=><option key={key} value={key}>{[item.classCode,item.sessionTitle||item.className].join(" · ")}</option>)}</select></label>}
    {openedScope&&<LessonEdition key={scopeKey(openedScope)} scope={openedScope} language={language} query={q} onOpen={onOpen}
      onDirtyChange={handleDirty}/>}
    {result&&!openedScope&&<div className={styles.workspace}>
      <aside className={styles.contents}>
        <div className={styles.contentsHeader}><h3><BookOpen size={19}/>{t("Mục lục sổ tay","Notebook contents")}</h3></div>
        <p className={styles.outlineEmpty}>{t("Chưa có mục hiển thị.","No sections to display.")}</p>
      </aside>
      <div className={styles.paper}>
        <header className={styles.banner}>
          <div className={styles.bannerIcon} aria-hidden="true"><BookOpen size={38} strokeWidth={1.7}/></div>
          <div className={styles.bannerText}><h2>{t("Ghi chép bài giảng","Lecture notebook")}</h2>
            <LearningProcessingStatus status={result.processing} t={t} />
            {!result.processing.processing && <p>{t("Chọn lớp và buổi học để mở sổ tay.", "Choose a class and lesson to open its notebook.")}</p>}
          </div>
        </header>
      </div>
    </div>}
    {!!result&&result.total>result.pageSize&&<nav className={styles.controls} aria-label={t("Buổi học khác","Other lessons")}>
      <button type="button" disabled={page===1} onClick={()=>setPage(value=>value-1)}>{t("Trước","Previous")}</button>
      <span>{page} / {Math.ceil(result.total/result.pageSize)}</span>
      <button type="button" disabled={page>=Math.ceil(result.total/result.pageSize)} onClick={()=>setPage(value=>value+1)}>{t("Sau","Next")}</button>
    </nav>}
  </section>;
}
