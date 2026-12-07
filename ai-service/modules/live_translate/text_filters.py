"""
text_filters.py (modules/live_translate)
==========================================
Làm sạch văn bản nhận dạng và lọc "ảo giác" của Whisper.

Nguồn gốc (ghi rõ theo CLAUDE.md):
- [EXISTING / từ tan-main] clean_transcript_text, remove_repeated_phrases, chặn ký tự
  ngoại lai (Hàn, Thái, Ả Rập...) — viết lại từ unified_speech_recognizer.py.
- [EXISTING / từ FinalNCKH] danh sách câu rác YouTube và luật từ lặp (ai_service.py).
- [CUSTOM — điều chỉnh của nhóm] Các câu ngắn hay bị Whisper bịa khi im lặng ("thank you",
  "cảm ơn", "yes", "ok"...) CHỈ bị chặn khi độ tin cậy thấp (no_speech_prob cao hoặc
  avg_logprob thấp). Hai bản gốc chặn tuyệt đối nên làm mất câu trả lời ngắn thật của lớp.
"""

from __future__ import annotations

from collections.abc import Iterable
import re
import unicodedata

_WS = re.compile(r"\s+")
_MATH_OR_DIGIT = re.compile(r"[\d=+\-*/<>^%]")
# Chỉ đúng các ký tự có dấu của tiếng Việt (NFC). Bản cũ dùng dải [À-ỹ] nên vô tình coi cả
# chữ Hy Lạp, Do Thái, Ấn Độ, ñ, ü, ç... là "tiếng Việt".
_VI_DIACRITICS = re.compile(
    "[àáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ"
    "ÀÁẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬÈÉẺẼẸÊẾỀỂỄỆÌÍỈĨỊÒÓỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÙÚỦŨỤƯỨỪỬỮỰỲÝỶỸỴĐ]"
)
# Ký tự CHỈ có trong tiếng Việt (không trùng tiếng Pháp/Ý/TBN như è, é, à, ò, ù, í)
_VI_SPECIFIC = re.compile(
    "[ăâđêôơưảãạẳẵặẩẫậẻẽẹểễệỉĩịỏõọổỗộởỡợủũụửữựỳỷỹỵắằấầếềốồớờứừ"
    "ĂÂĐÊÔƠƯẢÃẠẲẴẶẨẪẬẺẼẸỂỄỆỈĨỊỎÕỌỔỖỘỞỠỢỦŨỤỬỮỰỲỶỸỴẮẰẤẦẾỀỐỒỚỜỨỪ]"
)
_VI_UNACCENTED = {
    "toi", "va", "khong", "nguoi", "lam", "nay", "duoc", "vao", "voi", "theo", "biet",
    "nhung", "thi", "cac", "lop", "hoc", "bai", "thay", "dang", "xin", "chao", "giang", "vien",
}
# Từ không dấu trùng từ tiếng Anh (do, ban, ra, con...): chỉ tính là tiếng Việt khi có >= 2 từ tiếng Việt.
_VI_UNACCENTED_AMBIGUOUS = {
    "ban", "anh", "em", "co", "la", "trong", "cho", "di", "ve", "do", "ra", "den", "noi",
    "ma", "da", "se", "con", "mot", "hai", "ba",
}

# Chữ viết ngoài song ngữ Anh–Việt: Hangul, Georgian, CJK, Kana, Cyrillic, Arabic, Thai
_FOREIGN_SCRIPTS = re.compile(
    "[가-힣ᄀ-ᇿႠ-ჿᲐ-Ჺ一-鿿㐀-䶿"
    "぀-ヿЀ-ӿ؀-ۿ฀-๿]"
)

