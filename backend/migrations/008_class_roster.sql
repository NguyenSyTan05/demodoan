-- 008: danh sách lớp do giảng viên nhập (roster) và các trường tùy chỉnh.
-- class_roster_fields   : nhãn cột phụ do giảng viên đặt cho từng lớp (không phân biệt hoa/thường trong một lớp).
-- class_roster_students : sinh viên trong danh sách lớp (khác class_members: chưa cần có tài khoản).
-- Mã backend dùng schema_features.has_table() nên vẫn chạy khi chưa áp dụng migration này.
CREATE TABLE IF NOT EXISTS class_roster_fields (
    field_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    field_label VARCHAR(80) NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_class_roster_fields_label_ci
    ON class_roster_fields(class_id, lower(field_label));

CREATE TABLE IF NOT EXISTS class_roster_students (
    roster_student_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    class_id UUID NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    full_name VARCHAR(100) NOT NULL,
    student_code VARCHAR(30) NOT NULL,
    extra_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (class_id, student_code),
    CHECK (length(trim(full_name)) > 0),
    CHECK (length(trim(student_code)) > 0)
);

CREATE INDEX IF NOT EXISTS idx_class_roster_students_class_name
    ON class_roster_students(class_id, full_name, student_code);
