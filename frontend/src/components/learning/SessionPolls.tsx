"use client";
import {useEffect,useState} from "react";
import api from "@/services/api";
import styles from "./study.module.css";

type Option={id:string;text:string;image:boolean};
type Poll={id:string;title:string;active:boolean;selected:string|null;options:Option[]};

function Picture({url}:{url:string}) {
  const [src,setSrc]=useState("");
  useEffect(()=>{
    let objectUrl=""; const controller=new AbortController();
    api.get<Blob>(url,{responseType:"blob",signal:controller.signal}).then(({data})=>{
      if(!controller.signal.aborted){objectUrl=URL.createObjectURL(data);setSrc(objectUrl);}
    }).catch(()=>{});
    return ()=>{controller.abort();if(objectUrl)URL.revokeObjectURL(objectUrl);};
  },[url]);
  return src?<img src={src} alt=""/>:null;
}

export default function SessionPolls({sessionId,stage=false,student=true}:{sessionId:string;stage?:boolean;student?:boolean}) {
  const base="/learning/sessions/"+encodeURIComponent(sessionId);
  const [polls,setPolls]=useState<Poll[]>([]);
  const [error,setError]=useState("");
  const [sending,setSending]=useState(false);
  const [collapsed,setCollapsed]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();let pending=false;
    async function load(){
      if(pending)return;pending=true;
      try {const {data}=await api.get<{polls:Poll[]}>(base+"/polls",{signal:controller.signal});if(!controller.signal.aborted)setPolls(data.polls);}
      catch {if(!controller.signal.aborted&&!stage)setError("Không thể tải câu hỏi.");}
      finally{pending=false;}
    }
    void load();const timer=setInterval(load,stage?7000:20000);
    return ()=>{controller.abort();clearInterval(timer);};
  },[base,stage]);
  async function vote(p:Poll,id:string){
    setSending(true);setError("");
    try {await api.post(base+"/polls/"+p.id+"/vote",{optionId:id});setPolls(old=>old.map(q=>q.id===p.id?{...q,selected:id}:q));}
    catch {setError("Chưa lưu được lựa chọn. Hãy kiểm tra câu hỏi còn mở.");}finally{setSending(false);}
  }
  const items=stage?polls.filter(p=>p.active).slice(0,1):polls;
  if(stage&&!items.length)return null;
  return <section className={stage?styles.overlay:styles.polls}>
    {stage?<button className={styles.pollToggle} aria-expanded={!collapsed} onClick={()=>setCollapsed(!collapsed)}>Câu hỏi trực tiếp {collapsed?"＋":"−"}</button>:<h2>Quiz &amp; Polls</h2>}
    {!collapsed && <>{!items.length&&<p>{error || "Chưa có câu hỏi trắc nghiệm cho buổi học."}</p>}
    {items.map(p=><article key={p.id}><strong>{p.title}</strong><div className={styles.choices}>{p.options.map((o,i)=><button key={o.id} disabled={!student||!p.active||sending} aria-pressed={p.selected===o.id} onClick={()=>void vote(p,o.id)}>
      {o.image&&<Picture url={base+"/poll-options/"+o.id+"/image"}/>}<span>{String.fromCharCode(65+i)} · {o.text}</span></button>)}</div>
      <small>{p.selected?"Đã ghi nhận lựa chọn":p.active?"Đang diễn ra":"Đã đóng"}</small></article>)}
      {error&&items.length>0&&<p role="alert">{error}</p>}</>}
  </section>;
}
