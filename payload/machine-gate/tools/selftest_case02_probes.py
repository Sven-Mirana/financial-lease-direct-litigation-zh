#!/usr/bin/env python3
"""CASE-02探针契约回归自测：①探针组与正文ASCII内部标签门无交集（契约自洽）；
②无E8/E9的合法起草文本命中全部8组探针且ASCII门零命中；③注入可见E8/E9后ASCII门fail-closed。
用法: selftest_case02_probes.py [--report <path>]   exit 0=PASS, 3=FAIL。"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_consistency_t2 import PROBES
from canonical_run import ASCII_LABEL_PAT
def main():
    results = {}
    # ① 契约自洽：CASE-02任何探针候选词均不得触发ASCII标签门
    conflict = [alt for probe in PROBES["CASE-02"] for alt in probe if ASCII_LABEL_PAT.search(alt)]
    results["probe_vs_ascii_gate_conflicts"] = conflict
    # ② 合法样本：中文实质表述（与CASE-02 probe_lines同口径），无内部码
    green = ("原出租人经合同转让协议转让权利义务，转让通知及邮寄单据在卷、对被告送达凭证待补"
             "（内部登记项：他案通知不得冒充本案送达）；身份证明与户籍材料不复制完整证件号码；"
             "历史台账旧口径不得冒充现时余额；所有权主张受权利转让与对抗效力证据边界约束。")
    miss = [probe for probe in PROBES["CASE-02"] if not any(alt in green for alt in probe)]
    results["green_probe_missing"] = ["/".join(p) for p in miss]
    results["green_ascii_hits"] = len(ASCII_LABEL_PAT.findall(green))
    # ③ 红样本：可见E8/E9必须被ASCII门拦截
    red = green + "（E8登记）E9身份材料"
    results["red_ascii_hits"] = len(ASCII_LABEL_PAT.findall(red))
    ok = (not conflict and not miss and results["green_ascii_hits"] == 0 and results["red_ascii_hits"] >= 2)
    results["verdict"] = "PASS" if ok else "FAIL"
    if "--report" in sys.argv:
        Path(sys.argv[sys.argv.index("--report")+1]).write_text(
            json.dumps(results, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
    print(f"SELFTEST-CASE02-PROBES: {results['verdict']} 冲突={len(conflict)} 缺组={len(miss)} 绿ASCII={results['green_ascii_hits']} 红ASCII={results['red_ascii_hits']}")
    return 0 if ok else 3
if __name__ == "__main__": sys.exit(main())
