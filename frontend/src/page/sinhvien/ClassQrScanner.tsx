"use client";

import { useEffect, useRef, useState } from "react";
import jsQR from "jsqr";
import { Camera, ImageUp, SwitchCamera } from "lucide-react";
import styles from "./studentDashboard.module.css";

function readQr(source: HTMLVideoElement | ImageBitmap, width: number, height: number, canvas: HTMLCanvasElement) {
  const scale = Math.min(1, 1000 / Math.max(width, height));
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) return null;
  context.drawImage(source, 0, 0, canvas.width, canvas.height);
  const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
  return jsQR(pixels.data, pixels.width, pixels.height)?.data ?? null;
}

export default function ClassQrScanner({ language, onCode }: {
  language: "vi" | "en";
  onCode: (value: string) => boolean;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const imageInput = useRef<HTMLInputElement>(null);
  const [camera, setCamera] = useState(false);
  const [facing, setFacing] = useState<"user" | "environment" | null>(null);
  const [problem, setProblem] = useState<"camera" | "image" | "code" | null>(null);
  const t = (vi: string, en: string) => language === "vi" ? vi : en;

  useEffect(() => {
    if (!camera) return;
    let cancelled = false;
    let stream: MediaStream | undefined;
    let timer: number | undefined;
    const preview = video.current;
    const canvas = document.createElement("canvas");
    let lastValue: string | null = null;

    const start = async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: false,
          video: { facingMode: facing ? { exact: facing } : { ideal: "environment" } },
        });
        if (cancelled || !preview) {
          stream.getTracks().forEach(track => track.stop());
          return;
        }
        preview.srcObject = stream;
        await preview.play();
        if (cancelled) return;
        timer = window.setInterval(() => {
          if (!preview.videoWidth) return;
          const value = readQr(preview, preview.videoWidth, preview.videoHeight, canvas);
          if (!value || value === lastValue) return;
          lastValue = value;
          if (!onCode(value)) setProblem("code");
        }, 250);
      } catch {
        if (!cancelled) {
          setProblem("camera");
          setCamera(false);
        }
      }
    };
    void start();
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      stream?.getTracks().forEach(track => track.stop());
      if (preview) preview.srcObject = null;
    };
  }, [camera, facing, onCode]);

  const readImage = async (file: File) => {
    setProblem(null);
    let bitmap: ImageBitmap | undefined;
    try {
      bitmap = await createImageBitmap(file);
      const value = readQr(bitmap, bitmap.width, bitmap.height, document.createElement("canvas"));
      if (!value) setProblem("image");
      else if (!onCode(value)) setProblem("code");
    } catch {
      setProblem("image");
    } finally {
      bitmap?.close();
    }
  };

  return (
    <div className={styles.qrScanner}>
      <p>{t("Quét mã QR chứa mã lớp hoặc chọn ảnh mã QR.", "Scan a QR code containing the class code or select a QR image.")}</p>
      {camera && <video ref={video} muted playsInline aria-label={t("Hình ảnh từ camera", "Camera preview")} />}
      {(camera || (problem === "camera" && facing)) && (
        <button type="button" className={styles.qrSwitch} onClick={() => {
          const current = video.current?.srcObject;
          const activeFacing = current instanceof MediaStream ? current.getVideoTracks()[0]?.getSettings().facingMode : undefined;
          setFacing((activeFacing ?? facing) === "user" ? "environment" : "user");
          setProblem(null);
          setCamera(true);
        }}>
          <SwitchCamera size={18} aria-hidden="true" />{t("Đổi camera", "Switch camera")}
        </button>
      )}
      <div className={styles.qrOptions}>
        <button type="button" className={styles.qrOption} onClick={() => {
          setProblem(null);
          if (!camera) setFacing(null);
          setCamera(!camera);
        }}>
          <span className={styles.qrOptionIcon}><Camera size={20} aria-hidden="true" /></span>
          <strong>{camera ? t("Tắt camera", "Stop camera") : t("Mở camera", "Start camera")}</strong>
          <small>{t("Quét trực tiếp", "Scan live")}</small>
        </button>
        <button type="button" className={styles.qrOption} onClick={() => imageInput.current?.click()}>
          <span className={styles.qrOptionIcon}><ImageUp size={20} aria-hidden="true" /></span>
          <strong>{t("Chọn ảnh QR", "Select QR image")}</strong>
          <small>{t("Từ thiết bị của bạn", "From your device")}</small>
        </button>
        <input ref={imageInput} type="file" accept="image/*" hidden onChange={event => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (file) void readImage(file);
        }} />
      </div>
      {problem && <p className={styles.qrError} role="alert">{{
        camera: t("Không mở được camera. Hãy kiểm tra quyền truy cập hoặc chọn ảnh QR.", "Could not open the camera. Check permissions or select a QR image."),
        image: t("Không đọc được mã QR trong ảnh.", "No QR code could be read from the image."),
        code: t("Mã QR này không chứa mã lớp hợp lệ.", "This QR code does not contain a valid class code."),
      }[problem]}</p>}
    </div>
  );
}
