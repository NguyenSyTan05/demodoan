"use client";

import {useEffect,useState} from "react";
import Link from "next/link";
import api from "@/services/api";
import {useAppLanguage} from "@/lib/language";
import LessonMaterials from "@/components/learning/LessonMaterials";
import LecturerInbox from "./LecturerInbox";
import styles from "@/components/learning/learning.module.css";

type Session={id:string;title:string;className:string;startsAt:string;status:string};
type Question={id:string;question:string;answer:string|null};

function Questions({session}:{session:Session}) {
  const [items,setItems]=useState<Question[]|null>(null);
  const [error,setError]=useState(false);
  const vi=useAppLanguage()==="vi";
  useEffect(()=>{
    let active=true;
    const load=()=>api.get<{items:Question[]}>("/learning/sessions/"+session.id+"/questions")
      .then(({data})=>{if(active){setItems(data.items);setError(false);}}).catch(()=>{if(active)setError(true);});
    void load();const timer=setInterval(load,30000);
    return ()=>{active=false;clearInterval(timer);};
  },[session.id]);
  return <section className={styles.lesson}>
    {session.status==="live" && <Link href={"/room?session="+session.id}>{vi?"Mở hỏi đáp trực tiếp":"Open live Q&A"}</Link>}
    {error?<p role="alert">{vi?"Không tải được câu hỏi.":"Could not load questions."}</p>:items===null?<p>…</p>:!items.length?<p>{vi?"Buổi học chưa có câu hỏi.":"No questions in this session."}</p>:items.map(q=><article key={q.id}><strong>{q.question}</strong><p>{q.answer || (vi?"Chưa trả lời":"Awaiting answer")}</p></article>)}
  </section>;
}

export default function SessionToolsPage({tool}:{tool:"qna"|"lessonSummaries"}) {
  const vi=useAppLanguage()==="vi";
  const focus=tool==="lessonSummaries";
  const [sessions,setSessions]=useState<Session[]|null>(null);
  const [error,setError]=useState(false);
  const [selected,setSelected]=useState("");
  useEffect(()=>{
    let active=true;
    api.get<{sessions:Session[]}>("/learning/sessions").then(({data})=>{
      if(active){setSessions(data.sessions);setSelected(data.sessions.find(s=>s.status==="live")?.id || data.sessions.find(s=>s.status==="ended")?.id || data.sessions[0]?.id || "");}
    }).catch(()=>{if(active)setError(true);});
    return ()=>{active=false;};
  },[]);
  const session=sessions?.find(s=>s.id===selected);
  return <main className={styles.page}><h1>{focus?(vi?"Trọng tâm bài giảng":"Lesson highlights"):"Chat and Q&A"}</h1>
    {!focus && <LecturerInbox/>}
    {error?<p role="alert">{vi?"Không thể tải buổi học.":"Could not load sessions."}</p>:sessions===null?<p>…</p>:!sessions.length?<p>{vi?"Chưa có buổi học.":"No sessions yet."}</p>:<label>{vi?"Buổi học":"Session"}
      <select value={selected} onChange={e=>setSelected(e.target.value)}>{sessions.map(s=><option value={s.id} key={s.id}>{s.className} · {s.title} · {new Date(s.startsAt).toLocaleDateString(vi?"vi-VN":"en-US")}</option>)}</select></label>}
    {session && (focus?<LessonMaterials teacher key={session.id} sessionId={session.id}/>:<Questions key={session.id} session={session}/>)}
  </main>;
}
