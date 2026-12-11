"""Chọn thiết bị và nạp model Whisper (speech_engine) với WhisperModel/ctranslate2 giả; cảnh báo NLLB chạy CPU."""

from __future__ import annotations

import sys
import types

import pytest

from core.lifespan import nllb_cpu_warning
from modules.live_translate import speech_engine as se


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(se, "_cuda_failed", False)
    for name in ("WHISPER_DEVICE", "WHISPER_COMPUTE_TYPE", "WHISPER_PRELOAD_EN", "STT_PRE_VAD"):
        monkeypatch.delenv(name, raising=False)


def _fake_ct2(monkeypatch, gpus: int, cublas: bool = True):
    monkeypatch.setitem(sys.modules, "ctranslate2", types.SimpleNamespace(get_cuda_device_count=lambda: gpus))
    monkeypatch.setattr(se, "_has_cublas12", lambda: cublas)


def _fake_whisper(monkeypatch, fail: set[tuple[str, str]] = frozenset()):
    made: list[tuple[str, str, str]] = []

    class FakeWhisperModel:
        def __init__(self, source, device, compute_type, cpu_threads, num_workers):
            made.append((source, device, compute_type))
            if (device, compute_type) in fail:
                raise RuntimeError(f"{device}/{compute_type} hỏng")
            self.device = device

        def transcribe(self, audio, **kw):
            return iter(()), None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeWhisperModel))
    return made


def test_device_order_turbo_small_cpu_and_forced(monkeypatch):
    _fake_ct2(monkeypatch, gpus=1)
    eng = se.WhisperEngine(device="auto")
    assert eng._device_candidates("x/faster-whisper-large-v3-turbo") == [
        ("cuda", "int8_float16"), ("cuda", "float16"), ("cpu", "int8")]
    assert eng._device_candidates("whisper-small-classroom")[0] == ("cuda", "float16")

    monkeypatch.setenv("WHISPER_COMPUTE_TYPE", "int8")
    assert eng._device_candidates("turbo")[0] == ("cuda", "int8")
    monkeypatch.setenv("WHISPER_COMPUTE_TYPE", "bogus")  # giá trị lạ bị bỏ qua
    assert eng._device_candidates("turbo")[0] == ("cuda", "int8_float16")


@pytest.mark.parametrize("gpus,cublas,device", [(0, True, "auto"), (1, False, "auto"), (1, True, "cpu")])
def test_cpu_only_when_no_gpu_no_cublas_or_cpu_requested(monkeypatch, gpus, cublas, device):
    _fake_ct2(monkeypatch, gpus=gpus, cublas=cublas)
    assert se.WhisperEngine(device=device)._device_candidates("turbo") == [("cpu", "int8")]


def test_load_falls_back_through_candidates_and_marks_cuda_failed(monkeypatch):
    _fake_ct2(monkeypatch, gpus=1)
    made = _fake_whisper(monkeypatch, fail={("cuda", "int8_float16"), ("cuda", "float16")})
    eng = se.WhisperEngine(device="auto")
    model, device, ct = eng._load_ct2_model("turbo", probe_lang="vi")
    assert (device, ct) == ("cpu", "int8") and [m[1:] for m in made] == [
        ("cuda", "int8_float16"), ("cuda", "float16"), ("cpu", "int8")]
    assert se._cuda_failed is True
    assert eng._device_candidates("turbo") == [("cpu", "int8")]  # không thử lại CUDA hỏng ở lần nạp sau


def test_load_raises_when_every_device_fails(monkeypatch):
    _fake_ct2(monkeypatch, gpus=0)
    _fake_whisper(monkeypatch, fail={("cpu", "int8")})
    with pytest.raises(RuntimeError, match="Không nạp được"):
        se.WhisperEngine(device="auto")._load_ct2_model("turbo", probe_lang="vi")


def test_load_on_gpu_preloads_en_unless_disabled(monkeypatch):
    _fake_ct2(monkeypatch, gpus=1)
    _fake_whisper(monkeypatch)
    monkeypatch.setenv("STT_PRE_VAD", "0")
    eng = se.WhisperEngine(device="auto")
    monkeypatch.setattr(eng, "_resolve_source", lambda: "deepdml/faster-whisper-large-v3-turbo-ct2")
    eng.load()
    assert (eng.device, eng.compute_type) == ("cuda", "int8_float16")
    assert eng.en_model is eng.model  # turbo đa ngôn ngữ: không nạp model EN thứ hai

    monkeypatch.setenv("WHISPER_PRELOAD_EN", "0")
    eng2 = se.WhisperEngine(device="auto")
    monkeypatch.setattr(eng2, "_resolve_source", lambda: "turbo")
    eng2.load()
    assert eng2.en_model is None


def test_nllb_cpu_warning():
    assert nllb_cpu_warning("cuda", "cpu", True)
    assert nllb_cpu_warning("cuda", "cuda", True) is None
    assert nllb_cpu_warning("cpu", "cpu", True) is None  # máy không GPU: không cảnh báo thừa
    assert nllb_cpu_warning("cuda", "cpu", False) is None  # NLLB chưa nạp: đã có log khác
