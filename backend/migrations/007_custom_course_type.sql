-- Giữ course_type = OTHER; lưu mã tùy chỉnh riêng để tương thích dữ liệu cũ.
ALTER TABLE classes
    ADD COLUMN IF NOT EXISTS custom_course_type VARCHAR(30);
