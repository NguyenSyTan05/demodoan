"use client";

import { useState } from "react";
import { aiHttp, aiWs } from "@/lib/ai";

/**
 * Trang chẩn đoán kết nối cho người dùng gặp lỗi "Không kết nối được máy chủ" (ví dụ Safari trên iPhone).
 * Chạy các phép thử thật từ chính trình duyệt đó tới API và ai-service rồi hiện kết quả để chụp màn hình gửi lại.
 * Không gửi dữ liệu nào đi nơi khác và không dùng tài khoản/mật khẩu.
 */
type Row = { name: string; ok: boolean | null; detail: string };

const API = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:5000").replace(/\/$/, "");

async function timed<T>(fn: () => Promise<T>): Promise<{ ms: number; value?: T; error?: unknown }> {
  const start = performance.now();
  try {
    const value = await fn();
    return { ms: Math.round(performance.now() - start), value };
  } catch (error) {
    return { ms: Math.round(performance.now() - start), error };
  }
}

const describe = (error: unknown) =>
  error instanceof Error ? `${error.name}: ${error.message}` : String(error);

export default function DiagnosePage() {
  const [rows, setRows] = useState<Row[]>([]);
  const [running, setRunning] = useState(false);
  const [info, setInfo] = useState("");

  async function run() {
    setRunning(true);
    const out: Row[] = [];
    const push = (row: Row) => { out.push(row); setRows([...out]); };
    const nav = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming | undefined;
    setInfo([
      `Thời gian: ${new Date().toLocaleString("vi-VN")}`,
      `Địa chỉ trang (Origin): ${location.origin}${location.protocol === "http:" ? "  <-- ĐANG DÙNG HTTP, API chặn origin này" : ""}`,
      `Trình duyệt: ${navigator.userAgent}`,
      `Trực tuyến: ${navigator.onLine ? "có" : "KHÔNG"}`,
      `Giao thức tải trang này: ${nav?.nextHopProtocol || "không rõ"}`,
      `API: ${API}`,
      `AI: ${aiHttp()}`,
    ].join("\n"));

    // 1) GET đơn giản tới API (không cần preflight CORS)
    let r = await timed(() => fetch(`${API}/ready`, { cache: "no-store" }).then(async (res) => `${res.status} ${(await res.text()).slice(0, 60)}`));
    push({ name: "API /ready (GET)", ok: !r.error, detail: r.error ? describe(r.error) : `${r.value} · ${r.ms} ms` });

    // 2) POST JSON tới API: có preflight CORS, đúng kiểu mà trang đăng ký dùng
    r = await timed(() => fetch(`${API}/auth/email/check`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: "khong-hop-le" }),
    }).then((res) => `${res.status} (400 là bình thường với email sai)`));
    push({ name: "API POST có preflight CORS", ok: !r.error, detail: r.error ? describe(r.error) : `${r.value} · ${r.ms} ms` });

    // 3) ai-service
    r = await timed(() => fetch(`${aiHttp()}/healthz`, { cache: "no-store" }).then(async (res) => `${res.status} ${(await res.text()).slice(0, 40)}`));
    push({ name: "AI /healthz (GET)", ok: !r.error, detail: r.error ? describe(r.error) : `${r.value} · ${r.ms} ms` });

    // 4) WebSocket tới ai-service (đóng 1008 vì chưa có token là bình thường: chứng tỏ bắt tay thành công)
    r = await timed(() => new Promise<string>((resolve, reject) => {
      let opened = false;
      const ws = new WebSocket(`${aiWs()}/api/v1/ws/qa?session=00000000-0000-0000-0000-000000000000`);
      const timer = window.setTimeout(() => { ws.close(); reject(new Error("Hết 8 giây không có phản hồi")); }, 8000);
      ws.onopen = () => { opened = true; };
      ws.onclose = (event) => { window.clearTimeout(timer); resolve(opened ? `đã mở rồi đóng (mã ${event.code})` : `bị từ chối khi bắt tay (mã ${event.code}) - máy chủ có trả lời`); };
      ws.onerror = () => { /* chi tiết nằm ở onclose */ };
    }));
    push({ name: "AI WebSocket (wss)", ok: !r.error, detail: r.error ? describe(r.error) : `${r.value} · ${r.ms} ms` });

    setRunning(false);
  }

  return (
    <main style={{ maxWidth: 680, margin: "0 auto", padding: "24px 16px 64px", lineHeight: 1.6, fontSize: 15 }}>
      <h1 style={{ fontSize: 22, marginBottom: 8 }}>Chẩn đoán kết nối</h1>
      <p>Bấm nút bên dưới, đợi vài giây rồi <b>chụp màn hình toàn bộ trang này</b> gửi cho nhóm phát triển.</p>
      <button type="button" onClick={() => void run()} disabled={running}
        style={{ minHeight: 44, padding: "0 18px", borderRadius: 10, background: "#1d63ed", color: "#fff", fontWeight: 700, border: 0 }}>
        {running ? "Đang kiểm tra…" : "Chạy kiểm tra"}
      </button>
      {info && <pre style={{ whiteSpace: "pre-wrap", wordBreak: "break-word", background: "#f1f5f9", padding: 12, borderRadius: 8, marginTop: 16, fontSize: 12 }}>{info}</pre>}
      <ul style={{ listStyle: "none", padding: 0, marginTop: 12 }}>
        {rows.map((row) => (
          <li key={row.name} style={{ padding: "8px 10px", marginBottom: 6, borderRadius: 8, background: row.ok ? "#ecfdf5" : "#fef2f2", wordBreak: "break-word" }}>
            <b>{row.ok ? "✅" : "❌"} {row.name}</b><br />{row.detail}
          </li>
        ))}
      </ul>
    </main>
  );
}
