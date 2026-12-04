"""Nạp bản chép dạng docx có mốc thời gian -> danh sách từ chuẩn kèm đoạn và nhóm ngôn ngữ.

Chỉ đọc. Không ghi gì vào Git. Bản chép là bản nháp của AI; chỉ phần ghi trong review.json mới được tính (AC-02).
Nhóm ngôn ngữ của một dòng: lấy từ nhãn [Vietnamese]/[English]/[VN]/[Vietnamese/English] nếu có;
nếu không có nhãn thì suy từ dấu thanh tiếng Việt (có dấu -> "vi", không -> "en"). Cách suy này là THỦ CÔNG và được ghi vào báo cáo.
"""

from __future__ import annotations

import html
import re
import zipfile
from dataclasses import dataclass

from metrics import normalize

_LINE = re.compile(r"^\[(\d+):(\d+)\]\s*([^:]*):\s*(.*)$")
_TAG = re.compile(r"\[(Vietnamese/English|Vietnamese|English|VN|EN)\]", re.I)
_VI_CHARS = re.compile(r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", re.I)


@dataclass
class Segment:
    index: int
    start_s: float
    speaker: str
    group: str            # "vi" | "en" | "mixed"
    group_source: str     # "tag" | "heuristic"
    text: str
    words: list[str]


def read_docx_paragraphs(path: str) -> list[str]:
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf8")
    out = []
    for p in re.findall(r"<w:p\b[^>]*>.*?</w:p>", xml, flags=re.S):
        t = "".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", p))
        if t.strip():
            out.append(html.unescape(t))
    return out


def parse_transcript(path: str) -> list[Segment]:
    segs: list[Segment] = []
    for para in read_docx_paragraphs(path):
        m = _LINE.match(para.strip())
        if not m:
            continue
        mins, secs, head, text = int(m[1]), int(m[2]), m[3], m[4]
        words = normalize(text)
        if not words:
            continue                      # dòng chỉ có chú thích không lời
        tag = _TAG.search(head) or _TAG.search(text)
        if tag:
            t = tag.group(1).lower()
            group = "mixed" if "/" in t else ("vi" if t in ("vietnamese", "vn") else "en")
            src = "tag"
        else:
            group = "vi" if _VI_CHARS.search(text) else "en"
            src = "heuristic"
        segs.append(Segment(len(segs), mins * 60 + secs, head.strip(), group, src, text, words))
    return segs


def reference(segs: list[Segment]) -> tuple[list[str], list[int]]:
    ref, owner = [], []
    for s in segs:
        ref.extend(s.words)
        owner.extend([s.index] * len(s.words))
    return ref, owner
