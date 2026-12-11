"""
Bộ chấm STT + dịch của phòng học theo kịch bản đọc (script.json).

Chạy từ thư mục ai-service (đã kích hoạt .venv):

  python scripts/stt_benchmark/run.py sheet                 # in tờ đọc -> scripts/stt_benchmark/READING_SHEET.md
  python scripts/stt_benchmark/run.py text                  # soát bảng sửa thuật ngữ + phương ngữ trên kịch bản (không cần âm thanh)
  python scripts/stt_benchmark/run.py seg <thư mục>         # đo bộ cắt câu: mất tiếng/cắt giữa lời/độ trễ (không cần model)
  python scripts/stt_benchmark/run.py score <âm thanh...>   # chấm bản thu thật

Âm thanh cho `score`:
  - file tên theo mã câu (VI01.wav, MX05.m4a...): chấm từng câu;
  - một hay nhiều file đọc liền cả kịch bản (wav/mp3/m4a/webm, hoặc .pcm16 16 kHz mono): ghép theo thứ tự rồi căn chỉnh
    với kịch bản, câu bỏ qua không đọc chỉ bị tính là thiếu;
  - một thư mục ghi âm của phòng học (transcripts/recordings/<phiên>, bật STT_SAVE_AUDIO=1 khi đọc): ghép các seg_*.wav.
  Âm thanh đi ĐÚNG đường của phòng học: gói 100 ms -> bộ cắt câu -> Whisper -> lọc ảo giác -> bảng sửa.

So sánh cấu hình (mỗi --config là một lượt chấm; 'beam' là beam Whisper, còn lại là biến môi trường):
  score doc.wav --config "hien_tai:" --config "cau_dai:STT_MAX_UTTERANCE_S=8,STT_SILENCE_MS=500" --config "beam1:beam=1"
Thêm --translate để xem bản dịch (chậm hơn, nạp NLLB), --items MX01-MX32 hoặc --cats MIX,DIA_NAM để chấm một phần.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
AI_ROOT = HERE.parents[1]
sys.path.insert(0, str(AI_ROOT))
SR = 16_000


# ----------------------------------------------------------------------------- kịch bản
def load_script(path: Path = HERE / "script.json") -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def select_items(script: dict, items: str | None, cats: str | None) -> list[dict]:
    chosen = script["items"]
    if cats:
        wanted = {c.strip().upper() for c in cats.split(",") if c.strip()}
        chosen = [it for it in chosen if it["cat"] in wanted]
    if items:
        ids = [it["id"] for it in script["items"]]
        keep: set[str] = set()
        for part in items.split(","):
            part = part.strip().upper()
            if "-" in part:
                a, b = part.split("-", 1)
                if a in ids and b in ids:
                    keep |= set(ids[ids.index(a): ids.index(b) + 1])
            elif part:
                keep.add(part)
        chosen = [it for it in chosen if it["id"] in keep]
    return chosen


# ----------------------------------------------------------------------------- chấm chữ
def norm_words(text: str) -> list[str]:
    """Chữ thường, bỏ dấu câu, chuẩn Unicode NFC (giữ dấu tiếng Việt: sai dấu là sai từ)."""
    text = unicodedata.normalize("NFC", text or "").casefold()
    return re.sub(r"[^\w\s]", " ", text).split()


def align(ref: list[str], hyp: list[str]) -> list[tuple[str | None, str | None]]:
    """Căn chỉnh Levenshtein theo từ; trả các cặp (từ chuẩn | None, từ nhận dạng | None)."""
    n, m = len(ref), len(hyp)
    dp = np.zeros((n + 1, m + 1), dtype=np.int32)
    dp[:, 0] = np.arange(n + 1)
    dp[0, :] = np.arange(m + 1)
    for i in range(1, n + 1):
        ri = ref[i - 1]
        row, prev = dp[i], dp[i - 1]
        for j in range(1, m + 1):
            row[j] = min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (ri != hyp[j - 1]))
    pairs: list[tuple[str | None, str | None]] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i, j] == dp[i - 1, j - 1] + (ref[i - 1] != hyp[j - 1]):
            pairs.append((ref[i - 1], hyp[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and dp[i, j] == dp[i - 1, j] + 1:
            pairs.append((ref[i - 1], None))
            i -= 1
        else:
            pairs.append((None, hyp[j - 1]))
            j -= 1
    return pairs[::-1]


def wer(ref: str, hyp: str) -> float:
    r = norm_words(ref)
    pairs = align(r, norm_words(hyp))
    return sum(1 for a, b in pairs if a != b) / max(1, len(r))


def split_hyp_by_item(items: list[dict], hyp_text: str) -> dict[str, str]:
    """Căn cả bản nhận dạng với cả kịch bản, chia phần nhận dạng về từng câu theo vị trí từ chuẩn."""
    ref_words: list[str] = []
    owner: list[str] = []
    for it in items:
        w = norm_words(it["text"])
        ref_words += w
        owner += [it["id"]] * len(w)
    out: dict[str, list[str]] = {it["id"]: [] for it in items}
    k = 0  # vị trí từ chuẩn kế tiếp
    for a, b in align(ref_words, norm_words(hyp_text)):
        cur = owner[min(k, len(owner) - 1)] if owner else None
        if b is not None and cur is not None:
            out[cur].append(b)
        if a is not None:
            k += 1
    return {i: " ".join(w) for i, w in out.items()}


def term_hit(term: str, hyp: str) -> bool:
    t = " ".join(norm_words(term))
    h = " " + " ".join(norm_words(hyp)) + " "
    return bool(t) and (" " + t + " ") in h


# ----------------------------------------------------------------------------- âm thanh
def read_audio(path: Path) -> np.ndarray:
    if path.suffix.lower() == ".pcm16":
        from modules.live_translate.audio_utils import decode_pcm16
        return decode_pcm16(path.read_bytes())
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wf:
            sr, ch, sw = wf.getframerate(), wf.getnchannels(), wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if sw == 2:
            a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            if ch > 1:
                a = a.reshape(-1, ch).mean(axis=1)
            if sr != SR:
                idx = np.linspace(0, a.size - 1, int(a.size * SR / sr))
                a = np.interp(idx, np.arange(a.size), a).astype(np.float32)
            return a
    from modules.live_translate.audio_utils import load_audio_file  # mp3/m4a/webm/ogg/wav lạ: qua ffmpeg
    return load_audio_file(str(path))


def collect_audio(paths: list[str], item_ids: set[str]) -> tuple[str, list[tuple[str, np.ndarray]]]:
    """Trả ('item', [(mã câu, âm thanh)...]) khi file đặt tên theo mã câu, ngược lại ('stream', [('*', âm thanh ghép)])."""
    files: list[Path] = []
    for p in map(Path, paths):
        if p.is_dir():
            files += sorted(p.glob("seg_*.wav")) or sorted(f for f in p.iterdir() if f.is_file())
        else:
            files.append(p)
    if not files:
        raise SystemExit("Không tìm thấy file âm thanh nào.")
    if all(f.stem.upper() in item_ids for f in files):
        return "item", [(f.stem.upper(), read_audio(f)) for f in files]
    gap = np.zeros(int(0.6 * SR), dtype=np.float32)  # ghép các mẩu có khoảng lặng như khi nói
    parts = []
    for f in files:
        parts += [read_audio(f), gap]
    return "stream", [("*", np.concatenate(parts))]


# ----------------------------------------------------------------------------- chạy đường phòng học
@dataclass
class Config:
    name: str
    env: dict[str, str] = field(default_factory=dict)
    beam: int | None = None


def parse_config(spec: str) -> Config:
    name, _, rest = spec.partition(":")
    cfg = Config(name=name.strip() or "cau_hinh")
    for kv in filter(None, (x.strip() for x in rest.split(","))):
        k, _, v = kv.partition("=")
        if k.strip().lower() == "beam":
            cfg.beam = int(v)
        else:
            cfg.env[k.strip()] = v.strip()
    return cfg


class Pipeline:
    def __init__(self, translate: bool) -> None:
        from modules.live_translate.speech_engine import WhisperEngine
        self.engine = WhisperEngine()
        self.engine.load()
        self.default_beam = self.engine.beam_size
        self.translate = translate
        if translate:
            from core.ai import ai_service
            ai_service.load_models(False)
            self.ai = ai_service

    def run(self, cfg: Config, audio: np.ndarray) -> list[dict]:
        """Một lượt như phòng học (chế độ ALL = tự nhận VI/EN). Trả từng câu đã phát: gốc, ngôn ngữ, bản dịch."""
        from modules.live_translate import router as lt
        from modules.live_translate.dialect import normalize_dialect
        from modules.live_translate.segmenter import UtteranceSegmenter
        from modules.live_translate.text_filters import decide_language

        saved = {k: os.environ.get(k) for k in cfg.env}
        os.environ.update(cfg.env)
        self.engine.beam_size = cfg.beam or self.default_beam
        try:
            seg = UtteranceSegmenter()
            chunks: list[np.ndarray] = []
            for i in range(0, audio.size, 1_600):  # gói 100 ms như AudioWorklet
                chunks += seg.feed(audio[i:i + 1_600])
            tail = seg.flush()
            if tail is not None:
                chunks.append(tail)
            out, recent = [], []
            for c in chunks:
                r = self.engine.transcribe(c, None)
                text = lt._clean_verified_stt_text(r, c, recent_texts=recent[-4:]) if r else ""
                if not text:
                    continue
                recent.append(text)
                src = decide_language(text, r.language, r.language_prob)
                tgt = "vi" if src == "en" else "en"
                mt_in = normalize_dialect(text) if src == "vi" else text
                tr = self.ai.transcript_text(mt_in, src, tgt) if self.translate else ""
                out.append({"text": text, "src": src, "mt_in": mt_in, "translation": tr, "sec": c.size / SR})
            return out
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            self.engine.beam_size = self.default_beam


# ----------------------------------------------------------------------------- lệnh
def cmd_sheet(script: dict) -> None:
    lines = ["# Kịch bản đọc thử nhận dạng giọng nói", "",
             "Cách đọc: vào phòng học (giảng viên), chọn **ALL**, bật mic, đọc lần lượt từng câu với giọng tự nhiên, "
             "nghỉ khoảng 1 giây giữa các câu. Câu đọc vấp thì đọc lại cả câu. Bỏ qua câu không đọc được cũng được.",
             "Muốn chấm: đặt `STT_SAVE_AUDIO=1` trong `ai-service/.env` trước khi đọc, rồi chạy "
             "`python scripts/stt_benchmark/run.py score transcripts/recordings/<mã buổi>`.", ""]
    for cat, title in script["categories"].items():
        its = [it for it in script["items"] if it["cat"] == cat]
        if not its:
            continue
        lines += [f"## {title} ({len(its)})", ""]
        lines += [f"- **{it['id']}**  {it['text']}" for it in its]
        lines.append("")
    out = HERE / "READING_SHEET.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Đã ghi {out} ({len(script['items'])} câu)")


def cmd_text(script: dict) -> int:
    """Không cần âm thanh: (1) bảng sửa + phương ngữ KHÔNG được làm hỏng câu chuẩn; (2) phương ngữ được chuẩn hoá tới đâu."""
    from modules.live_translate.dialect import normalize_dialect
    from modules.live_translate.term_fixes import fix_terms

    bad = 0
    print("1) Câu chuẩn bị bảng sửa / phương ngữ thay đổi (phải RỖNG, trừ câu địa phương):")
    for it in script["items"]:
        if it["cat"].startswith("DIA"):
            continue
        for name, fn in (("bảng sửa", fix_terms), ("phương ngữ", normalize_dialect)):
            out = fn(it["text"])
            if out != it["text"]:
                bad += 1
                print(f"   [SAI] {it['id']} {name}: {it['text']}\n         -> {out}")
    if not bad:
        print("   (không có)")
    print("\n2) Chuẩn hoá phương ngữ trước khi dịch (so với câu phổ thông 'std'):")
    total_w = total_e = 0
    for it in script["items"]:
        if "std" not in it:
            continue
        out = normalize_dialect(it["text"])
        r = norm_words(it["std"])
        e = sum(1 for a, b in align(r, norm_words(out)) if a != b)
        total_w, total_e = total_w + len(r), total_e + e
        mark = "OK " if e == 0 else f"{e} từ"
        print(f"   [{mark:>4}] {it['id']} {it['text']}\n          -> {out}" + ("" if e == 0 else f"\n          chuẩn: {it['std']}"))
    print(f"\n   Còn lệch so với câu phổ thông: {total_e}/{total_w} từ ({total_e / max(1, total_w) * 100:.0f}%)."
          f" Câu không địa phương bị sửa nhầm: {bad}.")
    return 1 if bad else 0


def cmd_score(script: dict, args: argparse.Namespace) -> None:
    items = select_items(script, args.items, args.cats)
    if not items:
        raise SystemExit("Không có câu nào khớp --items/--cats.")
    by_id = {it["id"]: it for it in items}
    mode, audios = collect_audio(args.audio, {it["id"] for it in script["items"]})
    if mode == "item":
        audios = [(i, a) for i, a in audios if i in by_id]
        items = [by_id[i] for i, _ in audios]
    configs = [parse_config(c) for c in (args.config or ["hien_tai:"])]
    pipe = Pipeline(args.translate)
    cats = list(dict.fromkeys(it["cat"] for it in items))
    report: list[str] = []
    summary: list[str] = []
    for cfg in configs:
        t0 = time.perf_counter()
        hyp: dict[str, str] = {}
        detail: dict[str, list[dict]] = {}
        if mode == "item":
            for iid, a in audios:
                detail[iid] = pipe.run(cfg, a)
                hyp[iid] = " ".join(u["text"] for u in detail[iid])
        else:
            utts = pipe.run(cfg, audios[0][1])
            hyp = split_hyp_by_item(items, " ".join(u["text"] for u in utts))
            detail = {"*": utts}
        secs = time.perf_counter() - t0
        # điểm theo nhóm (cộng dồn theo số từ chuẩn)
        cat_err = {c: [0, 0] for c in cats}
        term_tot = term_ok = 0
        rows = []
        for it in items:
            r = norm_words(it["text"])
            e = sum(1 for a, b in align(r, norm_words(hyp.get(it["id"], ""))) if a != b)
            cat_err[it["cat"]][0] += e
            cat_err[it["cat"]][1] += len(r)
            missed = [t for t in it.get("terms", []) if not term_hit(t, hyp.get(it["id"], ""))]
            term_tot += len(it.get("terms", []))
            term_ok += len(it.get("terms", [])) - len(missed)
            rows.append((e / max(1, len(r)), it, missed))
        all_e = sum(v[0] for v in cat_err.values())
        all_w = sum(v[1] for v in cat_err.values())
        summary.append(f"{cfg.name:16} | WER {all_e / max(1, all_w) * 100:5.1f}% | thuật ngữ đúng {term_ok}/{term_tot}"
                       f" ({term_ok / max(1, term_tot) * 100:.0f}%) | " +
                       " ".join(f"{c} {v[0] / max(1, v[1]) * 100:.0f}%" for c, v in cat_err.items()) + f" | {secs:.0f}s")
        report += [f"\n{'=' * 100}\nCẤU HÌNH {cfg.name}  env={cfg.env} beam={cfg.beam or pipe.default_beam}\n{'=' * 100}"]
        for w, it, missed in sorted(rows, key=lambda x: -x[0]):
            report.append(f"[{it['id']} {it['cat']}] WER {w * 100:.0f}%" + (f" | sai thuật ngữ: {', '.join(missed)}" if missed else ""))
            report.append(f"   chuẩn : {it['text']}")
            report.append(f"   nghe  : {hyp.get(it['id'], '') or '(trống)'}")
            if args.translate and mode == "item":
                report.append(f"   dịch  : {' '.join(u['translation'] for u in detail[it['id']])}")
        if args.translate and mode == "stream":
            report.append("\n--- Bản dịch theo từng câu đã phát ---")
            report += [f"   [{u['src']}] {u['text']}\n        -> {u['translation']}" for u in detail["*"]]
    head = ["KẾT QUẢ (WER = tỉ lệ từ sai, càng thấp càng tốt)", *summary]
    text = "\n".join(head + report)
    out = Path(args.out) if args.out else HERE / "report.txt"
    out.write_text(text, encoding="utf-8")
    print("\n".join(head))
    print(f"\nBáo cáo chi tiết: {out}")


def _frame_rms(a: np.ndarray, frame: int = 800) -> np.ndarray:
    n = len(a) // frame
    return np.sqrt((a[: n * frame].reshape(n, frame) ** 2).mean(axis=1)) if n else np.zeros(0)


def segment_stats(clips: list[np.ndarray], gap_lo: float, gap_hi: float, noise: float, seed: int = 1) -> dict:
    """Ghép các câu (mỗi file một câu) với khoảng nghỉ ngẫu nhiên, cho qua bộ cắt câu của phòng học, rồi đo:
    mất tiếng nói, số lần cắt giữa lời (không được câu sau gối lại), độ vụn, độ trễ cắt sau cuối câu.
    Không cần model, chạy vài giây."""
    from modules.live_translate.segmenter import UtteranceSegmenter

    rng = np.random.default_rng(seed)
    parts, masks, ends, pos = [], [], [], 0
    for c in clips:
        r = _frame_rms(c)
        if not r.size or r.max() <= 0:
            continue
        idx = np.where(r > max(0.1 * r.max(), 0.004))[0]
        c = c[idx[0] * 800: (idx[-1] + 1) * 800]  # bỏ lặng đầu/cuối của file, khoảng nghỉ do tham số quyết định
        rr = _frame_rms(c)
        gap = np.zeros(int(rng.uniform(gap_lo, gap_hi) * SR), np.float32)
        parts += [c, gap]
        masks += [rr > max(0.1 * rr.max(), 0.004), np.zeros(len(gap) // 800, bool)]
        ends.append(pos + len(c))
        pos += len(c) + len(gap)
    audio = np.concatenate(parts)
    mask = np.zeros(len(audio) // 800 + 1, bool)
    p = 0
    for c, g, m in zip(parts[0::2], parts[1::2], masks[0::2]):
        mask[p // 800: p // 800 + len(m)] = m
        p += len(c) + len(g)
    audio = audio + (rng.normal(size=audio.size) * noise).astype(np.float32)
    seg = UtteranceSegmenter()
    spans: list[tuple[int, int, int]] = []
    for i in range(0, len(audio), 1_600):
        for _, span in zip(seg.feed(audio[i: i + 1_600]), seg.last_spans):
            spans.append((*span, i + 1_600))
    if seg.flush() is not None:
        spans.append((*seg.last_span, len(audio)))
    covered = np.zeros_like(mask)
    for s, e, _ in spans:
        covered[s // 800: (e + 799) // 800] = True
    mid = sum(1 for (s, e, _), (s2, _, _) in zip(spans[:-1], spans[1:])
              if 0 < e // 800 < len(mask) - 1 and mask[e // 800 - 1] and mask[e // 800] and s2 >= e)
    lat = [min(t for s, e, t in spans if s < end <= e + 1_600) - end for end in ends
           if any(s < end <= e + 1_600 for s, e, _ in spans)]
    lens = np.array([(e - s) / SR for s, e, _ in spans])
    return {"cau": len(ends), "doan": len(spans), "mat_tieng_noi_ms": int((mask & ~covered[: len(mask)]).sum() * 50),
            "cat_giua_loi": mid, "doan_duoi_2s": int((lens < 2).sum()), "do_dai_tb_s": round(float(lens.mean()), 2),
            "tre_cat_p50_ms": int(np.median(lat) * 1000 / SR) if lat else -1,
            "tre_cat_p90_ms": int(np.percentile(lat, 90) * 1000 / SR) if lat else -1}


def cmd_seg(script: dict, args: argparse.Namespace) -> None:
    mode, audios = collect_audio(args.audio, {it["id"] for it in script["items"]})
    if mode != "item":
        raise SystemExit("Lệnh seg cần mỗi câu một file đặt tên theo mã câu (VI01.wav...), ví dụ thư mục tts_audio.")
    clips = [a for _, a in audios]
    for name, (lo, hi, noise) in {"nghỉ bình thường 0.3-0.7 s": (0.3, 0.7, 0.003),
                                  "nói sát 0.12-0.3 s": (0.12, 0.3, 0.003),
                                  "phòng ồn 0.2-0.5 s": (0.2, 0.5, 0.02)}.items():
        print(f"{name:28} {segment_stats(clips, lo, hi, noise)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sheet", help="in tờ đọc READING_SHEET.md")
    sub.add_parser("text", help="soát bảng sửa + phương ngữ trên kịch bản")
    sg = sub.add_parser("seg", help="đo bộ cắt câu (mất tiếng, cắt giữa lời, độ trễ) - không cần model")
    sg.add_argument("audio", nargs="+")
    sc = sub.add_parser("score", help="chấm bản thu")
    sc.add_argument("audio", nargs="+")
    sc.add_argument("--config", action="append", help='"ten:KEY=V,beam=4" (lặp lại để so sánh)')
    sc.add_argument("--items", help="vd. VI01-VI18,MX05")
    sc.add_argument("--cats", help="vd. MIX,DIA_NAM")
    sc.add_argument("--translate", action="store_true")
    sc.add_argument("--out")
    args = ap.parse_args()
    script = load_script()
    if args.cmd == "sheet":
        cmd_sheet(script)
    elif args.cmd == "text":
        raise SystemExit(cmd_text(script))
    elif args.cmd == "seg":
        cmd_seg(script, args)
    else:
        cmd_score(script, args)


if __name__ == "__main__":
    main()