# Ký tự rác Latin-1 / mojibake không bao giờ có trong tiếng Anh hoặc tiếng Việt
_SOFT_LATIN = re.compile(r"[ñÑåÅäÄöÖüÜïÏëËîÎ]")
_SOFT_LATIN_LIMIT = 3  # chữ có dấu phụ trong tên riêng/thuật ngữ thật (Schrödinger, naïve) chỉ bị coi là rác khi >= 3 ký tự
_CYRILLIC_TO_LATIN = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "з": "z", "и": "i", "й": "y",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "p", "с": "c", "т": "t",
    "у": "y", "ф": "f", "х": "x",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C",
    "Т": "T", "Х": "X",
})
_CYRILLIC_CHAR = re.compile("[Ѐ-ӿ]")
_LATIN_CHAR = re.compile("[A-Za-zÀ-ỹ]")


def repair_homoglyphs(text: str) -> str:
    """Đổi ký tự Cyrillic về Latin, chỉ trong từ đã có chữ Latin/Việt; từ thuần Cyrillic giữ nguyên để bị chặn."""
    if not text or not _CYRILLIC_CHAR.search(text):
        return text
    return " ".join(
        tok.translate(_CYRILLIC_TO_LATIN) if _CYRILLIC_CHAR.search(tok) and _LATIN_CHAR.search(tok) else tok
        for tok in text.split(" ")
    )


_GARBAGE_LATIN = re.compile(r"[þÞßæÆøØðÐ×÷¿¡\ufffd]")

# Nhãn âm thanh nền Whisper hay tự chèn khi có nhạc/tạp âm/im lặng
_SOUND_TAGS = re.compile(
    r"[\[(]\s*(?:music|applause|laughter|silence|cheering|coughing|sigh|noise|inaudible|"
    r"âm nhạc|nhạc|vỗ tay|tiếng vỗ tay|cười|tiếng cười|im lặng|nhiễu|ho|thở dài)[^\]\)]*[\])]"
    r"|[♪♫]+",
    re.IGNORECASE,
)

# Câu rác cố định do phụ đề YouTube / nhạc nền / nhại prompt khi im lặng: luôn chặn
_ARTIFACTS = (
    "la la school", "like and share", "like and subscribe", "dang ky kenh",
    "đăng ký kênh", "hãy đăng ký kênh", "đừng quên đăng ký", "hen gap lai", "hẹn gặp lại",
    "chia se video", "subtitles by", "captioned by", "transcribed by", "translated by",
    "để không bỏ lỡ", "bấm chuông", "nhấn chuông", "amara.org", "đón xem video",
    "kênh youtube", "phụ đề được thực hiện bởi", "video hấp dẫn", "những video hay",
    "theo dõi kênh", "ủng hộ kênh", "cho kênh ", "thuyết minh bởi", "phụ đề bởi",
    "cảm ơn các bạn đã đón xem", "cảm ơn các bạn đã xem", "cảm ơn các bạn đã theo dõi",
    "cám ơn các bạn đã theo dõi", "cảm ơn các bạn đã lắng nghe", "cảm ơn quý vị và các bạn",
    "cảm ơn mọi người đã xem", "cám ơn các bạn, tạm biệt", "cảm ơn các bạn, tạm biệt",
    "xin chào và hẹn gặp lại", "xin chào tạm biệt", "chào tạm biệt", "bye bye, tạm biệt", "bài giảng đại học bằng tiếng việt", "bài giảng và hội thoại tiếng việt",
    "nội dung bài giảng và thảo luận trên lớp học", "thảo luận trên lớp học bằng tiếng việt",
    "đầy đủ dấu thanh điệu", "dấu câu rõ ràng từng từ ngữ", "ghiền mì gõ", "fap tv",
    "storm meeting done", "thank you for listening", "thanks for listening",
    "see you in the next video", "mbc news", "sbs news", "kbs news",
    "aplausos", "applaudissements", "oh shit", "what the fuck",
)

# Chỉ chặn lời mời đăng ký kênh; "subscribe"/"subscriber" còn là thuật ngữ lập trình.
_CHANNEL_SUBSCRIBE = re.compile(
    r"\bsubscribe\s+to\s+(?:(?:my|our|the|this|a)\s+)?(?:youtube\s+)?channel\b"
)

