-- 006: thêm trường cho thời khóa biểu theo tuần học (Loại hình, Địa điểm).
-- classes.course_type        : LEC / PRJ / LAB / SEM / TUT / OTHER (cột "Loại hình").
-- class_schedules.location   : địa điểm/cơ sở của buổi học (cột "Địa điểm"); phòng vẫn ở room_name.
-- Mã backend vẫn chạy khi chưa áp dụng migration này (địa điểm được ghép vào room_name, bỏ qua loại hình).
ALTER TABLE classes
    ADD COLUMN IF NOT EXISTS course_type VARCHAR(10);

ALTER TABLE class_schedules
    ADD COLUMN IF NOT EXISTS location VARCHAR(200);
