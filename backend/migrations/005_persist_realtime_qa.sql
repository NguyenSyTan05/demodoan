-- 005: lưu bền câu hỏi / trả lời của phòng học do ai-service đẩy sang (/internal/...).
-- questions.client_ref : id do client tạo (ai-service dùng nó làm id câu hỏi); cùng (session, client_ref)
--                        gửi lại = cùng một câu hỏi (idempotent), và dùng để nạp lại RAM khi ai-service khởi động lại.
-- answers.total_count  : số câu hỏi của cụm tại lúc giảng viên trả lời (để nạp lại danh sách trả lời).
ALTER TABLE questions
    ADD COLUMN IF NOT EXISTS client_ref VARCHAR(100);

CREATE UNIQUE INDEX IF NOT EXISTS uq_questions_session_client_ref
    ON questions(session_id, client_ref)
    WHERE client_ref IS NOT NULL;

ALTER TABLE answers
    ADD COLUMN IF NOT EXISTS total_count INTEGER NOT NULL DEFAULT 1;
