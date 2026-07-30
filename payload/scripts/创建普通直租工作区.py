#!/usr/bin/env python3
"""Create an isolated ordinary-direct workspace from the public templates."""
from __future__ import annotations
import argparse, json, shutil
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--mode", choices=["production-intake", "retrospective-benchmark"], required=True)
    args=parser.parse_args()
    target=args.workspace.resolve()
    if target.exists(): raise RuntimeError(f"refusing to overwrite: {target}")
    (target/"documents").mkdir(parents=True)
    for template in sorted((PACKAGE/"templates").glob("*.docx")):
        shutil.copy2(template, target/"documents"/template.name)
    state={"package_version":"1.0.1","route":"ordinary-direct","mode":args.mode,"answer_key":"CLOSED/ISOLATED" if args.mode=="retrospective-benchmark" else "NOT-APPLICABLE","external_publish":"HOLD"}
    (target/"workspace-state.json").write_text(json.dumps(state,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"status":"READY","workspace":target.name,"templates":9},ensure_ascii=False))
    return 0

if __name__ == "__main__": raise SystemExit(main())
