"use client";

import { useEffect, useRef, useState } from "react";
import { aiWsProtocols, aiWsUrl, watchKick } from "@/lib/ai";

type Kind = "screen" | "camera";
type Stage = { allowStudents: boolean; presenter: string | null; kind: Kind | null; studentCount: number };
type Signal = { description?: RTCSessionDescriptionInit; candidate?: RTCIceCandidateInit };
type Event = ({ type: "state" } & Stage)
  | { type: "welcome" | "left"; id: string }
  | { type: "signal"; from: string; signal: Signal }
  | { type: "watch"; from: string }
  | { type: "denied" };

const empty: Stage = { allowStudents: false, presenter: null, kind: null, studentCount: 0 };

function iceServers(): RTCIceServer[] {
  try {
    return JSON.parse(process.env.NEXT_PUBLIC_ROOM_ICE_SERVERS || "[]") as RTCIceServer[];
  } catch {
    return [];
  }
}

export function useRoomMedia(enabled: boolean) {
  const [stage, setStage] = useState<Stage>(empty);
  const [ownId, setOwnId] = useState("");
  const [ready, setReady] = useState(false);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [problem, setProblem] = useState<"capture" | "denied" | "connection" | null>(null);
  const socket = useRef<WebSocket | null>(null);
  const local = useRef<MediaStream | null>(null);
  const capturing = useRef(false);

  function send(payload: object) {
    if (socket.current?.readyState !== WebSocket.OPEN) return false;
    socket.current.send(JSON.stringify(payload));
    return true;
  }

  useEffect(() => {
    if (!enabled) return;
    let closed = false;
    let reconnect: number | undefined;
    let current = empty;
    let id = "";
    let handling = Promise.resolve();
    const peers = new Map<string, RTCPeerConnection>();
    const queued = new Map<string, RTCIceCandidateInit[]>();

    function dropPeer(peerId: string) {
      peers.get(peerId)?.close();
      peers.delete(peerId);
      queued.delete(peerId);
    }

    function stopLocal() {
      local.current?.getTracks().forEach(track => track.stop());
      local.current = null;
    }

    function peerFor(peerId: string) {
      const found = peers.get(peerId);
      if (found) return found;
      const peer = new RTCPeerConnection({ iceServers: iceServers() });
      peers.set(peerId, peer);
      peer.onicecandidate = event => {
        if (event.candidate) send({ type: "signal", to: peerId, signal: { candidate: event.candidate.toJSON() } });
      };
      peer.onconnectionstatechange = () => {
        if (peer.connectionState === "failed" && current.presenter === peerId) setProblem("connection");
      };
      peer.ontrack = event => { if (current.presenter === peerId) setStream(event.streams[0] || new MediaStream([event.track])); };
      return peer;
    }

    async function handle(event: Event) {
      if (closed) return;
      if (event.type === "welcome") {
        id = event.id;
        setOwnId(id);
        setReady(true);
      } else if (event.type === "state") {
        if (current.presenter !== event.presenter || current.kind !== event.kind) {
          peers.forEach((_, peerId) => dropPeer(peerId));
          if (current.presenter === id && event.presenter !== id) stopLocal();
          setStream(event.presenter === id ? local.current : null);
          current = event;
          if (event.presenter && event.presenter !== id) send({ type: "watch" });
        }
        setStage(event);
      } else if (event.type === "watch" && local.current && current.presenter === id) {
        if (peers.has(event.from)) return;
        const peer = peerFor(event.from);
        for (const track of local.current.getTracks()) peer.addTrack(track, local.current);
        await peer.setLocalDescription(await peer.createOffer());
        send({ type: "signal", to: event.from, signal: { description: peer.localDescription } });
      } else if (event.type === "signal" && (current.presenter === id || current.presenter === event.from)) {
        const peer = peerFor(event.from);
        const { candidate, description } = event.signal;
        if (description) {
          await peer.setRemoteDescription(description);
          for (const waiting of queued.get(event.from) || []) await peer.addIceCandidate(waiting);
          queued.delete(event.from);
          if (description.type === "offer") {
            await peer.setLocalDescription(await peer.createAnswer());
            send({ type: "signal", to: event.from, signal: { description: peer.localDescription } });
          }
        }
        if (candidate) {
          if (peer.remoteDescription) await peer.addIceCandidate(candidate);
          else queued.set(event.from, [...(queued.get(event.from) || []), candidate]);
        }
      } else if (event.type === "left") {
        dropPeer(event.id);
      } else if (event.type === "denied") {
        stopLocal();
        setStream(null);
        setProblem("denied");
      }
    }

    function connect() {
      if (closed) return;
      const ws = watchKick(new WebSocket(aiWsUrl("/api/v1/ws/room-media"), aiWsProtocols()));
      socket.current = ws;
      ws.onmessage = message => {
        handling = handling.then(async () => {
          if (ws === socket.current) await handle(JSON.parse(message.data));
        }).catch(() => { if (!closed) setProblem("connection"); });
      };
      ws.onclose = () => {
        if (closed) return;
        peers.forEach((_, peerId) => dropPeer(peerId));
        stopLocal();
        current = empty;
        setReady(false);
        setStream(null);
        setStage(empty);
        reconnect = window.setTimeout(connect, 3000);
      };
    }
    connect();
    return () => {
      closed = true;
      window.clearTimeout(reconnect);
      const ws = socket.current;
      socket.current = null;
      ws?.close();
      peers.forEach((_, peerId) => dropPeer(peerId));
      stopLocal();
    };
  }, [enabled]);

  function stop() {
    local.current?.getTracks().forEach(track => track.stop());
    local.current = null;
    setStream(null);
    send({ type: "stop" });
  }

  async function start(kind: Kind) {
    if (!ready || capturing.current) return;
    const client = socket.current;
    capturing.current = true;
    try {
      setProblem(null);
      const media = await (kind === "camera" ? navigator.mediaDevices.getUserMedia({ video: true }) :
        navigator.mediaDevices.getDisplayMedia({ video: true, audio: false }));
      if (client !== socket.current || !send({ type: "start", kind })) {
        media.getTracks().forEach(track => track.stop());
        return;
      }
      local.current?.getTracks().forEach(track => track.stop());
      local.current = media;
      media.getVideoTracks()[0]?.addEventListener("ended", () => { if (local.current === media) stop(); }, { once: true });
      setStream(media);
    } catch {
      setProblem("capture");
    } finally {
      capturing.current = false;
    }
  }

  return { ...stage, ready, stream, problem, isPresenting: !!ownId && stage.presenter === ownId,
    start, stop, grant: (allow: boolean) => send({ type: "permission", allow }) };
}
