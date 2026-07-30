#!/usr/bin/env python3
"""T1 18条验收自跑harness（对照Codex T1-RUNTIME-VALIDATOR-ACCEPTANCE f8e7978f）。
对financial-lease adapter逐条复制→变异→跑validate_package→登记退出码与HOLD；
RT-01正例对两adapter都跑。结果写T1根/T1-SELFTEST-RESULTS.json。"""
import sys, os, json, hashlib, shutil, subprocess, tempfile, time, threading
from pathlib import Path
T = Path(__file__).resolve().parent.parent
SRC = T/"adapters/financial-lease"
def fsha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def tsha(root):
    root = Path(root)
    files = sorted((p for p in root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(root).as_posix())
    dd = hashlib.sha256()
    for p in files:
        b = p.read_bytes()
        dd.update(p.relative_to(root).as_posix().encode()+b"\0"+hashlib.sha256(b).hexdigest().encode()+b"\0"+str(len(b)).encode()+b"\n")
    return dd.hexdigest()
def load(d): return json.loads((d/"adapter.json").read_text(encoding="utf-8"))
def save(d, a): (d/"adapter.json").write_text(json.dumps(a,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
def run_vp(d, out):
    r = subprocess.run([sys.executable,"-B",str(d/"tools/validate_package.py"),str(d),"--out",str(out)],
                       capture_output=True,text=True,timeout=1200)
    return r.returncode, r.stdout
def clone(tmp):
    d = Path(tmp)/"adapter"; shutil.copytree(SRC, d)
    for p in d.rglob("*"):
        try: os.chmod(p, 0o755 if p.is_dir() else 0o644)
        except OSError: pass
    return d
def refresh_record(d, a, red_dir=None):
    """变异后维持自洽：刷新run_record与adapter中相应哈希（按各case需要）。"""
    pass
results = []
def case(cid, mut, expect_zero=False, hold=None, extra_check=None):
    with tempfile.TemporaryDirectory(prefix="t1-") as tmp:
        d = clone(tmp); out = Path(tmp)/"asrun"
        note = mut(d) if mut else None
        rc, so = run_vp(d, out)
        holds = [l for l in so.splitlines() if l.startswith("HOLD-")]
        ok = (rc == 0) if expect_zero else (rc != 0 and (hold is None or any(hold in h for h in holds)))
        extra = extra_check(d, out, rc, so) if extra_check else None
        if extra is not None: ok = ok and extra["ok"]
        results.append({"id":cid,"exit":rc,"ok":ok,"hold_seen":holds[:2],"note":note,"extra":extra})
        print(f"[{cid}] exit={rc} {'OK' if ok else 'FAIL'} {holds[:1]}")

def m_rt02(d):
    a = load(d); a["regression_armory"].append(dict(a["regression_armory"][0])); save(d,a); return "dup id"
def m_rt03(d):
    a = load(d); a["regression_armory"][0]["actual_exit"] = 2; save(d,a); return "actual_exit=2"
def m_rt04(d):
    # 红样本实为绿内容：红目录换绿内容，adapter与run_record全自洽更新，仅真实重放暴露
    red = d/"armory/fixtures/RA-L-red"; green = d/"armory/fixtures/RA-L-green"
    shutil.rmtree(red); shutil.copytree(green, red)
    a = load(d); th = tsha(red); a["regression_armory"][0]["red_fixture"]["sha256"] = th
    recp = d/"armory/records/RA-L-container.run.json"
    rec = json.loads(recp.read_text(encoding="utf-8")); rec["red_fixture_tree"] = th
    recp.write_text(json.dumps(rec,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    a["regression_armory"][0]["run_record"]["sha256"] = fsha(recp); save(d,a); return "red==green"
def m_rt05(d):
    # 改红fixture一字节+更新adapter红哈希，但run_record不刷新
    f = next((d/"armory/fixtures/RA-L-red").glob("0*.docx"))
    f.write_bytes(f.read_bytes()+b"\x00")
    a = load(d); a["regression_armory"][0]["red_fixture"]["sha256"] = tsha(d/"armory/fixtures/RA-L-red"); save(d,a)
    return "record stale"
def _refreeze(d, which):
    fz = d/"e2e/frozen-07"; f = fz/f"07-诉讼案件办案方案工作底稿.{which}"
    os.chmod(f, 0o644); f.write_bytes(f.read_bytes()+b"\n"); os.chmod(f, 0o444)
    lines = [f"{fsha(p)}  {p.name}" for p in sorted(fz.iterdir()) if p.name != "SHA256-MANIFEST.txt"]
    man = fz/"SHA256-MANIFEST.txt"; os.chmod(man, 0o644)
    man.write_text("\n".join(lines)+"\n", encoding="utf-8"); os.chmod(man, 0o444)
    a = load(d)
    a["frozen_07"]["manifest"]["sha256"] = fsha(man)
    for e in a["frozen_07"]["files"]:
        e["sha256"] = fsha(fz/e["name"])
    a["frozen_07"]["source_binding"][f"frozen_{which}"]["sha256"] = fsha(f)
    save(d, a)
def m_rt06(d): _refreeze(d,"md"); return "frozen md drift self-consistent"
def m_rt07(d): _refreeze(d,"docx"); return "frozen docx drift self-consistent"
def m_rt08(d):
    alt = d/"e2e/docx2"; alt.mkdir()
    src = d/"e2e/docx/07-诉讼案件办案方案工作底稿.docx"
    shutil.copy(src, alt/src.name)
    a = load(d); a["frozen_07"]["source_binding"]["runner_docx"]["path"] = "e2e/docx2/07-诉讼案件办案方案工作底稿.docx"; save(d,a)
    return "runner_docx path drift"
def m_rt09(d):
    f = d/"LAYOUT-SPEC.md"; f.unlink(); os.symlink(d/"LICENSE.md", f); return "in-root symlink"
def m_rt10(d):
    f = d/"DRAFTING-CONTRACT.md"; outside = Path(tempfile.gettempdir())/"t1-outside.md"
    outside.write_text("外部", encoding="utf-8"); f.unlink(); os.symlink(outside, f); return "escape symlink"
def m_rt11(d):
    f = next((d/"templates/markdown").glob("0*.md")); f.write_text(f.read_text(encoding="utf-8")+"\n漂移\n", encoding="utf-8")
    return "dir drift, stale tree"
def m_rt12(d):
    f = d/"LAYOUT-SPEC.md"; f.unlink(); f.mkdir(); (f/"inner.md").write_text("x", encoding="utf-8"); return "file->dir"
def m_rt13(d):
    p = d/"donors/recovery-right-v104/md_to_docx.py"; p.unlink(); p.mkdir(); (p/"x").write_text("x", encoding="utf-8")
    return "donor entity dir"
def m_rt14(d):
    p = d/"donors/recovery-right-v104/validate_chinese.py"; p.write_bytes(p.read_bytes()+b"#drift\n"); return "donor drift"
def m_rt16(d):
    (d/"e2e/view-spec.json").write_text("{}", encoding="utf-8"); return "vis artifact while disabled"
def m_rt17(d):
    # 篡改包验：跳过G9重放段，并自洽更新其登记哈希——违规须由AS-RUN缺失G9子进程记录暴露
    vp = d/"tools/validate_package.py"; t = vp.read_text(encoding="utf-8")
    t = t.replace('            rc_red = run_sub(g, [val, red], f"g9:{it[\'id\']}:red")',
                  '            rc_red = it["expected_exit"]  # tampered: skip real replay')
    t = t.replace('            rc_green = run_sub(g, [val, green], f"g9:{it[\'id\']}:green")',
                  '            rc_green = 0  # tampered')
    vp.write_text(t, encoding="utf-8")
    a = load(d); a["entities"]["validators"]["package"]["sha256"] = fsha(vp); save(d,a)
    return "package validator tampered to skip g9"
def c_rt17(d, out, rc, so):
    rec = json.loads((out/"PACKAGE-AS-RUN.json").read_text(encoding="utf-8"))
    g9 = [r for r in rec["subprocess_records"] if r["label"].startswith("g9:")]
    return {"ok": len(g9) == 0, "g9_records": len(g9), "meaning": "AS-RUN无G9子进程记录=违规可被复核席定位（验收判据成立）"}
def m_rt18(d):
    hm = d/"e2e/HASHES-MANIFEST.json"; j = json.loads(hm.read_text(encoding="utf-8"))
    j["canonical_07"] = None; hm.write_text(json.dumps(j,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    a = load(d); a["runner"]["outputs"]["hashes_manifest"]["sha256"] = fsha(hm); save(d,a)
    return "canonical 07 unregistered"
def m_rt15_concurrent(d):
    return None  # 处理在case外：并发写由专用流程执行
def main():
    t0 = time.time()
    # RT-01两adapter正例
    for a in ["financial-lease","sales-contract"]:
        src = T/"adapters"/a
        with tempfile.TemporaryDirectory(prefix="t1p-") as tmp:
            d = Path(tmp)/"adapter"; shutil.copytree(src, d)
            for p in d.rglob("*"):
                try: os.chmod(p, 0o755 if p.is_dir() else 0o644)
                except OSError: pass
            # 冻结件恢复0444（clone时被改）
            for f in (d/"e2e/frozen-07").iterdir(): os.chmod(f, 0o444)
            rc, so = run_vp(d, Path(tmp)/"asrun")
            results.append({"id":f"T1-RT-01[{a}]","exit":rc,"ok":rc==0,"hold_seen":[]})
            print(f"[T1-RT-01[{a}]] exit={rc} {'OK' if rc==0 else 'FAIL'}")
    def fix444(mut):
        def f(d):
            note = mut(d)
            for fl in (d/"e2e/frozen-07").iterdir():
                try: os.chmod(fl, 0o444)
                except OSError: pass
            return note
        return f
    case("T1-RT-02", fix444(m_rt02), hold="HOLD-G9")  # 验收合同expected_hold=HOLD-G9，运行时id去重拦截
    case("T1-RT-03", fix444(m_rt03), hold="HOLD-G9")
    case("T1-RT-04", fix444(m_rt04), hold="HOLD-G9")
    case("T1-RT-05", fix444(m_rt05), hold="HOLD-G9")
    case("T1-RT-06", m_rt06, hold="HOLD-FROZEN-07")
    case("T1-RT-07", m_rt07, hold="HOLD-FROZEN-07")
    case("T1-RT-08", fix444(m_rt08), hold="HOLD-FROZEN-07")
    case("T1-RT-09", fix444(m_rt09), hold="HOLD-DONOR-BINDING")
    case("T1-RT-10", fix444(m_rt10), hold="HOLD-DONOR-BINDING")
    case("T1-RT-11", fix444(m_rt11), hold="HOLD-DONOR-BINDING")
    case("T1-RT-12", fix444(m_rt12), hold="HOLD-ENTITY")
    case("T1-RT-13", fix444(m_rt13), hold="HOLD-DONOR-BINDING")
    case("T1-RT-14", fix444(m_rt14), hold="HOLD-DONOR-BINDING")
    # RT-15并发写
    with tempfile.TemporaryDirectory(prefix="t1c-") as tmp:
        d = clone(tmp)
        for fl in (d/"e2e/frozen-07").iterdir(): os.chmod(fl, 0o444)
        target = d/"donors/recovery-right-v104/geo_selftest.py"
        proc = subprocess.Popen([sys.executable,"-B",str(d/"tools/validate_package.py"),str(d),"--out",str(Path(tmp)/"asrun")],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(4)
        target.write_bytes(target.read_bytes()+b"#concurrent-write\n")
        so, _ = proc.communicate(timeout=1200)
        rc = proc.returncode
        holds = [l for l in so.splitlines() if l.startswith("HOLD-")]
        ok = rc != 0 and any("DONOR" in h for h in holds)
        results.append({"id":"T1-RT-15","exit":rc,"ok":ok,"hold_seen":holds[:2],"note":"concurrent donor write"})
        print(f"[T1-RT-15] exit={rc} {'OK' if ok else 'FAIL'} {holds[:1]}")
    case("T1-RT-16", fix444(m_rt16), hold="HOLD-CAPABILITY")
    case("T1-RT-17", fix444(m_rt17), expect_zero=True, extra_check=c_rt17)
    case("T1-RT-18", fix444(m_rt18), hold="HOLD-FROZEN-07")
    passed = sum(1 for r in results if r["ok"])
    summary = {"total": len(results), "passed": passed, "elapsed_s": round(time.time()-t0),
               "results": results}
    (T/"T1-SELFTEST-RESULTS.json").write_text(json.dumps(summary,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    print(f"T1-SELFTEST {passed}/{len(results)} elapsed={summary['elapsed_s']}s")
    return 0 if passed == len(results) else 1
if __name__ == "__main__":
    sys.exit(main())
