"use client";
import {useEffect,useState} from "react";
import api from "@/services/api";
import {useAppLanguage} from "@/lib/language";
import styles from "@/components/learning/learning.module.css";

type Ticket={id:string;className:string;question:string;answer:string|null};
export default function LecturerInbox(){
  const vi=useAppLanguage()==="vi";
  const [items,setItems]=useState<Ticket[]|null>(null);
  const [drafts,setDrafts]=useState<Record<string,string>>({});
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [revision,refresh]=useState(0);
  useEffect(()=>{
    let active=true;
    const load=()=>api.get<{items:Ticket[]}>("/chatbot/inbox").then(({data})=>{if(active)setItems(data.items);}).catch(()=>{if(active)setError(vi?"Không thể tải hộp thư.":"Could not load inbox.");});
    void load();const timer=setInterval(load,30000);
    return ()=>{active=false;clearInterval(timer);};
  },[vi,revision]);
  async function reply(id:string){
    setBusy(id);setError("");
    try{await api.post("/chatbot/inbox/"+id+"/reply",{answer:drafts[id].trim()});refresh(n=>n+1);}
    catch{setError(vi?"Chưa gửi được câu trả lời. Hãy kiểm tra lại hộp thư.":"Could not send the reply. Check the inbox.");}
    finally{setBusy("");}
  }
  return <section className={styles.lesson}><h2>{vi?"Câu hỏi từ chatbox":"Chatbox questions"}</h2>
    {error && <p role="alert">{error}</p>}
    {items===null?<p>…</p>:!items.length?<p>{vi?"Chưa có câu hỏi được chuyển đến.":"No forwarded questions yet."}</p>:items.map(i=><article key={i.id} className={styles.lesson}>
      <small>{i.className}</small><p><strong>{i.question}</strong></p>
      {i.answer ? <p>{i.answer}</p> : <form onSubmit={e=>{e.preventDefault();void reply(i.id);}}>
        <textarea aria-label={vi?"Câu trả lời":"Answer"} value={drafts[i.id]||""} maxLength={8000} onChange={e=>setDrafts(d=>({...d,[i.id]:e.target.value}))}/>
        <button disabled={!!busy||!drafts[i.id]?.trim()}>{vi?"Gửi cho sinh viên":"Reply to student"}</button></form>}
    </article>)}</section>;
}
