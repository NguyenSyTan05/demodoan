"""
schema.py (modules/qa)
=======================

Pydantic request/response models cho cụm Q&A: câu hỏi sinh viên gửi lên
(QuestionInput/QuestionListResponse) và câu trả lời của giảng viên
(AnswerRequest/AnswerOutput/AnswerListResponse). [EXISTING LIBRARY: Pydantic]

Chỉ validate hình dạng/kiểu dữ liệu — luật nghiệp vụ (text không rỗng,
timestamp hợp lệ...) nằm ở service, xem
modules/question_clustering/semantic_question_aggregator.py.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

# Đồng bộ với backend/routes/internal_sync.py (MAX_TEXT, MAX_CLIENT_REF): vượt giới hạn thì Flask từ chối
# và dữ liệu không được lưu bền, nên chặn ngay tại đây bằng lỗi 422 rõ ràng.
MAX_TEXT = 5000
MAX_ID = 100


def _check_len(value: str, limit: int, label: str) -> str:
    if len(value.strip()) > limit:
        raise ValueError(f"{label} quá dài (tối đa {limit} ký tự).")
    return value


# ---------------------------------------------------------------------------
# Câu hỏi
# ---------------------------------------------------------------------------

class QuestionInput(BaseModel):
    id: str
    text: str
    timestamp: str

    @field_validator("id")
    @classmethod
    def _id_len(cls, v: str) -> str:
        return _check_len(v, MAX_ID, "Mã câu hỏi")

    @field_validator("text")
    @classmethod
    def _text_len(cls, v: str) -> str:
        return _check_len(v, MAX_TEXT, "Nội dung câu hỏi")


class QuestionListResponse(BaseModel):
    questions: list[QuestionInput]


# ---------------------------------------------------------------------------
# Câu trả lời
# ---------------------------------------------------------------------------

class AnswerRequest(BaseModel):
    representative_id: str
    representative_text: str
    total_count: int
    answer_text: str
    question_ids: list[str] = Field(default_factory=list)

    @field_validator("representative_id")
    @classmethod
    def _rep_id_len(cls, v: str) -> str:
        return _check_len(v, MAX_ID, "Mã câu hỏi đại diện")

    @field_validator("answer_text")
    @classmethod
    def _answer_len(cls, v: str) -> str:
        return _check_len(v, MAX_TEXT, "Nội dung câu trả lời")

    @field_validator("question_ids")
    @classmethod
    def _question_ids_len(cls, values: list[str]) -> list[str]:
        if len(values) > 2000 or any(not value or len(value) > MAX_ID for value in values):
            raise ValueError("Danh sách câu hỏi trong cụm không hợp lệ.")
        return values


class AnswerOutput(BaseModel):
    representative_id: str
    representative_text: str
    total_count: int
    answer_text: str
    answered_at: str


class AnswerListResponse(BaseModel):
    answers: list[AnswerOutput]
