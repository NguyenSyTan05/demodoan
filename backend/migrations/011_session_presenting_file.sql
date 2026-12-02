-- 011: ghi nhớ file đang trình chiếu của một buổi học (mục 4 kế hoạch Duyên).
-- Giảng viên chọn một PDF đã tải lên để chiếu cho cả phòng; sau khi tải lại trang hoặc khởi động lại ai-service,
-- phòng phát lại đúng file này thay vì file tải lên mới nhất.
-- Mã backend dùng schema_features.has_column() nên vẫn chạy khi chưa áp dụng migration này
-- (khi đó quay về cách cũ: phát lại file tải lên mới nhất).
ALTER TABLE sessions
    ADD COLUMN IF NOT EXISTS presenting_file_id UUID REFERENCES lecture_files(file_id) ON DELETE SET NULL;
