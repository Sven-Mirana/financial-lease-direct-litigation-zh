#!/usr/bin/env python3
"""融资租赁路由编译器（按FINANCE-ROUTE-COMPILER-CONTRACT 2bfd60ef）。
输入signals JSON→{status, base_route, stage_tags}；base必备否则HOLD-ROUTE。
用法: route_compile.py <signals.json> 或 --fixtures <fixtures.json>（批跑）"""
import sys, json
from pathlib import Path
def compile_route(sig):
    tags = []
    direct = (not sig.get("lessee_owned_or_controlled_before_financing", False)
              and sig.get("lessor_bought_from_independent_seller", False)
              and sig.get("independent_seller_delivered_asset", False))
    slb = (sig.get("lessee_owned_or_controlled_before_financing", False)
           and sig.get("asset_transferred_to_lessor", False)
           and sig.get("transfer_price_paid", False)
           and sig.get("lessee_continued_possession", False))
    consistent = sig.get("contract_property_and_funds_consistent", False)
    if direct and slb:
        return {"status":"HOLD-ROUTE","reason":"直租与售后回租信号冲突","human_review":"human_review_required"}
    if not consistent:
        return {"status":"HOLD-ROUTE","reason":"合同物权与资金流不一致","human_review":"human_review_required"}
    if direct: base = "普通直租"
    elif slb: base = "售后回租"
    else:
        return {"status":"HOLD-ROUTE","reason":"base路线信号不足","human_review":"human_review_required"}
    if sig.get("later_installment_or_restructuring_agreement", False):
        tags.append("融资转分期")
    tp_signal = sig.get("third_party_role") or sig.get("document_contains_financing_word", False)
    tp_supported = sig.get("third_party_role_supported_by_primary_evidence", False)
    if sig.get("third_party_role") and tp_supported:
        tags.append("第三方融资")
        return {"status":"PASS","base_route":base,"stage_tags":tags}
    if tp_signal and not tp_supported:
        # 融资字样/第三方角色出现但无原始凭证：base照判，标签不加，转人工复核
        return {"status":"PASS-WITH-PENDING-THIRD-PARTY-REVIEW","base_route":base,"stage_tags":tags,"human_review_required":True}
    return {"status":"PASS","base_route":base,"stage_tags":tags}
def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--fixtures":
        fx = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        bad = 0
        results = []
        for f in fx["fixtures"]:
            got = compile_route(f["signals"])
            exp = f["expected"]
            if str(exp.get("status","")).startswith("PASS"):
                ok = (got.get("status")==exp.get("status") and got.get("base_route")==exp.get("base_route")
                      and got.get("stage_tags",[])==exp.get("stage_tags",[])
                      and (not exp.get("human_review_required") or got.get("human_review_required")==True))
            else:
                ok = got.get("status")==exp.get("status")
            results.append({"id":f["id"],"got":got,"ok":ok})
            print(f["id"], "OK" if ok else f"FAIL got={got}")
            bad += 0 if ok else 1
        print(json.dumps({"total":len(results),"failed":bad},ensure_ascii=False))
        return 0 if bad==0 else 3
    sig = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print(json.dumps(compile_route(sig),ensure_ascii=False))
    return 0
if __name__ == "__main__":
    sys.exit(main())
