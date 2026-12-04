"""Tạo bảng kiểm cho người nghe: đoạn nào model bỏ sót nhiều, kèm lời chuẩn, lời model nghe được, và đoạn âm thanh ngắn để nghe lại.
Chỉ đọc kết quả baseline đã có (không chạy lại model). Ghi vào <data>/results, ngoài Git.

  python tools/stt_eval/review_sheet.py --data D:/NCKH_DEmmm/Spec_Driven_Dev/stt_data --hyp <baseline-....hyp.json>
"""
import argparse, csv, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ingest import parse_transcript, reference
from metrics import align


def mmss(s): return f"{int(s)//60:02d}:{int(s)%60:02d}"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--hyp", required=True)
    ap.add_argument("--top", type=int, default=30); a = ap.parse_args()
    review = json.load(open(os.path.join(a.data, "bo_do", "review.json"), encoding="utf8"))
    hyp_all = json.load(open(a.hyp, encoding="utf8"))
    rows = []
    for item in review["files"]:
        segs = parse_transcript(os.path.join(a.data, "bo_do", item["transcript"]))
        ref, owner = reference(segs)
        hyp = hyp_all[item["audio"]].split()
        heard = {s.index: [] for s in segs}; missing = {s.index: [] for s in segs}; last = segs[0].index if segs else None
        for op, i, j in align(ref, hyp):
            if i is not None: last = owner[i]
            if op in ("C", "S"): heard[owner[i]].append(hyp[j])
            elif op == "D": missing[owner[i]].append(ref[i])
            elif op == "I" and last is not None: heard[last].append("+" + hyp[j])
        file_end = item["reviewed_ranges_s"][-1][1]
        for k, s in enumerate(segs):
            end = segs[k + 1].start_s if k + 1 < len(segs) else file_end
            n = len(s.words); d = len(missing[s.index])
            rows.append({"file": item["audio"].split("/")[-1], "start_s": s.start_s, "end_s": max(end, s.start_s + 2), "speaker": s.speaker,
                         "group": s.group, "ref_words": n, "missing": d, "miss_pct": round(100 * d / n) if n else 0,
                         "ref_text": " ".join(s.words), "model_heard": " ".join(heard[s.index]), "missing_words": " ".join(missing[s.index])})
    ranked = sorted([r for r in rows if r["ref_words"] >= 3], key=lambda r: (-r["missing"], -r["miss_pct"]))
    for rank, r in enumerate(ranked, 1): r["priority"] = rank
    for r in rows: r.setdefault("priority", "")
    out = os.path.join(a.data, "results"); os.makedirs(out, exist_ok=True)
    cols = ["priority", "file", "mm:ss", "group", "speaker", "ref_words", "missing", "miss_pct", "ref_text", "model_heard", "missing_words",
            "Gemini đúng? (Y/N/một phần)", "Từ bị sót có NGHE ĐƯỢC không? (Y/N/một phần)", "Ghi chú"]
    path = os.path.join(out, "review-sheet.csv")
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(cols)
        for r in sorted(rows, key=lambda r: (r["priority"] == "", r["priority"] or 0, r["file"], r["start_s"])):
            w.writerow([r["priority"], r["file"], mmss(r["start_s"]) + "-" + mmss(r["end_s"]), r["group"], r["speaker"], r["ref_words"], r["missing"],
                        r["miss_pct"], r["ref_text"], r["model_heard"], r["missing_words"], "", "", ""])
    clips = os.path.join(out, "review_clips"); os.makedirs(clips, exist_ok=True)
    for r in ranked[: a.top]:
        src = os.path.join(a.data, "bo_do", "audio", r["file"])
        dst = os.path.join(clips, f"{r['priority']:02d}_{r['file'].split('.')[0]}_{mmss(r['start_s']).replace(':','m')}s.m4a")
        t0 = max(0, r["start_s"] - 1); dur = (r["end_s"] - r["start_s"]) + 2
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t0), "-t", str(dur), "-i", src, "-ac", "1", "-c:a", "aac", dst], check=True)
    print("rows", len(rows), "ranked", len(ranked), "->", path)
    print("clips ->", clips)


if __name__ == "__main__":
    main()
