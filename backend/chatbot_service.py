"""Trợ lý ClassBridge: trả lời câu hỏi hướng dẫn sử dụng theo vai trò (giảng viên / sinh viên).

Dựa trên kho câu trả lời có sẵn (khớp từ khóa, bỏ dấu tiếng Việt), không gọi mô hình bên ngoài và
không đọc dữ liệu cá nhân, nên an toàn khi dùng chung cho mọi tài khoản.
"""

import re
import unicodedata


LECTURER = "lecturer"
STUDENT = "student"
MAX_MESSAGE_LENGTH = 500


def _entry(keywords, vi, en, actions=()):
    return {
        "keywords": tuple(keywords),
        "answer": {"vi": vi, "en": en},
        "actions": tuple(actions),
    }


def _action(vi, en, href):
    return {"label": {"vi": vi, "en": en}, "href": href}


COMMON_ENTRIES = (
    _entry(
        ("xin chao", "chao", "hello", "hi", "hey"),
        "Xin chào! Mình là trợ lý ClassBridge. Bạn cần hỗ trợ gì về lớp học, phụ đề, câu hỏi hay thông báo?",
        "Hello! I'm the ClassBridge assistant. How can I help with classes, captions, questions or notifications?",
    ),
    _entry(
        ("classbridge la gi", "gioi thieu", "what is classbridge", "about"),
        "ClassBridge là hệ thống lớp học song ngữ Anh–Việt: lời giảng được chuyển thành phụ đề và bản dịch trực tiếp, "
        "kèm chia sẻ slide và hỏi đáp ẩn danh.",
        "ClassBridge is a bilingual English–Vietnamese classroom: lectures become live captions and translations, "
        "with slide sharing and anonymous Q&A.",
    ),
    _entry(
        ("doi ngon ngu", "ngon ngu", "tieng anh", "tieng viet", "language", "english", "vietnamese"),
        "Dùng nút VI / EN ở góc phải header để đổi ngôn ngữ giao diện.",
        "Use the VI / EN switch at the right of the header to change the interface language.",
    ),
    _entry(
        ("thong bao", "notification", "chuong"),
        "Biểu tượng chuông trên header hiển thị số thông báo bạn chưa xem (lớp sắp diễn ra, tin nhắn, "
        "cập nhật mới). Bấm vào một thông báo để mở đúng trang liên quan. Danh sách tự cập nhật mỗi phút.",
        "The bell on the header shows how many notifications you haven't seen (upcoming classes, messages, "
        "updates). Click one to open the related page. The list refreshes every minute.",
    ),
    _entry(
        ("tim kiem", "search", "tim"),
        "Gõ từ khóa vào thanh tìm kiếm trên header: hệ thống gợi ý lớp học, buổi học, câu hỏi, tài liệu... "
        "Chọn một gợi ý để chuyển thẳng tới trang đó.",
        "Type a keyword in the header search box: it suggests classes, sessions, questions, materials... "
        "Pick a suggestion to jump straight to that page.",
    ),
    _entry(
        ("quen mat khau", "doi mat khau", "dat lai mat khau", "forgot password", "reset password"),
        "Ở trang đăng nhập, chọn “Quên mật khẩu” và làm theo hướng dẫn qua email để đặt lại mật khẩu.",
        "On the login page choose “Forgot password” and follow the email instructions to reset it.",
        (_action("Quên mật khẩu", "Forgot password", "/forgot-password"),),
    ),
    _entry(
        ("dang xuat", "logout", "log out", "sign out"),
        "Bấm vào ảnh đại diện ở góc phải header rồi chọn “Đăng xuất”.",
        "Click your avatar at the right of the header and choose “Log out”.",
    ),
    _entry(
        ("cam on", "thanks", "thank you"),
        "Rất vui được hỗ trợ bạn!",
        "Happy to help!",
    ),
)

