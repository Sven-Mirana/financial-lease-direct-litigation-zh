#!/usr/bin/env python3
"""clean-input生产runner：盲稿md→九DOCX→九PDF→全部逐页PNG+hashes/PAGE-MANIFEST+AS-RUN。
用法: run_produce.py <adapter根> <输出目录(adapter根外或e2e内)>
exit 0=九件全链成功；非零=失败（不留部分冻结产物）。"""
import sys, subprocess, hashlib, json, re, os
from pathlib import Path
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def find_soffice():
    c = Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies"
    s = c/"bin/override/soffice"
    return (str(s), {"FONTCONFIG_FILE": str(c/"native/libreoffice-headless/libreoffice/LibreOfficeDev.app/Contents/Resources/fontconfig/fonts.conf"),
                     "FONTCONFIG_PATH": str(c/"native/libreoffice-headless/libreoffice/LibreOfficeDev.app/Contents/Resources/fontconfig"),
                     "PATH": str(c/"bin/override")+":"+os.environ.get("PATH","")}) if s.is_file() else (None,{})
def main():
    if len(sys.argv) < 3: print("用法见docstring"); return 2
    root, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    src = root/"example/盲稿md"
    mds = sorted(src.glob("0*.md"))
    if len(mds) != 9: print(f"FAIL: 盲稿md非9件({len(mds)})"); return 3
    (out/"docx").mkdir(parents=True, exist_ok=True)
    r = subprocess.run([sys.executable,"-B",str(root/"tools/md_to_docx.py"),str(src),str(out/"docx")],capture_output=True,text=True)
    if r.returncode: print("FAIL转换:",r.stdout[-200:]); return 3
    docx = sorted((out/"docx").glob("0*.docx"))
    if len(docx) != 9: print("FAIL: DOCX非9"); return 3
    soffice, env2 = find_soffice()
    if not soffice: print("FAIL: 无soffice渲染链"); return 3
    env = dict(os.environ); env.update(env2)
    (out/"pdf").mkdir(exist_ok=True); (out/"preview").mkdir(exist_ok=True)
    subprocess.run([soffice,"--headless","--convert-to","pdf","--outdir",str(out/"pdf")]+[str(d) for d in docx],capture_output=True,env=env,timeout=600)
    pdfs = sorted((out/"pdf").glob("0*.pdf"))
    if len(pdfs) != 9: print(f"FAIL: PDF非9({len(pdfs)})"); return 3
    page_manifest = []
    for pdf in pdfs:
        subprocess.run(["pdftoppm","-png","-r","110",str(pdf),str(out/"preview"/(pdf.stem+"-页"))],capture_output=True,env=env,timeout=300)
        info = subprocess.run(["pdfinfo",str(pdf)],capture_output=True,text=True,env=env).stdout
        pages = int(next(l for l in info.splitlines() if l.startswith("Pages:")).split()[-1])
        pngs = sorted((out/"preview").glob(f"{pdf.stem}-页-*.png"))
        if len(pngs) != pages: print(f"FAIL: {pdf.stem} PDF{pages}页≠PNG{len(pngs)}"); return 3
        if any(p.stat().st_size < 8192 for p in pngs): print(f"FAIL: {pdf.stem}存在疑似空白页"); return 3
        page_manifest.append({"doc": pdf.stem, "pdf_sha256": sha(pdf), "pages": pages, "png_count": len(pngs)})
    hashes = {p.name: sha(p) for p in docx}
    (out/"HASHES-MANIFEST.json").write_text(json.dumps({"nine_docx": hashes, "canonical_07": "07-诉讼案件办案方案工作底稿.docx" if "07-诉讼案件办案方案工作底稿.docx" in hashes else None},ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    (out/"PAGE-MANIFEST.json").write_text(json.dumps(page_manifest,ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    (out/"AS-RUN.json").write_text(json.dumps({"tool":"run_produce.py","exit_code":0,"docx":9,"pdf":9,"png_total":sum(p['png_count'] for p in page_manifest)},ensure_ascii=False,indent=1)+"\n",encoding="utf-8")
    print(f"RUNNER-OK: 9docx/9pdf/{sum(p['png_count'] for p in page_manifest)}png")
    return 0
if __name__ == "__main__":
    sys.exit(main())
