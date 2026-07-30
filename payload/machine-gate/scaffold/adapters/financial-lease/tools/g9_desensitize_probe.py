#!/usr/bin/env python3
"""G9脱敏探针：fixture目录含canary-segments.json→运行时拼接→随包36库扫描→命中exit3；clean→exit0。
源码与fixture均不含连续命中明文。用法: g9_desensitize_probe.py <fixture目录>"""
import sys, json, hashlib
from pathlib import Path
def main():
    fx = Path(sys.argv[1])
    sigs = json.loads((Path(__file__).resolve().parent/"desensitize_sigs.json").read_text(encoding="utf-8"))
    sset = {(l, h) for l, h in sigs}
    lens = sorted({l for l, _ in sigs})
    seg_p = fx/"canary-segments.json"
    if seg_p.is_file():
        text = "本段为红样：" + "".join(json.loads(seg_p.read_text(encoding="utf-8"))["segments"]) + "，应被拦。"
    else:
        text = (fx/"clean.txt").read_text(encoding="utf-8")
    hits = 0; seen = set()
    for L in lens:
        for i in range(0, max(0, len(text)-L+1)):
            sub = text[i:i+L]
            if sub in seen: continue
            seen.add(sub)
            if (L, hashlib.sha256(sub.encode()).hexdigest()) in sset: hits += 1
    if hits: print(f"HOLD-DESENSITIZE: 随包签名命中×{hits}"); return 3
    print("VALID: 零命中"); return 0
if __name__ == "__main__": sys.exit(main())
