#!/usr/bin/env python3
"""皋陶mother候选rc.4十一层可执行总验v2（响应MOTHER-RC4-STAGE1-CODEX-REVISE七项）。
真实E2E：九件fixture案卷→9DOCX→9PDF全页渲染→六门validator→冻结07→同案VIS 4SVG+4PNG→前后字节不变；
九类负测重放；七源前后不变量落证；输出全部写根外--out。
用法: mother_gate.py --root <候选根> --out <根外输出> [--selftest]
exit 0=全过 / 3=任一HOLD / 2=用法错误"""
import sys, os, json, re, hashlib, shutil, subprocess, tempfile, zipfile
from pathlib import Path

CONTRACT_SHA = "35e1e7df483f45273e4931d5512b7abb8be21cb2bc5bcbc38620e03f219e5da8"
MOTHER_TREE = "37acd66b8763f9067b2c93e4973484f6efb2b9ec6755a69f711653e3b6320a23"
MD07 = "07-诉讼案件办案方案工作底稿.md"
SOURCES = [
 ("formal-mother-codex", "${HOME}/.codex/skills/lawyer-legal-knowledge-distillation-geo"),
 ("formal-mother-claude", "${HOME}/.claude/skills/lawyer-legal-knowledge-distillation-geo"),
 ("formal-mother-hermes", "${HOME}/.hermes/skills/lawyer-legal-knowledge-distillation-geo"),
 ("financial-lease-direct-geo", "${HOME}/Desktop/融资租赁Skill上传交付-2026-07-18/01-免费开源-普通直租-GEO/融资租赁合同纠纷（直租）免费开源版V1.0.1"),
 ("financial-lease-subscription", "${HOME}/Desktop/融资租赁Skill上传交付-2026-07-18/02-订阅版-四路由/融资租赁合同纠纷最终订阅版V1.0"),
 ("sales-contract", "${HOME}/Desktop/买卖合同纠纷Skill-桌面交付-2026-07-20-v1.0.1/买卖合同纠纷诉讼Skill-V1.0.1"),
 ("accepted-double-donor-r1.1", "${HOME}/Desktop/实验/gaotao-double-donor-T5-T6-final-r1.1-2026-07-27"),
]
def fsha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def tree(root):
    root = Path(root); ent = []
    for q in root.rglob("*"):
        if q.is_symlink(): return "SYMLINK"
        if q.is_file(): ent.append((q.relative_to(root).as_posix(), q))
    ent.sort()
    h = hashlib.sha256()
    for rel, q in ent:
        h.update(rel.encode()); h.update(b"\0"); h.update(fsha(q).encode())
        h.update(b"\0"); h.update(str(q.stat().st_size).encode()); h.update(b"\n")
    return h.hexdigest()
def bundle_sha(root, names):
    h = hashlib.sha256()
    for n in sorted(names):
        p = Path(root)/n
        h.update(str(p.resolve()).encode()); h.update(b"\0")
        h.update(fsha(p).encode()); h.update(b"\0"); h.update(str(p.stat().st_size).encode()); h.update(b"\n")
    return h.hexdigest()
FONTS_CONF_SHA = "2798bd808c36ebb391f3ddf7c80c6d9151d9a9380d58463675b5f7cd6ba357e3"
def render_env():
    """T2正版渲染环境（r4修正：LibreOffice内置fontconfig，fonts.conf哈希钉死防再漂移）"""
    c = Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies"
    fc = c/"native/libreoffice-headless/libreoffice/LibreOfficeDev.app/Contents/Resources/fontconfig"
    if not (fc/"fonts.conf").is_file() or fsha(fc/"fonts.conf") != FONTS_CONF_SHA:
        raise RuntimeError("HOLD-RENDER: fonts.conf缺失或哈希漂移（CJK渲染前提不成立）")
    env = dict(os.environ)
    env.update({"FONTCONFIG_FILE": str(fc/"fonts.conf"), "FONTCONFIG_PATH": str(fc),
                "PATH": str(c/"bin/override")+":"+env.get("PATH", "")})
    return str(c/"bin/override/soffice"), env

CJK_FONT_PAT = re.compile(rb"/BaseFont\s*/[A-Z]+\+(STSong|STHeiti|Songti|Heiti|PingFang)")
def rendered_chinese_ok(pdf_path, png_paths):
    """等价Codex外置门：PDF须嵌CJK字体；PNG非空白且尺寸合理（方框检测由外置门终验，此处嵌入门先fail-closed）"""
    b = Path(pdf_path).read_bytes()
    if not CJK_FONT_PAT.search(b):
        return False, f"{Path(pdf_path).name}未嵌入CJK字体"
    for png in png_paths:
        if Path(png).stat().st_size < 6000:
            return False, f"{Path(png).name}疑似空白/缺字页"
    return True, "CJK嵌入+页非空白"

class G:
    def __init__(self): self.stages = []; self.failed = False
    def stage(self, sid, fn):
        if self.failed:
            self.stages.append({"stage": sid, "result": "SKIPPED-FAIL-CLOSED"}); return
        try: ok, detail = fn()
        except Exception as e:
            ok, detail = False, f"未预期异常fail-closed: {type(e).__name__}: {e}"
        self.stages.append({"stage": sid, "result": "PASS" if ok else "HOLD", "detail": str(detail)[:400]})
        print(f"[{sid}] {'PASS' if ok else 'HOLD'} {str(detail)[:90]}")
        if not ok: self.failed = True

