#!/usr/bin/env python3
"""候选级受信orchestrator（r1.3合同bf12ef9a）：外层入口，fail-closed；不受信validator只在根外execution copy运行，源候选逐字节零写入。

用法: validate_candidate.py --candidate-root <根> --adapter <financial-lease|sales-contract> --out <根外目录>
门序：--out根外校验 → 精确清单（实际普通文件集合==SHA256SUMS集合+全哈希验证）→ 全候选零symlink
→ 候选树前快照 → adapter validator真实子进程 → 解析其AS-RUN逐armory核对g9:red/green+六基础标签
（缺失/重复=自身nonzero HOLD-G9，不信任adapter退出码单独结论）→ 候选树后快照逐字节比对。
exit 0=VALID；3=INVALID；2=用法错误。
"""
import sys, os, json, hashlib, subprocess
from pathlib import Path

BASE_LABELS = ["selftest:layout", "selftest:chinese", "selftest:desensitize",
               "gate:layout", "gate:chinese", "gate:desensitize"]

def fsha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def tree_snapshot(root):
    files = sorted((p for p in Path(root).rglob("*") if p.is_file() and not p.is_symlink()),
                   key=lambda p: p.relative_to(root).as_posix())
    dd = hashlib.sha256()
    for p in files:
        b = p.read_bytes()
        dd.update(p.relative_to(root).as_posix().encode()+b"\0"+hashlib.sha256(b).hexdigest().encode()+b"\0"+str(len(b)).encode()+b"\n")
    return dd.hexdigest(), len(files)

