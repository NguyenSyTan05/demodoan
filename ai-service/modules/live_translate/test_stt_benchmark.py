"""Tests cho công cụ chấm STT theo kịch bản (scripts/stt_benchmark/run.py): căn chỉnh, chia theo câu, kịch bản hợp lệ."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_RUN = Path(__file__).resolve().parents[2] / "scripts" / "stt_benchmark" / "run.py"
_spec = importlib.util.spec_from_file_location("stt_benchmark_run", _RUN)
bench = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = bench  # @dataclass trong run.py cần module đã đăng ký
_spec.loader.exec_module(bench)


def test_wer_keeps_vietnamese_tones():
    assert bench.wer("Xử lý sự cố.", "xử lý sự cố") == 0          # hoa thường, dấu câu: không tính
    assert bench.wer("xử lý sự cố", "sử lý sự cố") == pytest.approx(0.25)  # sai một âm đầu = sai một từ
    assert bench.wer("nghĩ kỹ", "nghỉ kỹ") == pytest.approx(0.5)            # sai dấu = sai từ


def test_split_stream_by_item_with_skips_and_insertions():
    items = [{"id": "A", "text": "xin chào cả lớp"}, {"id": "B", "text": "hôm nay học mạng"},
             {"id": "C", "text": "deploy backend lên server"}]
    # B bị đọc sót hẳn; C có thêm một từ thừa và một từ sai
    out = bench.split_hyp_by_item(items, "xin chào cả lớp ờ deploy backhand lên server")
    assert out["A"] == "xin chào cả lớp"
    assert out["B"] in ("", "ờ")                      # câu bị sót: không "ăn" chữ của câu sau
    assert out["C"] == "deploy backhand lên server"


def test_term_hit_whole_words():
    assert bench.term_hit("pull request", "tạo Pull-Request nhé")
    assert not bench.term_hit("API", "rapid")
    assert bench.term_hit("JSON", "trả về JSON.")


def test_config_parse():
    cfg = bench.parse_config("cau_dai:STT_MAX_UTTERANCE_S=8,beam=2")
    assert cfg.name == "cau_dai" and cfg.beam == 2 and cfg.env == {"STT_MAX_UTTERANCE_S": "8"}
    assert bench.parse_config("hien_tai:").env == {}


def test_script_is_valid():
    script = bench.load_script()
    ids = [it["id"] for it in script["items"]]
    assert len(ids) == len(set(ids)) >= 100
    assert all(it["cat"] in script["categories"] for it in script["items"])
    for it in script["items"]:
        assert it["text"].strip()
        for t in it.get("terms", []):  # thuật ngữ phải nằm trong chính câu chuẩn
            assert bench.term_hit(t, it["text"]), (it["id"], t)
        if it["cat"].startswith("DIA"):
            assert it.get("std"), it["id"]


def test_text_audit_has_no_false_corrections(capsys):
    """Bảng sửa thuật ngữ + phương ngữ không được đổi chữ nào trong các câu chuẩn của kịch bản."""
    assert bench.cmd_text(bench.load_script()) == 0