# Cụm có thể là lời giảng thật ("hãy xem video này", "người dịch" trong bài về dịch thuật,
# "tạm biệt các bạn" cuối buổi): CHỈ chặn khi độ tin cậy thấp, giống _SILENCE_PHRASES.
_WEAK_ARTIFACTS = (
    "xem video này", "video tiếp theo", "người dịch", "biên tập viên", "tạm biệt các bạn",
)

# Whisper ảo giác 1 từ khi nhìn slide/màn hình. Chỉ chặn khi CẢ CÂU là đúng từ đó; trước đây khớp theo
# chuỗi con nên mất cả câu thật như "Today we process an image with a CNN" hay "In this video lecture...".
_STANDALONE_ARTIFACT_WORDS = {"picture", "image", "photo", "video", "pictures", "images", "photos", "videos", "subscribe"}

# Mẫu câu cố định / câu "học vẹt" Whisper hay tự bịa khi không nói (im lặng, tiếng thở, tạp âm):
# Chặn TUYỆT ĐỐI nếu cả câu chỉ khớp đúng mẫu này (không phụ thuộc no_speech_prob/avg_logprob).
# Câu giảng thật dài hơn (VD: "Cảm ơn em đã hỏi về deadlock") vẫn được giữ nguyên.
_BLOCKED_STANDALONE_PHRASES = {
    "i'm not", "i am not", "i see the light", "i'm coming", "i am coming",
    "i'm cold", "i'm single", "that is so", "big way", "big big way",
    "welcome back", "the end", "storm meeting done",
    "music", "silence", "applause", "laughter", "laughing", "cheering",
    "noise", "background noise", "inaudible", "watching", "subtitles",
    "cough", "coughing", "cough cough", "sigh", "sighing", "clapping", "breathing", "static", "achoo",
    "âm nhạc", "nhạc", "tiếng nhạc", "im lặng", "tiếng ồn", "tiếng nhiễu", "nhiễu",
    "tiếng cười", "cười", "vỗ tay", "tiếng vỗ tay", "tiếng ho", "thở dài", "tiếng thở dài",
    "không nghe rõ", "không rõ",
    "thanks for watching", "thank you for watching", "thank you for listening", "thanks for listening",
    "please subscribe", "don't forget to subscribe",
}

# Lời chào, cảm ơn, tạm biệt và từ phản hồi siêu ngắn: giảng viên nói thật ở đầu/cuối buổi
# ("Xin chào các bạn", "Thank you", "Cảm ơn các bạn") nên KHÔNG chặn tuyệt đối;
# chỉ chặn khi độ tin cậy thấp (no_speech_prob cao hoặc avg_logprob thấp).
_SILENCE_PHRASES = {
    "yeah", "yes", "no", "ok", "okay", "all right", "alright", "vâng", "dạ",
    "thank you", "thanks", "thank you so much", "thank you very much", "thanks a lot",
    "bye", "bye bye", "bye now", "goodbye", "bye guys", "bye son",
    "you", "you know", "i know", "see you next time", "see you later",
    "uh", "um", "hmm", "hm", "oh", "ah", "so", "hey",
    "cảm ơn", "cám ơn", "cam on", "cảm ơn các bạn", "cám ơn các bạn", "cam on cac ban",
    "cảm ơn các bạn rất nhiều", "cám ơn các bạn rất nhiều", "rất cảm ơn các bạn",
    "rất cám ơn các bạn", "cảm ơn mọi người", "cám ơn mọi người",
    "cảm ơn mọi người đã lắng nghe", "cám ơn mọi người đã lắng nghe",
    "cảm ơn quý vị", "cảm ơn đã xem", "cảm ơn đã lắng nghe",
    "cảm ơn bạn", "cám ơn bạn", "cảm ơn nhé", "cám ơn nhé", "cảm ơn ạ", "cám ơn ạ",
    "cảm ơn nhiều", "cám ơn nhiều",
    "tạm biệt", "tam biet", "tạm biệt các bạn", "xin chào", "xin chao",
    "xin chào các bạn", "xin chào tất cả các bạn", "chào các bạn",
    "chào giáo viên", "xin chào giáo viên", "chào thầy", "chào cô", "chào thầy cô",
    "em chào thầy", "em chào cô", "xin chào thầy", "xin chào cô",
    "chào các em", "xin chào các em", "hello các em", "hello các bạn", "hi các em", "hi các bạn",
    "chào cả lớp", "xin chào cả lớp", "chào mọi người", "xin chào mọi người",
    "hello", "hi", "hey", "hello teacher", "hi teacher", "hey you guys", "hey guys", "hi guys",
    "hello everyone", "hi everyone", "hello everybody", "good morning", "good afternoon", "good evening",
    "i don't know", "i dont know", "i don't know i don't think so", "i dont know i dont think so",
    "i don't know i don't care", "i dont know i dont care",
}

