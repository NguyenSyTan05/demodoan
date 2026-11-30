"use client";

import axios from "axios";
import { useEffect, useState, type ChangeEvent } from "react";
import { useAppLanguage } from "@/lib/language";
import {
  downloadSessionSummaryFile,
  fetchSessionSummaryFile,
  uploadSessionSummaryFile,
  type SessionSummaryFile as SummaryFile,
} from "@/services/session-summary-file.service";
import styles from "./chitiet.module.css";

async function errorMessage(error: unknown, language: "vi" | "en"): Promise<string> {
  const copy = (vi: string, en: string) => language === "en" ? en : vi;
  if (axios.isAxiosError(error)) {
    if (error.response?.status === 401) return copy("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.", "Your session has expired. Please sign in again.");
    if (error.response?.status === 403) return copy("Bạn không có quyền sử dụng file tóm tắt này.", "You do not have permission to access this summary file.");
    let data: unknown = error.response?.data;
    if (data instanceof Blob) {
      try {
        data = JSON.parse(await data.text());
      } catch {
        return copy("Không thể xử lý file tóm tắt. Vui lòng thử lại.", "Could not process the summary file. Please try again.");
      }
    }
    if (data && typeof data === "object") {
      const message = (data as { message?: string; msg?: string }).message
        || (data as { msg?: string }).msg;
      if (message) return message;
    }
  }
  return copy("Không thể xử lý file tóm tắt. Vui lòng thử lại.", "Could not process the summary file. Please try again.");
}

export default function SessionSummaryFile({ sessionId, canUpload }: {
  sessionId: string;
  canUpload: boolean;
}) {
  const language = useAppLanguage();
  const copy = (vi: string, en: string) => language === "en" ? en : vi;
  const [file, setFile] = useState<SummaryFile | null>(null);
  const [loading, setLoading] = useState(true);
  const [loaded, setLoaded] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchSessionSummaryFile(sessionId)
      .then((result) => {
        if (active) {
          setFile(result);
          setLoaded(true);
          setError(null);
        }
      })
      .catch(async (err: unknown) => {
        const message = await errorMessage(err, language);
        if (active) setError(message);
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [sessionId, attempt, language]);

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0];
    event.target.value = "";
    if (!selected) return;
    if (!/\.(pdf|doc|docx|txt)$/i.test(selected.name)) {
      setError(copy("Chỉ hỗ trợ file PDF, DOC, DOCX hoặc TXT.", "Only PDF, DOC, DOCX, and TXT files are supported."));
      return;
    }
    if (selected.size === 0 || selected.size > 20 * 1024 * 1024) {
      setError(copy("File không được rỗng và dung lượng tối đa là 20 MB.", "The file must not be empty and must be at most 20 MB."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setFile(await uploadSessionSummaryFile(sessionId, selected));
    } catch (err: unknown) {
      setError(await errorMessage(err, language));
    } finally {
      setBusy(false);
    }
  }

  async function download() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const blob = await downloadSessionSummaryFile(sessionId, file.fileId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = file.fileName;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (err: unknown) {
      setError(await errorMessage(err, language));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={styles.summaryCard}>
      <p className={styles.materialFileName}>{copy("File tóm tắt của buổi học", "Session summary file")}</p>
      {loading ? (
        <p className={styles.materialStatus}>{copy("Đang kiểm tra file tóm tắt...", "Checking for a summary file...")}</p>
      ) : file ? (
        <>
          <p className={styles.materialFileName}>{file.fileName}</p>
          {file.storageType === "BYTEA" ? (
            <button type="button" className={styles.btnSecondary} disabled={busy} onClick={() => void download()}>
              {copy("Tải file xuống", "Download file")}
            </button>
          ) : (
            <p className={styles.materialError}>{copy("File cũ lưu bằng liên kết không hỗ trợ tải xuống tại đây. Vui lòng tải file mới lên.", "This older linked file cannot be downloaded here. Please upload a new file.")}</p>
          )}
        </>
      ) : !error ? (
        <p className={styles.materialStatus}>{copy("Chưa có file tóm tắt cho buổi học này.", "There is no summary file for this session yet.")}</p>
      ) : null}
      {error && <p className={styles.materialError} role="alert">{error}</p>}
      {!loading && !loaded && (
        <button type="button" className={styles.btnSecondary} onClick={() => {
          setLoading(true);
          setAttempt((value) => value + 1);
        }}>{copy("Thử lại", "Try again")}</button>
      )}
      {canUpload && loaded && (
        <>
          <label className={`${styles.uploadMaterialButton} ${busy || loading ? styles.uploadMaterialButtonDisabled : ""}`}>
            {busy ? copy("Đang xử lý...", "Processing...") : file ? copy("Thay file tóm tắt", "Replace summary file") : copy("Tải file tóm tắt lên", "Upload summary file")}
            <input type="file" accept=".pdf,.doc,.docx,.txt" disabled={busy || loading} onChange={(event) => void upload(event)} />
          </label>
          <span className={styles.materialHint}>{copy("PDF, DOC, DOCX hoặc TXT (tối đa 20 MB)", "PDF, DOC, DOCX, or TXT (up to 20 MB)")}</span>
        </>
      )}
    </div>
  );
}
