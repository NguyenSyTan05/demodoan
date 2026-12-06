"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { closeDialog, openDialog } from "@/lib/compat";
import { isAxiosError } from "axios";
import { useNavigate } from "@/lib/router-compat";
import { classJoinCode } from "@/lib/class-join";
import { localizeMessage, type LocalizedMessage } from "@/lib/language";
import {
  X,
  CameraIcon,
  Hash,
  QrCode,
} from "lucide-react";
import authService from "../../services/auth.service";
import api from "../../services/api";
import studentService from "../../services/student.service";
import styles from "./home.module.css";
import StudentDashboard from "./StudentDashboard";
import StudentClasses, { type StudentClass } from "./StudentClasses";
import ClassQrScanner from "./ClassQrScanner";
import dashboardStyles from "./studentDashboard.module.css";

type JoinScreen = "none" | "scanQr" | "enterCode";
const joinErrors: Partial<Record<number, LocalizedMessage>> = {
  400: ["Mã lớp không hợp lệ.", "The class code is invalid."],
  403: ["Bạn không có quyền tham gia lớp này.", "You do not have permission to join this class."],
  404: ["Mã lớp không hợp lệ hoặc lớp không còn hoạt động.", "The class code is invalid or the class is no longer active."],
  429: ["Bạn thử quá nhiều lần. Vui lòng thử lại sau.", "Too many attempts. Please try again later."],
};

