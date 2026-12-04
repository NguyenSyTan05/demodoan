"""Đo baseline: chạy ĐÚNG đường mã STT trực tiếp (iter_utterances -> WhisperEngine.transcribe -> verify_and_clean_stt),
không qua mạng, không dịch. Ghi kết quả thật vào <data>/results. Không sửa mã ứng dụng.

  python tools/stt_eval/run_eval.py --data D:/NCKH_DEmmm/Spec_Driven_Dev/stt_data --tag baseline
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "ai-service"))

from ingest import parse_transcript, reference  # noqa: E402
from metrics import Counts, bootstrap_ci, count_by_segment, normalize, total  # noqa: E402


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_audio(path: str, start: float, end: float) -> np.ndarray:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(end - start), "-i", path,
                        "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""


def gpu_info() -> str:
    try:
        return subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
                              capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--tag", default="baseline")
    ap.add_argument("--review", default="review.json", help="tên file danh sách đoạn đã soát trong <data>/bo_do")
    ap.add_argument("--model-dir", default=os.path.join(ROOT, "ai-service", "trained_models", "stt", "whisper-large-v3-turbo-ct2"))
    args = ap.parse_args()

    from modules.live_translate.segmenter import iter_utterances
    from modules.live_translate.speech_engine import WhisperEngine
    from modules.live_translate.text_filters import verify_and_clean_stt

    review = json.load(open(os.path.join(args.data, "bo_do", args.review), encoding="utf8"))
    engine = WhisperEngine()
    t0 = time.time()
    engine.load()
    load_s = time.time() - t0
    min_rms = float(os.getenv("STT_FILLER_MIN_RMS", "0.02"))

    all_counts: dict[int, Counts] = {}
    seg_group: dict[int, str] = {}
    files_report, hyp_dump, next_id = [], {}, 0
    for item in review["files"]:
        audio_path = os.path.join(args.data, "bo_do", item["audio"])
        segs = parse_transcript(os.path.join(args.data, "bo_do", item["transcript"]))
        ref, owner = reference(segs)
        hyp_words: list[str] = []
        recent: list[str] = []
        utt_count = 0
        proc_s = 0.0
        for a, b in item["reviewed_ranges_s"]:
            audio = load_audio(audio_path, a, b)
            for utt in iter_utterances(audio):
                utt_count += 1
                t1 = time.time()
                res = engine.transcribe(utt, None)
                proc_s += time.time() - t1
                rms = float(np.sqrt(np.mean(np.square(utt)))) if utt.size else 0.0
                text = verify_and_clean_stt(res, rms=rms, forced_lang=None, recent_texts=recent[-4:], min_filler_rms=min_rms)
                if text:
                    recent.append(text)
                    hyp_words.extend(normalize(text))
        per = count_by_segment(ref, hyp_words, owner)
        for sid, c in per.items():
            gid = next_id + sid
            all_counts[gid] = c
            seg_group[gid] = segs[sid].group
        next_id += len(segs)
        tot = total(per)
        files_report.append({"audio": item["audio"], "audio_sha256": sha256(audio_path), "transcript": item["transcript"],
                             "reviewed_ranges_s": item["reviewed_ranges_s"], "n_segments": len(segs), "n_utterances_cut": utt_count,
                             "stt_seconds": round(proc_s, 2), **tot.as_dict()})
        hyp_dump[item["audio"]] = " ".join(hyp_words)

    def block(keys):
        keys = set(keys)
        t = total(all_counts, keys)
        out = t.as_dict()
        for m in ("wer", "del_rate", "sub_rate", "ins_rate"):
            lo, hi = bootstrap_ci(all_counts, m, groups=keys)
            out[m + "_ci95"] = [lo, hi]
        out["n_segments"] = len(keys)
        return out

    groups = {g: block([k for k, v in seg_group.items() if v == g]) for g in sorted(set(seg_group.values()))}
    model_bin = os.path.join(args.model_dir, "model.bin")
    report = {
        "tag": args.tag, "date": dt.datetime.now().isoformat(timespec="seconds"), "commit": git_commit(),
        "gpu": gpu_info(), "python": platform.python_version(),
        "model_dir": args.model_dir, "model_bin_sha256": sha256(model_bin) if os.path.exists(model_bin) else None,
        "pipeline": "iter_utterances -> WhisperEngine.transcribe(language=auto) -> verify_and_clean_stt (không dịch, không qua mạng)",
        "normalization": "NFC, chữ thường, bỏ [..] và (..), bỏ dấu câu, bỏ từ đệm (um, uh, hmm...), giữ dấu tiếng Việt",
        "reference_note": review.get("attestation"), "model_load_seconds": round(load_s, 2),
        "overall": block(all_counts.keys()), "by_group": groups, "files": files_report,
        "not_measured": ["nhóm thuật ngữ (chưa có danh sách thuật ngữ)", "độ trễ", "hotwords (chưa có PDF slide)"],
    }
    outdir = os.path.join(args.data, "results")
    os.makedirs(outdir, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    base = os.path.join(outdir, f"{args.tag}-{stamp}")
    json.dump(report, open(base + ".json", "w", encoding="utf8"), ensure_ascii=False, indent=2)
    json.dump(hyp_dump, open(base + ".hyp.json", "w", encoding="utf8"), ensure_ascii=False, indent=2)
    json.dump({"per_segment": {str(k): v.as_dict() for k, v in all_counts.items()}, "segment_group": {str(k): v for k, v in seg_group.items()}},
              open(base + ".segments.json", "w", encoding="utf8"), ensure_ascii=False)
    print(json.dumps({k: report[k] for k in ("overall", "by_group")}, ensure_ascii=False, indent=2))
    print("saved", base + ".json")


if __name__ == "__main__":
    main()
