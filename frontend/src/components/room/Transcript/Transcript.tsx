"use client";
import {useEffect,useRef} from "react";
import type {TranScript} from "@/types";
import styles from "./Transcript.module.css";

export default function Transcript({enTrans=[],vnTrans=[]}:{enTrans?:TranScript[];vnTrans?:TranScript[]}) {
  const box=useRef<HTMLDivElement>(null);
  const follow=useRef(true);
  useEffect(()=>{if(follow.current && box.current)box.current.scrollTop=box.current.scrollHeight;},[enTrans,vnTrans]);
  const vi=new Map(vnTrans.map(t=>[t.id,t.text]));
  return <div ref={box} className={styles.log} role="log" onScroll={()=>{const el=box.current;if(el)follow.current=el.scrollHeight-el.clientHeight-el.scrollTop<30;}}>
    {!enTrans.length&&<p>Phụ đề sẽ hiển thị khi giảng viên bật mic và bắt đầu nói.</p>}
    {enTrans.map(t=><div key={t.id}><p><b>EN</b> {t.text}</p><p><b>VI</b> {vi.get(t.id)}</p></div>)}
  </div>;
}
