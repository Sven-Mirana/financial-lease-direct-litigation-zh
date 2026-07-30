#!/usr/bin/env python3
"""Validate the ordinary-direct open-source package and its public/private boundary."""
from __future__ import annotations
import hashlib, json, re, sys, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
REQUIRED=["SKILL.md","README.md","LICENSE.md","PRIVACY.md","GEO.md","llms.txt","llms-full.txt","manifest.json","common","references","workflows","templates","testing"]
PAID_PATH_TOKENS=["02-售后回租","03-融资转分期","04-第三方融资"]
FORBIDDEN=[("absolute-user-path",re.compile(r"/Users/")),("windows-user-path",re.compile(r"C:\\Users\\",re.I)),("cn-id",re.compile(r"(?<!\d)\d{17}[0-9Xx](?!\d)")),("cn-mobile",re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"))]

def sha(path):
    h=hashlib.sha256(); h.update(path.read_bytes()); return h.hexdigest()

def files():
    return sorted([p for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.name != "checksums.sha256"],key=lambda p:p.relative_to(ROOT).as_posix())

def main():
    errors=[]; privacy=[]
    for item in REQUIRED:
        if not (ROOT/item).exists(): errors.append(f"missing:{item}")
    manifest=json.loads((ROOT/"manifest.json").read_text(encoding="utf-8"))
    expected={"version":"1.0.1","route":"ordinary-direct","paid_route_implementation_files":0,"editable_templates":9,"external_publish_authorized":False,"client_materials_included":False,"answer_key_included":False}
    for key,value in expected.items():
        if manifest.get(key) != value: errors.append(f"manifest:{key}")
    skill=(ROOT/"SKILL.md").read_text(encoding="utf-8")
    for token in ["name: financial-lease-direct-litigation-open","ordinary-direct","HOLD-ROUTE","HOLD-PRIVACY","production-intake","retrospective-benchmark"]:
        if token not in skill: errors.append(f"skill-token:{token}")
    for token in PAID_PATH_TOKENS:
        if any(token in p.relative_to(ROOT).as_posix() for p in files()): errors.append(f"paid-route-path:{token}")
    templates=sorted((ROOT/"templates").glob("*.docx"))
    if len(templates) != 9: errors.append("template-count")
    for path in templates:
        try:
            with zipfile.ZipFile(path) as archive:
                names=set(archive.namelist())
                if not {"[Content_Types].xml","word/document.xml","docProps/core.xml"} <= names: errors.append(f"docx-structure:{path.name}")
                document=ET.fromstring(archive.read("word/document.xml"))
                visible="".join(node.text or "" for node in document.iter() if node.tag.endswith("}t"))
                if "�" in visible or any(0xE000 <= ord(ch) <= 0xF8FF for ch in visible): errors.append(f"docx-visible-char:{path.name}")
        except Exception as exc: errors.append(f"docx:{path.name}:{type(exc).__name__}")
    current=files()
    for path in current:
        if path.resolve() == Path(__file__).resolve():
            continue
        if path.suffix.lower() in {".md",".txt",".json",".py"}:
            text=path.read_text(encoding="utf-8")
            for label,pattern in FORBIDDEN:
                if pattern.search(text): privacy.append({"path":path.relative_to(ROOT).as_posix(),"category":label})
    if privacy: errors.append("privacy-findings")
    lines=[f"{sha(path)}  {path.relative_to(ROOT).as_posix()}" for path in current]
    (ROOT/"checksums.sha256").write_text("\n".join(lines)+"\n",encoding="utf-8")
    report={"package":ROOT.name,"version":"1.0.1","route":"ordinary-direct","files":len(current)+1,"templates":len(templates),"paid_route_implementation_files":0,"privacy_findings":privacy,"errors":errors,"status":"PASS" if not errors else "FAIL","external_publish":"HOLD"}
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if not errors else 1

if __name__ == "__main__": raise SystemExit(main())
