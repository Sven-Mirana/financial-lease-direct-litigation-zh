#!/usr/bin/env python3
"""验证融资租赁起诉阶段 SSOT、在先程序门和跨文书值一致性。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


SCHEMA_PATH = Path(__file__).resolve().parents[1] / "common" / "ssot.schema.json"
FIELD_KEYS = {
    "value",
    "status",
    "source_locator",
    "reviewer",
    "updated_at",
    "used_by_claims",
    "used_by_documents",
}
ASSERTABLE_STATUSES = {"verified", "single-source", "not-applicable"}
BLOCKING_STATUSES = {"ocr-only", "conflict", "missing"}
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DOC_METADATA_KEYS = {"file", "sha256", "artifact_sha256", "layout_note"}
MISSING = object()


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"JSON 根必须为对象：{path}")
    return value


def finding(gate: str, code: str, detail: str) -> dict[str, str]:
    return {"gate": gate, "code": code, "detail": detail}


def resolve_relative_pointer(value: Any, pointer: str) -> Any:
    if pointer == "":
        return value
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        return MISSING
    current = value
    for raw_part in pointer[1:].split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return MISSING
    return current


def normalize_observed_checks(observed: Any) -> list[dict[str, Any]] | None:
    if isinstance(observed, dict) and "mode" in observed:
        return None
    if isinstance(observed, dict) and "whole_value" in observed:
        if set(observed) != {"whole_value"}:
            return None
        return [{"value": observed["whole_value"]}]
    if isinstance(observed, dict) and "single_subfield" in observed:
        if set(observed) != {"single_subfield"}:
            return None
        single = observed["single_subfield"]
        if not isinstance(single, dict) or set(single) != {"ssot_path", "value"}:
            return None
        return [single]
    if isinstance(observed, dict) and "multiple_subfields" in observed:
        if set(observed) != {"multiple_subfields"}:
            return None
        multiple = observed["multiple_subfields"]
        if not isinstance(multiple, dict) or set(multiple) != {"checks"}:
            return None
        observed = multiple
    if isinstance(observed, dict) and "checks" in observed:
        checks = observed.get("checks")
        if not isinstance(checks, list) or not checks or not all(isinstance(item, dict) for item in checks):
            return None
        return checks
    if isinstance(observed, dict) and (
        bool({"ssot_path", "mark"} & set(observed)) or set(observed) <= {"value"}
    ):
        return [observed]
    return [{"value": observed}]


def validate_structure(ssot: dict[str, Any], schema: dict[str, Any]) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    case_code = ssot.get("case_code")
    if not isinstance(case_code, str) or not re.fullmatch(schema["case_code_pattern"], case_code):
        findings.append(finding("STRUCTURE", "INVALID-CASE-CODE", "case_code 必须使用匿名 CASE- 代码"))

    context = ssot.get("validation_context")
    if not isinstance(context, dict):
        findings.append(finding("STRUCTURE", "MISSING-VALIDATION-CONTEXT", "缺少 validation_context"))
    elif context.get("mode") not in schema["validation_modes"]:
        findings.append(finding("STRUCTURE", "INVALID-VALIDATION-MODE", str(context.get("mode"))))

    fields = ssot.get("fields")
    if not isinstance(fields, dict):
        return findings + [finding("STRUCTURE", "MISSING-FIELDS", "缺少 fields 对象")]

    for name in schema["required_fields"]:
        if name not in fields:
            findings.append(finding("STRUCTURE", "MISSING-SSOT-FIELD", name))

    valid_statuses = set(schema["field_statuses"])
    for name, metadata in fields.items():
        if not isinstance(metadata, dict):
            findings.append(finding("STRUCTURE", "INVALID-FIELD", f"{name} 不是字段对象"))
            continue
        missing_keys = FIELD_KEYS - set(metadata)
        if missing_keys:
            findings.append(finding("STRUCTURE", "INCOMPLETE-FIELD", f"{name} 缺少 {sorted(missing_keys)}"))
        if metadata.get("status") not in valid_statuses:
            findings.append(finding("STRUCTURE", "INVALID-STATUS", f"{name}={metadata.get('status')!r}"))
        for list_key in ("used_by_claims", "used_by_documents"):
            if list_key in metadata and not isinstance(metadata[list_key], list):
                findings.append(finding("STRUCTURE", "INVALID-FIELD", f"{name}.{list_key} 必须为数组"))
    return findings


def validate_p0(ssot: dict[str, Any], schema: dict[str, Any]) -> list[dict[str, str]]:
    fields = ssot.get("fields") or {}
    findings: list[dict[str, str]] = []

    readability = fields.get("material_readability") or {}
    route = fields.get("primary_route") or {}
    route_hold = fields.get("route_hold") or {}
    if readability.get("status") in BLOCKING_STATUSES or readability.get("value") not in {"READY", True}:
        findings.append(finding("P0-1", "HOLD-MATERIAL-READABILITY", "关键材料可读性未关闭"))
    if route.get("value") not in schema["routes"] or route.get("status") in BLOCKING_STATUSES:
        findings.append(finding("P0-1", "HOLD-ROUTE", "主路由无效、缺失或冲突"))
    if route_hold.get("value") is True:
        findings.append(finding("P0-1", "HOLD-ROUTE", "route_hold 仍为 true"))

    context = ssot.get("validation_context") or {}
    mode = context.get("mode")
    prior = fields.get("has_effective_judgment_or_mediation") or {}
    withdrawal = fields.get("has_withdrawal_or_arbitration") or {}
    repeat = fields.get("repeat_filing_risk") or {}
    execution_clue = fields.get("execution_materials_as_clue_only") or {}
    prior_review = fields.get("prior_proceeding_review") or {}
    if mode == "production-intake":
        prior_signal = prior.get("value") is True or withdrawal.get("value") is True or execution_clue.get("value") is True
        if prior_signal and prior_review.get("value") != "ISOLATED-NOT-SAME-CLAIM":
            findings.append(finding("P0-2", "HOLD-PRIOR-PROCEEDING", "存在在先程序线索，尚未证明本次诉请相互隔离"))
        if repeat.get("value") in {True, "unknown", "PENDING"} or repeat.get("status") in BLOCKING_STATUSES:
            findings.append(finding("P0-2", "HOLD-REPEAT-FILING", "重复起诉风险未关闭"))
        if prior_review.get("status") in BLOCKING_STATUSES:
            findings.append(finding("P0-2", "HOLD-PRIOR-PROCEEDING", "在先程序双维检索尚未完成原页复核"))
    elif mode == "retrospective-benchmark":
        if not DATE_PATTERN.fullmatch(str(context.get("cutoff") or "")) or not context.get("cutoff_basis"):
            findings.append(finding("P0-2B", "HOLD-BENCHMARK-CUTOFF", "历史基准 cutoff 必须是有依据的 YYYY-MM-DD 起诉前截点"))
        for key in ("input_manifest_sha256", "answer_key_manifest_sha256"):
            if not SHA256_PATTERN.fullmatch(str(context.get(key) or "")):
                findings.append(finding("P0-2B", "HOLD-BENCHMARK-MANIFEST", f"{key} 不是完整 sha256"))
        for key in ("input_file_count", "answer_key_file_count"):
            value = context.get(key)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                findings.append(finding("P0-2B", "HOLD-BENCHMARK-EMPTY-SET", f"{key} 必须为正整数"))
        overlap = context.get("content_overlap_count")
        if not isinstance(overlap, int) or isinstance(overlap, bool) or overlap != 0:
            findings.append(finding("P0-2B", "HOLD-ANSWER-KEY-CONTENT-OVERLAP", f"content_overlap_count={overlap!r}"))
        temporal_sha = context.get("input_temporal_audit_sha256")
        if not SHA256_PATTERN.fullmatch(str(temporal_sha or "")):
            findings.append(finding("P0-2B", "HOLD-BENCHMARK-TEMPORAL-AUDIT", "输入时间审计缺少完整 sha256"))
        temporal_keys = (
            "input_temporal_files_reviewed",
            "input_temporal_pre_cutoff_count",
            "input_temporal_post_cutoff_count",
            "input_temporal_uncertain_count",
        )
        temporal_values = {key: context.get(key) for key in temporal_keys}
        temporal_counts_valid = all(
            isinstance(value, int) and not isinstance(value, bool) and value >= 0
            for value in temporal_values.values()
        )
        if not temporal_counts_valid:
            findings.append(finding("P0-2B", "HOLD-BENCHMARK-TEMPORAL-AUDIT", "输入时间审计计数无效或缺失"))
        else:
            input_count = context.get("input_file_count")
            temporal_clean = (
                temporal_values["input_temporal_files_reviewed"] == input_count
                and temporal_values["input_temporal_pre_cutoff_count"] == input_count
                and temporal_values["input_temporal_post_cutoff_count"] == 0
                and temporal_values["input_temporal_uncertain_count"] == 0
            )
            if not temporal_clean:
                findings.append(
                    finding(
                        "P0-2B",
                        "HOLD-BENCHMARK-TEMPORAL-CONTAMINATION",
                        "输入集未全部证明属于起诉前截点",
                    )
                )
        if context.get("input_temporal_audit_verdict") != "READY":
            findings.append(finding("P0-2B", "HOLD-BENCHMARK-TEMPORAL-AUDIT", "输入时间审计未 READY"))
        if context.get("benchmark_manifest_verdict") != "READY":
            findings.append(finding("P0-2B", "HOLD-BENCHMARK-MANIFEST", "双 manifest 冻结报告未 READY"))
        if context.get("answer_key_isolation_mode") not in {"physical-directories", "logical-allowlist"}:
            findings.append(finding("P0-2B", "HOLD-ANSWER-KEY-ISOLATION", "答案集隔离模式缺失或无效"))
        if context.get("answer_key_isolated") is not True:
            findings.append(finding("P0-2B", "HOLD-ANSWER-KEY-ISOLATION", "裁判答案集未隔离"))
        phase = context.get("phase")
        if phase not in {"input-frozen", "drafts-frozen", "answer-key-opened", "review-complete"}:
            findings.append(finding("P0-2B", "INVALID-BENCHMARK-PHASE", str(phase)))
        if context.get("answer_key_opened_after_draft_freeze") is True and not SHA256_PATTERN.fullmatch(str(context.get("draft_freeze_sha256") or "")):
            findings.append(finding("P0-2B", "HOLD-DRAFT-FREEZE", "答案集已打开但缺少文书冻结 sha256"))
        if phase in {"answer-key-opened", "review-complete"} and context.get("answer_key_opened_after_draft_freeze") is not True:
            findings.append(finding("P0-2B", "HOLD-BENCHMARK-CONTAMINATION", "答案集阶段与解封记录不一致"))

    for name in schema["blocking_fields"]:
        metadata = fields.get(name) or {}
        if metadata.get("status") in BLOCKING_STATUSES:
            findings.append(finding("P0-3", "HOLD-SSOT-FIELD", f"{name}={metadata.get('status')}"))
        if metadata.get("status") in {"verified", "single-source"} and not metadata.get("source_locator"):
            findings.append(finding("P0-3", "HOLD-SOURCE-LOCATOR", f"{name} 缺少 source_locator"))
    return findings


def validate_doc_values(ssot: dict[str, Any], values: dict[str, Any]) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    fields = ssot.get("fields") or {}
    document_field_count = 0
    for document, payload in (values.get("documents") or {}).items():
        if not isinstance(payload, dict):
            findings.append(finding("P0-3", "INVALID-DOC-VALUES", f"{document} 不是对象"))
            continue
        artifact_sha = payload.get("artifact_sha256") or payload.get("sha256")
        if not SHA256_PATTERN.fullmatch(str(artifact_sha or "")):
            findings.append(finding("P0-3", "INVALID-DOC-VALUES", f"{document}.artifact_sha256 不是完整 sha256"))
        if "fields" in payload:
            pairs = payload.get("fields")
            if not isinstance(pairs, dict):
                findings.append(finding("P0-3", "INVALID-DOC-VALUES", f"{document}.fields 不是对象"))
                continue
        else:
            pairs = {key: value for key, value in payload.items() if key not in DOC_METADATA_KEYS}
        if not pairs:
            findings.append(finding("P0-3", "INVALID-DOC-VALUES", f"{document} 缺少逐字段 fields 映射"))
            continue
        document_field_count += len(pairs)
        for name, observed in pairs.items():
            metadata = fields.get(name)
            if not isinstance(metadata, dict):
                findings.append(finding("P0-3", "HOLD-CONSISTENCY", f"{document} 使用未知字段 {name}"))
                continue
            status = metadata.get("status")
            checks = normalize_observed_checks(observed)
            if checks is None:
                findings.append(finding("P0-3", "INVALID-DOC-VALUES", f"{document}.{name}.checks 无效"))
                continue
            for index, check in enumerate(checks):
                observed_value = check.get("value")
                pending_mark = check.get("mark")
                pointer = check.get("ssot_path", "")
                expected_value = resolve_relative_pointer(metadata.get("value"), pointer)
                suffix = f"[{index}]" if len(checks) > 1 else ""
                if expected_value is MISSING:
                    findings.append(
                        finding("P0-3", "INVALID-DOC-VALUES", f"{document}.{name}{suffix}.ssot_path 无效")
                    )
                    continue
                if (
                    status in ASSERTABLE_STATUSES
                    and pointer == ""
                    and isinstance(expected_value, (dict, list))
                    and not isinstance(observed_value, type(expected_value))
                ):
                    findings.append(
                        finding(
                            "P0-3",
                            "INVALID-DOC-VALUES",
                            f"{document}.{name}{suffix} 将结构化 SSOT 值压成无路径标量",
                        )
                    )
                    continue
                if status in ASSERTABLE_STATUSES and observed_value != expected_value:
                    findings.append(
                        finding("P0-3", "HOLD-CONSISTENCY", f"{document}.{name}{suffix} 与 SSOT 不一致")
                    )
                if (
                    status in BLOCKING_STATUSES
                    and observed_value not in (None, "", "待核实", "待核", "HOLD")
                    and pending_mark not in {"待核实", "待核", "待补", "HOLD"}
                ):
                    findings.append(
                        finding("P0-3", "HOLD-EVIDENCE", f"{document}.{name}{suffix} 对阻断字段作出确定陈述")
                    )
    if document_field_count == 0 and values.get("values"):
        findings.append(finding("P0-3", "INVALID-DOC-VALUES", "全局 values 不能替代逐文书 fields 映射"))
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="验证融资租赁案件 SSOT")
    parser.add_argument("--ssot", type=Path, required=True)
    parser.add_argument("--doc-values", type=Path)
    parser.add_argument("--json-report", type=Path)
    args = parser.parse_args()

    schema = load_json(SCHEMA_PATH)
    ssot = load_json(args.ssot)
    findings = validate_structure(ssot, schema)
    findings.extend(validate_p0(ssot, schema))
    if args.doc_values:
        findings.extend(validate_doc_values(ssot, load_json(args.doc_values)))

    verdict = "READY" if not findings else "HOLD"
    report = {
        "case_code": ssot.get("case_code"),
        "route": ((ssot.get("fields") or {}).get("primary_route") or {}).get("value"),
        "validation_mode": (ssot.get("validation_context") or {}).get("mode"),
        "benchmark_phase": (ssot.get("validation_context") or {}).get("phase"),
        "verdict": verdict,
        "findings": findings,
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.json_report:
        args.json_report.parent.mkdir(parents=True, exist_ok=True)
        args.json_report.write_text(rendered + "\n", encoding="utf-8")
    return 0 if verdict == "READY" else 2


if __name__ == "__main__":
    sys.exit(main())
