"use client";
import {useSearchParams} from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import api from "@/services/api";
import studentService from "@/services/student.service";
import { useAppLanguage } from "@/lib/language";

type Course = {id:string; name:string; code:string};
type Message = {id:string; sender:string; text:string; ticket:string|null};

function Conversation({course, ticket}: {course: Course; ticket:string|null}) {
  const vi = useAppLanguage() === "vi";
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<"load" | "send" | null>(null);
  const [revision, refresh] = useState(0);
  const requestId = useRef("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(()=>{
    let active = true;
    let sequence = 0;
    const load = async () => {
      const current = ++sequence;
      try {
        const {data} = await api.get<{messages:Message[]}>("/chatbot/classes/"+course.id+"/history");
        if (active && current===sequence) { setMessages(data.messages); }
      } catch { if(active && current === sequence) setError("load"); }
    };
    void load();
    const timer = window.setInterval(load, 15000);
    window.addEventListener("chat-reply",load);
    return ()=>{active=false; clearInterval(timer); window.removeEventListener("chat-reply",load);};
  },[course.id,revision]);
  useEffect(()=>{(document.getElementById("reply-"+ticket) || end.current)?.scrollIntoView({block:"nearest"});},[messages.length,ticket]);
  async function send() {
    const message = draft.trim();
    if(!message || busy) return;
    if (!requestId.current) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      bytes[6]=(bytes[6]&15)|64; bytes[8]=(bytes[8]&63)|128;
      const hex=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("");
      requestId.current=[hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join("-");
    }
    setBusy(true); setError(null);
    try {
      await api.post("/chatbot/message",{classId:course.id,message,requestId:requestId.current,language:vi?"vi":"en"});
      setDraft(""); requestId.current=""; refresh(n=>n+1);
    } catch {setError("send");}
    finally {setBusy(false);}
  }
  return <><div className="cbot-body" aria-live="polite">
    {!messages.length && <p>{vi?"Bạn muốn hỏi gì về bài giảng của lớp này?":"What would you like to know about this class?"}</p>}
    {messages.map(m=><div key={m.id} id={m.ticket ? 'reply-'+m.ticket : undefined} className={"cbot-msg cbot-msg--"+(m.sender==="STUDENT"?"user":"bot")}>
      {m.sender==="LECTURER" && <strong>{vi?"Giảng viên · ":"Lecturer · "}</strong>}{m.text}
    </div>)}
    {busy && <p role="status">{vi?"Đang tra cứu…":"Searching…"}</p>}
    {error && <p role="alert">{error === "load" ? (vi ? "Không thể tải hội thoại." : "Could not load conversation.")
      : (vi ? "Không gửi được câu hỏi. Bạn có thể gửi lại." : "Could not send. Please retry.")}</p>}<div ref={end}/>
  </div><form className="cbot-form" onSubmit={e=>{e.preventDefault();void send();}}>
    <input aria-label={vi?"Câu hỏi":"Question"} disabled={busy} maxLength={500} value={draft} placeholder={vi?"Nhập câu hỏi về lớp học…":"Ask about this class…"} onChange={e=>{setDraft(e.target.value);requestId.current="";}}/>
    <button disabled={busy || !draft.trim()}>{vi?"Gửi":"Send"}</button>
  </form></>;
}

function CoursePicker() {
  const search=useSearchParams();
  const requested=search.get('class');
  const vi = useAppLanguage()==="vi";
  const [courses,setCourses]=useState<Course[] | null>(null);
  const [id,setId]=useState("");
  const [failed,setFailed]=useState(false);
  useEffect(()=>{
    let active=true;
    studentService.getMyClasses().then((items:Course[])=>{
      if(!active) return;
      setCourses(items);setId(items.find(c=>c.id===requested)?.id || items[0]?.id || "");
    }).catch(()=>{if(active)setFailed(true);});
    return ()=>{active=false;};
  },[requested]);
  const course=courses?.find(c=>c.id===id);
  return <>{courses?.length ? <label className="cbot-class">{vi?"Lớp học":"Class"} <select value={id} onChange={e=>setId(e.target.value)}>
    {courses.map(c=><option key={c.id} value={c.id}>{c.name} · {c.code}</option>)}</select></label> :
    <p className="cbot-body">{failed?(vi?"Không thể tải lớp học.":"Could not load classes."):courses?(vi?"Tham gia lớp học để đặt câu hỏi cho giảng viên.":"Join a class to ask a question."):(vi?"Đang tải lớp…":"Loading classes…")}</p>}
    {course && <Conversation key={course.id} course={course} ticket={search.get('reply')}/>}</>;
}

export default function StudentCourseChat() {
  return <Suspense fallback={<p>…</p>}><CoursePicker/></Suspense>;
}
