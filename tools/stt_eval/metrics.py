"""Chỉ số STT: WER, tỷ lệ bỏ sót (Del), thay thế (Sub), chèn thừa (Ins), bootstrap.

Chuẩn hóa văn bản CỐ ĐỊNH và dùng chung cho bản chuẩn và bản nhận dạng (AC-06):
Unicode NFC, chữ thường, bỏ chú thích [..] và (..), bỏ dấu câu (giữ dấu thanh tiếng Việt và dấu nháy trong từ),
bỏ từ đệm không lời (um, uh, hmm...). Không bỏ dấu tiếng Việt.
"""

from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import dataclass, field

FILLERS = frozenset({"um", "uh", "uhm", "umm", "erm", "er", "hmm", "mm", "mmm", "mhm", "ah", "eh"})
_BRACKETS = re.compile(r"\[[^\]]*\]|\([^)]*\)")
_PUNCT = re.compile(r"[^\w\s']", re.UNICODE)


def normalize(text: str) -> list[str]:
    """Văn bản -> danh sách từ đã chuẩn hóa."""
    t = unicodedata.normalize("NFC", text or "")
    t = _BRACKETS.sub(" ", t).lower().replace("’", "'")
    t = _PUNCT.sub(" ", t).replace("_", " ")
    words = [w.strip("'") for w in t.split()]
    return [w for w in words if w and w not in FILLERS]


def align(ref: list[str], hyp: list[str]) -> list[tuple[str, int | None, int | None]]:
    """Căn chỉnh Levenshtein. Trả danh sách (op, chỉ số ref, chỉ số hyp), op: C đúng, S thay, D bỏ sót, I chèn thừa."""
    n, m = len(ref), len(hyp)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = i
    for j in range(1, m + 1):
        dp[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            cost = 0 if ref[i - 1] == hyp[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j - 1] + cost, dp[i - 1][j] + 1, dp[i][j - 1] + 1)
    ops: list[tuple[str, int | None, int | None]] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i - 1][j - 1] + (0 if ref[i - 1] == hyp[j - 1] else 1):
            ops.append(("C" if ref[i - 1] == hyp[j - 1] else "S", i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            ops.append(("D", i - 1, None))
            i -= 1
        else:
            ops.append(("I", None, j - 1))
            j -= 1
    ops.reverse()
    return ops


@dataclass
class Counts:
    n: int = 0      # số từ chuẩn
    sub: int = 0
    dele: int = 0
    ins: int = 0

    def add(self, other: "Counts") -> None:
        self.n += other.n
        self.sub += other.sub
        self.dele += other.dele
        self.ins += other.ins

    @property
    def wer(self) -> float:
        return (self.sub + self.dele + self.ins) / self.n if self.n else float("nan")

    @property
    def del_rate(self) -> float:
        return self.dele / self.n if self.n else float("nan")

    @property
    def sub_rate(self) -> float:
        return self.sub / self.n if self.n else float("nan")

    @property
    def ins_rate(self) -> float:
        return self.ins / self.n if self.n else float("nan")

    def as_dict(self) -> dict:
        return {"n_ref_words": self.n, "sub": self.sub, "del": self.dele, "ins": self.ins,
                "wer": self.wer, "del_rate": self.del_rate, "sub_rate": self.sub_rate, "ins_rate": self.ins_rate}


def count_by_segment(ref: list[str], hyp: list[str], ref_segment: list[int]) -> dict[int, Counts]:
    """Căn chỉnh toàn bài rồi quy lỗi về đoạn của từ chuẩn. Chèn thừa tính cho đoạn của từ chuẩn ngay trước
    (hoặc ngay sau nếu ở đầu bài). Không phụ thuộc mốc thời gian của bản chép."""
    assert len(ref) == len(ref_segment)
    out: dict[int, Counts] = {s: Counts() for s in set(ref_segment)}
    for s in ref_segment:
        out[s].n += 1
    last_seg = ref_segment[0] if ref_segment else None
    for op, i, _j in align(ref, hyp):
        if i is not None:
            last_seg = ref_segment[i]
        if op == "S":
            out[ref_segment[i]].sub += 1
        elif op == "D":
            out[ref_segment[i]].dele += 1
        elif op == "I" and last_seg is not None:
            out[last_seg].ins += 1
    return out


def total(counts: dict[int, Counts], keys=None) -> Counts:
    t = Counts()
    for k, c in counts.items():
        if keys is None or k in keys:
            t.add(c)
    return t


def bootstrap_ci(counts: dict[int, Counts], metric: str, groups=None, n_boot: int = 2000, seed: int = 1234) -> tuple[float, float]:
    """Khoảng 95% (phân vị 2,5 và 97,5) bằng cách lấy mẫu lại các đoạn có hoàn lại."""
    keys = [k for k in counts if groups is None or k in groups]
    if not keys:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        t = Counts()
        for _k in keys:
            t.add(counts[rng.choice(keys)])
        vals.append(getattr(t, metric))
    vals = sorted(v for v in vals if v == v)
    if not vals:
        return (float("nan"), float("nan"))
    return (vals[int(0.025 * (len(vals) - 1))], vals[int(0.975 * (len(vals) - 1))])


def paired_bootstrap_diff(a: dict[int, Counts], b: dict[int, Counts], metric: str, n_boot: int = 2000, seed: int = 1234) -> dict:
    """So sánh ghép cặp hai hệ thống trên CÙNG các đoạn (a trừ b). Chênh lệch dương = a tệ hơn b (lỗi cao hơn)."""
    keys = [k for k in a if k in b]
    rng = random.Random(seed)
    diffs = []
    for _ in range(n_boot):
        ta, tb = Counts(), Counts()
        for _k in keys:
            k = rng.choice(keys)
            ta.add(a[k]); tb.add(b[k])
        diffs.append(getattr(ta, metric) - getattr(tb, metric))
    diffs = sorted(d for d in diffs if d == d)
    lo, hi = diffs[int(0.025 * (len(diffs) - 1))], diffs[int(0.975 * (len(diffs) - 1))]
    ta, tb = total({k: a[k] for k in keys}), total({k: b[k] for k in keys})
    point = getattr(ta, metric) - getattr(tb, metric)
    verdict = "không kết luận được" if lo <= 0 <= hi else ("a tệ hơn b" if lo > 0 else "a tốt hơn b")
    return {"metric": metric, "point": point, "ci95": [lo, hi], "verdict": verdict, "n_segments": len(keys)}
