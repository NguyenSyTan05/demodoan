"use client";
import {useEffect,useState} from "react";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {aiWs} from "@/lib/ai";
import {getStoredSession} from "@/lib/session";
import {fetchNotifications} from "@/services/notification.service";

export default function ReplyNotice() {
  const path = usePathname();
  const [notice,setNotice] = useState<{href:string; title:string}|null>(null);
  useEffect(()=>{
    setNotice(null);
    const session = getStoredSession();
    if (!session || !["student", "sinh_vien"].includes(session.user.role ?? "")) return;
    const {user, token} = session;
    let active=true;
    let socket:WebSocket | undefined;
    let retry=0;
    const key="classbridge-last-chat-reply:"+user.email;
    async function check() {
      try {
        const items=await fetchNotifications();
        if(!active)return;
        const reply=items.find(n=>n.type==="new_answer" && n.href.startsWith("/chatbot?"));
        if(reply && localStorage.getItem(key)!==reply.id){
          localStorage.setItem(key,reply.id);
          setNotice({href:reply.href,title:reply.title || ""});
          window.dispatchEvent(new Event("chat-reply"));
        }
      } catch { /* The next reconnect or refresh will read the durable notification. */ }
    }
    const connect=()=>{
      try { socket=new WebSocket(aiWs()+"/ws/chat-replies"); }
      catch { return; }
      socket.onopen=()=>{socket?.send(token); void check();};
      socket.onmessage=e=>{if(JSON.parse(e.data).reply)void check();};
      socket.onclose=()=>{if(active)retry=window.setTimeout(connect,5000);};
    };
    connect();
    void check();
    const timer=window.setInterval(check,60000);
    return ()=>{active=false;clearInterval(timer);clearTimeout(retry);socket?.close();};
  },[path]);
  return notice ? <aside role="status" className="fixed bottom-24 right-4 z-[90] max-w-xs rounded-lg border border-blue-200 bg-white p-4 text-slate-900 shadow-lg">
    <Link onClick={()=>setNotice(null)} href={notice.href}><strong>Giảng viên đã trả lời</strong><br/>{notice.title}</Link>
    <button className="ml-2" aria-label="Đóng thông báo" onClick={()=>setNotice(null)}>×</button></aside> : null;
}
