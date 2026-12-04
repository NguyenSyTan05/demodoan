"""Test công cụ đo bằng ví dụ tính tay (AC-06). Chạy: python -m pytest tools/stt_eval -q"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from metrics import Counts, align, bootstrap_ci, count_by_segment, normalize, paired_bootstrap_diff, total


def _wer(ref, hyp):
    seg = [0] * len(normalize(ref))
    return total(count_by_segment(normalize(ref), normalize(hyp), seg))


def test_normalize():
    assert normalize("Um, Hello [laughs] world (noise)!") == ["hello", "world"]
    assert normalize("Xin chào, các bạn.") == ["xin", "chào", "các", "bạn"]   # giữ dấu thanh
    assert normalize("don't  stop") == ["don't", "stop"]
    assert normalize("") == []


def test_perfect():
    c = _wer("the cat sat", "the cat sat")
    assert (c.n, c.sub, c.dele, c.ins) == (3, 0, 0, 0) and c.wer == 0


def test_one_substitution():          # tính tay: 1 thay / 3 từ
    c = _wer("the cat sat", "the dog sat")
    assert (c.sub, c.dele, c.ins) == (1, 0, 0) and math.isclose(c.wer, 1 / 3)


def test_one_deletion():              # tính tay: bỏ sót 1 / 4 từ
    c = _wer("one two three four", "one two four")
    assert (c.sub, c.dele, c.ins) == (0, 1, 0) and math.isclose(c.del_rate, 0.25)


def test_one_insertion():             # tính tay: chèn thừa 1 / 2 từ
    c = _wer("hello world", "hello big world")
    assert (c.sub, c.dele, c.ins) == (0, 0, 1) and math.isclose(c.ins_rate, 0.5)


def test_empty_hypothesis_is_all_deletions():
    c = _wer("a b c d", "")
    assert (c.sub, c.dele, c.ins) == (0, 4, 0) and c.wer == 1.0


def test_empty_reference_has_no_rate():
    ref, hyp = [], ["x"]
    assert align(ref, hyp) == [("I", None, 0)]
    assert math.isnan(Counts().wer)


def test_vietnamese_diacritics_matter():
    c = _wer("xin chào các bạn", "xin chao các bạn")      # mất dấu = thay thế
    assert c.sub == 1 and c.dele == 0


def test_attribution_to_segments():
    ref = normalize("alpha beta gamma delta")
    hyp = normalize("alpha gamma delta delta")             # beta bỏ sót? -> beta bị thay hoặc bỏ; tổng lỗi phải = 2 hoặc ít hơn
    seg = [0, 0, 1, 1]
    per = count_by_segment(ref, hyp, seg)
    t = total(per)
    assert t.n == 4 and per[0].n == 2 and per[1].n == 2
    assert t.sub + t.dele + t.ins == 2


def test_bootstrap_deterministic_and_ordered():
    per = {i: Counts(n=10, dele=i % 3) for i in range(12)}
    a = bootstrap_ci(per, "del_rate", seed=7)
    b = bootstrap_ci(per, "del_rate", seed=7)
    assert a == b and a[0] <= a[1]


def test_paired_diff_detects_clear_difference():
    a = {i: Counts(n=10, dele=3) for i in range(30)}
    b = {i: Counts(n=10, dele=1) for i in range(30)}
    r = paired_bootstrap_diff(a, b, "del_rate")
    assert r["verdict"] == "a tệ hơn b" and r["point"] > 0
    same = paired_bootstrap_diff(a, a, "del_rate")
    assert same["verdict"] == "không kết luận được"
