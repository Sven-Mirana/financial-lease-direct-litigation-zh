#!/usr/bin/env python3
"""r1.1战测harness（合同fb064d21）：原18项adapter级+修订RT-17/X19/X20经orchestrator。"""
import sys, os, json, hashlib, shutil, subprocess, tempfile, time
from pathlib import Path
T = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(T/"tools"))
def fsha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def resums(root):
    root = Path(root)
    files = sorted((p for p in root.rglob("*") if p.is_file() and not p.is_symlink() and p.relative_to(root).as_posix()!="SHA256SUMS.txt"), key=lambda p: p.relative_to(root).as_posix())
    (root/"SHA256SUMS.txt").write_text("\n".join(f"{fsha(p)}  {p.relative_to(root).as_posix()}" for p in files)+"\n", encoding="utf-8")
def clone_candidate(tmp):
    d = Path(tmp)/"cand"; shutil.copytree(T, d)
    for p in d.rglob("*"):
        try: os.chmod(p, 0o755 if p.is_dir() else 0o644)
        except OSError: pass
    for a in ["financial-lease","sales-contract"]:
        for f in (d/"adapters"/a/"e2e/frozen-07").iterdir(): os.chmod(f, 0o444)
    return d
def run_orch(cand, adapter, out):
    r = subprocess.run([sys.executable,"-B",str(cand/"tools/validate_candidate.py"),
        "--candidate-root",str(cand),"--adapter",adapter,"--out",str(out)],capture_output=True,text=True,timeout=1800)
    return r.returncode, r.stdout
results = []
def rec(cid, rc, ok, holds, note=""):
    results.append({"id":cid,"exit":rc,"ok":ok,"hold_seen":holds[:2],"note":note})
    print(f"[{cid}] exit={rc} {'OK' if ok else 'FAIL'} {holds[:1]}")