export default function StudentHome({ showMyClasses = false, showSchedulePage = false, showKeywords = false, showResponses = false, materialFilter, initialClassId }: {
  showMyClasses?: boolean;
  showSchedulePage?: boolean;
  showKeywords?: boolean;
  showResponses?: boolean;
  initialClassId?: string;
  materialFilter?: { classId?: string; sessionId?: string };
}) {
  const navigate = useNavigate();

  const user = authService.getCurrentUser();
  const studentName: string = user?.full_name || "";

  const [initialJoinCode] = useState(() => typeof window === "undefined" ? null : classJoinCode(window.location.search));
  const [joinScreen, setJoinScreen] = useState<JoinScreen>(initialJoinCode ? "enterCode" : "none");
  const [classCodeInput, setClassCodeInput] = useState(initialJoinCode ?? "");
  const [joinError, setJoinError] = useState<LocalizedMessage | null>(null);
  const [joining, setJoining] = useState(false);
  const [classes, setClasses] = useState<StudentClass[]>([]);
  const [classesLoading, setClassesLoading] = useState(true);
  const [classesError, setClassesError] = useState("");
  const [classesNotice, setClassesNotice] = useState("");
  const [membershipVersion, setMembershipVersion] = useState(0);

  const loadClasses = useCallback(async (signal: AbortSignal) => {
    try {
      const current = await studentService.getMyClasses(signal);
      if (!signal.aborted) {
        setClasses(current);
        setClassesError("");
      }
    } catch {
      if (!signal.aborted) setClassesError("Không tải được danh sách lớp. Vui lòng thử lại.");
    } finally {
      if (!signal.aborted) setClassesLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!initialJoinCode) return;
    const url = new URL(window.location.href);
    url.searchParams.delete("join");
    window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
  }, [initialJoinCode]);

  useEffect(() => {
    if (!showMyClasses) return;
    const controller = new AbortController();
    let loading = false;
    const refresh = async () => {
      if (loading || document.visibilityState !== "visible") return;
      loading = true;
      try {
        await loadClasses(controller.signal);
      } finally {
        loading = false;
      }
    };
    const initial = window.setTimeout(refresh, 0);
    const timer = window.setInterval(refresh, 10_000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearTimeout(initial);
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [loadClasses, showMyClasses, membershipVersion]);

  const handleJoinByCode = async () => {
    const code = classCodeInput.trim();
    if (!code || joining) return;
    setJoining(true);
    setJoinError(null);
    try {
      const result = await studentService.joinClassByCode(code);
      setClassCodeInput("");
      setJoinScreen("none");
      setClassesNotice(result.class?.name ?? code);
      setMembershipVersion(version => version + 1);
    } catch (error: unknown) {
      const status = isAxiosError(error) ? error.response?.status : undefined;
      setJoinError((status ? joinErrors[status] : undefined) ?? ["Không thể tham gia lớp. Vui lòng thử lại.", "Could not join the class. Please try again."]);
    } finally {
      setJoining(false);
    }
  };

  const handleLogout = async () => {
    try {
      await api.post("/auth/logout"); // ghi audit log, lỗi cũng bỏ qua
    } catch {
      /* ignore */
    }
    authService.logout();
    navigate("/login", { replace: true });
  };

  const closeJoin = () => {
    setJoinError(null);
    setJoinScreen("none");
  };

  const fillScannedCode = useCallback((raw: string) => {
    const value = raw.trim();
    let code = value;
    if (/^https?:\/\//i.test(value)) {
      try {
        const url = new URL(value);
        if (url.origin !== window.location.origin) return false;
        code = classJoinCode(url.search) ?? url.searchParams.get("code") ?? url.searchParams.get("classCode") ?? "";
      } catch {
        return false;
      }
    }
    if (!/^[\p{L}\p{N}_-]{1,30}$/u.test(code)) return false;
    setClassCodeInput(code.toUpperCase());
    setJoinError(null);
    setJoinScreen("enterCode");
    return true;
  }, []);

  const joinDialog = useRef<HTMLDialogElement>(null);
  const joinMenu = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const dismissOutside = (event: PointerEvent) => {
      const menu = joinMenu.current;
      if (menu?.open && !event.composedPath().includes(menu)) menu.open = false;
    };
    const dismissOnEscape = (event: KeyboardEvent) => {
      const menu = joinMenu.current;
      if (event.key !== "Escape" || !menu?.open) return;
      menu.open = false;
      menu.querySelector("summary")?.focus();
    };
    document.addEventListener("pointerdown", dismissOutside);
    document.addEventListener("keydown", dismissOnEscape);
    return () => {
      document.removeEventListener("pointerdown", dismissOutside);
      document.removeEventListener("keydown", dismissOnEscape);
    };
  }, []);

  const openJoin = (screen: "enterCode" | "scanQr") => {
    if (joinMenu.current) joinMenu.current.open = false;
    setJoinScreen(screen);
  };

  useEffect(() => {
    const dialog = joinDialog.current;
    if (!dialog) return;
    if (joinScreen !== "none") openDialog(dialog);
    if (joinScreen === "none") closeDialog(dialog);
  }, [joinScreen]);

  return (
    <StudentDashboard
      key={user?.email ?? studentName}
      account={user?.email ?? studentName}
      showMyClasses={showMyClasses}
      showSchedulePage={showSchedulePage}
      showKeywords={showKeywords}
      showResponses={showResponses}
      materialFilter={materialFilter}
      onLogout={handleLogout}
      joinNotice={classesNotice}
      membershipVersion={membershipVersion}
      joinActions={(language) => (
        <>
          <details ref={joinMenu}>
            <summary><QrCode size={15} aria-hidden="true" />{language === "vi" ? "Nhập mã / Quét QR" : "Enter code / Scan QR"}</summary>
            <div>
              <button type="button" onClick={() => openJoin("enterCode")}>
                <Hash size={16} />{language === "vi" ? "Nhập mã lớp" : "Enter class code"}
              </button>
              <button type="button" onClick={() => openJoin("scanQr")}>
                <CameraIcon size={16} />{language === "vi" ? "Quét mã QR" : "Scan QR code"}
              </button>
            </div>
          </details>
          <dialog ref={joinDialog} className={dashboardStyles.joinDialog} onClose={closeJoin} aria-labelledby="join-dialog-title">
            <button type="button" className={dashboardStyles.joinDialogClose} onClick={closeJoin}
              aria-label={language === "vi" ? "Đóng" : "Close"}><X size={20} /></button>
            {joinScreen === "scanQr" ? (
              <>
                <h2 id="join-dialog-title">{language === "vi" ? "Quét mã QR" : "Scan QR code"}</h2>
                <ClassQrScanner language={language} onCode={fillScannedCode} />
                <div className={dashboardStyles.qrFooter}>
                  <button type="button" onClick={() => setJoinScreen("enterCode")}>
                    <Hash size={16} aria-hidden="true" />{language === "vi" ? "Nhập mã lớp" : "Enter class code"}
                  </button>
                </div>
              </>
            ) : (
              <form onSubmit={(event) => { event.preventDefault(); void handleJoinByCode(); }}>
                <h2 id="join-dialog-title">{language === "vi" ? "Nhập mã lớp" : "Enter class code"}</h2>
                <p>{language === "vi" ? "Dùng mã tham gia do giảng viên cung cấp." : "Use the join code provided by your lecturer."}</p>
                <label className={styles.selectField}>
                  <Hash size={16} aria-hidden="true" />
                  <input className={styles.selectFieldInput} maxLength={30} value={classCodeInput}
                    aria-label={language === "vi" ? "Mã lớp" : "Class code"}
                    onChange={(event) => { setClassCodeInput(event.target.value.toUpperCase()); setJoinError(null); }} />
                </label>
                {joinError && <p className={styles.errorText} role="alert">{localizeMessage(joinError, language)}</p>}
                <div className={styles.modalActions}>
                  <button type="button" className={styles.cancelBtn} onClick={closeJoin}>{language === "vi" ? "Hủy" : "Cancel"}</button>
                  <button type="submit" className={styles.joinBtn} disabled={!classCodeInput.trim() || joining}>
                    {joining ? (language === "vi" ? "Đang tham gia…" : "Joining…") : (language === "vi" ? "Tham gia" : "Join")}
                  </button>
                </div>
              </form>
            )}
          </dialog>
        </>
      )}
    >
      {(query, language, openDetails) => <StudentClasses key={initialClassId} initialClassId={initialClassId} classes={classes} loading={classesLoading}
        error={Boolean(classesError)} query={query} language={language} onDetails={openDetails}
        membershipVersion={membershipVersion} onRetry={() => setMembershipVersion(version => version + 1)} />}
    </StudentDashboard>
  );
}