# Bắt tổng quát mọi câu chào / cảm ơn / tạm biệt ngắn đứng một mình ("Chào giáo viên!", "Hello các em!", "Hey, you guys!")
_GREETING_FILLER_RE = re.compile(
    r"^(?:em\s+|dạ\s+)?(?:xin\s+)?"
    r"(?:chào|chao|hello|hi|hey|tạm\s+biệt|tam\s+biet|bye|goodbye|good\s+(?:morning|afternoon|evening)|"
    r"cảm\s+ơn|cám\s+ơn|cam\s+on|thank\s+you|thanks)"
    r"(?:\s+(?:tất\s+cả\s+)?(?:các\s+(?:bạn|em|anh\s+chị)|giáo\s+viên|giao\s+vien|giảng\s+viên|thầy|cô|thầy\s+cô|"
    r"mọi\s+người|cả\s+lớp|cả\s+nhà|bạn|em|ạ|nhé|nha|"
    r"teacher|professor|everyone|everybody|guys|you\s+guys|all|class|so\s+much|very\s+much))?$",
    re.IGNORECASE,
)

# Âm tượng thanh tiếng ho / cười / gõ phím / còi hú lặp (ESC-50 -> "Cơ cơ", "Cough cough", "Há há hát", "Tick tick")
_COUGH_ROOTS = {
    "cơ", "khụ", "hụ", "ặc", "ờ", "ư", "hơ", "hờ", "khà", "khẹc", "hắt",
    "há", "ha", "hihi", "hehe", "huhu", "tick",
    "cough", "achoo", "ups", "oops", "uh", "um", "hm", "hmm",
}
_ROMANCE_LEAK = re.compile(
    r"\b(non\s+è|della|delle|nostra|nostro|allora|ematina|cabe\s+aí|vamos\s+a|jij\s+bent\s+het|"
    r"atenção|o\s+que\s+é|isso\s+aí|tá\s+pra|acertar\s+com|polícia|c'est|c'était|à\s+la\s+salle|"
    r"nouvelle-paris|la\s+gente|no\s+lo\s+digan|sampai\s+jumpa|qu'est-ce|não|você|está|estão)\b",
    re.IGNORECASE,
)

NO_SPEECH_LIMIT = 0.30  # trên mức này coi câu ngắn/mẫu cố định là ảo giác
LOGPROB_LIMIT = -0.75   # dưới mức này coi câu ngắn/mẫu cố định là ảo giác

# ---------------------------------------------------------------------------
# Post-processing bằng underthesea (tùy chọn — nếu chưa cài thì bỏ qua)
# Sửa lỗi dấu thanh điệu tiếng Việt mà Whisper hay nhầm (sắc↔nặng, huyền↔nặng...)
# ---------------------------------------------------------------------------
_underthesea_normalize = None
_underthesea_checked = False