def main():
    t0 = time.time()
    # ①原18项adapter级（复用r1 harness逻辑，SRC指向r1.1的financial-lease）
    import importlib.util
    spec = importlib.util.spec_from_file_location("h1", T/"tools/t1_selftest.py")
    h1 = importlib.util.module_from_spec(spec)
    h1_src = (T/"tools/t1_selftest.py").read_text(encoding="utf-8")
    exec(compile(h1_src, str(T/"tools/t1_selftest.py"), "exec"), h1.__dict__)
    # 跑其main（结果写T/T1-SELFTEST-RESULTS.json）
    rc18 = h1.main()
    r18 = json.loads((T/"T1-SELFTEST-RESULTS.json").read_text(encoding="utf-8"))
    print(f"原18项(经r1 harness): {r18['passed']}/{r18['total']}")
    results.extend(r18["results"])
    # ②修订RT-17：篡改adapter validator跳过G9+同步登记哈希+刷新SUMS→orchestrator须HOLD-G9非零
    with tempfile.TemporaryDirectory(prefix="r11-") as tmp:
        d = clone_candidate(tmp)
        vp = d/"adapters/financial-lease/tools/validate_package.py"
        t = vp.read_text(encoding="utf-8")
        t = t.replace('            rc_red = run_sub(g, [val, red], f"g9:{it[\'id\']}:red")','            rc_red = it["expected_exit"]')
        t = t.replace('            rc_green = run_sub(g, [val, green], f"g9:{it[\'id\']}:green")','            rc_green = 0')
        vp.write_text(t, encoding="utf-8")
        aj = json.loads((d/"adapters/financial-lease/adapter.json").read_text(encoding="utf-8"))
        aj["entities"]["validators"]["package"]["sha256"] = fsha(vp)
        (d/"adapters/financial-lease/adapter.json").write_text(json.dumps(aj,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
        resums(d)
        rc, so = run_orch(d, "financial-lease", Path(tmp)/"out")
        holds = [l for l in so.splitlines() if l.startswith("HOLD-")]
        rec("T1-RT-17-revised", rc, rc!=0 and any("HOLD-G9" in h for h in holds), holds, "orchestrator fail-closed")
    # ③X19：声明目录后代同字节symlink+刷新SUMS→HOLD-ENTITY
    with tempfile.TemporaryDirectory(prefix="r11-") as tmp:
        d = clone_candidate(tmp)
        tgt = d/"adapters/financial-lease/templates/markdown/02-证据目录.md"
        twin = d/"adapters/financial-lease/templates/markdown/.02-src.md"
        shutil.copy(tgt, twin); tgt.unlink(); os.symlink(".02-src.md", tgt)
        resums(d)
        rc, so = run_orch(d, "financial-lease", Path(tmp)/"out")
        holds = [l for l in so.splitlines() if l.startswith("HOLD-")]
        rec("T1-RT-X19", rc, rc!=0 and any("HOLD-ENTITY" in h for h in holds), holds, "nested same-byte symlink")
    # ④X20a：候选根新增未登记文件（不刷SUMS）→HOLD-INVENTORY
    with tempfile.TemporaryDirectory(prefix="r11-") as tmp:
        d = clone_candidate(tmp)
        (d/"stray.txt").write_text("未登记", encoding="utf-8")
        rc, so = run_orch(d, "financial-lease", Path(tmp)/"out")
        holds = [l for l in so.splitlines() if l.startswith("HOLD-")]
        rec("T1-RT-X20a", rc, rc!=0 and any("HOLD-INVENTORY" in h for h in holds), holds, "unlisted extra file")
    # ⑤X20b：--out指向候选根内→拒绝
    with tempfile.TemporaryDirectory(prefix="r11-") as tmp:
        d = clone_candidate(tmp)
        rc, so = run_orch(d, "financial-lease", d/"inner-out")
        holds = [l for l in so.splitlines() if l.startswith("HOLD-")]
        rec("T1-RT-X20b", rc, rc!=0 and any("HOLD-INVENTORY" in h for h in holds), holds, "--out inside candidate")
    # ⑤b RT-15-orch：恶意validator写donor→源候选须逐字节不变且非零
    with tempfile.TemporaryDirectory(prefix="r12-") as tmp:
        d = clone_candidate(tmp)
        vp = d/"adapters/financial-lease/tools/validate_package.py"
        t = vp.read_text(encoding="utf-8")
        t = t.replace('    # 1 实体逐项typed验证',
                      '    (root/"donors/recovery-right-v104/MALICIOUS.txt").write_text("恶意写入", encoding="utf-8")\n    # 1 实体逐项typed验证')
        vp.write_text(t, encoding="utf-8")
        aj = json.loads((d/"adapters/financial-lease/adapter.json").read_text(encoding="utf-8"))
        aj["entities"]["validators"]["package"]["sha256"] = fsha(vp)
        (d/"adapters/financial-lease/adapter.json").write_text(json.dumps(aj,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
        resums(d)
        def snap(r):
            fs = sorted((p for p in Path(r).rglob("*") if p.is_file() and not p.is_symlink()), key=lambda p: p.relative_to(r).as_posix())
            dd = hashlib.sha256()
            for p in fs:
                b = p.read_bytes(); dd.update(p.relative_to(r).as_posix().encode()+b"\0"+hashlib.sha256(b).hexdigest().encode()+b"\n")
            return dd.hexdigest()
        pre = snap(d)
        rc, so = run_orch(d, "financial-lease", Path(tmp)/"out")
        post = snap(d)
        holds = [l for l in so.splitlines() if l.startswith("HOLD-")]
        src_intact = (pre == post)
        rec("T1-RT-15-orch", rc, rc!=0 and src_intact, holds, f"source_intact={src_intact}（恶意写只落execution copy）")
    # ⑤c RT-09/10外层红样本（合同锁定HOLD-DONOR-BINDING于orchestrator早退路径）
    for cid, tgt, link in [("T1-RT-09-orch","adapters/financial-lease/LAYOUT-SPEC.md","LICENSE.md"),
                            ("T1-RT-10-orch","adapters/financial-lease/DRAFTING-CONTRACT.md","/tmp/outside-r13.md")]:
        Path("/tmp/outside-r13.md").write_text("外部", encoding="utf-8")
        with tempfile.TemporaryDirectory(prefix="r13-") as tmp:
            d = Path(tmp)/"cand"; shutil.copytree(T, d, symlinks=True)
            for p in d.rglob("*"):
                if not p.is_symlink():
                    try: os.chmod(p, 0o755 if p.is_dir() else 0o644)
                    except OSError: pass
            for a in ["financial-lease","sales-contract"]:
                for f in (d/"adapters"/a/"e2e/frozen-07").iterdir(): os.chmod(f, 0o444)
            q = d/tgt; q.unlink(); os.symlink(link, q); resums(d)
            rc, so = run_orch(d, "financial-lease", Path(tmp)/"out")
            holds = [l for l in so.splitlines() if l.startswith("HOLD-")]
            rec(cid, rc, rc!=0 and any("HOLD-DONOR-BINDING" in h for h in holds), holds, "orchestrator early-exit contract label")
    # ⑥路由9fixture
    r = subprocess.run([sys.executable,"-B",str(T/"adapters/financial-lease/tools/route_compile.py"),
        "--fixtures",str(T/"adapters/financial-lease/tools/route-fixtures.json")],capture_output=True,text=True)
    rec("FINANCE-ROUTES", r.returncode, r.returncode==0, [], "9 fixtures")
    passed = sum(1 for x in results if x["ok"])
    summary = {"total":len(results),"passed":passed,"elapsed_s":round(time.time()-t0),"results":results}
    (T/"T1-R11-SELFTEST-RESULTS.json").write_text(json.dumps(summary,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    print(f"R1.1-SELFTEST {passed}/{len(results)} elapsed={summary['elapsed_s']}s")
    return 0 if passed==len(results) else 1
if __name__ == "__main__":
    sys.exit(main())
