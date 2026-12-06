"use client";
import {useEffect,useState} from "react";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {aiWs} from "@/lib/ai";
import {getStoredSession} from "@/lib/session";
import {useAppLanguage} from "@/lib/language";
import {fetchNotifications} from "@/services/notification.service";
import { useAccountSettings } from "../settings/AccountSettings";

export default function ReplyNotice() {
  const path = usePathname();
  const vi = useAppLanguage() === "vi";
  const { preferences, playSound } = useAccountSettings();
  const [notice,setNotice] = useState<{href:string; title:string}|null>(null);
  useEffect(()=>{
    const reset = window.setTimeout(() => setNotice(null), 0);
    const session = getStoredSession();
    if (!preferences.notifications || !session || !["student", "sinh_vien"].includes(session.user.role ?? "")) {
      return () => window.clearTimeout(reset);
    }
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
          playSound();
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
    const start = window.setTimeout(() => {
      connect();
      void check();
    }, 0);
    const timer=window.setInterval(check,60000);
    return ()=>{active=false;clearInterval(timer);clearTimeout(reset);clearTimeout(start);clearTimeout(retry);socket?.close();};
  },[path, preferences.notifications, playSound]);
  return notice ? <aside role="status" className="fixed bottom-24 right-4 z-[90] max-w-xs rounded-lg border border-blue-200 bg-white p-4 text-slate-900 shadow-lg">
    <Link onClick={()=>setNotice(null)} href={notice.href}><strong>{vi ? "Giảng viên đã trả lời" : "Your lecturer replied"}</strong><br/>{notice.title}</Link>
    <button className="ml-2" aria-label={vi ? "Đóng thông báo" : "Dismiss notification"} onClick={()=>setNotice(null)}>×</button></aside> : null;
}
