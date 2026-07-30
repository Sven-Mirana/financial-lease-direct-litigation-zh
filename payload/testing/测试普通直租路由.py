#!/usr/bin/env python3
"""Small synthetic assertions for the ordinary-direct public route."""
from __future__ import annotations
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sample=json.loads((ROOT/"合成样例-普通直租.json").read_text(encoding="utf-8"))
assert sample["synthetic"] is True
assert sample["route"] == "ordinary-direct"
assert sample["answer_key"] == "CLOSED/ISOLATED"
assert sample["real_party_data"] is False
assert all(value == "verified-synthetic" for value in sample["signals"].values())
print(json.dumps({"status":"PASS","route":"ordinary-direct","synthetic":True},ensure_ascii=False))
