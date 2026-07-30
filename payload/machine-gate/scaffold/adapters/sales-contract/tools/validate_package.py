#!/usr/bin/env python3
"""adapter runtime总验（T1，实现S1 v1.5六类运行时义务+Codex 18条验收合同）。

用法: validate_package.py <adapter根> [--out <AS-RUN输出目录>]
- schema先验（vendored schema哈希自检后校验adapter.json）
- 总验期间禁止写adapter根（AS-RUN写--out，默认<root>父目录/<rootname>-ASRUN）
exit 0=VALID；3=INVALID（打印HOLD-*类别）；2=用法/环境错误。
"""
import sys, os, json, hashlib, subprocess, zipfile
from pathlib import Path

SCHEMA_SHA = "ced62222bf28c4c7bb8f65d87439e6a4b345f0ebc0b64bf23e0ea5ccfa2bfbba"
TREE_ALGO = "sha256-tree/relpath-NUL-sha256-NUL-size-LF/sorted-posix/v1"

def fsha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def tree_sha(root, g=None, label=""):
    root = Path(root)
    # X19: 逐后代lstat禁symlink后才计算树哈希
    for q in root.rglob("*"):
        if q.is_symlink():
            if g is not None:
                g.fail("HOLD-ENTITY", f"{label}: 后代symlink禁用: {q.relative_to(root)}")
            raise ValueError(f"descendant symlink: {q}")
    files = sorted((p for p in root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(root).as_posix())
    dd = hashlib.sha256()
    for p in files:
        b = p.read_bytes()
        dd.update(p.relative_to(root).as_posix().encode()+b"\0"+hashlib.sha256(b).hexdigest().encode()+b"\0"+str(len(b)).encode()+b"\n")
    return dd.hexdigest(), len(files)

class Gate:
    def __init__(self):
        self.errs = []
        self.subprocess_records = []
    def fail(self, hold, msg):
        self.errs.append((hold, msg))

def resolve_in_root(root, rel, g, hold):
    """相对路径解析：逐段禁symlink，最终须在root内。返回Path或None。"""
    p = root
    for part in Path(rel).parts:
        p = p / part
        if p.is_symlink():
            g.fail(hold, f"symlink禁用: {rel} 于 {part}")
            g.fail("HOLD-DONOR-BINDING", f"symlink违反绑定合同: {rel}")  # 合同锁定标签(RT-09/10)
            return None
    try:
        rp = p.resolve()
        if not str(rp).startswith(str(root.resolve()) + os.sep) and rp != root.resolve():
            g.fail(hold, f"路径逃逸root: {rel}"); return None
    except Exception as e:
        g.fail(hold, f"路径解析失败 {rel}: {e}"); return None
    return p

def verify_typed(root, obj, g, hold, label):
    p = resolve_in_root(root, obj["path"], g, hold)
    if p is None: return None
    # selftestTool等未分型对象按file语义（S1 v1.5 schema既定形态）
    et = obj.get("entity_type", "file")
    if et == "file":
        if not p.is_file() or p.is_symlink():
            g.fail("HOLD-ENTITY", f"{label}: 声明file但实际非普通文件: {obj['path']}"); return None
        if fsha(p) != obj["sha256"]:
            g.fail(hold, f"{label}: file哈希失配: {obj['path']}"); return None
    elif et == "directory":
        if not p.is_dir():
            g.fail("HOLD-ENTITY", f"{label}: 声明directory但实际非目录: {obj['path']}"); return None
        try:
            th, _ = tree_sha(p, g, label)
        except ValueError:
            return None
        if th != obj["sha256"]:
            g.fail(hold, f"{label}: 目录树哈希失配: {obj['path']}")
            g.fail("HOLD-DONOR-BINDING", f"{label}: 目录绑定漂移: {obj['path']}")  # 合同锁定标签(RT-11)
            return None
    return p

def run_sub(g, args, label, cwd=None):
    r = subprocess.run([sys.executable, "-B"] + [str(a) for a in args], capture_output=True, text=True, cwd=cwd, timeout=900)
    g.subprocess_records.append({"label": label, "cmd": [str(a) for a in args], "exit": r.returncode,
                                 "stdout_tail": r.stdout[-300:]})
    return r.returncode

def main():
    if len(sys.argv) < 2: print(__doc__); return 2
    root = Path(sys.argv[1]).resolve()
    if "--out" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--out")+1]).resolve()
    else:
        import tempfile
        out = Path(tempfile.mkdtemp(prefix="adapter-asrun-"))
    if str(out).startswith(str(root) + os.sep) or out == root:
        print("HOLD-INVENTORY: --out禁止落入adapter根内"); return 3
    out.mkdir(parents=True, exist_ok=True)
    g = Gate()
    # 0 schema自检+先验
    sp = root/"tools/adapter-contract.schema.json"
    if not sp.is_file() or fsha(sp) != SCHEMA_SHA:
        print("HOLD-CONTRACT: vendored schema缺失或哈希≠S1 v1.5"); return 3
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        print("环境缺jsonschema"); return 2
    try:
        adapter = json.loads((root/"adapter.json").read_text(encoding="utf-8"))
    except Exception as e:
        print(f"HOLD-CONTRACT: adapter.json不可读: {e}"); return 3
    schema = json.loads(sp.read_text(encoding="utf-8"))
    errs = list(Draft202012Validator(schema).iter_errors(adapter))
    if errs:
        for e in errs[:10]: print("HOLD-CONTRACT(schema):", e.json_path, e.message[:120])
        print(f"INVALID: schema {len(errs)}"); return 3
    # donor前置树快照（T1-RT-15）
    donor_before = {}
    for d in adapter["donors"]:
        dp = resolve_in_root(root, d["vendored_subset"], g, "HOLD-DONOR-BINDING")
        if dp:
            try: donor_before[d["name"]] = tree_sha(dp, g, f"donor:{d['name']}")
            except ValueError: pass
    # 1 实体逐项typed验证
    ent = adapter["entities"]
    verify_typed(root, ent["templates_dir"], g, "HOLD-ENTITY", "templates_dir")
    verify_typed(root, ent["converter"], g, "HOLD-ENTITY", "converter")
    verify_typed(root, ent["layout_spec"], g, "HOLD-ENTITY", "layout_spec")
    verify_typed(root, adapter["drafting_contract"], g, "HOLD-DRAFTING", "drafting_contract")
    verify_typed(root, adapter["license"]["license_file"], g, "HOLD-CONTRACT", "license_file")
    lic = (root/adapter["license"]["license_file"]["path"])
    if lic.is_file():
        head = lic.read_text(encoding="utf-8", errors="ignore")[:200]
        if "GNU GENERAL PUBLIC LICENSE" not in head or "Version 3" not in head:
            g.fail("HOLD-CONTRACT", "LICENSE非GPL-3.0全文")
    # 2 validators：typed+selftest wired（真实子进程）
    st_dirs = {"layout": [root], "chinese": [], "desensitize": [], "package": None}
    for name, tool in ent["validators"].items():
        p = verify_typed(root, tool, g, "HOLD-VALIDATOR", f"validator:{name}")
        if p is None: continue
        if name == "package": continue  # 本文件自身
        args = [p, "--selftest"] + ([root] if name == "layout" else [])
        rc = run_sub(g, args, f"selftest:{name}")
        if rc != 0: g.fail("HOLD-VALIDATOR", f"{name} selftest exit={rc}")
    # 正例门：layout+chinese对e2e/docx、desensitize全root
    e2e_docx = root/"e2e/docx"
    if run_sub(g, [root/ent["validators"]["layout"]["path"], e2e_docx], "gate:layout") != 0:
        g.fail("HOLD-VALIDATOR", "layout正例未过")
    if run_sub(g, [root/ent["validators"]["chinese"]["path"], e2e_docx], "gate:chinese") != 0:
        g.fail("HOLD-VALIDATOR", "chinese正例未过")
    if run_sub(g, [root/ent["validators"]["desensitize"]["path"], root], "gate:desensitize") != 0:
        g.fail("HOLD-VALIDATOR", "脱敏扫描命中")
    # 3 runner outputs
    rn = adapter["runner"]
    verify_typed(root, rn["tool"], g, "HOLD-E2E", "runner.tool")
    verify_typed(root, rn["clean_input"], g, "HOLD-E2E", "runner.clean_input")
    hm_p = verify_typed(root, rn["outputs"]["hashes_manifest"], g, "HOLD-E2E", "hashes_manifest")
    pm_p = verify_typed(root, rn["outputs"]["page_manifest"], g, "HOLD-E2E", "page_manifest")
    ar_p = verify_typed(root, rn["as_run"]["record"], g, "HOLD-E2E", "runner.as_run")
    hashes = {}
    if hm_p:
        hm = json.loads(hm_p.read_text(encoding="utf-8"))
        hashes = hm.get("nine_docx", {})
        if len(hashes) != 9: g.fail("HOLD-E2E", f"hashes_manifest九件计数={len(hashes)}")
        for nme, h in hashes.items():
            fp = e2e_docx/nme
            if not fp.is_file() or fsha(fp) != h: g.fail("HOLD-E2E", f"九DOCX失配:{nme}")
        if hm.get("canonical_07") != "07-诉讼案件办案方案工作底稿.docx":
            g.fail("HOLD-FROZEN-07", "runner manifest未登记canonical 07")  # T1-RT-18
    if pm_p:
        for e in json.loads(pm_p.read_text(encoding="utf-8")):
            pdf = root/"e2e/pdf"/(e["doc"]+".pdf")
            if not pdf.is_file() or fsha(pdf) != e["pdf_sha256"]: g.fail("HOLD-E2E", f"PDF失配:{e['doc']}")
            pngs = list((root/"e2e/preview").glob(f"{e['doc']}-页-*.png"))
            if len(pngs) != e["pages"]: g.fail("HOLD-E2E", f"{e['doc']} 页数{e['pages']}≠PNG{len(pngs)}")
    if ar_p:
        arj = json.loads(ar_p.read_text(encoding="utf-8"))
        if arj.get("exit_code") != 0: g.fail("HOLD-E2E", "runner as_run exit非0")
    # 4 frozen_07（含四端source_binding现场重算）
    fz = adapter["frozen_07"]
    fdir = resolve_in_root(root, fz["dir"], g, "HOLD-FROZEN-07")
    man_p = verify_typed(root, fz["manifest"], g, "HOLD-FROZEN-07", "frozen manifest")
    if fdir and man_p:
        for ln in man_p.read_text(encoding="utf-8").strip().split("\n"):
            h, name = ln.split(None, 1)
            fp = fdir/name.strip().lstrip("*")
            if not fp.is_file() or fsha(fp) != h: g.fail("HOLD-FROZEN-07", f"冻结清单失配:{name.strip()}")
        for f in fz["files"]:
            fp = fdir/f["name"]
            if not fp.is_file() or fsha(fp) != f["sha256"]: g.fail("HOLD-FROZEN-07", f"冻结文件失配:{f['name']}")
            mode = oct(fp.stat().st_mode & 0o777)
            if mode != "0o444": g.fail("HOLD-FROZEN-07", f"{f['name']}非0444({mode})")
    sb = fz["source_binding"]
    ends = {}
    for k in ("runner_md","runner_docx","frozen_md","frozen_docx"):
        p = verify_typed(root, sb[k], g, "HOLD-FROZEN-07", f"source_binding.{k}")
        ends[k] = (p, sb[k]["sha256"])
    if all(v[0] for v in ends.values()):
        if ends["runner_md"][1] != ends["frozen_md"][1] or fsha(ends["runner_md"][0]) != fsha(ends["frozen_md"][0]):
            g.fail("HOLD-FROZEN-07", "MD四端不一致")
        if ends["runner_docx"][1] != ends["frozen_docx"][1] or fsha(ends["runner_docx"][0]) != fsha(ends["frozen_docx"][0]):
            g.fail("HOLD-FROZEN-07", "DOCX四端不一致")
        # T1-RT-08：runner端必须是本次runner输出（哈希须在hashes_manifest内且路径在e2e/docx）
        rdx = sb["runner_docx"]
        if hashes and (Path(rdx["path"]).name not in hashes or hashes.get(Path(rdx["path"]).name) != rdx["sha256"]):
            g.fail("HOLD-FROZEN-07", "runner_docx非本次runner输出（不在hashes_manifest或哈希不符）")
        if not rdx["path"].startswith("e2e/docx/"):
            g.fail("HOLD-FROZEN-07", "runner_docx路径不在e2e/docx/")
    # 5 donors
    for d in adapter["donors"]:
        dp = resolve_in_root(root, d["vendored_subset"], g, "HOLD-DONOR-BINDING")
        if dp is None: continue
        if not dp.is_dir(): g.fail("HOLD-DONOR-BINDING", f"donor非目录:{d['name']}"); continue
        try:
            th, cnt = tree_sha(dp, g, f"donor:{d['name']}")
        except ValueError:
            continue
        if th != d["tree_sha256"]: g.fail("HOLD-DONOR-BINDING", f"donor树失配:{d['name']}")
        if cnt != d["file_count"]: g.fail("HOLD-DONOR-BINDING", f"donor计数失配:{d['name']}({cnt})")
        mp = verify_typed(root, d["manifest"], g, "HOLD-DONOR-BINDING", f"donor manifest:{d['name']}")
        if mp:
            for ln in mp.read_text(encoding="utf-8").strip().split("\n"):
                h, name = ln.split(None, 1)
                fp = dp/name.strip()
                if not fp.is_file() or fsha(fp) != h: g.fail("HOLD-DONOR-BINDING", f"donor清单失配:{d['name']}/{name.strip()}")
        for e in d["entities"]:
            ep = resolve_in_root(root, e["path"], g, "HOLD-DONOR-BINDING")
            if ep is None: continue
            if not ep.is_file(): g.fail("HOLD-DONOR-BINDING", f"donor实体非文件:{e['path']}")  # T1-RT-13
            elif fsha(ep) != e["sha256"]: g.fail("HOLD-DONOR-BINDING", f"donor实体哈希失配:{e['path']}")
    # 6 G9军备：唯一ID+真实子进程重放+run_record绑定
    registry_sha = fsha(root/"tools/desensitize_sigs.json") if (root/"tools/desensitize_sigs.json").is_file() else None
    ids = [it["id"] for it in adapter["regression_armory"]]
    if len(ids) != len(set(ids)): g.fail("HOLD-G9", "armory id重复")
    for it in adapter["regression_armory"]:
        red = verify_typed(root, it["red_fixture"], g, "HOLD-G9", f"{it['id']}.red")
        green = verify_typed(root, it["green_fixture"], g, "HOLD-G9", f"{it['id']}.green")
        val = verify_typed(root, it["validator"], g, "HOLD-G9", f"{it['id']}.validator")
        recp = verify_typed(root, it["run_record"], g, "HOLD-G9", f"{it['id']}.run_record")
        if it["expected_exit"] != it["actual_exit"]:
            g.fail("HOLD-G9", f"{it['id']} expected≠actual登记")
        if recp:
            rec = json.loads(recp.read_text(encoding="utf-8"))
            if rec.get("validator", {}).get("sha256") != it["validator"]["sha256"]:
                g.fail("HOLD-G9", f"{it['id']} run_record validator哈希漂移")
            if rec.get("red_fixture_tree") != it["red_fixture"]["sha256"] or rec.get("green_fixture_tree") != it["green_fixture"]["sha256"]:
                g.fail("HOLD-G9", f"{it['id']} run_record fixture哈希漂移")
            if rec.get("red_exit") != it["expected_exit"] or rec.get("green_exit") != 0:
                g.fail("HOLD-G9", f"{it['id']} run_record退出码与登记不符")
            if it.get("layer") == "desensitize":
                if registry_sha is None or rec.get("signature_registry_sha256") != registry_sha:
                    g.fail("HOLD-G9", f"{it['id']} run_record签名库哈希与随包desensitize_sigs.json不符")
        if red and green and val:
            rc_red = run_sub(g, [val, red], f"g9:{it['id']}:red")
            rc_green = run_sub(g, [val, green], f"g9:{it['id']}:green")
            if rc_red != it["expected_exit"]: g.fail("HOLD-G9", f"{it['id']} 红样本真实exit={rc_red}≠{it['expected_exit']}")
            if rc_green != 0: g.fail("HOLD-G9", f"{it['id']} 绿样本真实exit={rc_green}≠0")
    # 7 VIS关闭态零产物
    vis = adapter["capabilities"]["vis"]
    if not vis["enabled"]:
        bad = [p for p in root.rglob("*.svg")] + [p for p in root.rglob("view-spec.json")]
        bad += [p for p in root.rglob("*.png") if "e2e/preview" not in p.as_posix()]
        if bad: g.fail("HOLD-CAPABILITY", f"VIS关闭但存在产物:{[str(b.relative_to(root)) for b in bad[:3]]}")
    # 8 donor前后不变（T1-RT-15）
    for d in adapter["donors"]:
        dp = root/d["vendored_subset"]
        if dp.is_dir() and d["name"] in donor_before:
            try:
                if tree_sha(dp, g, f"donor:{d['name']}") != donor_before[d["name"]]:
                    g.fail("HOLD-DONOR-BINDING", f"总验期间donor被写:{d['name']}")
            except ValueError: pass
    # AS-RUN落盘（root外）
    asrun = {"adapter_root": str(root), "schema_sha256": SCHEMA_SHA,
             "subprocess_records": g.subprocess_records,
             "result": "INVALID" if g.errs else "VALID",
             "holds": [f"{h}: {m}" for h, m in g.errs[:40]]}
    (out/"PACKAGE-AS-RUN.json").write_text(json.dumps(asrun, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
    if g.errs:
        for h, m in g.errs[:30]: print(f"{h}: {m}")
        print(f"INVALID: {len(g.errs)}"); return 3
    print(f"VALID: schema先验+实体typed+validators自测wired+runner九件/页清单+冻结四端+donors+G9真实重放+VIS关闭零产物 全过（子进程记录{len(g.subprocess_records)}条→{out}/PACKAGE-AS-RUN.json）")
    return 0

if __name__ == "__main__":
    sys.exit(main())
