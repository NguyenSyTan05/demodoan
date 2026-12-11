"""
dialect.py (modules/live_translate)
====================================
Chuẩn hoá từ địa phương (miền Trung, miền Nam) sang từ phổ thông, CHỈ cho bản đưa vào máy dịch.
Phụ đề tiếng Việt vẫn giữ nguyên lời giảng viên nói; NLLB thì dịch từ phổ thông đúng hơn nhiều
("răng rứa" -> "sao vậy", "hổng biết" -> "không biết").

An toàn trước hết: nhiều từ địa phương trùng từ phổ thông ("mô" trong "mô hình", "răng" = cái răng,
"hổng" trong "lỗ hổng", "chi" trong "chi phí"), nên các từ đó chỉ được thay khi đi trong CỤM rõ nghĩa.
Chỉ từ gần như không có nghĩa khác mới thay đơn lẻ.

Tắt: STT_DIALECT_NORMALIZE=0.
"""

from __future__ import annotations

import os
from functools import lru_cache

from modules.live_translate.term_fixes import Replacer, apply_replacer, compile_table

# Từ đơn: không có nghĩa phổ thông nào hay gặp trong bài giảng.
_SINGLE_WORDS: dict[str, str] = {
    # miền Trung
    "rứa": "vậy",
    "nớ": "đó",
    "mần": "làm",
    "bây chừ": "bây giờ",
    "bây trừ": "bây giờ",  # Whisper hay nghe "chừ" thành "trừ" (đo trên ghi âm); "bây trừ" không phải từ phổ thông
    "chừ": "giờ",
    "hỉ": "nhỉ",
    "tau": "tao",
    "chộ": "thấy",
    # miền Nam
    "vầy": "vậy",
    "zậy": "vậy",
    "dzậy": "vậy",
    "dzô": "vào",
    "zô": "vào",
    "dìa": "về",
    "zìa": "về",
    "xài": "dùng",
    "nghen": "nhé",
    "nhen": "nhé",
    "ổng": "ông ấy",
    "mầy": "mày",
    "hổm rày": "mấy hôm nay",
    "bữa giờ": "mấy hôm nay",
    "bữa nay": "hôm nay",
    "hồi nãy": "lúc nãy",
    "dễ ẹc": "rất dễ",
    "chút xíu": "một chút",
    "hết trơn": "hết",
    "tụi em": "các em",
    "lẹ": "nhanh",
    # "ni" (= này) đứng sau danh từ: "bên ni", "chương trình ni". Từ ghép phổ thông (ni lông, ni cô, ni sư) bị chặn
    # bởi _COMPOUND_TAILS["ni"]; "ni" đứng riêng gần như không có nghĩa phổ thông khác.
    "ni": "này",
}