def _get_underthesea_normalize():
    """Lazy-load underthesea.text_normalize. Trả None nếu chưa cài."""
    global _underthesea_normalize, _underthesea_checked
    if _underthesea_checked:
        return _underthesea_normalize
    _underthesea_checked = True
    try:
        from underthesea import text_normalize  # type: ignore
        _underthesea_normalize = text_normalize
        import logging
        logging.getLogger("classbridge.text_filters").info(
            "✅ underthesea text_normalize loaded — Vietnamese tone post-correction enabled"
        )
    except ImportError:
        import logging
        logging.getLogger("classbridge.text_filters").warning(
            "⚠️  underthesea chưa được cài — bỏ qua sửa thanh điệu. "
            "Cài bằng: pip install underthesea"
        )
    return _underthesea_normalize


def apply_vi_tone_correction(text: str) -> str:
    """Sửa lỗi dấu thanh điệu tiếng Việt sau Whisper bằng underthesea.text_normalize().
    Nếu underthesea chưa cài, trả nguyên bản text. An toàn 100% (try/except bảo vệ)."""
    fn = _get_underthesea_normalize()
    if fn is None or not text:
        return text
    try:
        corrected = fn(text)
        # Chỉ dùng kết quả nếu độ dài hợp lý (không bị rút ngắn quá nhiều)
        if corrected and len(corrected) >= len(text) * 0.7:
            return corrected
    except Exception:
        pass
    return text



def normalize_text(text: str) -> str:
    return _WS.sub(" ", unicodedata.normalize("NFC", text or "")).strip()


def clean_transcript_text(text: str) -> str:
    """NFC, bỏ nhãn tạp âm [Music]/♪, dọn dấu câu lỗi/mồ côi, viết hoa đầu câu (giữ Node.js, URL, 10:30)."""
    s = _SOUND_TAGS.sub(" ", text or "")
    s = normalize_text(s)
    if not s:
        return ""
    # Dọn khoảng trắng thừa trước dấu câu và gộp dấu câu lặp/lỗi (",.", "..", "??")
    s = re.sub(r"\s+([,\.!\?:;])", r"\1", s)
    s = re.sub(r"([,\.!\?:;])\1+", r"\1", s)
    s = re.sub(r",\s*([.!?])", r"\1", s)
    # Chèn khoảng trắng sau dấu câu nhưng bảo toàn tên file/domain (Node.js, main.py), số thập phân (3.14), URL/giờ (10:30, http://)
    s = re.sub(r"([,!\?;])([^\s0-9])", r"\1 \2", s)
    s = re.sub(r"(?<!\w)\.([^\s0-9\.])", r". \1", s)
    s = re.sub(r"([:\.])(?=\s*[A-ZÀ-Ỹ])", r"\1 ", s)
    # Xoá dấu câu mồ côi ở đầu chuỗi
    s = re.sub(r"^[,.;:!?\-–—\s]+", "", s)
    s = _WS.sub(" ", s).strip()
    if not s:
        return ""
    if not re.match(r"^(?:https?://|www\.)", s, re.IGNORECASE):
        s = re.sub(r"(^|[.!?]\s+)([^\W\d_])", lambda m: m.group(1) + m.group(2).upper(), s, flags=re.UNICODE)
    return s


def _tok(t: str) -> str:
    return re.sub(r"^[^\w\s]+|[^\w\s]+$", "", t).lower()


