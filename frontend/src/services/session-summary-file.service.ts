import api from "./api";

export type SessionSummaryFile = {
  fileId: string;
  fileName: string;
  extension: string;
  fileSize: number;
  storageType: string;
};

const fileUrl = (sessionId: string) =>
  `/auth/lecturer/sessions/${encodeURIComponent(sessionId)}/summary-file`;

export async function fetchSessionSummaryFile(sessionId: string) {
  const { data } = await api.get<{ file: SessionSummaryFile | null }>(fileUrl(sessionId));
  return data.file;
}

export async function uploadSessionSummaryFile(sessionId: string, file: File) {
  const body = new FormData();
  body.append("file", file);
  const { data } = await api.post<{ file: SessionSummaryFile }>(fileUrl(sessionId), body, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data.file;
}

export async function downloadSessionSummaryFile(sessionId: string, fileId: string) {
  const { data } = await api.get<Blob>(
    `${fileUrl(sessionId)}/${encodeURIComponent(fileId)}/content`,
    { responseType: "blob" },
  );
  return data;
}