LECTURER_ENTRIES = (
    _entry(
        ("lich hoc", "thoi khoa bieu", "schedule", "timetable", "calendar"),
        "Mở “Lịch học” để xem buổi học theo ngày, tuần hoặc tháng, lọc Online/Offline và bấm “Vào lớp” khi buổi học đang LIVE.",
        "Open “Schedule” to see sessions by day, week or month, filter Online/Offline and click “Enter class” when a session is LIVE.",
        (_action("Lịch học", "Schedule", "/giangvien/lichhoc"),),
    ),
    _entry(
        ("tao lop", "them lop", "lop moi", "create class", "new class", "add class", "create a class"),
        "Vào “Lớp của tôi”, bấm nút thêm lớp, nhập tên lớp, mã môn và lịch học. Sau đó chia sẻ mã lớp cho sinh viên.",
        "Go to “My Classes”, click add class, enter the class name, course code and schedule, then share the class code with students.",
        (_action("Lớp của tôi", "My Classes", "/giangvien/classes"),),
    ),
    _entry(
        ("bat dau buoi hoc", "vao phong hoc", "phong hoc", "start session", "start a session", "start class", "classroom", "live"),
        "Mở “Phòng học”, chọn buổi học trong tuần rồi bấm bắt đầu. Khi phiên LIVE, hệ thống nhận giọng nói, "
        "tạo phụ đề và bản dịch cho sinh viên.",
        "Open “Classroom”, pick a session this week and start it. While LIVE the system transcribes your speech and "
        "translates it for students.",
        (_action("Phòng học", "Classroom", "/giangvien/classroom"),),
    ),
    _entry(
        ("hoi dap an danh", "cau hoi cua sinh vien", "anonymous", "q&a", "qna"),
        "Sinh viên gửi câu hỏi ẩn danh trong phòng học. Bạn xem ở “Hỏi đáp ẩn danh” hoặc ngay trong phòng học đang LIVE.",
        "Students send anonymous questions in the room. See them under “Anonymous Q&A” or inside the live classroom.",
        (_action("Hỏi đáp ẩn danh", "Anonymous Q&A", "/giangvien/qna"),),
    ),
    _entry(
        ("gom nhom", "nhom cau hoi", "cluster", "grouping"),
        "AI gom các câu hỏi giống nhau thành một nhóm để bạn trả lời một lần cho nhiều sinh viên. "
        "Số liệu trước/sau khi gom nhóm có trên Tổng quan.",
        "AI groups similar questions so you can answer once for many students. Before/after grouping numbers are on the Dashboard.",
        (_action("Tổng quan", "Dashboard", "/giangvien/dashboard"),),
    ),
    _entry(
        ("tra loi", "cau tra loi", "answer", "reply"),
        "Chọn một nhóm câu hỏi và nhập câu trả lời (Việt/Anh); sinh viên liên quan sẽ nhận được câu trả lời. "
        "Xem lại tại “Hỏi đáp ẩn danh”.",
        "Pick a question group and write your answer (VI/EN); the related students receive it. Review it under “Anonymous Q&A”.",
        (_action("Hỏi đáp ẩn danh", "Anonymous Q&A", "/giangvien/qna"),),
    ),
    _entry(
        ("tong ket", "ban do nhiet", "heatmap", "summary"),
        "“Tổng kết & Bản đồ nhiệt” cho biết phần bài giảng sinh viên thắc mắc nhiều và tóm tắt từng buổi học.",
        "“Session Summary & Heatmap” shows which parts of the lecture confused students and summarises each session.",
        (_action("Tổng kết", "Summary", "/giangvien/summary"),),
    ),
    _entry(
        ("ho so", "cai dat", "tai khoan", "profile", "settings", "account"),
        "Mở menu ảnh đại diện trên header để vào “Hồ sơ cá nhân” hoặc “Cài đặt”.",
        "Open the avatar menu on the header to reach “Personal profile” or “Settings”.",
        (
            _action("Hồ sơ cá nhân", "Profile", "/giangvien/profile"),
            _action("Cài đặt", "Settings", "/giangvien/settings"),
        ),
    ),
    _entry(
        ("ma lop", "moi sinh vien", "class code", "invite"),
        "Mỗi lớp có một mã lớp. Mở chi tiết lớp để xem mã rồi gửi cho sinh viên; sinh viên nhập mã ở trang chủ của họ.",
        "Each class has a class code. Open the class details to see it and send it to students, who enter it on their home page.",
        (_action("Lớp của tôi", "My Classes", "/giangvien/classes"),),
    ),
)

