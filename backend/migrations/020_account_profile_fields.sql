-- 020: hồ sơ tài khoản lưu trên máy chủ (mục F3 gộp code Duyên): email liên hệ, ngày sinh, giới tính.
-- Trước đây giao diện chỉ lưu các thông tin này trong localStorage của trình duyệt.
-- Mã backend dùng schema_features.has_column() nên vẫn chạy khi chưa áp dụng migration này
-- (khi đó PATCH /auth/{lecturer,student}/profile chỉ cho sửa họ tên và ảnh, trả 409 nếu gửi các trường mới).
ALTER TABLE lecturers
    ADD COLUMN IF NOT EXISTS contact_email VARCHAR(255),
    ADD COLUMN IF NOT EXISTS birth_date DATE,
    ADD COLUMN IF NOT EXISTS gender VARCHAR(20)
        CHECK (gender IN ('female', 'male', 'other', 'undisclosed'));

ALTER TABLE students
    ADD COLUMN IF NOT EXISTS contact_email VARCHAR(255),
    ADD COLUMN IF NOT EXISTS birth_date DATE,
    ADD COLUMN IF NOT EXISTS gender VARCHAR(20)
        CHECK (gender IN ('female', 'male', 'other', 'undisclosed'));
