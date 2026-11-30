"use client";

import {useEffect, useRef, useState} from "react";
import {aiWsUrl} from "@/lib/ai";

export default function useRoomAudio(session: string | null, enabled: boolean) {
  const socket = useRef<WebSocket | null>(null);
  const playback = useRef<AudioContext | null>(null);
  const [connected, setConnected] = useState(false);
  const [listening, setListening] = useState(false);
  useEffect(() => {
    if (!session || !enabled) return;
    let active = true;
    let timer = 0;
    const schedule = new Map<number, number>();
    function connect() {
      const ws = new WebSocket(aiWsUrl("/api/v1/ws/room-audio"));
      socket.current = ws;
      ws.binaryType = "arraybuffer";
      ws.onopen = () => ws.send(localStorage.getItem("token") || "");
      ws.onmessage = ({data}) => {
        if (!active) return;
        if (data === "ready") { setConnected(true); return; }
        const ctx = playback.current;
        if (!ctx || ctx.state !== "running" || !(data instanceof ArrayBuffer) || data.byteLength !== 6404) return;
        const id = new DataView(data).getUint32(0,true);
        const pcm = ctx.createBuffer(1,1600,16000);
        pcm.copyToChannel(new Float32Array(data,4),0);
        const source = ctx.createBufferSource();
        source.buffer = pcm;
        source.connect(ctx.destination);
        const next = schedule.get(id) ?? 0;
        const start = next < ctx.currentTime || next > ctx.currentTime + 0.4 ? ctx.currentTime + 0.035 : next;
        source.start(start);
        schedule.set(id,start + pcm.duration);
      };
      ws.onclose = () => {
        if (active) { setConnected(false); timer = window.setTimeout(connect,3500); }
      };
    }
    connect();
    return () => {
      active = false; clearTimeout(timer);
      socket.current?.close(); socket.current = null;
      void playback.current?.close(); playback.current = null;
    };
  },[session,enabled]);
  async function toggleListening(on: boolean) {
    const ctx = playback.current ?? new AudioContext();
    playback.current = ctx;
    if (on) await ctx.resume(); else await ctx.suspend();
    setListening(ctx.state === "running");
  }
  function send(frame: ArrayBuffer) {
    if (socket.current?.readyState === WebSocket.OPEN && socket.current.bufferedAmount < 64000) socket.current.send(frame);
  }
  return {connected,listening,toggleListening,send};
}
