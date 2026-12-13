"""
term_fixes.py (modules/live_translate)
=======================================
Sửa các lỗi phiên âm thuật ngữ IT hay gặp sau STT, TRƯỚC khi dịch.
Giảng viên Việt hay chêm từ tiếng Anh; Whisper hay viết chúng thành chữ Việt na ná âm
("backhand" thay cho "backend", "ri đít" thay cho "Redis"). Bản dịch từ chữ sai thì sai theo.

- Chỉ thay nguyên cụm từ (có ranh giới từ), không phân biệt hoa thường; khoảng trắng/gạch nối giữa các âm tiết linh hoạt.
- Chỉ đưa vào bảng những cụm gần như không có nghĩa khác trong bài giảng, tránh sửa nhầm câu đúng.
- Thêm cụm riêng cho cả máy chủ: file JSON {"sai": "đúng", ...} đặt ở STT_TERM_FIXES_FILE.
- Tắt: STT_TERM_FIXES=0.
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from functools import lru_cache

logger = logging.getLogger("classbridge.term_fixes")

# cụm nghe sai -> thuật ngữ đúng
DEFAULT_TERM_FIXES: dict[str, str] = {
    # backend / frontend
    "backhand": "backend",
    "back hand": "backend",
    "back end": "backend",
    "bách en": "backend",
    "béc en": "backend",
    "bếch en": "backend",
    "front end": "frontend",
    "phờ ron en": "frontend",
    "phron en": "frontend",
    # Redis
    "ri đít": "Redis",
    "ri đích": "Redis",
    "rê đít": "Redis",
    "rì đít": "Redis",
    # request / response
    "ri quét": "request",
    "rì quét": "request",
    "ri quest": "request",
    "ri xpon": "response",
    "ri spon": "response",
    "rì spon": "response",
    # database / API / JSON
    "đa ta bết": "database",
    "đa ta bê": "database",
    "data bết": "database",
    "ây pi ai": "API",
    "ê pi ai": "API",
    "giây sơn": "JSON",
    # framework / công cụ
    "ri ác": "React",
    "rì ác": "React",
    "phờ lách": "Flask",
    "phờ lát xờ": "Flask",
    "pai thon": "Python",
    "pai tông": "Python",
    "gít hấp": "GitHub",
    "ghít hấp": "GitHub",
    "đóc cơ": "Docker",  # KHÔNG thêm "đốc cơ": trùng "giám đốc cơ sở"
    # thao tác
    "đi ploi": "deploy",
    "đi ploy": "deploy",
    "com mít": "commit",
    "còm mít": "commit",
    "sơ vơ": "server",
    "sờ vơ": "server",
    "cờ lai en": "client",
    "cờ lai ần": "client",
    "lóc gin": "login",
    "web sóc két": "WebSocket",
    "goép sóc két": "WebSocket",
    # trình chiếu slide (ghi âm thật: "trình chiếu" bị nghe thành "tinh chiều" -> dịch ra "Who is it to?")
    "tinh chiều": "trình chiếu",
    "tình chiều": "trình chiếu",
    "trình chiều": "trình chiếu",
    "xờ lai": "slide",
    "sờ lai": "slide",
    "xì lai": "slide",
    "sờ lai đờ": "slide",
    "sở lại": "slide",       # đo: giọng Việt đọc "slide" -> Whisper ghi "sở lại"
    "xờ lại": "slide",       # KHÔNG thêm "sờ lại": từ thật ("sờ lại vết thương")
    # chặn: cụm dài khớp trước nên các từ ghép thật chứa "sở lại" được giữ nguyên
    "cơ sở lại": "cơ sở lại",
    "trụ sở lại": "trụ sở lại",
    "pao pơ poi": "PowerPoint",
    "pao bơ poi": "PowerPoint",
    # Từ demo (13/12/2026). Thử trực tiếp ở chế độ EN: nói "class" ra "Cờ lách", nói "ClassBridge" ra "Cờ lát bình".
    # Mỗi cụm đã dò trên 13.834 câu tiếng Việt thật (GigaSpeech2, LSVSC, VLSP, ViMD, FPT, giọng nhóm): không khớp câu nào.
    "cờ lát bình": "ClassBridge",
    "cờ lát bờ rít": "ClassBridge",
    "cờ lát bờ rịt": "ClassBridge",
    "cờ lách bờ rít": "ClassBridge",
    "cờ lát brít": "ClassBridge",
    "class bờ rít": "ClassBridge",
    "class bridge": "ClassBridge",
    "cờ lách": "class",      # KHÔNG thêm "cờ lát": câu thật "lá cờ lát nữa kéo lên"
    "cờ lát xờ": "class",
    "sờ cun": "school",
    "xờ cun": "school",
    "sờ kun": "school",
    "xờ kun": "school",
    "sờ tiu đần": "student",
    "xờ tiu đần": "student",
    "sờ tiu đờn": "student",
    "sờ tu đần": "student",
    "sờ chiu đần": "student",
    "đét lai": "deadline",
    "đét lai n": "deadline",
    "đẹt lai": "deadline",
    "ê bi ai": "API",
    "ây bi ai": "API",
    "a pi ai": "API",
    "đây ta bết": "database",
    "đê ta bết": "database",
    "xơ vơ": "server",
    "sơ vờ": "server",
    # Thử trực tiếp lần 2 (13/12/2026, chế độ EN): "teacher" ra "tick choo"/"ticture". Dò thêm 2.272 câu tiếng Anh: 0 khớp.
    # KHÔNG thêm các cách nghe nhầm là từ/cụm có thật: "good luck"/"colab" (class), "cờ lắp" (class; "cột cờ lắp đặt").
    # "so cool" chỉ sửa khi đứng riêng cả câu: xem STANDALONE_FIXES.
    "tick choo": "teacher",
    "tick yo": "teacher",     # thử trực tiếp lần 3; dò 15.334 câu thật: 0 khớp
    "ticto": "teacher",
    "tic to": "teacher",
    "tick toe": "teacher",
    "tick chu": "teacher",
    "ticture": "teacher",
    "tích chơ": "teacher",
    "tít chơ": "teacher",
    "ti chơ": "teacher",
    "tia chơ": "teacher",
    "scool": "school",
    "sờ cool": "school",
    "xờ cool": "school",
}

# Cụm có thật trong tiếng Anh nhưng khi đứng RIÊNG CẢ CÂU (nói một từ) thì là từ demo bị nghe nhầm.
# Thử trực tiếp 13/12/2026: nói "school" ra "So cool." Câu "That was so cool" vẫn giữ nguyên.
STANDALONE_FIXES: dict[str, str] = {
    "so cool": "school",
    "good luck": "class",   # thử trực tiếp: nói "class" ra "Good luck." (người dùng chọn 13/12/2026: chỉ khi đứng riêng)
}

@dataclass(frozen=True)
class Replacer:
    """Bảng thay thế đã biên dịch: một regex cho mọi cụm + bảng tra cụm (đã chuẩn hoá) -> thay bằng."""

    pattern: re.Pattern[str]
    lookup: dict[str, str]
    keep_case: bool = False


def _key(text: str) -> str:
    return " ".join(re.split(r"[\s\-]+", text.casefold().strip()))


def compile_table(
    table: dict[str, str], *, keep_case: bool = False, tail_guards: dict[str, tuple[str, ...]] | None = None,
) -> Replacer | None:
    """Biên dịch bảng {cụm sai: cụm đúng}. Cụm dài khớp trước.
    tail_guards {từ cuối: (chữ sau,...)}: cụm KẾT THÚC bằng `từ cuối` không được thay nếu ngay sau nó là một `chữ sau`
    (vd. "mô": ("hình",) giữ nguyên "cái mô hình"). Chặn theo từng từ, không chặn chung, để không chặn quá tay.
    keep_case=True: cụm bị thay viết hoa chữ đầu thì bản thay cũng viết hoa chữ đầu."""
    lookup: dict[str, str] = {}
    parts: list[str] = []
    for wrong in sorted(table, key=len, reverse=True):
        key = _key(wrong)
        if not key or key in lookup:
            continue
        lookup[key] = table[wrong]
        words = key.split(" ")
        part = r"[\s\-]+".join(re.escape(w) for w in words) + r"(?!\w)"
        tails = (tail_guards or {}).get(words[-1])
        if tails:
            part += r"(?![\s\-]+(?:" + "|".join(re.escape(t) for t in tails) + r")(?!\w))"
        parts.append(part)
    if not parts:
        return None
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(parts) + r")", re.IGNORECASE | re.UNICODE)
    return Replacer(pattern, lookup, keep_case)


def apply_replacer(replacer: Replacer | None, text: str) -> str:
    if replacer is None or not text:
        return text

    def _sub(match: re.Match[str]) -> str:
        found = match.group(0)
        new = replacer.lookup.get(_key(found))
        if new is None:
            return found
        if replacer.keep_case and found[:1].isupper() and new[:1].islower():
            new = new[:1].upper() + new[1:]
        return new

    return replacer.pattern.sub(_sub, text)


def _enabled() -> bool:
    return os.getenv("STT_TERM_FIXES", "1").strip().lower() not in ("0", "false", "no")


def _load_extra(path: str) -> dict[str, str]:
    if not path:
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return {str(k): str(v) for k, v in data.items() if str(k).strip() and str(v).strip()}
    except Exception as exc:  # noqa: BLE001
        logger.warning("Không đọc được STT_TERM_FIXES_FILE (%s): %s", path, exc)
        return {}


@lru_cache(maxsize=4)
def _compiled(extra_path: str) -> Replacer | None:
    return compile_table({**DEFAULT_TERM_FIXES, **_load_extra(extra_path)}, keep_case=True)


def fix_terms(text: str) -> str:
    """Thay các cụm phiên âm sai bằng thuật ngữ đúng (bảng chung). Trả nguyên văn nếu tắt hoặc không có gì để sửa."""
    if not text or not _enabled():
        return text
    fixed = apply_replacer(_compiled(os.getenv("STT_TERM_FIXES_FILE", "").strip()), text)
    core = fixed.strip()
    tail = core[len(core.rstrip(".!?,")):]
    new = STANDALONE_FIXES.get(_key(core.rstrip(".!?,")))
    if new:  # cả câu chỉ là cụm này: giữ dấu câu cuối, viết hoa chữ đầu như câu gốc
        return (new[:1].upper() + new[1:] if core[:1].isupper() else new) + tail
    return fixed
