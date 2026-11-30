"use client";

import { notFound, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import LiveClassroomView from "../room/LiveClassroomView";
import LecturerClassroomView from "../room/LecturerClassroomView";
import type { TranScript } from "@/types";

/**
 * Trang xem trước CHỈ DÙNG KHI PHÁT TRIỂN (404 khi build production): dựng phòng học với dữ liệu giả để đo bố cục
 * ở nhiều cỡ màn hình bằng `npm run audit:responsive`, không cần backend hay đăng nhập.
 */
const lines = (prefix: string, count: number): TranScript[] =>
  Array.from({ length: count }, (_, i) => ({
    id: `s${i}`, speaker: "Giảng viên", timestamp: "10:00:00",
    text: `${prefix} ${i + 1}: A mutex protects a critical section so that only one thread can run it at a time.`,
  }));

function Preview() {
  if (process.env.NODE_ENV === "production") notFound();
  const view = useSearchParams().get("view") ?? "student";
  const en = lines("Sentence", 14);
  const vn = lines("Câu", 14).map((item) => ({ ...item, text: item.text.replace("A mutex", "Khóa mutex") }));
  if (view === "lecturer") {
    return <LecturerClassroomView sessionId="00000000-0000-0000-0000-000000000001" enTrans={en} vnTrans={vn}
      speechLang="auto" onSpeechLang={() => {}} onMic={async () => true} onRoomStatus={() => {}} onExit={() => {}} />;
  }
  return <LiveClassroomView
    info={{ id: "00000000-0000-0000-0000-000000000001", title: "Buổi 5: Đồng bộ hóa", status: "LIVE", startedAt: null,
      class: { id: "c1", code: "CS201", name: "Hệ điều hành" }, lecturerName: "TS. Nguyễn Văn A" }}
    userName="Sinh viên Test" enTrans={en} vnTrans={vn} onExit={() => {}} />;
}

export default function DevPreviewPage() {
  return <Suspense fallback={null}><Preview /></Suspense>;
}
