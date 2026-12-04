"""So sánh ghép cặp hai lần chạy run_eval (a trừ b; dương = a tệ hơn). Dùng file *.segments.json.
  python tools/stt_eval/compare.py <after.segments.json> <baseline.segments.json>"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import Counts, paired_bootstrap_diff, total


def load(p):
    d = json.load(open(p, encoding="utf8"))
    return ({int(k): Counts(v["n_ref_words"], v["sub"], v["del"], v["ins"]) for k, v in d["per_segment"].items()},
            {int(k): g for k, g in d["segment_group"].items()})


def main(a_path, b_path):
    a, grp = load(a_path); b, _ = load(b_path)
    for name, keys in [("tổng", set(a))] + [(g, {k for k, v in grp.items() if v == g}) for g in sorted(set(grp.values()))]:
        aa = {k: a[k] for k in keys}; bb = {k: b[k] for k in keys}
        print(f"== {name}: {sum(c.n for c in aa.values())} từ chuẩn, {len(keys)} đoạn")
        for m in ("del_rate", "wer", "sub_rate", "ins_rate"):
            r = paired_bootstrap_diff(aa, bb, m)
            print(f"   {m:9} a-b = {r['point']:+.3f}  95% [{r['ci95'][0]:+.3f}, {r['ci95'][1]:+.3f}]  -> {r['verdict']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
