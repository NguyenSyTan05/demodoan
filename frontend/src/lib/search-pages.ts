import type { AppLanguage } from "@/lib/language";

export type SearchPage = {
  href: string;
  label: Record<AppLanguage, string>;
  keywords: string;
};

const LECTURER_PAGES: SearchPage[] = [
  { href: "/giangvien/dashboard", label: { vi: "Tổng quan", en: "Dashboard" }, keywords: "dashboard tong quan thong ke" },
  { href: "/giangvien/classes", label: { vi: "Lớp của tôi", en: "My Classes" }, keywords: "lop hoc class sinh vien student" },
  { href: "/giangvien/lichhoc", label: { vi: "Lịch dạy của tôi", en: "My teaching schedule" }, keywords: "lich hoc thoi khoa bieu schedule timetable calendar" },
  { href: "/giangvien/classroom", label: { vi: "Phòng học", en: "Classroom" }, keywords: "phong hoc buoi hoc session live" },
  { href: "/giangvien/qna", label: { vi: "Hỏi đáp ẩn danh", en: "Anonymous Q&A" }, keywords: "hoi dap an danh cau hoi cau tra loi qna question answers" },
  { href: "/giangvien/lesson-summaries", label: { vi: "Trọng tâm bài giảng", en: "Lesson highlights" }, keywords: "tom tat bai giang lesson summary" },
  { href: "/giangvien/summary", label: { vi: "Tổng kết & Bản đồ nhiệt", en: "Session Summary & Heatmap" }, keywords: "tong ket ban do nhiet heatmap summary" },
  { href: "/giangvien/profile", label: { vi: "Hồ sơ cá nhân", en: "Personal profile" }, keywords: "ho so ca nhan profile tai khoan account" },
  { href: "/giangvien/settings", label: { vi: "Cài đặt", en: "Settings" }, keywords: "cai dat settings" },
  { href: "/chatbot", label: { vi: "Trợ lý ClassBridge", en: "ClassBridge assistant" }, keywords: "chatbot tro ly tro giup help assistant" },
];

const STUDENT_PAGES: SearchPage[] = [
  { href: "/sinhvien/schedule", label: { vi: "Lịch học của tôi", en: "My class schedule" }, keywords: "lich hoc thoi khoa bieu schedule timetable calendar" },
  { href: "/sinhvien/materials", label: { vi: "Tài liệu & Tóm tắt AI", en: "Materials & AI summaries" }, keywords: "tom tat slide trong tam ai scription summary" },
  { href: "/sinhvien/keywords", label: { vi: "Từ khóa chuyên ngành", en: "Specialized keywords" }, keywords: "keyword tu vung" },
  { href: "/sinhvien", label: { vi: "Trang chủ sinh viên", en: "Student home" }, keywords: "trang chu home lop hoc class tham gia join ma lop" },
  { href: "/chatbot", label: { vi: "Trợ lý ClassBridge", en: "ClassBridge assistant" }, keywords: "chatbot tro ly tro giup help assistant" },
];

const ADMIN_PAGES: SearchPage[] = [
  { href: "/admin", label: { vi: "Dashboard", en: "Dashboard" }, keywords: "dashboard tong quan" },
  { href: "/admin/users", label: { vi: "Quản lý người dùng", en: "User management" }, keywords: "nguoi dung tai khoan user account" },
  { href: "/admin/logs", label: { vi: "Ghi log", en: "Audit logs" }, keywords: "log nhat ky ghi log audit" },
  { href: "/admin/engagement", label: { vi: "Mức độ tương tác", en: "Engagement" }, keywords: "tuong tac engagement" },
  { href: "/admin/classes", label: { vi: "Quản lý danh sách lớp", en: "Class management" }, keywords: "lop hoc class danh sach" },
];

export function pagesForRole(role: string | undefined): SearchPage[] {
  if (role === "giang_vien") return LECTURER_PAGES;
  if (role === "admin") return ADMIN_PAGES;
  if (role === "sinh_vien" || role === "student") return STUDENT_PAGES;
  return [];
}

/** Bỏ dấu tiếng Việt và hạ chữ thường để so khớp không phân biệt dấu. */
export function normalizeText(value: string): string {
  return value
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/gi, "d")
    .toLowerCase()
    .trim();
}
