"""Dịch NLLB-200 (tools/ai_service.py) với tokenizer/model giả: kiểm tham số gọi, khoá, chế độ chỉ STT."""

from __future__ import annotations

import sys
import threading
import types

import pytest
import torch

from modules.live_translate.tools import ai_service as mod
from modules.live_translate.tools.ai_service import AiService, TranslationUnavailable


class FakeBatch(dict):
    def to(self, device):
        self["device"] = device
        return self


class FakeTokenizer:
    def __init__(self):
        self.src_lang = None
        self.calls: list[dict] = []
        self.lang_ids = {"eng_Latn": 101, "vie_Latn": 102}

    def __call__(self, text, return_tensors=None, truncation=False, max_length=None):
        self.calls.append({"text": text, "src_lang": self.src_lang, "truncation": truncation, "max_length": max_length})
        n = min(len(text.split()), max_length or 10_000)
        return FakeBatch(input_ids=torch.ones((1, n), dtype=torch.long))

    def convert_tokens_to_ids(self, token):
        return self.lang_ids[token]

    def batch_decode(self, generated, skip_special_tokens=True):
        return [f"  {generated['text']}  "]


class FakeModel:
    def __init__(self, lock=None):
        self.kwargs: list[dict] = []
        self.lock = lock
        self.lock_held = []

    def generate(self, **kw):
        if self.lock is not None:
            self.lock_held.append(self.lock.locked())
        self.kwargs.append(kw)
        return {"text": "translated <" + {101: "en", 102: "vi"}[kw["forced_bos_token_id"]] + ">"}


def _loaded():
    svc = AiService()
    svc.nllb_tokenizer = FakeTokenizer()
    svc.nllb_model = FakeModel(svc.model_lock)
    return svc


def test_translate_sets_source_and_forced_target_and_strips():
    svc = _loaded()
    out = svc.transcript_text("Xin chào cả lớp hôm nay", "vi", "en")
    assert out == "translated <en>"
    assert svc.nllb_tokenizer.calls[-1]["src_lang"] == "vie_Latn"
    kw = svc.nllb_model.kwargs[-1]
    assert kw["forced_bos_token_id"] == 101 and kw["num_beams"] == 1 and kw["do_sample"] is False
    assert kw["no_repeat_ngram_size"] == 3 and kw["max_new_tokens"] == 80  # câu ngắn: sàn 80 token
    assert svc.nllb_model.lock_held == [True]  # model dùng chung giữa các phòng: luôn gọi trong khoá

    svc.transcript_text("Hello everyone", "en", "vi")
    assert svc.nllb_tokenizer.calls[-1]["src_lang"] == "eng_Latn"
    assert svc.nllb_model.kwargs[-1]["forced_bos_token_id"] == 102


def test_long_input_is_truncated_and_output_budget_capped():
    svc = _loaded()
    svc.transcript_text("từ " * 2000, "vi", "en")
    assert svc.nllb_tokenizer.calls[-1]["truncation"] is True and svc.nllb_tokenizer.calls[-1]["max_length"] == 512
    assert svc.nllb_model.kwargs[-1]["max_new_tokens"] == 256


def test_blank_unsupported_and_not_loaded():
    svc = AiService()
    assert svc.transcript_text("   ", "vi", "en") == ""
    with pytest.raises(ValueError):
        svc.transcript_text("bonjour", "fr", "en")
    with pytest.raises(TranslationUnavailable):  # AI_REQUIRE_NLLB=0: router vẫn phát phụ đề gốc
        svc.transcript_text("Xin chào", "vi", "en")


def test_concurrent_calls_are_serialised():
    svc = _loaded()
    active, peak = [0], [0]
    gate = threading.Lock()
    original = svc.nllb_model.generate

    def slow_generate(**kw):
        with gate:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        threading.Event().wait(0.02)
        with gate:
            active[0] -= 1
        return original(**kw)

    svc.nllb_model.generate = slow_generate
    threads = [threading.Thread(target=svc.transcript_text, args=("Xin chào", "vi", "en")) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak[0] == 1 and len(svc.nllb_model.kwargs) == 6


def test_load_models_falls_back_to_hub_id_and_is_idempotent(monkeypatch):
    loaded: list[tuple] = []

    class FakeAutoModel:
        @staticmethod
        def from_pretrained(source, **kw):
            loaded.append((source, kw["torch_dtype"]))
            model = FakeModel()
            model.to = lambda device: model
            model.eval = lambda: None
            return model

    class FakeAutoTokenizer:
        @staticmethod
        def from_pretrained(source):
            return FakeTokenizer()

    def offline(repo_id, local_files_only=False):
        raise mod.LocalEntryNotFoundError("not cached")

    fake_transformers = types.SimpleNamespace(AutoModelForSeq2SeqLM=FakeAutoModel, AutoTokenizer=FakeAutoTokenizer)
    monkeypatch.setitem(sys.modules, "transformers", fake_transformers)
    monkeypatch.setattr(mod, "snapshot_download", offline)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    svc = AiService()
    svc.load_models()
    svc.load_models()
    assert loaded == [("facebook/nllb-200-distilled-600M", torch.float32)]  # CPU: fp32, nạp đúng một lần
    assert svc.device == "cpu" and svc.nllb_model is not None
    assert svc.transcript_text("Xin chào", "vi", "en") == "translated <en>"