def main():
    args = sys.argv[1:]
    try:
        root = Path(args[args.index("--candidate-root")+1]).resolve()
        adapter = args[args.index("--adapter")+1]
        out = Path(args[args.index("--out")+1]).resolve()
    except (ValueError, IndexError):
        print(__doc__); return 2
    errs = []
    # ① out须在候选根外
    if str(out).startswith(str(root) + os.sep) or out == root:
        print("HOLD-INVENTORY: --out落入候选根内，拒绝"); return 3
    out.mkdir(parents=True, exist_ok=True)
    # ② 精确清单：实际普通文件集合==manifest集合（manifest自身除外）+全哈希验证
    man = root/"SHA256SUMS.txt"
    if not man.is_file():
        print("HOLD-INVENTORY: SHA256SUMS.txt缺失"); return 3
    listed = {}
    for ln in man.read_text(encoding="utf-8").strip().split("\n"):
        h, rel = ln.split(None, 1)
        listed[rel.strip()] = h
    actual = {p.relative_to(root).as_posix(): p for p in root.rglob("*")
              if p.is_file() and not p.is_symlink() and p.relative_to(root).as_posix() != "SHA256SUMS.txt"}
    extra = set(actual) - set(listed)
    missing = set(listed) - set(actual)
    if extra: errs.append(("HOLD-INVENTORY", f"清单外额外文件: {sorted(extra)[:5]}"))
    if missing:
        errs.append(("HOLD-INVENTORY", f"清单缺实体: {sorted(missing)[:5]}"))
        for rel in missing:
            if rel.startswith(f"adapters/{adapter}/") and (root/rel).is_symlink():
                errs.append(("HOLD-DONOR-BINDING", f"所选adapter实体被symlink顶替: {rel}"))  # 合同锁定(RT-09/10外层)
                break
    for rel, h in listed.items():
        if rel in actual and fsha(actual[rel]) != h:
            errs.append(("HOLD-INVENTORY", f"哈希失配: {rel}"))
    # ③ 全候选零symlink（逐项lstat）
    adapter_binding_hit = False
    for q in root.rglob("*"):
        if q.is_symlink():
            rel_q = q.relative_to(root).as_posix()
            errs.append(("HOLD-ENTITY", f"候选内symlink: {rel_q}"))
            if rel_q.startswith(f"adapters/{adapter}/") and not adapter_binding_hit:
                errs.append(("HOLD-DONOR-BINDING", f"所选adapter内symlink违反绑定合同: {rel_q}"))  # 合同锁定(RT-09/10外层)
                adapter_binding_hit = True
    if errs:
        for h, m in errs[:20]: print(f"{h}: {m}")
        print(f"INVALID: {len(errs)}"); return 3
    # ④ 源候选树前快照
    pre, pre_n = tree_snapshot(root)
    # ⑤ 不受信validator只在根外一次性execution copy运行（源候选零写入隔离）
    aroot_src = root/"adapters"/adapter
    if not (aroot_src/"tools/validate_package.py").is_file():
        print("HOLD-ENTITY: adapter validator缺失"); return 3
    import shutil as _sh
    exec_root = out/"execution-copy"
    if exec_root.exists(): _sh.rmtree(exec_root)
    _sh.copytree(aroot_src, exec_root/"adapters"/adapter, symlinks=True)
    aroot = exec_root/"adapters"/adapter
    for q in aroot.rglob("*"):
        try: os.chmod(q, 0o755 if q.is_dir() else 0o644)
        except OSError: pass
    fz = aroot/"e2e/frozen-07"
    if fz.is_dir():
        for q in fz.iterdir():
            try: os.chmod(q, 0o444)
            except OSError: pass
    aout = out/f"{adapter}-asrun"
    r = subprocess.run([sys.executable, "-B", str(aroot/"tools/validate_package.py"), str(aroot), "--out", str(aout)],
                       capture_output=True, text=True, timeout=1800)
    adapter_exit = r.returncode
    # ⑥ 解析AS-RUN：六基础标签+逐armory红绿，缺失/重复=HOLD-G9（不信任adapter exit单独结论）
    asrun_p = aout/"PACKAGE-AS-RUN.json"
    labels = []
    if asrun_p.is_file():
        rec = json.loads(asrun_p.read_text(encoding="utf-8"))
        labels = [x["label"] for x in rec.get("subprocess_records", [])]
    try:
        aj = json.loads((aroot/"adapter.json").read_text(encoding="utf-8"))
        armory_ids = [it["id"] for it in aj.get("regression_armory", [])]
    except Exception as e:
        print(f"HOLD-G9: adapter.json不可读: {e}"); return 3
    required = list(BASE_LABELS) + [f"g9:{i}:{c}" for i in armory_ids for c in ("red", "green")]
    for lab in required:
        n = labels.count(lab)
        if n == 0: errs.append(("HOLD-G9", f"AS-RUN缺必需标签: {lab}"))
        elif n > 1: errs.append(("HOLD-G9", f"AS-RUN标签重复: {lab}×{n}"))
    # ⑦ 候选树后快照
    post, post_n = tree_snapshot(root)
    if (pre, pre_n) != (post, post_n):
        errs.append(("HOLD-INVENTORY", f"总验前后候选树漂移: {pre[:12]}({pre_n})→{post[:12]}({post_n})"))
    # 汇总（orchestrator独立于adapter退出码给出结论）
    (out/"ORCHESTRATOR-AS-RUN.json").write_text(json.dumps({
        "candidate_root": str(root), "adapter": adapter,
        "adapter_exit": adapter_exit, "labels_seen": labels,
        "required_labels": required,
        "pre_tree": pre, "post_tree": post,
        "holds": [f"{h}: {m}" for h, m in errs],
        "result": "INVALID" if (errs or adapter_exit != 0) else "VALID"
    }, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
    if errs:
        for h, m in errs[:20]: print(f"{h}: {m}")
        print(f"INVALID: orchestrator {len(errs)}项（adapter_exit={adapter_exit}）"); return 3
    if adapter_exit != 0:
        for ln in r.stdout.splitlines():
            if ln.startswith("HOLD-"): print(ln)  # adapter合同标签原样透传
        print(f"INVALID: adapter validator exit={adapter_exit}")
        return 3
    print(f"VALID: 精确清单+零symlink+adapter子进程exit0+AS-RUN必需标签{len(required)}项齐备唯一+候选树前后逐字节不变")
    return 0

if __name__ == "__main__":
    sys.exit(main())