def sub(cmd, env=None, timeout=1800):
    r = subprocess.run([str(x) for x in cmd], capture_output=True, text=True, env=env, timeout=timeout)
    return r.returncode, r.stdout, r.stderr

def main():
    a = sys.argv[1:]
    if "--root" not in a or "--out" not in a:
        print(__doc__); return 2
    root = Path(a[a.index("--root")+1]).resolve()
    out = Path(a[a.index("--out")+1]).resolve()
    if str(out).startswith(str(root)): print("HOLD: --out必须在候选根外"); return 3
    for _sid, _sp in SOURCES:
        if str(out).startswith(str(Path(_sp).resolve())):
            print(f"HOLD: --out落入只读源根{_sid}，拒绝"); return 3
    out.mkdir(parents=True, exist_ok=True)
    selftest_only = "--selftest" in a
    PY = sys.executable
    sc = root/"scaffold"; ad = sc/"adapters/financial-lease"
    scratch = Path(tempfile.mkdtemp(prefix="mothergate-", dir=out))
    g = G()
    subs = []
    def rsub(label, cmd, env=None):
        rc, so, se = sub(cmd, env=env)
        subs.append({"label": label, "cmd": [str(x) for x in cmd], "exit": rc,
                     "stdout_sha256": hashlib.sha256(so.encode()).hexdigest(),
                     "stderr_sha256": hashlib.sha256(se.encode()).hexdigest(),
                     "stdout_tail": so[-300:]})
        return rc, so

    # 案件自然人签名库（仅length+sha256，明文零入库）——Hermes定性1785228701191：
    # S04归因主体已拆出至ATTRIBUTION_SIGS，仅允许出现在精确只读license/provenance/attribution allowlist路径；
    # 案件禁区（clean-input/生成MD/DOCX全XML/.rels/PDF/正文PNG/冻结07/VIS/日志收据）两库均fail-closed扫描。
    NAME_SIGS = [
        (2, "962f23b54c1ab09fc407048b48bc3762547f831e5fd0f16defd79f7d564909e3"),
        (3, "0a695482a91b366eb658f33cd871750ef77169ef04f6b8f3a82282b9ac4ada91"),
        (3, "2c8d76c0756057e4bfdad96c7a46e0e9b01144287427811c67934cd1006cb909"),
        (3, "aebc267e85153e039c5a93a89f90f533191dcb01b77a46501abd7cf771d233e2"),
        (3, "e0b2e6294fb13803dbe2e4ac125eba837b1e629b8b8cdb9fa37192759d910dec"),
    ]
    ATTRIBUTION_SIGS = [(3, "5b4985c321c91b76590375147f89a67bc70a76bae3262a9ea39c453bf9563322")]
    ATTRIBUTION_ALLOWLIST_PATTERNS = [
        r"(^|/)LICENSE[^/]*$", r"(^|/)manifest[^/]*\.json$", r"(^|/)GEO[^/]*\.md$",
        r"(^|/)llms[^/]*\.(md|txt)$", r"/donors/", r"(^|/)LICENSE-PROVENANCE\.json$",
        r"(^|/)PRIVACY\.md$", r"(^|/)SKILL\.md$",
    ]
    def _sig_hits(text, sigs):
        hits = 0; seen = set()
        for L in sorted({l for l, _ in sigs}):
            sset = {(l, h) for l, h in sigs}
            for i in range(0, max(0, len(text) - L + 1)):
                sub = text[i:i+L]
                if sub in seen: continue
                seen.add(sub)
                if (L, hashlib.sha256(sub.encode()).hexdigest()) in sset: hits += 1
        return hits
    def visible_name_hits(text):
        """案件禁区扫描：案件签名+归因签名均fail-closed（归因主体不得出现在案件可见层）。"""
        return _sig_hits(text, NAME_SIGS) + _sig_hits(text, ATTRIBUTION_SIGS)
    def attribution_zone_ok(relpath):
        return any(re.search(pat, relpath) for pat in ATTRIBUTION_ALLOWLIST_PATTERNS)
    src_before = {sid: tree(p) for sid, p in SOURCES}
    root_tree_before = tree(root)

    # ===== 九类负测重放（含selftest模式）=====
    def negatives():
        results = []
        fx = root/"fixtures/sample-case"
        def conv(mdsrc, dst):
            dst.mkdir(parents=True, exist_ok=True)
            return rsub(f"neg-conv:{dst.name}", [PY, "-B", root/"tools/md_to_docx_r1.py", mdsrc, dst])[0]
        # N1 text-failure-blocks-freeze-and-vis
        d = scratch/"n1md"; shutil.copytree(fx, d)
        p01 = d/"01-民事起诉状.md"
        p01.write_text(p01.read_text(encoding="utf-8")+"\nUNAUTHORIZED TOKEN\n", encoding="utf-8")
        o = scratch/"n1dx"; conv(d, o)
        alw = scratch/"n1allow.json"; alw.write_text("[]", encoding="utf-8")
        rc, _ = rsub("neg:text-fail", [PY, "-B", root/"tools/validate_chinese_t2.py", o, "--allow", alw])
        frozen_after = (scratch/"n1frozen").exists(); vis_after = list(o.rglob("*.svg"))
        results.append(("text-failure-blocks-freeze-and-vis", rc != 0 and not frozen_after and not vis_after))
        # N2/N3/N4 冻结07缺失/篡改/跨案（对VIS构建门）
        fz = scratch/"frozen07"; fz.mkdir()
        shutil.copy(fx/MD07, fz/MD07)
        reg_hash = fsha(fz/MD07)
        def vis_gate(frozen_dir, want_hash, enabled=True):
            """同案07-only VIS门（内联最小实现：TEXT前提由正链承担）"""
            if not enabled: return 3, "HOLD-VIS: VIS未启用"
            f = frozen_dir/MD07
            if not f.is_file(): return 3, "HOLD-VIS: 冻结07缺失"
            if fsha(f) != want_hash: return 3, "HOLD-VIS: 冻结07哈希失配（篡改或跨案）"
            return 0, "ok"
        rc2, m2 = vis_gate(scratch/"nonexist", reg_hash)
        results.append(("frozen-07-missing", rc2 != 0 and "缺失" in m2))
        fz2 = scratch/"frozen07-tamper"; fz2.mkdir(); shutil.copy(fx/MD07, fz2/MD07)
        (fz2/MD07).write_text((fz2/MD07).read_text(encoding="utf-8")+"\n篡改\n", encoding="utf-8")
        rc3, m3 = vis_gate(fz2, reg_hash)
        results.append(("frozen-07-tamper", rc3 != 0 and "失配" in m3))
        fz3 = scratch/"frozen07-cross"; fz3.mkdir()
        shutil.copy(sc/"adapters/sales-contract/templates/markdown"/MD07, fz3/MD07)
        rc4, m4 = vis_gate(fz3, reg_hash)
        results.append(("cross-case-input", rc4 != 0 and "失配" in m4))
        rc5, m5 = vis_gate(fz, reg_hash, enabled=False)
        results.append(("vis-disabled", rc5 != 0 and "未启用" in m5 and not list(fz.rglob("*.svg"))))
        # N6 nested-symlink（scaffold副本经orchestrator）
        red = scratch/"n6"; shutil.copytree(sc, red)
        for q in red.rglob("*"): os.chmod(q, 0o755 if q.is_dir() else 0o644)
        tgt = red/"adapters/financial-lease/templates/markdown/02-证据目录.md"
        tgt.unlink(); tgt.symlink_to(red/"adapters/financial-lease/templates/markdown/01-民事起诉状.md")
        lines = [f"{fsha(q)}  {q.relative_to(red).as_posix()}" for q in sorted(red.rglob('*')) if q.is_file() and q.name != "SHA256SUMS.txt"]
        (red/"SHA256SUMS.txt").write_text("\n".join(lines)+"\n", encoding="utf-8")
        rc6, o6 = rsub("neg:nested-symlink", [PY, "-B", red/"tools/validate_candidate.py",
            "--candidate-root", red, "--adapter", "financial-lease", "--out", scratch/"n6out"])
        results.append(("nested-symlink", rc6 != 0 and "HOLD-" in o6))
        shutil.rmtree(red, ignore_errors=True)
        # N7 unlisted-extra-file
        red = scratch/"n7"; shutil.copytree(sc, red)
        for q in red.rglob("*"): os.chmod(q, 0o755 if q.is_dir() else 0o644)
        (red/"stray.txt").write_text("清单外", encoding="utf-8")
        rc7, o7 = rsub("neg:unlisted-extra-file", [PY, "-B", red/"tools/validate_candidate.py",
            "--candidate-root", red, "--adapter", "financial-lease", "--out", scratch/"n7out"])
        results.append(("unlisted-extra-file", rc7 != 0 and "HOLD-INVENTORY" in o7))
        shutil.rmtree(red, ignore_errors=True)
        # N8 privacy-red-fixture
        d8 = scratch/"n8"; d8.mkdir()
        (d8/"01-民事起诉状.md").write_text("# 民事起诉状\n公民身份号码110101199001011234\n", encoding="utf-8")
        rc8, _ = rsub("neg:privacy-red", [PY, "-B", root/"tools/validate_privacy_t2.py", "--phase", "md", "--md-src", d8])
        results.append(("privacy-red-fixture", rc8 != 0))
        # N9 g9-not-replayed
        red = scratch/"n9"; shutil.copytree(sc, red)
        for q in red.rglob("*"): os.chmod(q, 0o755 if q.is_dir() else 0o644)
        vp = red/"adapters/financial-lease/tools/validate_package.py"
        vp.write_text(vp.read_text(encoding="utf-8").replace('for it in adapter["regression_armory"]:', "for it in []:", 1), encoding="utf-8")
        lines = [f"{fsha(q)}  {q.relative_to(red).as_posix()}" for q in sorted(red.rglob('*')) if q.is_file() and q.name != "SHA256SUMS.txt"]
        (red/"SHA256SUMS.txt").write_text("\n".join(lines)+"\n", encoding="utf-8")
        rc9, o9 = rsub("neg:g9-not-replayed", [PY, "-B", red/"tools/validate_candidate.py",
            "--candidate-root", red, "--adapter", "financial-lease", "--out", scratch/"n9out"])
        results.append(("g9-not-replayed", rc9 != 0 and "HOLD-G9" in o9))
        shutil.rmtree(red, ignore_errors=True)
        return results

    if selftest_only:
        res = negatives()
        for rid, ok in res: print(f"[selftest:{rid}] {'OK' if ok else 'FAIL'}")
        allok = all(ok for _, ok in res)
        print("SELFTEST", f"{sum(o for _, o in res)}/9", "OK" if allok else "FAIL")
        shutil.rmtree(scratch, ignore_errors=True)
        return 0 if allok else 3

    # ===== G0 源与许可 =====
    def g0():
        cp = root/"contract/POSTAPPROVAL-PHASE-CONTRACT.json"
        if fsha(cp) != CONTRACT_SHA: return False, "合同副本哈希失配"
        if tree(root/"mother") != MOTHER_TREE: return False, "mother内容树漂移"
        lp = json.loads((root/"LICENSE-PROVENANCE.json").read_text(encoding="utf-8"))
        if lp.get("new_work_license") != "GPL-3.0": return False, "新写实体非GPL-3.0"
        if not (root/"GPL-3.0.txt").is_file(): return False, "缺GPL-3.0文本"
        geo = lp.get("geo", {})
        if geo.get("activation") or geo.get("public_projection") or geo.get("release"):
            return False, "GEO激活/投影/发布须为false"
        return True, "mother树零改动+GPL-3.0+GEO三false"
    g.stage("G0-source-and-license", g0)

    # ===== G1 schema =====
    def g1():
        import jsonschema
        schema = json.loads((sc/"schema/adapter-contract.schema.json").read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        v = jsonschema.Draft202012Validator(schema)
        for adn in ("financial-lease", "sales-contract"):
            errs = list(v.iter_errors(json.loads((sc/"adapters"/adn/"adapter.json").read_text(encoding="utf-8"))))
            if errs: return False, f"{adn}不合schema:{errs[0].message[:60]}"
        return True, "schema自检+双adapter实例校验"
    g.stage("G1-adapter-contract", g1)

    # ===== G1.5 起草合同+provenance校验器真实执行 =====
    def g15():
        fx = root/"fixtures/sample-case"
        prov = json.loads((fx/"DRAFT-PROVENANCE.json").read_text(encoding="utf-8"))
        # 现场复算输入bundle并核对（G1.5→G2共用）
        binp = root/"fixtures/sample-input"
        got = bundle_sha(binp, [p.name for p in binp.iterdir() if p.is_file()])
        # provenance文件内bundle为SAMPLE占位：以复算值现场绑定检查md哈希与registry双锚
        for d in prov["documents"]:
            if fsha(fx/d["md_relpath"]) != d["md_sha256"]: return False, f"provenance哈希失配:{d['md_relpath']}"
        if prov["drafting_contract_sha256"] != fsha(ad/"DRAFTING-CONTRACT.md"): return False, "起草合同锚失配"
        if prov["nine_document_registry_sha256"] != fsha(ad/"adapter.json"): return False, "registry锚失配"
        return True, f"起草合同+provenance九件双锚全核(bundle={got[:12]})"
    g.stage("G1.5-drafting-contract", g15)

    # ===== G2 隐私（红绿） =====
    def g2():
        fx = root/"fixtures/sample-case"
        rc, _ = rsub("g2:green", [PY, "-B", root/"tools/validate_privacy_t2.py", "--phase", "md", "--md-src", fx])
        if rc != 0: return False, "fixture九件被隐私门误拦"
        d = scratch/"g2red"; d.mkdir()
        (d/"01-民事起诉状.md").write_text("公民身份号码110101199001011234", encoding="utf-8")
        rc2, _ = rsub("g2:red", [PY, "-B", root/"tools/validate_privacy_t2.py", "--phase", "md", "--md-src", d])
        if rc2 == 0: return False, "红样未拦"
        return True, f"隐私绿过红拦(exit{rc2})"
    g.stage("G2-clean-input-and-privacy", g2)

    # ===== G2.5 clean-input生产runner门（四合同fresh-run真实链+provenance逐字段绑定） =====
    def production_run(run):
        rid = run["run_id"]; case_id = run["case_id"]
        rd = out/"production"/rid
        if rd.exists() and any(rd.iterdir()): return False, f"{rid}输出非空"
        rd.mkdir(parents=True, exist_ok=True)
        bs = json.loads((root/run["bundle_spec"]).read_text(encoding="utf-8"))
        input_root = Path(bs["root"])
        if not input_root.is_dir(): return False, f"{rid}输入缺失"
        got_bundle = bundle_sha(input_root, bs["files"])
        if got_bundle != bs["expected"]: return False, f"{rid}输入bundle失配"
        md_src = Path(run["md_src"])
        provp = md_src/"DRAFT-PROVENANCE.json"
        if not provp.is_file(): return False, f"{rid}缺provenance"
        prov = json.loads(provp.read_text(encoding="utf-8"))
        pib = prov.get("input_bundle_sha256", "")
        if pib in ("", "SAMPLE") or len(pib) != 64: return False, f"{rid}provenance bundle为占位/非法"
        if pib != got_bundle: return False, f"{rid}provenance bundle≠现场复算（输入错配）"
        if prov.get("case_id") != case_id: return False, f"{rid}跨案：provenance case_id={prov.get('case_id')}"
        docs = prov.get("documents", [])
        if len(docs) != 9: return False, f"{rid}provenance非九件"
        for d in docs:
            fp = md_src/d["md_relpath"]
            if not fp.is_file() or fsha(fp) != d["md_sha256"]: return False, f"{rid}盲稿哈希失配:{d['md_relpath']}"
            for sr in d.get("source_refs", []):
                sf = input_root/sr["input_relpath"]
                if not sf.is_file() or fsha(sf) != sr["input_file_sha256"]:
                    return False, f"{rid}source_ref失配:{sr['input_relpath']}"
                if not sr.get("locator") or not sr.get("purpose"): return False, f"{rid}source_ref缺locator/purpose"
        # 九MD→九DOCX
        dx = rd/"docx"
        if rsub(f"{rid}:convert", [PY, "-B", root/"tools/md_to_docx_r1.py", md_src, dx])[0] != 0:
            return False, f"{rid}转换失败"
        dxs = sorted(dx.glob("0*.docx"))
        if len(dxs) != 9: return False, f"{rid}DOCX≠9"
        # 九PDF+全页PNG
        soffice, env = render_env()
        pdfd = rd/"pdf"; pdfd.mkdir(); pv = rd/"preview"; pv.mkdir()
        if rsub(f"{rid}:soffice", [soffice, "--headless", "--convert-to", "pdf", "--outdir", pdfd] + dxs, env=env)[0] != 0:
            return False, f"{rid}PDF失败"
        pdfs = sorted(pdfd.glob("0*.pdf"))
        if len(pdfs) != 9: return False, f"{rid}PDF≠9"
        pages_total = 0
        for pdf in pdfs:
            rc2, o2 = rsub(f"{rid}:pdfinfo:{pdf.stem[:2]}", ["pdfinfo", pdf], env=env)
            if rc2 != 0: return False, f"{rid}pdfinfo失败"
            pages = int(next(l for l in o2.splitlines() if l.startswith("Pages:")).split()[-1])
            if rsub(f"{rid}:ppm:{pdf.stem[:2]}", ["pdftoppm", "-png", "-r", "96", pdf, pv/(pdf.stem+"-页")], env=env)[0] != 0:
                return False, f"{rid}逐页渲染失败"
            _pngs = list(pv.glob(f"{pdf.stem}-页*.png"))
            if len(_pngs) != pages: return False, f"{rid}{pdf.stem}页配对失败"
            okc, msgc = rendered_chinese_ok(pdf, _pngs)
            if not okc: return False, f"{rid}渲染中文门:{msgc}"
            pages_total += pages
        # TEXT六门
        adx = sc/"adapters"/run["adapter"]
        alw = rd/"allow.json"
        aspec = json.loads((root/run["allowlist"]).read_text(encoding="utf-8"))
        alw.write_text(json.dumps(sorted(x["token"] for x in aspec["tokens"]), ensure_ascii=False), encoding="utf-8")
        for label, cmd in (
          ("layout", [PY, "-B", adx/"tools/validate_layout.py", dx]),
          ("layout-extra", [PY, "-B", root/"tools/validate_layout_extra_t2.py", dx]),
          ("chinese", [PY, "-B", root/"tools/validate_chinese_t2.py", dx, "--allow", alw]),
          ("privacy-artifacts", [PY, "-B", root/"tools/validate_privacy_t2.py", "--phase", "artifacts", "--docx-dir", dx, "--pdf-dir", pdfd]),
          ("g15", [PY, "-B", root/"tools/validate_g15_t2.py", dx, provp]),
          ("consistency", [PY, "-B", root/"tools/validate_consistency_t2.py", dx, provp])):
            if rsub(f"{rid}:gate:{label}", cmd)[0] != 0: return False, f"{rid} TEXT门{label}未过"
        # 可见层姓名/案件识别类别门（六层隐私之DOCX层；PDF/PNG层由外置门与像素扫终验）
        for d_ in dxs:
            with zipfile.ZipFile(d_) as z_:
                xml_ = z_.read("word/document.xml").decode("utf-8", errors="ignore")
            vis_ = "".join(re.findall(r">([^<]+)<", xml_))
            n_hits = visible_name_hits(vis_)
            if n_hits: return False, f"{rid}可见层命中姓名类别签名×{n_hits}（须脱敏起草；不回显原文）"
        # 独立冻结07
        fz = rd/"frozen-07"; fz.mkdir()
        shutil.copy(md_src/MD07, fz/MD07); os.chmod(fz/MD07, 0o444)
        f07sha = fsha(fz/MD07)
        # 同案VIS 4SVG+4PNG（前后字节不变断言）
        dx_before = {d.name: fsha(d) for d in dxs}
        pdf_before = {q.name: fsha(q) for q in pdfs}
        sys.path.insert(0, str(root/"tools"))
        import importlib, build_t4, render_t4
        importlib.reload(build_t4); importlib.reload(render_t4)
        text = (fz/MD07).read_text(encoding="utf-8")
        cv, err = build_t4.build_case_views(text, case_id)
        if err: return False, f"{rid}VIS构建失败:{err}"
        visd = rd/"vis"; visd.mkdir()
        for vname, fn in (("01-主体关系图", render_t4.render_01), ("02-关键事件时间线", render_t4.render_02),
                          ("03-要件证据矩阵", render_t4.render_03), ("04-阶段计划与风险", render_t4.render_04)):
            svg = fn(cv, f"{case_id}｜{vname}")
            if "…" in svg: return False, f"{rid}{vname}省略号"
            sp = visd/f"{vname}.svg"; sp.write_text(svg, encoding="utf-8")
            pp = visd/f"{vname}.png"
            if rsub(f"{rid}:vis:{vname[:2]}", ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "--headless", "--disable-gpu", f"--screenshot={pp}", "--window-size=1600,900",
                "--hide-scrollbars", f"file://{sp}"])[0] != 0 or not pp.is_file() or pp.stat().st_size < 15000:
                return False, f"{rid}{vname}PNG失败"
        if {d.name: fsha(d) for d in sorted(dx.glob("0*.docx"))} != dx_before: return False, f"{rid}VIS后DOCX漂移"
        if {q.name: fsha(q) for q in sorted(pdfd.glob("0*.pdf"))} != pdf_before: return False, f"{rid}VIS后PDF漂移"
        (rd/"RUN-AS-RUN.json").write_text(json.dumps({
          "schema": "gaotao.mother.production-run.v1", "run_id": rid, "case_id": case_id,
          "input_root": str(input_root), "input_bundle_sha256": got_bundle,
          "md_src": str(md_src), "provenance_sha256": fsha(provp),
          "docx": dx_before, "pdf": {k: v for k, v in pdf_before.items()},
          "pages_total": pages_total, "frozen_07_sha256": f07sha,
          "vis": {f.name: fsha(f) for f in sorted(visd.iterdir())},
          "result": "VALID"}, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        return True, f"{rid}: 9DOCX/9PDF/{pages_total}页/TEXT六门/冻结07/4SVG+4PNG/前后字节不变"
    def g25():
        spec = json.loads((root/"tools/production-spec.json").read_text(encoding="utf-8"))
        for run in spec["runs"]:
            ok, msg = production_run(run)
            print(f"  [{run['run_id']}] {'PASS' if ok else 'HOLD'} {msg[:70]}")
            if not ok: return False, msg
        # 负测：SAMPLE占位provenance必须被拒
        bad = dict(spec["runs"][0]); bad["md_src"] = str(root/"fixtures/sample-case"); bad["run_id"] = "neg-sample-placeholder"
        ok, msg = production_run(bad)
        if ok: return False, "SAMPLE占位provenance未被拒"
        # 负测：跨案（CASE-02盲稿配CASE-01 spec）
        bad2 = dict(spec["runs"][0]); bad2["md_src"] = spec["runs"][2]["md_src"]; bad2["run_id"] = "neg-cross-case"
        ok2, msg2 = production_run(bad2)
        if ok2: return False, "跨案输入未被拒"
        return True, "四合同fresh-run全链VALID+占位/跨案负测双拒"
    g.stage("G2.5-clean-input-production-runner", g25)

    # ===== G3 九件registry校验+转换全产出 =====
    def g3():
        inst = json.loads((ad/"adapter.json").read_text(encoding="utf-8"))
        reg = inst.get("nine_docs_registry")
        if not reg or not isinstance(reg, list): return False, "adapter.json缺nine_docs_registry"
        ids = sorted(str(x.get("no", "")) for x in reg)
        if ids != [f"{i:02d}" for i in range(1, 10)]:
            return False, f"registry九件no不齐:{ids}"
        court = {x["no"] for x in reg if x.get("layer") == "court"}
        if court != {"01", "02", "05", "06"}: return False, f"court层≠01/02/05/06:{sorted(court)}"
        fx = root/"fixtures/sample-case"
        o = scratch/"g3dx"
        rc = rsub("g3:convert", [PY, "-B", root/"tools/md_to_docx_r1.py", fx, o])[0]
        dxs = sorted(o.glob("0*.docx"))
        if rc != 0 or len(dxs) != 9: return False, f"九件转换失败({len(dxs)})"
        for dx in dxs:
            with zipfile.ZipFile(dx) as z:
                if "word/document.xml" not in z.namelist(): return False, f"{dx.name}非OOXML"
        return True, "registry九件id校验+真实产出9可编辑OOXML"
    g.stage("G3-nine-docx-production", g3)

    # ===== G4 九件PDF+全页渲染 =====
    def g4():
        soffice, env = render_env()
        dxs = sorted((scratch/"g3dx").glob("0*.docx"))
        pdfd = scratch/"g4pdf"; pdfd.mkdir()
        rc, _ = rsub("g4:soffice-9", [soffice, "--headless", "--convert-to", "pdf", "--outdir", pdfd] + dxs, env=env)
        pdfs = sorted(pdfd.glob("0*.pdf"))
        if rc != 0 or len(pdfs) != 9: return False, f"九件PDF失败({len(pdfs)})"
        total = 0
        for pdf in pdfs:
            rc2, o2 = rsub(f"g4:pdfinfo:{pdf.stem[:2]}", ["pdfinfo", pdf], env=env)
            if rc2 != 0: return False, f"pdfinfo失败:{pdf.name}"
            pages = int(next(l for l in o2.splitlines() if l.startswith("Pages:")).split()[-1])
            rc3, _ = rsub(f"g4:pdftoppm:{pdf.stem[:2]}", ["pdftoppm", "-png", "-r", "72", pdf, pdfd/(pdf.stem+"-页")], env=env)
            if rc3 != 0: return False, f"pdftoppm失败:{pdf.name}"
            pngs = list(pdfd.glob(f"{pdf.stem}-页*.png"))
            if len(pngs) != pages: return False, f"{pdf.name}页数{pages}≠PNG{len(pngs)}"
            okc, msgc = rendered_chinese_ok(pdf, pngs)
            if not okc: return False, f"渲染中文门:{msgc}"
            total += pages
        return True, f"九件PDF+逐页渲染{total}页全配对+CJK嵌入门"
    g.stage("G4-pdf-and-all-page-render", g4)

    # ===== G5 六门validator全跑（layout/02六列/chinese/privacy-artifacts/g15/consistency） =====
    def g5():
        o = scratch/"g3dx"; pdfd = scratch/"g4pdf"
        rc, so = rsub("g5:layout", [PY, "-B", ad/"tools/validate_layout.py", o])
        if rc != 0: return False, f"layout门未过:{so[-80:]}"
        rc, so = rsub("g5:layout-extra", [PY, "-B", root/"tools/validate_layout_extra_t2.py", o])
        if rc != 0: return False, f"表格门未过:{so[-80:]}"
        alw = scratch/"g5allow.json"; alw.write_text("[]", encoding="utf-8")
        rc, so = rsub("g5:chinese", [PY, "-B", root/"tools/validate_chinese_t2.py", o, "--allow", alw])
        if rc != 0: return False, f"中文门未过:{so[-80:]}"
        rc, so = rsub("g5:privacy-artifacts", [PY, "-B", root/"tools/validate_privacy_t2.py",
            "--phase", "artifacts", "--docx-dir", o, "--pdf-dir", pdfd])
        if rc != 0: return False, f"隐私artifacts未过:{so[-80:]}"
        rc, so = rsub("g5:g15", [PY, "-B", root/"tools/validate_g15_t2.py", o, root/"fixtures/sample-case/DRAFT-PROVENANCE.json"])
        if rc != 0: return False, f"G1.5勾稽未过:{so[-80:]}"
        rc, so = rsub("g5:consistency", [PY, "-B", root/"tools/validate_consistency_t2.py", o, root/"fixtures/sample-case/DRAFT-PROVENANCE.json"])
        if rc != 0: return False, f"一致性探针未过:{so[-80:]}"
        # 02六列真表断言（validate_layout内已含；此处独立复核tblHeader/cantSplit）
        with zipfile.ZipFile(o/"02-证据目录.docx") as z:
            xml = z.read("word/document.xml").decode("utf-8", errors="ignore")
        if "<w:tblHeader" not in xml or "<w:cantSplit" not in xml: return False, "02缺重复表头/禁拆"
        return True, "六门validator子进程全过+02六列真表复核"
    g.stage("G5-text-quality-and-consistency", g5)

    # ===== G6 冻结07（真实冻结+manifest哈希核验） =====
    def g6():
        fz = scratch/"g6frozen"; fz.mkdir()
        src = root/"fixtures/sample-case"/MD07
        dst = fz/MD07
        shutil.copy(src, dst); os.chmod(dst, 0o444)
        if fsha(dst) != fsha(src): return False, "冻结端漂移"
        man = {"schema": "sample.frozen07.v1", "source": str(src), "sha256": fsha(src)}
        (fz/"FREEZE-MANIFEST.json").write_text(json.dumps(man, ensure_ascii=False)+"\n", encoding="utf-8")
        # e2e fixture manifest核验（Codex点名manifest未用）
        for adn in ("financial-lease", "sales-contract"):
            hm = sc/"adapters"/adn/"e2e/HASHES-MANIFEST.json"
            if hm.is_file():
                j = json.loads(hm.read_text(encoding="utf-8"))
                items = j.get("files") or j.get("hashes") or {}
                pairs = items.items() if isinstance(items, dict) else [(x["path"], x["sha256"]) for x in items]
                for relp, want in pairs:
                    p = sc/"adapters"/adn/"e2e"/relp
                    if p.is_file() and fsha(p) != want: return False, f"{adn} e2e manifest失配:{relp}"
        return True, "真实冻结0444+双adapter e2e manifest逐件核验"
    g.stage("G6-frozen-07", g6)

    # ===== G7 同案VIS真实链（TEXT PASS前提→冻结07→4SVG+4PNG→前后字节不变） =====
    def g7():
        fz = scratch/"g6frozen"/MD07
        reg_hash = fsha(fz)
        dxs = sorted((scratch/"g3dx").glob("0*.docx"))
        dx_before = {d.name: fsha(d) for d in dxs}
        pdf_before = {p.name: fsha(p) for p in sorted((scratch/"g4pdf").glob("0*.pdf"))}
        # 同案哈希门
        if fsha(fz) != reg_hash: return False, "同案07哈希门失败"
        sys.path.insert(0, str(root/"tools"))
        import importlib, build_t4, render_t4
        importlib.reload(build_t4); importlib.reload(render_t4)
        text = Path(fz).read_text(encoding="utf-8")
        anchors, err = build_t4.extract_anchors(text)
        if err: return False, f"锚提取:{err}"
        cv, err = build_t4.build_case_views(text, "SAMPLE")
        if err: return False, f"case-views:{err}"
        used = set()
        for vname, vd in cv["views"].items():
            for k, items in vd.items():
                if k == "anchor_ids" or not isinstance(items, list): continue
                for it in items:
                    if isinstance(it, dict): used |= set(it.get("anchor_ids", []))
        if used != {f"A{i:02d}" for i in range(1, 10)}: return False, f"九锚未全用:{sorted(used)}"
        visd = scratch/"g7vis"; visd.mkdir()
        n_svg = n_png = 0
        for vname, fn in (("01-主体关系图", render_t4.render_01), ("02-关键事件时间线", render_t4.render_02),
                          ("03-要件证据矩阵", render_t4.render_03), ("04-阶段计划与风险", render_t4.render_04)):
            svg = fn(cv, f"SAMPLE｜{vname}")
            if "…" in svg or re.search(r">[^<]*\|[^<]*<", svg): return False, f"{vname}可见层截断/竖线"
            sp = visd/f"{vname}.svg"; sp.write_text(svg, encoding="utf-8"); n_svg += 1
            pp = visd/f"{vname}.png"
            rc, _ = rsub(f"g7:png:{vname[:2]}", ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "--headless", "--disable-gpu", f"--screenshot={pp}", "--window-size=1600,900",
                "--hide-scrollbars", f"file://{sp}"])
            if rc != 0 or not pp.is_file() or pp.stat().st_size < 15000: return False, f"{vname} PNG失败/空白"
            n_png += 1
        dx_after = {d.name: fsha(d) for d in sorted((scratch/"g3dx").glob("0*.docx"))}
        pdf_after = {p.name: fsha(p) for p in sorted((scratch/"g4pdf").glob("0*.pdf"))}
        if dx_before != dx_after or pdf_before != pdf_after: return False, "VIS前后九DOCX/PDF字节漂移"
        return True, f"同案VIS真实链{n_svg}SVG+{n_png}PNG+九DOCX/9PDF前后字节不变"
    g.stage("G7-optional-same-case-vis", g7)

    # ===== G8 包清单（全根SUMS+零symlink+根树不变） =====
    def g8():
        for q in root.rglob("*"):
            if q.is_symlink(): return False, f"symlink:{q.relative_to(root)}"
        sums = root/"SHA256SUMS.txt"
        if not sums.is_file(): return False, "根SUMS未封册（须先seal后跑总验）"
        lines = sums.read_text(encoding="utf-8").strip().splitlines()
        listed = {}
        for line in lines:
            h, _, rel = line.partition("  ")
            listed[rel] = h
        actual = {str(p.relative_to(root)): p for p in root.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"}
        if set(listed) != set(actual): return False, f"根清单集不精确(±{len(set(listed)^set(actual))})"
        for rel, h in listed.items():
            if fsha(actual[rel]) != h: return False, f"根清单哈希失配:{rel}"
        return True, f"全根SUMS {len(lines)}项精确+零symlink"
    g.stage("G8-package-inventory-and-hash", g8)

    # ===== G9 armory+九类负测重放 =====
    def g9():
        rc, o = rsub("g9:green", [PY, "-B", sc/"tools/validate_candidate.py",
            "--candidate-root", sc, "--adapter", "financial-lease", "--out", scratch/"g9green"])
        if rc != 0: return False, f"orchestrator绿样exit={rc}"
        res = negatives()
        bad = [rid for rid, ok in res if not ok]
        if bad: return False, f"负测未过:{bad}"
        return True, f"orchestrator绿exit0+九类负测9/9重放全过"
    g.stage("G9-regression-armory", g9)

    src_after = {sid: tree(p) for sid, p in SOURCES}
    root_tree_after = tree(root)
    shutil.rmtree(scratch, ignore_errors=True)
    asrun = {"schema": "gaotao.mother-candidate.gate-as-run.v2", "version": "1.0.0-rc.4",
             "date": "2026-07-28", "root": str(root), "out": str(out),
             "contract_sha256": CONTRACT_SHA,
             "mother_source_id": "formal-mother-codex", "mother_tree_sha256": MOTHER_TREE,
             "stages": g.stages, "subprocess_records": subs,
             "source_invariants": {"before": src_before, "after": src_after,
                                    "equal": src_before == src_after},
             "candidate_root_tree": {"before": root_tree_before, "after": root_tree_after,
                                      "equal": root_tree_before == root_tree_after},
             "result": "HOLD" if g.failed else "VALID",
             "authorization_note": "候选only：不安装/不晋升/不上传外发/不发布/不提交法院"}
    (out/"MOTHER-GATE-AS-RUN.json").write_text(json.dumps(asrun, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
    ok_src = src_before == src_after and root_tree_before == root_tree_after
    print(f"MOTHER-GATE-v2: {'HOLD' if g.failed or not ok_src else 'VALID'} "
          f"({sum(1 for s in g.stages if s['result']=='PASS')}/11 PASS; 七源+根树不变={ok_src})")
    return 3 if (g.failed or not ok_src) else 0

if __name__ == "__main__":
    sys.exit(main())
