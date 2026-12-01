-- 010: giảng viên mời sinh viên ra khỏi một buổi học (kick).
-- Dòng student_sessions của sinh viên bị mời ra được đánh dấu; sinh viên vẫn là thành viên lớp và vào được các buổi khác.
-- Không vào lại buổi đó cho đến khi giảng viên "Cho vào lại" (đặt các cột này về NULL).
-- Mã backend dùng schema_features.has_column() nên vẫn chạy khi chưa áp dụng migration này (tính năng tự ẩn).
ALTER TABLE student_sessions
    ADD COLUMN IF NOT EXISTS kicked_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS kicked_by_lecturer_id UUID REFERENCES lecturers(lecturer_id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS kick_reason VARCHAR(200);
