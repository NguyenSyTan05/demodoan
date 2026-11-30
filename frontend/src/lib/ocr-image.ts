/** Đọc chữ từ ảnh bảng thời khóa biểu bằng Tesseract (chạy trong trình duyệt, tải dữ liệu ngôn ngữ lần đầu). */

const TARGET_WIDTH = 2800;
const MAX_SCALE = 5;

async function loadImage(file: File): Promise<HTMLImageElement> {
  const url = URL.createObjectURL(file);
  try {
    return await new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error("Không đọc được ảnh."));
      image.src = url;
    });
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Phóng to ảnh nhỏ (ảnh chụp bảng thường < 800px) để chữ đủ lớn cho OCR. */
async function prepareCanvas(file: File): Promise<HTMLCanvasElement> {
  const image = await loadImage(file);
  const scale = Math.min(MAX_SCALE, Math.max(1, TARGET_WIDTH / image.naturalWidth));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.naturalWidth * scale);
  canvas.height = Math.round(image.naturalHeight * scale);
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Trình duyệt không hỗ trợ xử lý ảnh.");
  context.imageSmoothingQuality = "high";
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  return canvas;
}

export async function recognizeImageText(
  file: File,
  onProgress: (fraction: number) => void,
): Promise<string> {
  const canvas = await prepareCanvas(file);
  const { createWorker } = await import("tesseract.js");
  const worker = await createWorker(["vie", "eng"], 1, {
    logger: (message: { status: string; progress: number }) => {
      if (message.status === "recognizing text") onProgress(message.progress);
    },
  });
  try {
    await worker.setParameters({ tessedit_pageseg_mode: "6" as never });
    const { data } = await worker.recognize(canvas);
    return data.text;
  } finally {
    await worker.terminate();
  }
}
