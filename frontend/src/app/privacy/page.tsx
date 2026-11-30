import LegalPage from "@/components/legal/LegalPage";

export const metadata = { title: "Chính sách bảo mật · ClassBridge" };

export default function PrivacyPage() {
  return (
    <LegalPage title="Chính sách bảo mật / Privacy Policy" updated="2026-11-30">
      <h2>1. Dữ liệu chúng tôi thu thập</h2>
      <ul>
        <li><b>Tài khoản:</b> họ tên, email, số điện thoại (nếu có), mã sinh viên/giảng viên, mật khẩu (chỉ lưu dạng băm), ngôn ngữ ưa dùng.</li>
        <li><b>Hoạt động học tập:</b> lớp đã tham gia, thời điểm vào/ra buổi học, câu trả lời câu hỏi nhanh, ghi chú cá nhân, tài liệu bạn tải lên.</li>
        <li><b>Nội dung buổi học:</b> lời giảng viên được nhận dạng thành văn bản và bản dịch (phụ đề), câu hỏi và câu trả lời trong lớp.</li>
        <li><b>Nhật ký hệ thống:</b> thời điểm và loại thao tác để bảo mật và gỡ lỗi.</li>
      </ul>
      <h2>2. Hỏi đáp ẩn danh</h2>
      <p>Sinh viên không nhìn thấy danh tính của nhau. Câu hỏi được hiển thị cho cả lớp dưới dạng &quot;ID: ẩn danh&quot;. Giảng viên của lớp có thể xem tên người hỏi để hỗ trợ trả lời. Quản trị viên hệ thống có thể truy cập dữ liệu để vận hành.</p>
      <h2>3. Âm thanh</h2>
      <p>Âm thanh giảng viên được xử lý theo thời gian thực để tạo phụ đề và <b>mặc định không được lưu</b>. Chỉ khi quản trị bật tùy chọn ghi âm và có sự đồng ý của người nói thì âm thanh mới được lưu.</p>
      <h2>4. Mục đích và chia sẻ</h2>
      <p>Dữ liệu chỉ dùng để vận hành lớp học, tạo phụ đề, tóm tắt bài học và hỗ trợ học tập. Nếu bật tính năng tóm tắt hoặc chatbot bằng mô hình ngôn ngữ ngoài, nội dung buổi học có thể được gửi tới dịch vụ đó theo cấu hình của nhà trường. Chúng tôi không bán dữ liệu cho bên thứ ba.</p>
      <h2>5. Lưu trữ và bảo mật</h2>
      <p>Dữ liệu được lưu trong cơ sở dữ liệu của dự án; truy cập yêu cầu đăng nhập và phân quyền theo vai trò (sinh viên, giảng viên, quản trị). Bạn nên dùng mật khẩu mạnh và không chia sẻ mã xác minh.</p>
      <h2>6. Quyền của bạn</h2>
      <p>Bạn có thể yêu cầu xem, chỉnh sửa hoặc xóa dữ liệu tài khoản bằng cách liên hệ quản trị viên hoặc giảng viên phụ trách lớp.</p>
      <h2>7. Liên hệ</h2>
      <p>Mọi thắc mắc xin gửi tới nhóm phát triển ClassBridge hoặc quản trị viên của nhà trường.</p>
      <hr />
      <h2>English summary</h2>
      <p>ClassBridge stores your account details, class activity, live captions and class Q&amp;A. Questions are shown to students as &quot;ID: anonymous&quot;; the class lecturer can see who asked. Lecturer audio is processed live and not stored by default. Data is used only to run classes and is not sold. Contact an administrator to access, correct or delete your data.</p>
    </LegalPage>
  );
}