STUDENT_ENTRIES = (
    _entry(
        ("tham gia lop", "vao lop", "ma lop", "nhap ma", "join a class", "join class", "class code"),
        "Ở trang chủ, chọn “Nhập mã lớp” và nhập mã do giảng viên cung cấp. Khi có buổi học đang diễn ra bạn sẽ vào phòng học ngay.",
        "On the home page choose “Enter class code” and type the code from your lecturer. If a session is live you'll enter the room right away.",
        (_action("Trang chủ sinh viên", "Student home", "/sinhvien"),),
    ),
    _entry(
        ("phu de", "dich", "subtitle", "caption", "translate", "translation"),
        "Trong phòng học, lời giảng hiện thành phụ đề và được dịch sang ngôn ngữ bạn chọn gần như theo thời gian thực.",
        "In the classroom, the lecture appears as captions and is translated into your chosen language almost in real time.",
    ),
    _entry(
        ("dat cau hoi", "hoi giang vien", "an danh", "ask question", "ask a question", "anonymous"),
        "Trong phòng học, dùng khung hỏi đáp để gửi câu hỏi. Câu hỏi ẩn danh: giảng viên không thấy tên bạn.",
        "In the classroom, use the Q&A box to send a question. It is anonymous: the lecturer can't see your name.",
    ),
    _entry(
        ("xem cau tra loi", "cau tra loi", "answer", "reply"),
        "Khi giảng viên trả lời, bạn nhận thông báo trên chuông và câu trả lời hiện trong phòng học của buổi đó.",
        "When the lecturer answers you get a bell notification and the answer appears in that session's room.",
    ),
    _entry(
        ("lich hoc", "schedule"),
        "Lớp sắp diễn ra được báo ở biểu tượng chuông. Danh sách lớp của bạn nằm ở trang chủ.",
        "Upcoming classes are announced on the bell; your classes are listed on the home page.",
        (_action("Trang chủ sinh viên", "Student home", "/sinhvien"),),
    ),
)

SUGGESTIONS = {
    LECTURER: {
        "vi": ["Cách tạo lớp học?", "Bắt đầu buổi học như thế nào?", "Gom nhóm câu hỏi là gì?"],
        "en": ["How do I create a class?", "How do I start a session?", "What is question grouping?"],
    },
    STUDENT: {
        "vi": ["Cách tham gia lớp?", "Xem phụ đề và bản dịch ở đâu?", "Cách đặt câu hỏi ẩn danh?"],
        "en": ["How do I join a class?", "Where are captions and translations?", "How do I ask anonymously?"],
    },
}

FALLBACK = {
    "vi": "Mình chưa hiểu rõ câu hỏi này. Bạn thử hỏi về lớp học, phòng học, câu hỏi, thông báo hoặc tìm kiếm nhé.",
    "en": "I'm not sure I understood. Try asking about classes, the classroom, questions, notifications or search.",
}


def normalize(value):
    """Bỏ dấu, hạ chữ thường, gộp khoảng trắng để so khớp từ khóa."""
    value = unicodedata.normalize("NFD", value or "")
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    value = value.replace("đ", "d").replace("Đ", "D").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w&\s]", " ", value)).strip()


def _contains_keyword(text, keyword):
    # Từ khóa từ 4 ký tự trở lên cho phép biến thể đuôi (số nhiều, -ly...); từ ngắn phải khớp nguyên từ.
    tail = r"\w*" if len(keyword) >= 4 else r"(?!\w)"
    return re.search(rf"(?<!\w){re.escape(keyword)}{tail}", text) is not None


def reply(message, role, language="vi"):
    """Trả về {"reply", "actions", "suggestions"} cho `message`; `role` là LECTURER hoặc STUDENT."""
    language = "en" if language == "en" else "vi"
    text = normalize(message[:MAX_MESSAGE_LENGTH])
    entries = (LECTURER_ENTRIES if role == LECTURER else STUDENT_ENTRIES) + COMMON_ENTRIES

    best, best_score = None, 0
    for entry in entries:
        # Từ khóa dài (cụm từ) có trọng số cao hơn từ đơn.
        score = sum(len(k) for k in entry["keywords"] if _contains_keyword(text, k))
        if score > best_score:
            best, best_score = entry, score

    suggestions = SUGGESTIONS[role][language]
    if not best:
        return {"reply": FALLBACK[language], "actions": [], "suggestions": suggestions}

    return {
        "reply": best["answer"][language],
        "actions": [
            {"label": action["label"][language], "href": action["href"]}
            for action in best["actions"]
        ],
        "suggestions": suggestions,
    }
