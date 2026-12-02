"use client";

import { useEffect, useState, type ReactNode } from "react";
import { isEmbeddedRoom } from "@/lib/room-bridge";

/** Chỉ hiện con khi trang KHÔNG chạy trong khung phòng học của trang chính (tránh chạy trùng bộ theo dõi hoạt động, thông báo trả lời). */
export default function EmbedGate({ children }: { children: ReactNode }) {
  const [show, setShow] = useState(false);
  useEffect(() => {
    setShow(!isEmbeddedRoom());
  }, []);
  return show ? <>{children}</> : null;
}