def remove_repeated_phrases(text: str) -> str:
    """Bỏ vòng lặp bất thường của decoder. Từ đơn chỉ bị coi là lặp khi xuất hiện >= 3 lần
    liên tiếp (giữ từ láy tiếng Việt như "luôn luôn", "từ từ"); cụm >= 2 từ lặp >= 2 lần."""
    current = (text or "").strip()
    for _ in range(3):
        tokens = re.findall(r"\S+", current)
        n = len(tokens)
        if n <= 1:
            break
        out: list[str] = []
        i = 0
        changed = False
        while i < n:
            matched = False
            for plen in range(1, min(15, (n - i) // 2 + 1)):
                phrase = [_tok(tokens[i + k]) for k in range(plen)]
                if not any(phrase):
                    continue
                repeats, j = 1, i + plen
                while j + plen <= n and [_tok(tokens[j + k]) for k in range(plen)] == phrase:
                    repeats += 1
                    j += plen
                if (plen == 1 and repeats >= 3) or (plen > 1 and repeats >= 2):
                    out.extend(tokens[i : i + plen])
                    i, matched, changed = j, True, True
                    break
            if not matched:
                out.append(tokens[i])
                i += 1
        current = re.sub(r"([,\.!?])(\s*\1)+", r"\1", " ".join(out))
        if not changed:
            break
    return re.sub(r",\s*$", "", current).strip()


def is_decoder_loop(text: str) -> bool:
    """Vòng lặp decoder (nguồn chính của 'tự nhảy chữ' khi im lặng/ồn): 1 từ lặp >= 4 lần liên tiếp
    hoặc cụm 2–6 từ lặp >= 3 lần liên tiếp. Bỏ dấu câu nên 'Hello, hello, hello, hello!' vẫn bắt được.
    Từ láy 2 lần ('luôn luôn', 'từ từ') không bị ảnh hưởng."""
    tokens = [t for t in (_tok(x) for x in re.findall(r"\S+", normalize_text(text))) if t]
    n = len(tokens)
    for plen in range(1, 7):
        need = 4 if plen == 1 else 3
        span = plen * need
        if span > n:
            break
        for i in range(n - span + 1):
            phrase = tokens[i:i + plen]
            if all(tokens[i + k * plen:i + (k + 1) * plen] == phrase for k in range(1, need)):
                return True
    return False


def _artifact_dominates(normalized: str, *, low_confidence: bool) -> bool:
    """Câu rác YouTube/outro. Chỉ chặn khi cụm đó chiếm phần lớn câu hoặc độ tin cậy thấp: câu giảng dài,
    tin cậy cao, có lời chào/hẹn gặp lại ở cuối vẫn là lời nói thật."""
    spans: list[list[int]] = []
    for artifact in _ARTIFACTS:
        start = normalized.find(artifact)
        while start != -1:
            spans.append([start, start + len(artifact)])
            start = normalized.find(artifact, start + 1)
    if not spans:
        return False
    if low_confidence:
        return True
    spans.sort()
    merged = [spans[0]]
    for s, e in spans[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    covered = sum(len(normalized[s:e].split()) for s, e in merged)
    total = len(normalized.split())
    return covered / max(total, 1) >= 0.40 or total - covered <= 3


def is_hallucination(
    text: str,
    *,
    no_speech_prob: float = 0.0,
    avg_logprob: float = 0.0,
    forced_lang: str | None = None,
    detected_lang: str | None = None,
) -> bool:
    """True nếu `text` nhiều khả năng là ảo giác/nhiễu chứ không phải lời nói thật."""
    normalized = normalize_text(text).casefold()
    if not re.search(r"[\w]", normalized, flags=re.UNICODE):
        return True
    if _FOREIGN_SCRIPTS.search(normalized):
        return True
    if _GARBAGE_LATIN.search(text or "") or len(_SOFT_LATIN.findall(text or "")) >= _SOFT_LATIN_LIMIT:
        return True
    if _CHANNEL_SUBSCRIBE.search(normalized) or _artifact_dominates(
        normalized, low_confidence=no_speech_prob > NO_SPEECH_LIMIT or avg_logprob < LOGPROB_LIMIT
    ):
        return True
    if re.search(r"\b(\w+)(?:\s+\1\b){2,}", normalized):  # "live live live"
        return True
    # "aaaaaa", "hmmmmm" — chỉ xét CHỮ CÁI để không chặn nhầm số như "100000"
    if re.search(r"([^\W\d_])\1{4,}", normalized, flags=re.UNICODE):
        return True
    words = normalized.split()
    # Chặn chuỗi cảm thán 1 âm tiết rác do tiếng thở/nhiễu (VD: "Ú, ơ.", "Ý, ạ.", "Ú, ú.")
    alpha_words = re.findall(r"[^\W\d_]+", normalized, flags=re.UNICODE)
    if alpha_words and all(len(w) <= 1 for w in alpha_words) and not _MATH_OR_DIGIT.search(normalized):
        return True
    # Chặn tiếng ho / hắng giọng / còi hú bị phiên âm thành từ lặp tượng thanh ("Cơ cơ", "Cough cough", "Ups. Ups.")
    if 2 <= len(alpha_words) <= 4 and alpha_words[0] in _COUGH_ROOTS:
        prefix2 = alpha_words[0][:2]
        has_adj_dup = any(alpha_words[i] == alpha_words[i + 1] for i in range(len(alpha_words) - 1))
        if has_adj_dup and all(len(w) <= 6 and w.startswith(prefix2) for w in alpha_words):
            return True

    if len(words) >= 5:
        unique = set(words)
        if len(unique) / len(words) < 0.35 or len(unique) <= 2:
            return True

    has_vi_specific = bool(_VI_SPECIFIC.search(normalized))
    # Whisper hay dùng nháy cong (’) — đổi về nháy thẳng trước khi so khớp cụm câu
    bare = _WS.sub(" ", re.sub(r"[^\w\s']", "", normalized.replace("\u2019", "'"))).strip()

    # Chặn tuyệt đối mọi mẫu câu cố định / câu học vẹt khi xuất hiện đứng riêng
    if bare in _BLOCKED_STANDALONE_PHRASES:
        return True

    # Luôn chặn câu ngoại lai Romance/Latin nếu không chứa dấu đặc trưng riêng của tiếng Việt
    if _ROMANCE_LEAK.search(normalized) and not has_vi_specific:
        return True

    if forced_lang is None:
        # Nếu Whisper phát hiện ngôn ngữ khác EN/VI (VD: pt, fr, es, id...) mà không có dấu riêng tiếng Việt thì chặn
        if detected_lang not in (None, "en", "vi") and not has_vi_specific:
            return True

    low_confidence = no_speech_prob > NO_SPEECH_LIMIT or avg_logprob < LOGPROB_LIMIT
    if bare in _STANDALONE_ARTIFACT_WORDS:
        return True
    if bare in _SILENCE_PHRASES or _GREETING_FILLER_RE.match(bare):
        return low_confidence
    if low_confidence and any(a in normalized for a in _WEAK_ARTIFACTS):
        return True
    return False


def _bare(text: str) -> str:
    return re.sub(r"[^\w\s]", "", normalize_text(text).casefold()).strip()


def is_filler_phrase(text: str) -> bool:
    """Câu chỉ gồm một cụm chào hỏi / xã giao Whisper hay bịa khi có tiếng ồn ("Chào giáo viên", "Hello các em", "thank you"...)."""
    b = _bare(text)
    return b in _SILENCE_PHRASES or bool(_GREETING_FILLER_RE.match(b))


def should_drop_filler(text: str, *, rms: float, recent_texts: Iterable[str] = (), min_rms: float = 0.02) -> bool:
    """Chặn cụm xã giao khi (a) đoạn âm thanh quá nhỏ để là lời nói thật, hoặc (b) đúng cụm đó vừa xuất hiện
    gần đây (Whisper lặp "thank you" liên tục trên nền ồn). Câu giảng dài chứa "cảm ơn" không bị ảnh hưởng."""
    if not is_filler_phrase(text):
        return False
    if rms < min_rms:
        return True
    bare = _bare(text)
    return any(_bare(previous) == bare for previous in recent_texts)


_EN_STOPWORDS = {
    "the", "is", "are", "was", "were", "what", "whats", "how", "why", "when", "where",
    "who", "this", "that", "these", "those", "you", "your", "we", "our", "they", "their",
    "hello", "today", "will", "can", "could", "would", "should", "have", "has", "had",
    "with", "from", "about", "let", "lets", "for", "and", "not", "but", "into", "whole",
}


def _strip_accents(s: str) -> str:
    nfd = unicodedata.normalize("NFD", s)
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d").replace("Đ", "D")


def decide_language(text: str, whisper_lang: str | None = None, whisper_prob: float = 0.0) -> str:
    """Trả về "vi" hoặc "en". Ưu tiên dấu đặc trưng tiếng Việt; kiểm tra từ vựng khi câu không dấu."""
    del whisper_prob
    if _VI_SPECIFIC.search(text or ""):
        return "vi"
    if _VI_DIACRITICS.search(text or ""):
        if whisper_lang == "en":
            words = set(re.findall(r"[a-z]+", _strip_accents(text or "").lower()))
            return "vi" if words & (_VI_UNACCENTED | _VI_UNACCENTED_AMBIGUOUS) else "en"
        return "vi"
    words = set(re.findall(r"[a-z]+", (text or "").replace("’", "'").replace("'", "").lower()))
    has_vi = bool(words & _VI_UNACCENTED) or len(words & _VI_UNACCENTED_AMBIGUOUS) >= 2
    has_en = bool(words & _EN_STOPWORDS)
    if has_en and not has_vi:
        return "en"
    if has_vi and not has_en:
        return "vi"
    if whisper_lang in ("en", "vi"):
        return whisper_lang
    return "vi" if has_vi else "en"


_TRAILING_NOISE = re.compile(
    r"(?<=[.!?])\s+(?:picture|image|photo|video|music|silence|applause|laughter|laughing|cheering|"
    r"noise|background noise|inaudible|cough|coughing|sigh|sighing|clapping|breathing|static|"
    r"âm nhạc|nhạc|tiếng nhạc|im lặng|tiếng ồn|tiếng nhiễu|nhiễu|tiếng cười|cười|vỗ tay|tiếng vỗ tay|"
    r"tiếng ho|thở dài|tiếng thở dài|không nghe rõ|không rõ)[.!?]?\s*$",
    re.IGNORECASE,
)


def finalize_text(text: str) -> str:
    """Chuỗi chuẩn hoá hiển thị dùng sau khi STT: dọn ký tự + khử lặp + loại từ ảo giác cuối câu."""
    s = remove_repeated_phrases(clean_transcript_text(repair_homoglyphs(text)))
    # Xoá từ ảo giác Whisper thêm vào cuối (VD: "...cloud architecture. Picture.")
    # Chỉ xoá khi nó là một CÂU riêng ở cuối (đứng sau dấu chấm), không xoá từ cuối của câu thật
    s = _TRAILING_NOISE.sub("", s).rstrip(" ,;")
    return s.strip()


def verify_and_clean_stt(
    result: object | None,
    *,
    rms: float = 0.0,
    forced_lang: str | None = None,
    recent_texts: Iterable[str] = (),
    min_filler_rms: float = 0.02,
) -> str:
    """Chuỗi hậu kiểm hợp nhất cho mọi điểm gọi STT (WS giảng viên, POST mic sinh viên, CLI stt_main)."""
    raw_text = getattr(result, "text", None) if result is not None else None
    if not raw_text or is_decoder_loop(raw_text):
        return ""
    text = finalize_text(raw_text)
    nsp = float(getattr(result, "no_speech_prob", 0.0) or 0.0)
    lp = float(getattr(result, "avg_logprob", 0.0) or 0.0)
    det_lang = getattr(result, "language", None)
    lang_prob = float(getattr(result, "language_prob", 1.0) or 1.0)
    if not text or is_hallucination(
        text,
        no_speech_prob=nsp,
        avg_logprob=lp,
        forced_lang=forced_lang,
        detected_lang=det_lang,
    ):
        return ""
    recent_list = list(recent_texts)
    if should_drop_filler(text, rms=rms, recent_texts=recent_list, min_rms=min_filler_rms):
        return ""
    if recent_list and len(text.split()) <= 5 and (nsp > 0.15 or lp < -0.45):
        norm_key = _bare(text)
        if any(_bare(prev) == norm_key for prev in recent_list[-3:]):
            return ""
    lang_hint = forced_lang or det_lang
    if lang_hint == "vi" or (lang_hint is None and lang_prob < 0.7):
        text = apply_vi_tone_correction(text)
    return text
