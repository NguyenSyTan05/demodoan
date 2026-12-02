import api from "./api";

/** File của một buổi học (dành cho giảng viên phụ trách). Chỉ PDF trình chiếu được; Word/PPT chỉ làm học liệu. */
export type SessionFile = {
  id: string;
  fileName: string;
  extension: string;
  fileSize: number;
  uploadedAt: string | null;
  presentable: boolean;
  presenting: boolean;
  previewUrl: string | null;
};

export type UploadedFile = { fileId: string; fileName: string; extension: string; presentable: boolean; presenting: boolean };

const base = (sessionId: string) => "/auth/lecturer/sessions/" + encodeURIComponent(sessionId);

export async function listSessionFiles(sessionId: string, signal?: AbortSignal) {
  const { data } = await api.get<{ files: SessionFile[]; presentingFileId: string | null; presentSupported: boolean }>(
    base(sessionId) + "/materials/files", { signal });
  return data;
}

/** fileId = null để bỏ chọn. Máy chủ chưa áp migration 011 thì trả 503 (`presenting_unavailable`). */
export async function setPresentingFile(sessionId: string, fileId: string | null) {
  const { data } = await api.put<{ presentingFileId: string | null }>(base(sessionId) + "/presenting", { fileId });
  return data;
}

/** Tải file lên làm học liệu của buổi; `present` = true thì PDF vừa tải trở thành file đang trình chiếu. */
export async function uploadSessionFile(sessionId: string, file: File, present: boolean) {
  const form = new FormData();
  form.append("file", file);
  if (present) form.append("present", "1");
  // `api` mặc định gửi JSON; phải đặt multipart rõ ràng để Axios giữ nguyên FormData.
  const { data } = await api.post<{ uploaded: UploadedFile }>(base(sessionId) + "/materials", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data.uploaded;
}

export const previewPath = (fileId: string) => "/auth/lecturer/sessions/" + encodeURIComponent(fileId) + "/materials/preview";
