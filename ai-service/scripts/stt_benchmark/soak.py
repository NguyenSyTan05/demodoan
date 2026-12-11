"""
Chạy kiểm thử STT liên tục (không nạp Whisper -> nhẹ RAM). Mỗi vòng:
  1) pytest modules/live_translate
  2) fuzz bộ cắt câu: luồng âm thanh ngẫu nhiên (nói nhanh/chậm, to/nhỏ, ồn, tiếng gõ, DC, gói lẻ) và kiểm tra bất biến
  3) fuzz văn bản: câu ghép ngẫu nhiên từ kịch bản + phụ đề thật qua bộ lọc / bảng sửa / phương ngữ

Chạy từ ai-service:  python scripts/stt_benchmark/soak.py --hours 2 --log soak.jsonl
Mỗi vòng ghi một dòng JSON; lỗi ghi kèm seed để chạy lại đúng trường hợp: --seed <n> --rounds 1
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
AI_ROOT = HERE.parents[1]
sys.path.insert(0, str(AI_ROOT))

from modules.live_translate.dialect import normalize_dialect  # noqa: E402
from modules.live_translate.segmenter import FRAME_SAMPLES, SAMPLE_RATE, UtteranceSegmenter  # noqa: E402
from modules.live_translate.term_fixes import fix_terms  # noqa: E402
from modules.live_translate.text_filters import decide_language, verify_and_clean_stt  # noqa: E402

SR = SAMPLE_RATE


# ----------------------------------------------------------------------------- âm thanh ngẫu nhiên
def random_stream(rng: np.random.Generator, seconds: float) -> tuple[np.ndarray, np.ndarray]:
    """Trả (âm thanh, mặt nạ mẫu 'chắc chắn là lời nói')."""
    noise = float(rng.choice([0.0005, 0.002, 0.005, 0.012, 0.025, 0.045]))
    level = float(rng.choice([0.03, 0.08, 0.18, 0.35]))  # giọng nhỏ .. to
    parts, sure = [], []
    total = 0
    while total < seconds * SR:
        kind = rng.random()
        if kind < 0.70:  # một cụm lời: nhiều âm tiết liền, khe giữa âm tiết nhỏ
            for _ in range(int(rng.integers(2, 25))):
                n = int(rng.uniform(0.08, 0.30) * SR)
                amp = level * rng.uniform(0.6, 1.4)
                syl = (rng.normal(size=n) * amp).astype(np.float32)
                syl *= np.hanning(n).astype(np.float32) ** 0.3  # lên/xuống mềm như âm tiết thật
                parts.append(syl)
                sure.append(np.abs(syl) > max(1.5 * amp, 6 * noise))
                gap = int(rng.uniform(0.0, 0.09) * SR)
                g = (rng.normal(size=gap) * level * 0.08).astype(np.float32)
                parts.append(g)
                sure.append(np.zeros(gap, bool))
                total += n + gap
        elif kind < 0.93:  # khoảng nghỉ
            n = int(rng.choice([rng.uniform(0.03, 0.2), rng.uniform(0.2, 0.6), rng.uniform(0.6, 2.5)]) * SR)
            parts.append(np.zeros(n, np.float32))
            sure.append(np.zeros(n, bool))
            total += n
        else:  # tiếng gõ / click ngắn
            n = int(rng.uniform(0.005, 0.04) * SR)
            parts.append((rng.normal(size=n) * rng.uniform(0.1, 0.6)).astype(np.float32))
            sure.append(np.zeros(n, bool))
            total += n
    audio = np.concatenate(parts)
    audio += (rng.normal(size=audio.size) * noise).astype(np.float32)
    if rng.random() < 0.2:
        audio += np.float32(rng.uniform(-0.05, 0.05))  # lệch DC
    if rng.random() < 0.2:
        audio = np.clip(audio, -0.6, 0.6)  # méo do mic quá tải
    return audio.astype(np.float32), np.concatenate(sure)


def run_segmenter(audio: np.ndarray, chunk_sizes: list[int], rng: np.random.Generator, max_s: float | None):
    seg = UtteranceSegmenter(max_utterance_s=max_s)
    out: list[tuple[np.ndarray, tuple[int, int]]] = []
    i = 0
    while i < len(audio):
        n = int(rng.choice(chunk_sizes))
        for u, span in zip(seg.feed(audio[i: i + n]), seg.last_spans):
            out.append((u, span))
        assert len(seg._frames) * FRAME_SAMPLES <= seg.max_samples + FRAME_SAMPLES, "câu đang gom vượt giới hạn"
        assert len(seg._pre_roll) <= seg.pre_roll_frames
        i += n
    tail = seg.flush()
    if tail is not None:
        out.append((tail, seg.last_span))
    return seg, out


def check_segmenter(seed: int) -> dict:
    rng = np.random.default_rng(seed)
    audio, sure = random_stream(rng, float(rng.uniform(20, 90)))
    max_s = [None, 3.0, 4.5, 8.0][int(rng.integers(4))] if rng.random() < 0.5 else None
    seg, out = run_segmenter(audio, [FRAME_SAMPLES, 1_600, 700, 333, 4_096, 12_345], rng, max_s)
    covered = np.zeros(audio.size, bool)
    prev_end = 0
    for u, (s, e) in out:
        assert np.array_equal(audio[s:e], u), "last_span không khớp âm thanh xuất ra"
        assert e - s <= seg.max_samples + FRAME_SAMPLES, f"câu dài {(e - s) / SR:.2f}s vượt giới hạn"
        # chỉ được gối phần đệm lặng (<= pre-roll), không được lặp lời nói của câu trước
        assert s >= prev_end - seg.pre_roll_frames * FRAME_SAMPLES, "gối quá pre-roll"
        prev_end = max(prev_end, e)
        covered[s:e] = True
    lost = int((sure & ~covered).sum())
    # Lời nói chắc chắn chỉ được phép rơi khi bộ lọc coi cả đoạn là ồn đều (phòng rất ồn + giọng rất nhỏ)
    lost_ratio = lost / max(1, int(sure.sum()))
    # Cùng âm thanh, gói kích thước khác -> kết quả giống hệt (không phụ thuộc mạng chia gói thế nào)
    _, out2 = run_segmenter(audio, [FRAME_SAMPLES], np.random.default_rng(0), max_s)
    same = [sp for _, sp in out] == [sp for _, sp in out2]
    assert same, "kết quả phụ thuộc kích thước gói"
    return {"seconds": round(audio.size / SR, 1), "utterances": len(out), "lost_sure_ratio": round(lost_ratio, 4)}


# ----------------------------------------------------------------------------- văn bản ngẫu nhiên
def load_sentences() -> list[str]:
    items = json.loads((HERE / "script.json").read_text(encoding="utf-8"))["items"]
    lines = [it["text"] for it in items]
    for f in (AI_ROOT / "transcripts").glob("*.txt"):
        if f.name.startswith("classroom_eval"):
            continue
        for raw in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"\[[\d:]+\] \((VI|EN)\) (.+)", raw.strip())
            if m:
                lines.append(m.group(2))
    return lines


def check_text(seed: int, script_items: list[dict], pool: list[str]) -> dict:
    rng = np.random.default_rng(seed)
    n = 0
    for _ in range(400):
        parts = [pool[int(rng.integers(len(pool)))] for _ in range(int(rng.integers(1, 4)))]
        text = " ".join(parts)
        if rng.random() < 0.3:
            text = text.lower()
        if rng.random() < 0.2:
            text = re.sub(r"[.,?!]", "", text)
        for fn in (fix_terms, normalize_dialect):
            once = fn(text)
            assert fn(once) == once, f"{fn.__name__} không ổn định khi chạy lại: {text!r} -> {once!r} -> {fn(once)!r}"
        lang = decide_language(text, str(rng.choice(["vi", "en"])), float(rng.uniform(0.3, 1.0)))
        assert lang in ("vi", "en")
        verify_and_clean_stt(
            SimpleNamespace(text=text, no_speech_prob=float(rng.uniform(0, 0.9)), avg_logprob=float(rng.uniform(-1.5, 0)),
                            language=lang, language_prob=0.9),
            rms=float(rng.uniform(0, 0.1)), recent_texts=[pool[int(rng.integers(len(pool)))] for _ in range(3)])
        n += 1
    # Câu chuẩn của kịch bản ghép đôi, Whisper chắc chắn: không bao giờ bị bộ lọc vứt
    for _ in range(100):
        a, b = (script_items[int(rng.integers(len(script_items)))]["text"] for _ in range(2))
        text = f"{a} {b}"
        res = SimpleNamespace(text=text, no_speech_prob=0.02, avg_logprob=-0.2, language="vi", language_prob=0.95)
        assert verify_and_clean_stt(res, rms=0.05), f"bộ lọc vứt câu thật: {text!r}"
        n += 1
    return {"texts": n}


# ----------------------------------------------------------------------------- vòng lặp
def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=2.0)
    ap.add_argument("--rounds", type=int, default=0, help="0 = theo --hours")
    ap.add_argument("--seed", type=int, default=int(time.time()) % 100_000)
    ap.add_argument("--log", default=str(HERE / "soak.jsonl"))
    ap.add_argument("--pytest-every", type=int, default=5, help="chạy pytest mỗi N vòng")
    args = ap.parse_args()
    script_items = json.loads((HERE / "script.json").read_text(encoding="utf-8"))["items"]
    pool = load_sentences()
    deadline = time.time() + args.hours * 3600
    log = open(args.log, "a", encoding="utf-8")
    rnd = 0
    fails = 0
    while (args.rounds and rnd < args.rounds) or (not args.rounds and time.time() < deadline):
        rnd += 1
        seed = args.seed + rnd
        row: dict = {"round": rnd, "seed": seed, "time": time.strftime("%H:%M:%S")}
        t0 = time.perf_counter()
        for name, fn in (("segmenter", lambda: check_segmenter(seed)),
                         ("text", lambda: check_text(seed, script_items, pool))):
            try:
                row[name] = fn()
            except Exception as exc:  # ghi lại, chạy tiếp
                fails += 1
                row[name] = {"FAIL": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc(limit=3)}
        if args.pytest_every and rnd % args.pytest_every == 1:
            p = subprocess.run([sys.executable, "-m", "pytest", "modules/live_translate", "-q", "-p", "no:cacheprovider"],
                               cwd=AI_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
            summary = (p.stdout.strip().splitlines() or [""])[-1]
            row["pytest"] = summary
            if p.returncode:
                fails += 1
                row["pytest_fail"] = [ln for ln in p.stdout.splitlines() if ln.startswith("FAILED")][:10]
        row["sec"] = round(time.perf_counter() - t0, 1)
        row["fails_total"] = fails
        log.write(json.dumps(row, ensure_ascii=False) + "\n")
        log.flush()
    log.write(json.dumps({"done": True, "rounds": rnd, "fails_total": fails}) + "\n")
    log.close()
    print(f"Xong {rnd} vòng, lỗi: {fails}. Nhật ký: {args.log}")


if __name__ == "__main__":
    main()
