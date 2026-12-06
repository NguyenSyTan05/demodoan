"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import studentService from "../../services/student.service";
import { subscribeKicked } from "../../lib/ai";

export interface SessionInfo {
  id: string;
  title: string;
  status: string; // LIVE | SCHEDULED | ENDED | CANCELLED
  startedAt: string | null;
  class: { id: string; code: string; name: string };
  lecturerName: string;
}

/**
 * Phiên học mà sinh viên đang vào:
 *  - tải thông tin phiên (lỗi nếu chưa là thành viên lớp);
 *  - điểm danh khi phiên LIVE và ghi nhận rời lớp khi thoát trang;
 *  - "phòng chờ": phiên SCHEDULED được hỏi lại mỗi 8 giây cho tới khi giảng viên bắt đầu.
 */
export function useStudentSession(sessionId: string | null, enabled: boolean) {
  const [info, setInfo] = useState<SessionInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  // Giảng viên đã mời sinh viên ra khỏi buổi học này (reason: lý do giảng viên ghi, có thể rỗng).
  const [kicked, setKicked] = useState<{ reason: string | null } | null>(null);
  // Buổi học đã kết thúc (ENDED) khi sinh viên đang ở trong phòng: màn hình "buổi học đã kết thúc".
  const [ended, setEnded] = useState<{ classId?: string } | null>(null);
  const joinedRef = useRef(false);
  const leave = useCallback(() => {
    if (!sessionId || !joinedRef.current) return Promise.resolve();
    joinedRef.current = false;
    return studentService.leaveSession(sessionId).catch(() => {});
  }, [sessionId]);

  useEffect(() => {
    if (!enabled) return;
    return subscribeKicked((reason) => setKicked((previous) => previous ?? { reason }));
  }, [enabled]);

  useEffect(() => {
    if (!enabled || !sessionId) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    (async () => {
      try {
        const session: SessionInfo = await studentService.getSession(sessionId, { roomState: true });
        if (cancelled) return;
        setInfo(session);
        if (session.status === "LIVE") {
          await studentService.joinSession(sessionId);
          joinedRef.current = true;
        }
      } catch (err: any) {
        if (!cancelled && err.response?.data?.code === "session_kicked") {
          setKicked({ reason: err.response.data.reason ?? null });
        } else if (!cancelled && err.response?.data?.code === "session_closed" && err.response.data.status === "ENDED") {
          setEnded({ classId: err.response.data.classId });
        } else if (!cancelled) {
          setError(
            err.response?.data?.message ||
              (err.response ? "Không thể tải phiên học." : "Không kết nối được máy chủ."),
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
      void leave();
    };
  }, [sessionId, enabled, leave]);

  useEffect(() => {
    if (!enabled || !sessionId || !["SCHEDULED", "LIVE"].includes(info?.status || "")) return;
    let stopped = false;
    const timer = window.setInterval(async () => {
      try {
        const fresh: SessionInfo = await studentService.getSession(sessionId, { roomState: true });
        if (stopped) return;
        setInfo(fresh);
        if (fresh.status === "LIVE" && !joinedRef.current) {
          await studentService.joinSession(sessionId);
          joinedRef.current = true;
        }
      } catch (err) {
        // Phiên bị huỷ trong lúc chờ -> báo lỗi; lỗi khác: thử lại ở lượt sau
        const data = (err as { response?: { data?: { code?: string; message?: string; reason?: string | null; status?: string; classId?: string } } }).response?.data;
        if (!stopped && data?.code === "session_kicked") {
          setKicked({ reason: data.reason ?? null });
        } else if (!stopped && data?.code === "session_closed") {
          if (data.status === "ENDED") setEnded({ classId: data.classId });
          else setError(data.message || "Phiên học đã kết thúc hoặc bị huỷ.");
          setInfo(previous => previous ? { ...previous, status: data.status || "ENDED" } : previous);
        }
      }
    }, info?.status === "LIVE" ? 5000 : 8000);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [sessionId, enabled, info?.status]);

  return { info, loading, error, kicked, ended, leave };
}
