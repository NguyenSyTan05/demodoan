import LegalPage from "@/components/legal/LegalPage";

export const metadata = { title: "Điều khoản sử dụng · ClassBridge" };

export default function TermsPage() {
  return (
    <LegalPage title="Điều khoản sử dụng / Terms of Service" updated="2026-11-30">
      <h2>1. Chấp nhận điều khoản</h2>
      <p>Khi tạo tài khoản hoặc dùng ClassBridge, bạn đồng ý với các điều khoản này và <a href="/privacy" style={{ color: "#4f46e5" }}>Chính sách bảo mật</a>.</p>
      <h2>2. Tài khoản</h2>
      <p>Bạn chịu trách nhiệm về thông tin đăng ký và mật khẩu của mình. Vai trò (sinh viên, giảng viên) do quản trị viên gán; không dùng tài khoản của người khác.</p>
      <h2>3. Hành vi sử dụng</h2>
      <ul>
        <li>Không đăng nội dung vi phạm pháp luật, xúc phạm hoặc quấy rối người khác, kể cả khi đặt câu hỏi ẩn danh.</li>
        <li>Không cố truy cập dữ liệu của lớp mình không tham gia, không làm quá tải hay phá hoại hệ thống.</li>
        <li>Không ghi âm, chụp lại hoặc phát tán nội dung buổi học khi chưa được giảng viên đồng ý.</li>
      </ul>
      <h2>4. Nội dung và bản quyền</h2>
      <p>Tài liệu giảng viên chia sẻ thuộc về giảng viên hoặc nhà trường. Phụ đề và bản dịch tự động có thể chưa chính xác, chỉ mang tính hỗ trợ.</p>
      <h2>5. Quản trị</h2>
      <p>Quản trị viên có thể khóa tài khoản hoặc xóa nội dung vi phạm. Dịch vụ có thể gián đoạn để bảo trì.</p>
      <h2>6. Miễn trừ</h2>
      <p>Dịch vụ được cung cấp &quot;nguyên trạng&quot; trong phạm vi dự án học tập; nhóm phát triển không bảo đảm hoạt động liên tục hay không có lỗi.</p>
      <hr />
      <h2>English summary</h2>
      <p>Use your own account, respect other users, do not record or redistribute class content without the lecturer&apos;s consent, and do not abuse the system. Automatic captions and translations may be inaccurate. The service is provided as-is for an academic project.</p>
    </LegalPage>
  );
}
