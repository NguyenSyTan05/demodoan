export interface ChatMessage {
    id: string;
    sender: string;
    content: string;
    avatar: string;
    timestamp: string;
}
export interface User {
    id: string;
    name: string;
    avatar: string;
    isMicOn: boolean;
    isMicOff: boolean;
    isCameraOn: boolean;
    isCameraOff: boolean;
}
export interface TranScript {
    id: string;
    text: string;
    speaker: string;
    timestamp: string;
    /** Lời gốc giảng viên nói (không phải bản dịch). */
    original?: boolean;
    /** Không dịch được câu này (lỗi máy dịch): hiện thông báo thay vì "…" treo mãi. */
    failed?: boolean;
}
/** Thông báo phụ đề cho giảng viên: máy chủ bỏ câu vì quá tải, hoặc đang nói khác ngôn ngữ đã chọn. */
export type CaptionNotice = { kind: "overload"; dropped: number } | { kind: "mismatch"; spoken: "en" | "vi" };