# Cụm: từ địa phương có nghĩa khác khi đứng một mình, chỉ thay trong ngữ cảnh rõ ràng.
_PHRASES: dict[str, str] = {
    # "chi" (= gì) — không đụng "chi phí", "chi tiết"
    "làm chi": "làm gì",
    "cái chi": "cái gì",
    "nói chi": "nói gì",
    "là chi": "là gì",
    "có chi": "có gì",
    "chi rứa": "gì vậy",
    "chi rứa hè": "gì vậy nhỉ",
    # "răng" (= sao) — không đụng "cái răng", "răng cưa"
    "răng rứa": "sao vậy",
    "tại răng": "tại sao",
    "vì răng": "vì sao",
    "làm răng": "làm sao",
    "răng mà": "sao mà",
    "như răng": "như thế nào",
    "răng không": "sao không",
    # "mô" (= đâu / nào) — không đụng "mô hình", "mô tả", "mô phỏng", "mô-đun"
    "ở mô": "ở đâu",
    "đi mô": "đi đâu",
    "chỗ mô": "chỗ nào",
    "cái mô": "cái nào",
    "khi mô": "khi nào",
    "bên mô": "bên nào",
    "đâu mô": "đâu",
    # "tê" (= kia) — không đụng "tê liệt"
    "bên tê": "bên kia",
    "chỗ tê": "chỗ kia",
    "cái tê": "cái kia",
    "hôm tê": "hôm kia",
    # "ni" (= này) — không đụng "ni lông"
    "cái ni": "cái này",
    "chỗ ni": "chỗ này",
    "bài ni": "bài này",
    "câu ni": "câu này",
    "hàm ni": "hàm này",
    "như ri": "như thế này",
    "rứa ni": "như thế này",
    # "nỏ" (Nghệ Tĩnh, = không) — không đụng "cái nỏ"
    "nỏ biết": "không biết",
    "nỏ có": "không có",
    "nỏ phải": "không phải",
    "nỏ được": "không được",
    # "hổng" / "hông" (Nam, = không) — không đụng "lỗ hổng", "cái hông"
    "hổng có": "không có",
    "hổng biết": "không biết",
    "hổng phải": "không phải",
    "hổng được": "không được",
    "hổng hiểu": "không hiểu",
    "hông có": "không có",
    "hông biết": "không biết",
    "hông phải": "không phải",
    "hông được": "không được",
    "hông hiểu": "không hiểu",
    "được hông": "được không",
    "phải hông": "phải không",
    "có hông": "có không",
    "hiểu hông": "hiểu không",
    "được hổng": "được không",
    "phải hổng": "phải không",
    "hiểu hổng": "hiểu không",
    # "vô" (= vào): CHỈ khi theo sau là chỗ chốn. KHÔNG dùng cụm "động từ + vô" ("bỏ vô", "thêm vô"...):
    # "vô" ghép với rất nhiều từ Hán Việt (đo trên phụ đề thật: "hủy bỏ vô ước" bị đổi thành "bỏ vào ước";
    # còn "thêm vô số", "đi vô định", "đưa vô hiệu"...).
    "vô đây": "vào đây",
    "vô trong": "vào trong",
    "vô lớp": "vào lớp",
    # "coi" (= xem) — không đụng "coi như", "coi chừng", "coi trọng"
    "coi nè": "xem này",
    "các em coi": "các em xem",
    "các bạn coi": "các bạn xem",
    "mình coi": "mình xem",
    "coi thử": "xem thử",
    "coi cái": "xem cái",
    "coi lại": "xem lại",
}


def _enabled() -> bool:
    return os.getenv("STT_DIALECT_NORMALIZE", "1").strip().lower() not in ("0", "false", "no")


# Từ địa phương cũng là chữ ĐẦU của từ ghép phổ thông: cụm kết thúc bằng từ đó KHÔNG được thay nếu ngay sau là chữ thứ hai
# của từ ghép. Đo trên phụ đề thật: "cái mô hình" từng bị đổi thành "cái nào hình" vì "cái mô" khớp giữa từ ghép.
# Chặn theo TỪNG từ (không chặn chung): "hàm ni trả về" vẫn đổi, chỉ "chi trả" mới bị giữ.
_COMPOUND_TAILS: dict[str, tuple[str, ...]] = {
    "mô": ("hình", "tả", "phỏng", "đun", "men", "tơ", "típ", "phạm"),
    "chi": ("tiết", "phí", "tiêu", "trả", "nhánh", "cục", "hội", "phối", "đoàn", "viện", "li"),
    "tê": ("liệt", "giác", "tái", "buốt"),
    "ni": ("lông", "cô", "tơ", "sư", "viện", "hao"),  # "ni hao" (chào tiếng Trung) có trong phụ đề thật
    "răng": ("cưa", "khôn", "giả", "sữa", "hàm", "nanh"),
    "coi": ("như", "chừng", "trọng", "thường", "sóc", "thi", "ngó"),
    "vô": ("hạn", "số", "ích", "định", "hiệu", "cùng", "tận", "nghĩa", "ước", "hướng", "danh", "tình", "lý", "tư",
           "vàn", "điều", "giá", "cơ", "biên", "tri", "dụng", "năng", "phép", "cảm", "tâm", "độ", "học", "sinh"),
    "hông": ("sườn",),
}


@lru_cache(maxsize=1)
def _replacer() -> Replacer | None:
    # Một bảng: cụm dài khớp trước nên "chi rứa" thắng "rứa", "bây chừ" thắng "chừ".
    return compile_table({**_SINGLE_WORDS, **_PHRASES}, keep_case=True, tail_guards=_COMPOUND_TAILS)


def normalize_dialect(text: str) -> str:
    """Đổi từ địa phương sang từ phổ thông để dịch. Chỉ dùng cho câu tiếng Việt, không đổi phụ đề hiển thị."""
    if not text or not _enabled():
        return text
    return apply_replacer(_replacer(), text)
