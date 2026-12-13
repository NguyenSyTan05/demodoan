"use client";
import { confirmDialog } from "@/lib/notify";
import {useEffect,useState} from "react";
import Link from "next/link";
import {BookOpen, ChevronRight, Send} from "lucide-react";
import ChatPage from "@/page/chat";
import {aiFetch} from "@/lib/ai";
import styles from "@/app/room/page.module.css";

type Question = {id:string; text:string};
type Answer = {representative_id:string; representative_text:string; answer_text:string};

export default function RoomDrawer({sessionId,student,live,close}:{sessionId:string;student:boolean;live:boolean;close:()=>void}) {
  const [tab,setTab] = useState<"chat"|"qa">("chat");
  const [questions,setQuestions] = useState<Question[]>([]);
  const [answers,setAnswers] = useState<Answer[]>([]);
  const [draft,setDraft] = useState("");
  const [error,setError] = useState("");
  const [sending,setSending] = useState(false);
  const [revision,setRevision] = useState(0);
  const [mine,setMine] = useState<string[]>([]);
  const [removing,setRemoving] = useState("");
  useEffect(()=>{
    if(tab!=="qa" || !live) return;
    const controller=new AbortController();
    let pending=false;
    async function load(){
      if(pending)return;
      pending=true;
      try {
        const [q,a,m]=await Promise.all(["questions","answers","questions/mine"].map(path=>aiFetch("/api/v1/"+path,{signal:controller.signal})));
        if(!q.ok || !a.ok) throw Error();
        const [list,replies,own]=await Promise.all([q.json(),a.json(),m.ok?m.json():{ids:[]}]);
        if(!controller.signal.aborted){setQuestions(list.questions);setAnswers(replies.answers);setMine(Array.isArray(own.ids)?own.ids:[]);}
      } catch { if(!controller.signal.aborted)setError("Không thể tải hỏi đáp."); }
      finally {pending=false;}
    }
    void load();const timer=setInterval(load,4000);
    return ()=>{controller.abort();clearInterval(timer);};
  },[tab,revision,live]);
  async function removeMine(id:string){
    if(removing || !(await confirmDialog({message:"Xóa câu hỏi này? Giảng viên sẽ không còn thấy câu hỏi.",danger:true})))return;
    setRemoving(id);setError("");
    try {
      const response=await aiFetch("/api/v1/questions/"+encodeURIComponent(id),{method:"DELETE"});
      if(!response.ok && response.status!==404)throw Error();
      setQuestions(list=>list.filter(q=>q.id!==id));setMine(ids=>ids.filter(x=>x!==id));setRevision(r=>r+1);
    } catch {setError("Chưa xóa được câu hỏi. Bạn có thể thử lại.");} finally{setRemoving("");}
  }
  async function ask(){
    if(!draft.trim() || sending)return;
    setSending(true);setError("");
    try {
      const response=await aiFetch("/api/v1/questions",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({id:"q_"+Date.now()+"_"+Math.random().toString(36).slice(2),text:draft.trim(),timestamp:new Date().toISOString()})});
      if(!response.ok)throw Error();
      setDraft("");setRevision(r=>r+1);
    } catch {setError("Chưa gửi được câu hỏi. Bạn có thể thử lại.");} finally{setSending(false);}
  }
  return <aside id="room-chat" className={styles.drawer} aria-label="Trao đổi trong lớp">
    <header><h2>Trao đổi trong lớp</h2><button onClick={close} aria-label="Đóng chat"><ChevronRight size={18}/></button></header>
    <nav className={styles.tabs} aria-label="Nội dung trao đổi">
      <button aria-pressed={tab==="chat"} onClick={()=>setTab("chat")}>Chat</button>
      <button aria-pressed={tab==="qa"} onClick={()=>setTab("qa")}>Hỏi đáp ẩn danh</button>
    </nav>
    {tab==="chat"?<ChatPage roomId={sessionId}/>:<div className={styles.qa}>
      <form onSubmit={e=>{e.preventDefault();void ask();}}>
        <label>Câu hỏi cho giảng viên<textarea rows={3} maxLength={500} value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Nhập câu hỏi về bài giảng…"/></label>
        <button disabled={!live||sending||!draft.trim()}><Send size={14}/> Gửi ẩn danh</button>
      </form>{error&&<p role="alert">{error}</p>}
      <h3>Câu hỏi trong buổi học ({questions.length})</h3>
      {questions.length===0&&<p>Chưa có câu hỏi.</p>}
      {questions.map(q=><article key={q.id}><strong>{q.text}</strong>{student&&mine.includes(q.id)&&<button type="button" onClick={()=>void removeMine(q.id)} disabled={removing===q.id} aria-label="Xóa câu hỏi của tôi" title="Xóa câu hỏi của tôi">{removing===q.id?"Đang xóa…":"Xóa câu hỏi của tôi"}</button>}{answers.find(a=>a.representative_id===q.id)?.answer_text && <p>{answers.find(a=>a.representative_id===q.id)?.answer_text}</p>}</article>)}
      {!!answers.filter(a=>!questions.some(q=>q.id===a.representative_id)).length && <h3>Giảng viên giải đáp</h3>}
      {answers.filter(a=>!questions.some(q=>q.id===a.representative_id)).map(a=><article key={a.representative_id}><strong>{a.representative_text}</strong><p>{a.answer_text}</p></article>)}
      {!student&&<Link href={"/dashboard/teacher?session="+sessionId} target="_blank">Trả lời trên bảng giảng viên ↗</Link>}
    </div>}
    <Link className={styles.materialLink} href={student?"/sinhvien/tai-lieu?session="+sessionId:"/giangvien/classroom/"+sessionId} target="_blank"><BookOpen size={16}/> Ghi chép và tài liệu buổi học ↗</Link>
  </aside>;
}
