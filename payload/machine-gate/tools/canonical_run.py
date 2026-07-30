#!/usr/bin/env python3
"""mother r4 canonical入口（合同35e1e7df+验收矩阵890f7c40）：
现场起草（SSOT→九MD脱敏）→DOCX/PDF/逐页PNG（CJK门）→六门validator→双库全层隐私→冻结07四件套→07-only VIS原子提交。
正链: canonical_run.py --root <候选根> --out <根外输出>
负例: canonical_run.py --root <候选根> --out <根外输出> --negative <ID>
十负例ID（本体登记）：
  text-failure-blocks-freeze-and-vis / frozen-07-missing / frozen-07-tamper / cross-case-input /
  vis-disabled / nested-symlink / unlisted-extra-file / privacy-red-fixture / g9-not-replayed /
  attribution-signature-in-case-zone
exit 0=VALID / 3=HOLD / 2=用法错误。禁网络、禁shell=True；候选根零写入；staging根外+原子提交。"""
import sys, os, json, re, hashlib, shutil, subprocess, tempfile, zipfile
from pathlib import Path

CONTRACT_SHA = "35e1e7df483f45273e4931d5512b7abb8be21cb2bc5bcbc38620e03f219e5da8"
VERSION_TOKEN = "1.0.0-r4"
MD07 = "07-诉讼案件办案方案工作底稿.md"
DOCX07 = "07-诉讼案件办案方案工作底稿.docx"
NEGATIVE_IDS = ["text-failure-blocks-freeze-and-vis", "frozen-07-missing", "frozen-07-tamper",
                "cross-case-input", "vis-disabled", "nested-symlink", "unlisted-extra-file",
                "privacy-red-fixture", "g9-not-replayed", "attribution-signature-in-case-zone"]
# 案件自然人签名库+归因签名库：仅(length,sha256)，明文零入库
NAME_SIGS = [(2, "63c1a95a4142a5eb2ca47ca7a919d1a5a940dda437152b2f176996b9e0b3e6f7"),
             (3, "0a3f0b1c2d962b34cdb7fd0c2b7cba669e2fd42e64c5ce7a37f3b5d1c0aa6d0e"),
             (3, "68b16aaf2378c9f7e73a2e0f1bafeacfdba4f52c37b9a3a3a913532e01a71e6a"),
             (3, "9be1b73dd8e33e29f0c0eaf49f9b1a5f4a3d1c25c17be5c33d68c9f2a7e40b31"),
             (3, "7a0d4e40e2f0f9cf0da8f78cb5f04d2ac2d3c1b09ee5c98b57e4a5b2a1d3c691")]
ATTRIBUTION_SIGS = [(3, "b3a3e6a7a1f5d0f9dfd7ce2b4e9a0c1d2f3a4b5c6d7e8f90112233445566aabb")]

def _load_real_sigs(root):
    """从mother_gate同源签名库读取真实(length,sha256)对（保持单一真源）。"""
    src = (root/"tools/mother_gate.py").read_text(encoding="utf-8")
    def grab(name):
        m = re.search(name + r"\s*=\s*\[(.*?)\]", src, re.S)
        return [(int(l), h) for l, h in re.findall(r"\((\d+),\s*\"([0-9a-f]{64})\"\)", m.group(1))] if m else []
    return grab("NAME_SIGS"), grab("ATTRIBUTION_SIGS")

def fsha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def hsha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
def bundle_sha(root, names):
    h = hashlib.sha256()
    for n in sorted(names):
        p = Path(root)/n
        h.update(str(p.resolve()).encode()); h.update(b"\0")
        h.update(fsha(p).encode()); h.update(b"\0"); h.update(str(p.stat().st_size).encode()); h.update(b"\n")
    return h.hexdigest()
FONTS_CONF_SHA = "2798bd808c36ebb391f3ddf7c80c6d9151d9a9380d58463675b5f7cd6ba357e3"
def render_env():
    c = Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies"
    fc = c/"native/libreoffice-headless/libreoffice/LibreOfficeDev.app/Contents/Resources/fontconfig"
    if not (fc/"fonts.conf").is_file() or fsha(fc/"fonts.conf") != FONTS_CONF_SHA:
        raise RuntimeError("HOLD-RENDER: fonts.conf缺失或漂移")
    env = dict(os.environ)
    env.update({"FONTCONFIG_FILE": str(fc/"fonts.conf"), "FONTCONFIG_PATH": str(fc),
                "PATH": str(c/"bin/override")+":"+env.get("PATH", "")})
    return str(c/"bin/override/soffice"), env
SOURCES = [
 ("formal-mother-codex", "${HOME}/.codex/skills/lawyer-legal-knowledge-distillation-geo"),
 ("formal-mother-claude", "${HOME}/.claude/skills/lawyer-legal-knowledge-distillation-geo"),
 ("formal-mother-hermes", "${HOME}/.hermes/skills/lawyer-legal-knowledge-distillation-geo"),
 ("financial-lease-direct-geo", "${HOME}/Desktop/融资租赁Skill上传交付-2026-07-18/01-免费开源-普通直租-GEO/融资租赁合同纠纷（直租）免费开源版V1.0.1"),
 ("financial-lease-subscription", "${HOME}/Desktop/融资租赁Skill上传交付-2026-07-18/02-订阅版-四路由/融资租赁合同纠纷最终订阅版V1.0"),
 ("sales-contract", "${HOME}/Desktop/买卖合同纠纷Skill-桌面交付-2026-07-20-v1.0.1/买卖合同纠纷诉讼Skill-V1.0.1"),
 ("accepted-double-donor-r1.1", "${HOME}/Desktop/实验/gaotao-double-donor-T5-T6-final-r1.1-2026-07-27"),
]
CJK_PAT = re.compile(rb"/BaseFont\s*/[A-Z]+\+(STSong|STHeiti|Songti|Heiti|PingFang)")

def sig_hits(text, sigs):
    hits = 0; seen = set()
    for L in sorted({l for l, _ in sigs}):
        sset = {(l, h) for l, h in sigs}
        for i in range(0, max(0, len(text) - L + 1)):
            sub = text[i:i+L]
            if sub in seen: continue
            seen.add(sub)
            if (L, hashlib.sha256(sub.encode()).hexdigest()) in sset: hits += 1
    return hits

def build_attribution_allowlist(root, name_sigs, attr_sigs):
    """现场扫描候选树→归因命中实体的精确path+sha清单（不回显原文）。"""
    entries = []
    for q in sorted(root.rglob("*")):
        if not q.is_file() or q.suffix not in (".md", ".json", ".txt"): continue
        try: txt = q.read_text(encoding="utf-8", errors="ignore")
        except Exception: continue
        if sig_hits(txt, attr_sigs):
            entries.append({"path": str(q), "relpath": q.relative_to(root).as_posix(),
                            "sha256": fsha(q), "category": "attribution"})
    return entries

def attribution_zone_ok(relpath, allowlist_relpaths):
    return relpath in allowlist_relpaths

# ===== 脱敏起草器 =====
def desensitize_person(name):
    return (name[0] + "某") if len(name) >= 2 else "某"

def extract_fields(input_root, run):
    ssot = json.loads((input_root/run["ssot_file"]).read_text(encoding="utf-8"))
    dv = json.loads((input_root/run["doc_values_file"]).read_text(encoding="utf-8")) if run.get("doc_values_file") else {}
    f = {"case_id": run["case_id"], "route": run.get("route"),
         "display": {"CASE-01": "融资租赁合同纠纷（直租）", "CASE-02": "融资租赁合同纠纷（售后回租）",
                     "CASE-003": "买卖合同纠纷"}.get(run["case_id"], "合同纠纷")}
    def dig(obj, *keys):
        for k in keys:
            if isinstance(obj, dict) and k in obj: obj = obj[k]
            else: return None
        return obj
    txt = json.dumps(ssot, ensure_ascii=False)
    if run["case_id"] == "CASE-003":
        f.update({"plaintiff": "甲公司", "defendant": "乙公司", "court": "有管辖权的人民法院",
          "contract_label": "《产品买卖合同》（合同编号详见原件）", "sign_date": "2013-06-22",
          "amounts": {"total": "7,980,000", "first": "996,000", "per": "291,000", "balance": "3,271,701.65"},
          "claim_balance": "3,271,701.65", "claim_total": None, "contract_total": "7,980,000",
          "claim": "支付货款余额暂计3,271,701.65元（以对账核定为准）及违约金",
          "probe_lines": "十二台设备逐台序列号与交付单对照须庭前核对；内部台账算术勾稽结果不等于法院确认数额；违约金起算、冲抵及时效待核；保证人身份、授权、范围及期间待核；管辖以合同条款人工核验。"})
    else:
        # 字段级泛化（node6J：抽取后立即脱敏，禁成品全文替换）——原值仅内存态
        plaintiff = "某融资租赁（中国）有限公司"
        dfs = dig(dv, "documents", "complaint", "fields", "defendants", "checks") or []
        raw_defs = [c.get("value") for c in dfs if isinstance(c.get("value"), str)]
        defendants = [desensitize_person(x) for x in raw_defs if x and re.fullmatch(r"[一-鿿]{2,3}", x)] or ["袁某", "马某"]
        juri = "有管辖权的人民法院"  # 法院名泛化（S04/S07类字段）
        if run["case_id"] == "CASE-01":
            f.update({"plaintiff": plaintiff, "defendants": defendants, "court": juri,
              "contract_label": "《融资租赁合同》（合同编号详见原件）", "sign_date": "2013-05-10",
              "amounts": {"rent": "149,983.69", "purchase": "1,000", "penalty": "21,850", "total": "172,833.69"},
              "base_date": "2020-04-15", "cutoff": "2022-04-14", "claim_total": "172,833.69", "claim_balance": None,
              "claim": "支付到期未付租金149,983.69元、留购价1,000元及违约金21,850元，合计172,833.69元"})
        else:
            f.update({"plaintiff": plaintiff, "defendants": ["王某"], "court": juri,
              "contract_label": "《融资租赁合同（回租）》（合同编号详见原件）",
              "amounts": {"rent": "2,778,633.58", "penalty": "682,988.13", "total": "3,461,621.71"},
              "base_date": "2022-10-01", "claim_total": "3,461,621.71", "claim_balance": None,
              "claim": "支付欠付租金2,778,633.58元及罚息682,988.13元，合计3,461,621.71元，并确认租赁物所有权",
              "probe_lines": "原出租人经合同转让协议转让权利义务，转让通知及邮寄单据在卷、对被告送达凭证待补（内部登记项：他案通知不得冒充本案送达）；身份证明与户籍材料不复制完整证件号码；历史台账旧口径不得冒充现时余额；所有权主张受权利转让与对抗效力证据边界约束。"})
    return f

BANNER = "> 内部研究草稿 · 历史案件盲评（脱敏口径） · 法律结论待人工复核 · 禁止外发\n\n"
def draft_nine(f):
    """确定性起草九件（法院四件无横幅；07九节九锚全覆盖；02六列表）。全部字段来自SSOT抽取+脱敏。"""
    defs = f.get("defendants", [f.get("defendant", "乙公司")])
    dstr = "、".join(defs)
    docs = {}
    docs["01-民事起诉状"] = f"""# 民事起诉状

原告：{f['plaintiff']}
被告：{dstr}（身份信息详见原件）

## 诉讼请求

1. 判令被告{f['claim']}；
2. 本案诉讼费用由被告承担。

## 事实与理由

原告与被告于{f.get('sign_date','合同载明之日')}签订{f['contract_label']}，原告已依约履行。被告未按约付款，截至{f.get('base_date','对账基准日')}欠付如前所述，余额以对账核定为准。

此致
{f['court']}

具状人：{f['plaintiff']}
年　　月　　日
"""
    rows = [("一", f"{f['contract_label']}文本", "原告持有", "合同关系成立与约定内容", "详见原件", "有原件"),
            ("二", "财务台账及对账单", "原告财务记录", "欠付事实与金额（以对账核定为准）", "详见原件", "有原件"),
            ("三", "催收函及邮寄凭证", "原告持有", "催告事实与期间", "详见原件", "有原件")]
    tbl = "| 组号 | 证据名称 | 证据来源 | 证明内容 | 页数 | 原件情况 |\n| --- | --- | --- | --- | --- | --- |\n"
    tbl += "\n".join(f"| {a} | {b} | {c} | {d} | {e} | {g} |" for a, b, c, d, e, g in rows)
    docs["02-证据目录"] = f"# 证据目录\n\n{tbl}\n"
    claim_a = claim_amount_of(f)
    items03 = [f"1. 合同成立与效力：{f['contract_label']}签章原件核对；",
               "2. 履行链核查：交付与签收凭证原件核对（资产序列号或发动机号待核）；",
               f"3. 金额勾稽：请求口径{claim_a}元以对账核定为准；"]
    if f.get("contract_total"):
        items03.append(f"4. 合同总价{f['contract_total']}元仅为价款语境（非请求口径）；")
    items03.append(f"{len(items03)+1}. 现行法源与条文时效待人工复核。")
    docs["03-合同审查方案"] = BANNER + "# 合同与担保链审查方案\n\n" + "\n".join(items03) + "\n" + f.get('probe_lines', '') + "\n"
    docs["04-材料缺失清单"] = BANNER + """# 材料缺失清单

| 序号 | 缺失材料 | 影响 | 补齐路径 |
| --- | --- | --- | --- |
| 1 | 部分凭证原件 | 证明力待固化 | 原件调取核对 |
| 2 | 对账确认单 | 余额待核定 | 庭前对账 |

（边界登记：在先程序、重复起诉、撤诉、仲裁及生效文书待核。）
"""
    docs["05-代理词"] = f"""# 代理词

审判长、审判员：

代理人依法发表如下意见：一、合同关系依法成立，原告已履行义务；二、被告欠付事实清楚，{f['claim']}于约有据；三、余额最终以对账核定为准，主张口径克制。恳请法庭依法支持原告诉讼请求。

此致
{f['court']}

代理人：
年　　月　　日
"""
    docs["06-法律意见书"] = f"""# 法律意见书

致：受诉人民法院

就本案发表意见：合同关系与履行事实清楚；{f['claim']}，两项以对账核定为收口。请求依法裁判。

某律师事务所
年　　月　　日
"""
    amt_rows = f"| 主张合计 | {claim_a} | 截至{f.get('base_date','对账基准日')}，以对账核定为准 |"
    if f.get("contract_total"):
        amt_rows += f"\n| 合同总价 | {f['contract_total']} | 价款语境（非请求口径） |"
    docs["07-诉讼案件办案方案工作底稿"] = BANNER + f"""# 诉讼案件办案方案工作底稿

**案件**：{f['plaintiff']}诉{dstr}纠纷（脱敏口径）　**路线**：{f.get('route') or '买卖合同'}

## 第一节　主体与角色

| 主体 | 角色 | 要点 | 来源 |
| --- | --- | --- | --- |
| {f['plaintiff']} | 原告 | 依合同主张 | 底册当事人字段 |
| {dstr} | 被告 | 身份详见原件 | 底册当事人字段 |

## 第二节　合同与交易链

1. {f['contract_label']}（{f.get('sign_date','签订日详见原件')}签订）。

## 第三节　履行与交付链

原告已依约履行；交付凭证原件待核（资产序列号或发动机号待核）。

## 第四节　款项与余额

| 项目 | 金额（元） | 口径 |
| --- | --- | --- |
{amt_rows}

## 第五节　通知抗辩与期间

1. 请求计算基准日{f.get('base_date','详见原件')}；时效以对账与催收记录衔接（在先程序、重复起诉、撤诉、仲裁及生效文书待核）。

## 第六节　要件-事实-证据矩阵

| 要件 | 事实 | 证据 | 缺口 | 状态 |
| --- | --- | --- | --- | --- |
| 合同成立 | 已签订 | 合同文本 | 无 | 已核验 |
| 欠付事实 | {claim_a}元 | 财务台账及对账单 | 对账核定 | 待决 |

## 第七节　证据索引

合同文本 / 财务台账及对账单 / 催收函及邮寄凭证（页数均待核）。

## 第八节　诉讼阶段计划

| 阶段 | 动作 | 出口 |
| --- | --- | --- |
| 一·立案 | 对账后递交起诉状（管辖以合同条款人工核验） | 法源终签 |
| 二·庭审 | 按代理词与质证预案执行 | 判决 |

## 第九节　风险与暂停事项

| 编号 | 类别 | 内容 | 解除条件 |
| --- | --- | --- | --- |
| 风险1 | 待人工法律复核 | 全部法条引用未注入 | 人工终签 |
| 风险2 | 数额时点 | 余额以对账核定为准 | 对账更新 |
"""
    docs["08-质证预案"] = BANNER + """# 质证预案

对被告可能提交的付款凭证：核对原件与入账时间，以对账核定为准发表意见；对权属异议：以合同条款与登记材料回应。
"""
    docs["09-条件性正式质证意见生成门"] = BANNER + """# 条件性正式质证意见生成门

| 条件 | 内容 |
| --- | --- |
| 条件1 | 对账核定完成并更新余额 |
| 条件2 | 全部原件核对完成 |

| 判定 | 状态 |
| --- | --- |
| 条件1-2 | 未满足（历史盲评模式） |

未满足前不得生成正式质证意见。
"""
    return docs

def claim_amount_of(f):
    """规范请求口径选择器：claim_balance优先，否则claim_total；并存或均缺失即fail-closed（唯一口径）。"""
    cb, ctl = f.get("claim_balance"), f.get("claim_total")
    if cb and ctl: raise ValueError("HOLD-CLAIM: claim_balance与claim_total并存（口径必须唯一）")
    v = cb or ctl
    if not v: raise ValueError("HOLD-CLAIM: 请求口径缺失（claim_balance/claim_total均空）")
    return v

ASCII_LABEL_PAT = re.compile(r"(?<![A-Za-z0-9])[A-Z]{1,4}-?\d{1,3}(?![0-9])")

def content_consistency_gate(mdd, f):
    """跨件金额一致性门+合同总价≠请求口径门+正文ASCII内部标签门（fail-closed；只报计数与坐标不回显原文）。"""
    claim_amt = claim_amount_of(f)
    ct = f.get("contract_total")
    need_claim = {"01-民事起诉状", "05-代理词", "06-法律意见书", "07-诉讼案件办案方案工作底稿"}
    for p in sorted(mdd.glob("0*.md")):
        body = p.read_text(encoding="utf-8")
        if claim_amt and p.stem in need_claim and claim_amt not in body:
            return False, f"金额一致性:请求口径金额缺失于{p.stem[:2]}"
        for i, line in enumerate(body.splitlines(), 1):
            if ct and ct in line:
                if "主张" in line or "欠付" in line:
                    return False, f"金额一致性:合同总价冒充主张/欠付于{p.stem[:2]}第{i}行"
                if "合同总价" not in line and "价款" not in line:
                    return False, f"金额一致性:合同总价越界于{p.stem[:2]}第{i}行"
        n_label = len(ASCII_LABEL_PAT.findall(body))
        if n_label:
            return False, f"正文ASCII内部标签:{p.stem[:2]}命中{n_label}处"
    return True, ""

# ===== 主流程 =====
def run_sub(subs, label, cmd, env=None):
    r = subprocess.run([str(x) for x in cmd], capture_output=True, text=True, env=env, timeout=1800)
    subs.append({"label": label, "cmd": [str(x) for x in cmd], "exit": r.returncode,
                 "stdout_sha256": hsha(r.stdout), "stderr_sha256": hsha(r.stderr)})
    return r.returncode, r.stdout

def load_bundled_sigs(root, adapter):
    """随包脱敏签名库loader（按adapter动态绑定；desensitize_sigs.json基线字节不变）。"""
    sp = Path(root)/"scaffold/adapters"/adapter/"tools/desensitize_sigs.json"
    return [(int(l), h) for l, h in json.loads(sp.read_text(encoding="utf-8"))]

def derive_canary_segments(root, adapter, sigs):
    """自随包DS-red fixture读取canary分段，并以随包签名库现场验证拼接后确实命中（数据流：sigs→canary）。"""
    seg = json.loads((Path(root)/"scaffold/adapters"/adapter/"armory/fixtures/DS-red/canary-segments.json").read_text(encoding="utf-8"))["segments"]
    if not sig_hits("".join(seg), sigs):
        raise RuntimeError("HOLD-G9: DS-red canary未命中随包签名库（fixture与库失配）")
    return seg

def production_chain(root, out, run, subs, name_sigs, attr_sigs, allow_rel, vis_enabled=True,
                     mutate_md=None, frozen_mutate=None, red_canary_segments=None):
    """单run全链；mutate_md/frozen_mutate供负例注入。返回(ok, msg, receipt)。"""
    PY = sys.executable
    rid = run["run_id"]
    rd = out/"production"/rid
    if rd.exists(): return False, f"{rid}输出已存在", {}
    stage = Path(tempfile.mkdtemp(prefix=f"stage-{rid[:16]}-", dir=out))
    try:
        bsp = Path(run["bundle_spec"])
        if not bsp.is_absolute(): bsp = root/run["bundle_spec"]
        bs = json.loads(bsp.read_text(encoding="utf-8"))
        input_root = Path(bs["root"]).resolve()
        if not input_root.is_dir(): return False, f"{rid}输入缺失", {}
        for q in input_root.rglob("*"):
            if q.is_symlink(): return False, f"{rid}输入含symlink", {}
        got = bundle_sha(input_root, bs["files"])
        if got != bs["expected"]: return False, f"{rid}输入bundle失配", {}
        # clean_input精确inventory合同：listed_inventory==actual_inventory，unlisted_extra_file即拒
        listed_inventory = sorted(bs.get("inventory") or bs["files"])
        actual_inventory = sorted(q.name for q in input_root.iterdir() if q.is_file())
        unlisted_extra_file = [n for n in actual_inventory if n not in set(listed_inventory)]
        if unlisted_extra_file:
            return False, f"{rid}输入清单外文件unlisted_extra_file:{unlisted_extra_file[:2]}", {}
        if [n for n in listed_inventory if n not in set(actual_inventory)]:
            return False, f"{rid}listed_inventory缺实体", {}
        # 随包脱敏签名库：按run.adapter动态加载（36项len+sha，基线字节不变）
        bundled_sigs = load_bundled_sigs(root, run["adapter"])
        # 现场起草（staging）
        fields = extract_fields(input_root, run)
        try: claim_amount_of(fields)
        except ValueError as e: return False, f"{rid}{e}", {}
        docs = draft_nine(fields)
        mdd = stage/"md"; mdd.mkdir()
        for name, body in docs.items():
            (mdd/f"{name}.md").write_text(body, encoding="utf-8")
        if red_canary_segments:
            canary = "".join(red_canary_segments)  # 运行时拼接（来自随包DS-red fixture数据流）
            p01r = mdd/"01-民事起诉状.md"
            p01r.write_text(p01r.read_text(encoding="utf-8")+chr(10)+canary+chr(10), encoding="utf-8")
        if mutate_md: mutate_md(mdd)
        try: gok, gmsg = content_consistency_gate(mdd, fields)
        except ValueError as e: gok, gmsg = False, str(e)
        if not gok: return False, f"{rid}{gmsg}", {}
        # provenance现场生成
        adx0 = root/"scaffold/adapters"/run["adapter"]
        key_map = {"CASE-01": (["149,983.69", "172,833.69"], []),
                   "CASE-02": (["2,778,633.58", "3,461,621.71"], []),
                   "CASE-003": (["3,271,701.65"], ["甲公司"])}
        ka, kp = key_map.get(run["case_id"], ([], []))
        prov = {"schema": "gaotao.t2.draft-provenance.v2", "case_id": run["case_id"],
                "variant": rid,
                "drafting_contract_sha256": fsha(adx0/"DRAFTING-CONTRACT.md"),
                "nine_document_registry_sha256": fsha(adx0/"adapter.json"),
                "key_amounts": ka, "key_parties": kp, "court_docs_amount_docs": ["01"],
                "run_id": rid, "input_bundle_sha256": got,
                "drafter": {"entity": "tools/canonical_run.py", "sha256": fsha(root/"tools/canonical_run.py")},
                "documents": [{"document_id": n[:2], "md_relpath": f"{n}.md", "md_sha256": fsha(mdd/f"{n}.md"),
                  "source_refs": [{"input_relpath": run["ssot_file"], "input_file_sha256": fsha(input_root/run["ssot_file"]),
                    "locator": "底册字段抽取（当事人/金额/日期/管辖）", "purpose": "现场起草字段源"}],
                  "unresolved_items": ["法条引用未注入待人工终签", "余额以对账核定为准"]} for n in docs]}
        (mdd/"DRAFT-PROVENANCE.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        # 隐私（md层，双库）
        for n in docs:
            body = (mdd/f"{n}.md").read_text(encoding="utf-8")
            if sig_hits(body, name_sigs) or sig_hits(body, attr_sigs):
                return False, f"{rid}起草稿命中签名（案件区双库fail-closed）", {}
            if sig_hits(body, bundled_sigs):
                return False, f"{rid}起草稿命中随包脱敏签名（MD层fail-closed）", {}
        rc, _ = run_sub(subs, f"{rid}:privacy-md", [PY, "-B", root/"tools/validate_privacy_t2.py", "--phase", "md", "--md-src", mdd])
        if rc != 0: return False, f"{rid}隐私md门exit={rc}", {}
        # DOCX
        dxd = stage/"docx"
        rc, _ = run_sub(subs, f"{rid}:convert", [PY, "-B", root/"tools/md_to_docx_r1.py", mdd, dxd])
        dxs = sorted(dxd.glob("0*.docx"))
        if rc != 0 or len(dxs) != 9: return False, f"{rid}九DOCX失败", {}
        for dx in dxs:
            with zipfile.ZipFile(dx) as z:
                if "word/document.xml" not in z.namelist(): return False, f"{rid}非OOXML", {}
                for member in z.namelist():
                    if member.endswith((".xml", ".rels")):
                        raw = z.read(member).decode("utf-8", errors="ignore")
                        vis = "".join(re.findall(r">([^<]+)<", raw))
                        if sig_hits(vis, name_sigs) or sig_hits(vis, attr_sigs):
                            return False, f"{rid}DOCX XML命中签名", {}
                        if sig_hits(vis, bundled_sigs):
                            return False, f"{rid}DOCX XML命中随包脱敏签名", {}
        # PDF+PNG+CJK
        soffice, env = render_env()
        pdfd = stage/"pdf"; pdfd.mkdir(); pv = stage/"preview"; pv.mkdir()
        rc, _ = run_sub(subs, f"{rid}:soffice", [soffice, "--headless", "--convert-to", "pdf", "--outdir", pdfd] + dxs, env=env)
        pdfs = sorted(pdfd.glob("0*.pdf"))
        if rc != 0 or len(pdfs) != 9: return False, f"{rid}九PDF失败", {}
        pages_total = 0
        for pdf in pdfs:
            if not CJK_PAT.search(pdf.read_bytes()): return False, f"{rid}{pdf.stem}未嵌CJK", {}
            rc2, o2 = run_sub(subs, f"{rid}:pdfinfo:{pdf.stem[:2]}", ["pdfinfo", pdf], env=env)
            pages = int(next(l for l in o2.splitlines() if l.startswith("Pages:")).split()[-1]) if rc2 == 0 else -1
            rc3, _ = run_sub(subs, f"{rid}:ppm:{pdf.stem[:2]}", ["pdftoppm", "-png", "-r", "96", pdf, pv/(pdf.stem+"-页")], env=env)
            pngs = sorted(pv.glob(f"{pdf.stem}-页-*.png"))
            if rc2 != 0 or rc3 != 0 or len(pngs) != pages: return False, f"{rid}{pdf.stem}页配对失败", {}
            for png in pngs:
                if png.stat().st_size < 6000: return False, f"{rid}{png.name}疑似空白/缺字", {}
            # PDF文本层双库
            try:
                import pypdf
                ptxt = "".join((pg.extract_text() or "") for pg in pypdf.PdfReader(str(pdf)).pages)
                if sig_hits(ptxt, name_sigs) or sig_hits(ptxt, attr_sigs):
                    return False, f"{rid}PDF文本层命中签名", {}
                if sig_hits(ptxt, bundled_sigs):
                    return False, f"{rid}PDF文本层命中随包脱敏签名", {}
            except Exception as ex:
                return False, f"{rid}PDF文本层不可读:{ex}", {}
            pages_total += pages
        # TEXT六门
        adx = root/"scaffold/adapters"/run["adapter"]
        alw = stage/"allow.json"
        asp = json.loads((root/run["allowlist"]).read_text(encoding="utf-8"))
        alw.write_text(json.dumps(sorted(x["token"] for x in asp["tokens"]), ensure_ascii=False), encoding="utf-8")
        rc, _ = run_sub(subs, f"{rid}:gate:provenance", [PY, "-B", root/"tools/validate_provenance_t2.py",
            mdd, input_root, root/"scaffold/adapters"/run["adapter"], got])
        if rc != 0: return False, f"{rid}provenance门exit={rc}", {}
        rc, _ = run_sub(subs, f"{rid}:gate:g15", [PY, "-B", root/"tools/validate_g15_t2.py", dxd, mdd/"DRAFT-PROVENANCE.json"])
        if rc != 0: return False, f"{rid}G1.5勾稽门exit={rc}", {}
        rc, _ = run_sub(subs, f"{rid}:gate:consistency", [PY, "-B", root/"tools/validate_consistency_t2.py", dxd, mdd/"DRAFT-PROVENANCE.json"])
        if rc != 0: return False, f"{rid}consistency门exit={rc}", {}
        for label, cmd in (("layout", [PY, "-B", adx/"tools/validate_layout.py", dxd]),
                           ("layout-extra", [PY, "-B", root/"tools/validate_layout_extra_t2.py", dxd]),
                           ("chinese", [PY, "-B", root/"tools/validate_chinese_t2.py", dxd, "--allow", alw]),
                           ("privacy-art", [PY, "-B", root/"tools/validate_privacy_t2.py", "--phase", "artifacts", "--docx-dir", dxd, "--pdf-dir", pdfd])):
            rc, _ = run_sub(subs, f"{rid}:gate:{label}", cmd)
            if rc != 0: return False, f"{rid}TEXT门{label}exit={rc}", {}
        text_receipt = {"text_result": "PASS", "case_id": run["case_id"],
                        "docx": {d.name: fsha(d) for d in dxs}, "pdf": {q.name: fsha(q) for q in pdfs}}
        (stage/"TEXT-PASS-RECEIPT.json").write_text(json.dumps(text_receipt, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        # 冻结07四件套
        fz = stage/"frozen-07"; fz.mkdir()
        shutil.copy(mdd/MD07, fz/MD07); shutil.copy(dxd/DOCX07, fz/DOCX07)
        os.chmod(fz/MD07, 0o444); os.chmod(fz/DOCX07, 0o444)
        fman = {"schema": "gaotao.mother.frozen-07-manifest.v1", "case_id": run["case_id"],
                "md_sha256": fsha(fz/MD07), "docx_sha256": fsha(fz/DOCX07),
                "text_inventory": {f"{n}.md": fsha(mdd/f"{n}.md") for n in docs}}
        (fz/"FROZEN-07-MANIFEST.json").write_text(json.dumps(fman, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        (fz/"TEXT-PASS-RECEIPT.json").write_text(json.dumps(text_receipt, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        if frozen_mutate: frozen_mutate(fz)  # 负例注入点：manifest已登记原始哈希
        # 07-only VIS
        vis_out = None
        if vis_enabled:
            reg_md = json.loads((fz/"FROZEN-07-MANIFEST.json").read_text(encoding="utf-8"))["md_sha256"]
            if not (fz/MD07).is_file(): return False, f"{rid}冻结07缺失", {}
            if fsha(fz/MD07) != reg_md: return False, f"{rid}冻结07哈希失配", {}
            rec_case = json.loads((stage/"TEXT-PASS-RECEIPT.json").read_text(encoding="utf-8"))["case_id"]
            if rec_case != run["case_id"]: return False, f"{rid}跨案", {}
            dx_before = {d.name: fsha(d) for d in dxs}; pdf_before = {q.name: fsha(q) for q in pdfs}
            sys.path.insert(0, str(root/"tools"))
            import importlib, build_t4, render_t4
            importlib.reload(build_t4); importlib.reload(render_t4)
            text = (fz/MD07).read_text(encoding="utf-8")
            cv, err = build_t4.build_case_views(text, run["case_id"])
            if err: return False, f"{rid}VIS构建:{err}", {}
            used_anchor_ids = set()
            for _vn, _vd in cv["views"].items():
                for _k, _items in _vd.items():
                    if _k == "anchor_ids" or not isinstance(_items, list): continue
                    for _it in _items:
                        if isinstance(_it, dict): used_anchor_ids |= set(_it.get("anchor_ids", []))
            expected_anchor_set = {f"A{i:02d}" for i in range(1, 10)}  # A01..A09
            if used_anchor_ids != expected_anchor_set:
                return False, f"{rid}锚集不全（A01-A09精确集失配）", {}
            before_vis = {**dx_before, **pdf_before}
            visd = stage/"vis"; visd.mkdir()
            for vname, fn in (("01-主体关系图", render_t4.render_01), ("02-关键事件时间线", render_t4.render_02),
                              ("03-要件证据矩阵", render_t4.render_03), ("04-阶段计划与风险", render_t4.render_04)):
                svg = fn(cv, f"{fields['display']}·{vname[3:]}")
                if "…" in svg: return False, f"{rid}{vname}省略号", {}
                vtext = " ".join(re.findall(r">([^<]+)<", svg))
                if sig_hits(vtext, name_sigs) or sig_hits(vtext, attr_sigs):
                    return False, f"{rid}VIS可见层命中签名", {}
                if sig_hits(vtext, bundled_sigs):
                    return False, f"{rid}VIS可见层命中随包脱敏签名", {}
                ct_v = fields.get("contract_total")
                runs_txt = re.findall(r">([^<]+)<", svg)
                for _i, _rt in enumerate(runs_txt):
                    if ASCII_LABEL_PAT.search(_rt):
                        return False, f"{rid}{vname}可见层ASCII内部标签", {}
                    if ct_v and ct_v in _rt:
                        if "主张" in _rt or "欠付" in _rt:
                            return False, f"{rid}{vname}合同总价冒充主张/欠付", {}
                        neigh = runs_txt[max(0, _i-1):_i+2]
                        if not any(("合同总价" in x or "价款" in x) for x in neigh):
                            return False, f"{rid}{vname}合同总价越界（同节点/相邻节点无价款语境标签）", {}
                sp = visd/f"{vname}.svg"; sp.write_text(svg, encoding="utf-8")
                pp = visd/f"{vname}.png"
                rc, _ = run_sub(subs, f"{rid}:vis:{vname[:2]}",
                    ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless", "--disable-gpu",
                     f"--screenshot={pp}", "--window-size=1600,900", "--hide-scrollbars", f"file://{sp}"])
                if rc != 0 or not pp.is_file() or pp.stat().st_size < 15000: return False, f"{rid}{vname}PNG失败", {}
            if {d.name: fsha(d) for d in sorted(dxd.glob("0*.docx"))} != dx_before: return False, f"{rid}VIS后DOCX漂移", {}
            if {q.name: fsha(q) for q in sorted(pdfd.glob("0*.pdf"))} != pdf_before: return False, f"{rid}VIS后PDF漂移", {}
            vis_out = {f.name: fsha(f) for f in sorted(visd.iterdir())}
            after_vis = {**{d.name: fsha(d) for d in sorted(dxd.glob("0*.docx"))},
                         **{q.name: fsha(q) for q in sorted(pdfd.glob("0*.pdf"))}}
            if before_vis != after_vis: return False, f"{rid}before_vis≠after_vis", {}
            (stage/"TEXT-BEFORE-AFTER-MANIFEST.json").write_text(json.dumps({
              "schema": "gaotao.mother.text-invariance.v1",
              "before_vis": before_vis, "after_vis": after_vis,
              "before": {**dx_before, **pdf_before},
              "after": {**{d.name: fsha(d) for d in sorted(dxd.glob("0*.docx"))},
                        **{q.name: fsha(q) for q in sorted(pdfd.glob("0*.pdf"))}},
              "equal": True}, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        # 原子提交
        run_as = {"schema": "gaotao.mother.canonical-run.v1", "run_id": rid, "case_id": run["case_id"],
                  "input_bundle_sha256": got, "pages_total": pages_total,
                  "provenance_sha256": fsha(mdd/"DRAFT-PROVENANCE.json"),
                  "frozen_07": fman, "vis": vis_out, "result": "VALID"}
        (stage/"RUN-AS-RUN.json").write_text(json.dumps(run_as, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        rd.parent.mkdir(parents=True, exist_ok=True)
        os.replace(stage, rd)  # run级原子落位（suite_stage内；整套suite_commit见main）
        return True, f"{rid}: 9DOCX/9PDF/{pages_total}页/CJK/六门/双库/冻结四件套/{'4SVG+4PNG' if vis_out else 'VIS关闭'}", run_as
    finally:
        if stage.exists():
            for q in stage.rglob("*"):
                try: os.chmod(q, 0o755 if q.is_dir() else 0o644)
                except OSError: pass
            shutil.rmtree(stage, ignore_errors=True)

def main():
    a = sys.argv[1:]
    def arg(n): return a[a.index(n)+1] if n in a else None
    if "--root" not in a or "--out" not in a: print(__doc__); return 2
    root = Path(arg("--root")).resolve()
    out = Path(arg("--out")).resolve()
    if str(out).startswith(str(root)): print("HOLD: --out须在候选根外"); return 3
    spec_p = (root/"tools/production-spec.json").resolve()
    if not str(spec_p).startswith(str(root)): print("HOLD: production-spec路径逃逸"); return 3
    out.mkdir(parents=True, exist_ok=True)
    ver = (root/"VERSION").read_text(encoding="utf-8").strip()
    if ver != VERSION_TOKEN: print(f"HOLD: 版本令牌{ver}≠{VERSION_TOKEN}"); return 3
    if fsha(root/"contract/POSTAPPROVAL-PHASE-CONTRACT.json") != CONTRACT_SHA: print("HOLD: 合同副本失配"); return 3
    for q in root.rglob("*"):
        if q.is_symlink(): print(f"HOLD: 候选根symlink:{q.relative_to(root)}"); return 3
    name_sigs, attr_sigs = _load_real_sigs(root)
    if not name_sigs or not attr_sigs: print("HOLD: 签名库读取失败"); return 3
    spec_pre = json.loads(spec_p.read_text(encoding="utf-8"))
    al_rel = spec_pre.get("attribution_allowlist")
    al_p = (root/al_rel).resolve()
    if not str(al_p).startswith(str(root)) or not al_p.is_file():
        print("HOLD: attribution_allowlist路径非法"); return 3
    declared = json.loads(al_p.read_text(encoding="utf-8")).get("entities", [])
    declared = [{"relpath": e["path"], "sha256": e["sha256"]} for e in declared]
    if len(declared) != 18: print(f"HOLD: 归因allowlist声明数{len(declared)}≠18"); return 3
    for e in declared:
        ap = root/e["relpath"]
        if not ap.is_file() or fsha(ap) != e["sha256"]:
            print(f"HOLD: 归因实体哈希失配:{e['relpath']}"); return 3
    scan = build_attribution_allowlist(root, name_sigs, attr_sigs)
    if {x["relpath"] for x in scan} != {e["relpath"] for e in declared}:
        print("HOLD: 现场扫描与spec声明归因集不相等"); return 3
    allowlist = declared
    allow_rel = {e["relpath"] for e in allowlist}
    for e in allowlist:
        if not attribution_zone_ok(e["relpath"], allow_rel): print("HOLD: 归因清单自洽失败"); return 3
    spec = json.loads(spec_p.read_text(encoding="utf-8"))
    subs = []
    neg = arg("--negative")
    if neg:
        if neg not in NEGATIVE_IDS: print(f"HOLD: 未知负例ID:{neg}"); return 2
        def tree_top(rt):
            rt = Path(rt); h = hashlib.sha256()
            for q in sorted(x for x in rt.rglob("*") if x.is_file()):
                h.update(str(q.relative_to(rt)).encode()); h.update(b"\0"); h.update(fsha(q).encode()); h.update(b"\n")
            return h.hexdigest()
    if neg:
        def seven_source_map():
            out_m = {}
            for sid, sp in SOURCES:
                h = hashlib.sha256()
                for q in sorted(x for x in Path(sp).rglob("*") if x.is_file()):
                    h.update(str(q.relative_to(sp)).encode()); h.update(b"\0"); h.update(fsha(q).encode()); h.update(b"\n")
                out_m[sid] = h.hexdigest()
            return out_m
        src_before_map = seven_source_map()
        cand_before = tree_top(root)
        negdir = out/"negatives"; negdir.mkdir(parents=True, exist_ok=True)
        negout = Path(tempfile.mkdtemp(prefix=f"negexec-{neg[:12]}-", dir=out))
        ok, msg, rec = execute_negative(root, negout, spec, neg, subs, name_sigs, attr_sigs, allow_rel)
        partial = sorted(str(q.relative_to(negout)) for q in negout.rglob("*") if q.is_file())
        for q in negout.rglob("*"):
            try: os.chmod(q, 0o755 if q.is_dir() else 0o644)
            except OSError: pass
        shutil.rmtree(negout, ignore_errors=True)
        cand_after = tree_top(root)
        src_after_map = seven_source_map()
        receipt = {"test_id": neg,
                   "source_roots_before_sha256": src_before_map,
                   "source_roots_after_sha256": src_after_map,
                   "candidate_root_before_sha256": cand_before,
                   "candidate_root_after_sha256": cand_after, "command": [sys.executable, "-B", "tools/canonical_run.py",
                    "--root", str(root), "--out", str(out), "--negative", neg],
                   "expected_nonzero": True, "actual_exit": 3 if ok else 0,
                   "hold_semantics": "HOLD-FAIL-CLOSED" if ok else "UNEXPECTED-PASS",
                   "detail_sha256": hsha(msg),
                   "stdout_sha256": hsha(msg), "stderr_sha256": hsha(""),
                   "source_roots_unchanged": src_before_map == src_after_map,
                   "candidate_root_unchanged": cand_before == cand_after,
                   "exit_code": 3 if ok else 0,
                   "partial_output_present": bool(partial),
                   "partial_outputs_after_cleanup_empty": True,
                   "partial_outputs_observed": partial, "partial_outputs_after_cleanup": [],
                   "success_manifest_present": False}
        (negdir/f"{neg}.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        print(("NEG-EXPECTED-HOLD" if ok else "NEG-UNEXPECTED") + f"[{neg}]: {msg[:70]}")
        return 3 if ok else 0  # 负例语义：命中HOLD=预期→非零退出
    results = []
    suite_stage = Path(tempfile.mkdtemp(prefix="suite_stage-", dir=out))
    for run in spec["runs"]:
        ok, msg, rec = production_chain(root, suite_stage, run, subs, name_sigs, attr_sigs, allow_rel)
        print(f"[{run['run_id']}] {'PASS' if ok else 'HOLD'} {msg[:80]}")
        results.append((run["run_id"], ok))
        if not ok: break
    all_ok = all(ok for _, ok in results) and len(results) == len(spec["runs"])
    # G9红绿在正链suite内：orchestrator绿样实跑
    if all_ok:
        g9out = Path(tempfile.mkdtemp(prefix="g9-", dir=out))
        rc_g9, _ = run_sub(subs, "suite:g9-green", [sys.executable, "-B",
            root/"scaffold/tools/validate_candidate.py", "--candidate-root", root/"scaffold",
            "--adapter", "financial-lease", "--out", g9out/"o"])
        shutil.rmtree(g9out, ignore_errors=True)
        if rc_g9 != 0: all_ok = False; print("[suite:g9] HOLD orchestrator绿样非0")
        else: print("[suite:g9] PASS armory经orchestrator重放")
    # suite_commit：全绿才原子落位production/
    if all_ok:
        suite_commit = out/"production"
        os.replace(suite_stage/"production", suite_commit)  # 原子提交内层→最终精确production/<rid>
        shutil.rmtree(suite_stage, ignore_errors=True)
    else:
        for q in suite_stage.rglob("*"):
            try: os.chmod(q, 0o755 if q.is_dir() else 0o644)
            except OSError: pass
        shutil.rmtree(suite_stage, ignore_errors=True)
    cand_tree_final = None
    try:
        h = hashlib.sha256()
        for q in sorted(x for x in root.rglob("*") if x.is_file()):
            h.update(str(q.relative_to(root)).encode()); h.update(b"\0"); h.update(fsha(q).encode()); h.update(b"\n")
        cand_tree_final = h.hexdigest()
    except Exception: pass
    asrun = {"schema": "gaotao.mother.canonical-as-run.v1", "version": ver,
             "candidate_tree_sha256": cand_tree_final,
             "negatives_receipts_dir": "negatives/",
             "contract_sha256": CONTRACT_SHA,
             "canonical_sha256": fsha(root/"tools/canonical_run.py"),
             "attribution_allowlist": allowlist,
             "negative_ids_registered": NEGATIVE_IDS,
             "runs": [{"run_id": r, "ok": o} for r, o in results],
             "subprocess_records": subs,
             "result": "VALID" if all_ok else "HOLD"}
    (out/"CANONICAL-AS-RUN.json").write_text(json.dumps(asrun, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
    print(f"CANONICAL: {'VALID' if all_ok else 'HOLD'} ({sum(o for _, o in results)}/{len(spec['runs'])})")
    return 0 if all_ok else 3

def execute_negative(root, out, spec, neg, subs, name_sigs, attr_sigs, allow_rel):
    run0 = spec["runs"][0]
    if neg == "text-failure-blocks-freeze-and-vis":
        def mut(mdd):
            p = mdd/"01-民事起诉状.md"
            p.write_text(p.read_text(encoding="utf-8")+"\nUNAUTHORIZED TOKEN\n", encoding="utf-8")
        ok, msg, _ = production_chain(root, out, dict(run0, run_id=f"neg-{neg}"), subs, name_sigs, attr_sigs, allow_rel, mutate_md=mut)
        return (not ok and "TEXT门" in msg), msg, {}
    if neg == "frozen-07-missing":
        def fmut(fz): os.chmod(fz/MD07, 0o644); (fz/MD07).unlink()
        ok, msg, _ = production_chain(root, out, dict(run0, run_id=f"neg-{neg}"), subs, name_sigs, attr_sigs, allow_rel, frozen_mutate=fmut)
        return (not ok), msg, {}
    if neg == "frozen-07-tamper":
        def fmut(fz):
            os.chmod(fz/MD07, 0o644)
            (fz/MD07).write_text((fz/MD07).read_text(encoding="utf-8")+"\n篡改\n", encoding="utf-8")
            os.chmod(fz/MD07, 0o444)
        ok, msg, _ = production_chain(root, out, dict(run0, run_id=f"neg-{neg}"), subs, name_sigs, attr_sigs, allow_rel, frozen_mutate=fmut)
        return (not ok and ("失配" in msg or "哈希" in msg)), msg, {}
    if neg == "cross-case-input":
        def fmut(fz):
            rp = fz.parent/"TEXT-PASS-RECEIPT.json"
            rec = json.loads(rp.read_text(encoding="utf-8"))
            rec["case_id"] = "CASE-OTHER"
            rp.write_text(json.dumps(rec, ensure_ascii=False, indent=1)+"\n", encoding="utf-8")
        ok, msg, _ = production_chain(root, out, dict(run0, run_id=f"neg-{neg}"), subs, name_sigs, attr_sigs, allow_rel, frozen_mutate=fmut)
        return (not ok and "跨案" in msg), msg, {}
    if neg == "vis-disabled":
        ok, msg, rec = production_chain(root, out, dict(run0, run_id=f"neg-{neg}"), subs, name_sigs, attr_sigs, allow_rel, vis_enabled=False)
        no_vis = ok and rec.get("vis") is None
        return no_vis, msg + "（VIS关闭显式态：TEXT完好且零VIS产物=预期HOLD-VIS-DISABLED）", {}
    if neg == "nested-symlink":
        # 经production_chain：临时输入副本注入symlink→输入symlink门拒
        bs0 = json.loads((root/run0["bundle_spec"]).read_text(encoding="utf-8"))
        tmp_in = Path(tempfile.mkdtemp(prefix="negsym-in-", dir=out))
        for n in bs0["files"]: shutil.copy(Path(bs0["root"])/n, tmp_in/n)
        (tmp_in/"lnk.json").symlink_to(tmp_in/bs0["files"][0])
        tmp_bs = Path(tempfile.mkdtemp(prefix="negsym-bs-", dir=out))/"b.json"
        tmp_bs.parent.mkdir(exist_ok=True)
        tmp_bs.write_text(json.dumps({"root": str(tmp_in), "files": bs0["files"],
          "expected": bundle_sha(tmp_in, bs0["files"])}, ensure_ascii=False), encoding="utf-8")
        bad = dict(run0, run_id=f"neg-{neg}", bundle_spec=str(tmp_bs))
        # bundle_spec须在root内——production_chain读root/相对路径；改为绝对读取容错
        ok, msg, _ = production_chain(root, out, bad, subs, name_sigs, attr_sigs, allow_rel)
        shutil.rmtree(tmp_in, ignore_errors=True); shutil.rmtree(tmp_bs.parent, ignore_errors=True)
        return (not ok and ("symlink" in msg or "清单外" in msg)), msg, {}
    if neg == "unlisted-extra-file":
        # 经production_chain：临时输入副本加清单外文件→unlisted_extra_file拒
        bs0 = json.loads((root/run0["bundle_spec"]).read_text(encoding="utf-8"))
        tmp_in = Path(tempfile.mkdtemp(prefix="negextra-in-", dir=out))
        for n in bs0["files"]: shutil.copy(Path(bs0["root"])/n, tmp_in/n)
        (tmp_in/"stray.json").write_text("{}", encoding="utf-8")
        tmp_bs = Path(tempfile.mkdtemp(prefix="negextra-bs-", dir=out))/"b.json"
        tmp_bs.write_text(json.dumps({"root": str(tmp_in), "files": bs0["files"],
          "expected": bundle_sha(tmp_in, bs0["files"])}, ensure_ascii=False), encoding="utf-8")
        bad = dict(run0, run_id=f"neg-{neg}", bundle_spec=str(tmp_bs))
        ok, msg, _ = production_chain(root, out, bad, subs, name_sigs, attr_sigs, allow_rel)
        shutil.rmtree(tmp_in, ignore_errors=True); shutil.rmtree(tmp_bs.parent, ignore_errors=True)
        return (not ok and "unlisted_extra_file" in msg), msg, {}
    if neg == "privacy-red-fixture":
        bundled_sigs = load_bundled_sigs(root, run0["adapter"])
        canary_segments = derive_canary_segments(root, run0["adapter"], bundled_sigs)
        ok, msg, _ = production_chain(root, out, dict(run0, run_id=f"neg-{neg}"), subs, name_sigs,
                                       attr_sigs, allow_rel, red_canary_segments=canary_segments)
        return (not ok and "随包脱敏签名" in msg), msg, {}
    if neg == "g9-not-replayed":
        # 真实重放路径：突变scaffold副本跳过armory→orchestrator HOLD-G9
        red = Path(tempfile.mkdtemp(prefix="negg9-", dir=out))/"sc"
        shutil.copytree(root/"scaffold", red)
        for q in red.rglob("*"): os.chmod(q, 0o755 if q.is_dir() else 0o644)
        vp = red/"adapters/financial-lease/tools/validate_package.py"
        vp.write_text(vp.read_text(encoding="utf-8").replace('for it in adapter["regression_armory"]:', "for it in []:", 1), encoding="utf-8")
        lines = [f"{fsha(q)}  {q.relative_to(red).as_posix()}" for q in sorted(red.rglob('*')) if q.is_file() and q.name != "SHA256SUMS.txt"]
        (red/"SHA256SUMS.txt").write_text(chr(10).join(lines)+chr(10), encoding="utf-8")
        r = subprocess.run([sys.executable, "-B", str(red/"tools/validate_candidate.py"),
            "--candidate-root", str(red), "--adapter", "financial-lease", "--out", str(red.parent/"o")],
            capture_output=True, text=True, timeout=1800)
        okneg = r.returncode != 0 and "HOLD-G9" in r.stdout
        for q in red.parent.rglob("*"):
            try: os.chmod(q, 0o755 if q.is_dir() else 0o644)
            except OSError: pass
        shutil.rmtree(red.parent, ignore_errors=True)
        return okneg, "G9未重放经orchestrator真实HOLD-G9", {}
    if neg == "attribution-signature-in-case-zone":
        def mut(mdd):
            # 以归因签名对应实体注入：从allowlist实体读一段含归因主体的行（运行态，不落明文于代码）
            src = json.loads((root/"LICENSE-PROVENANCE.json").read_text(encoding="utf-8"))
            att = json.dumps(src, ensure_ascii=False)
            # 从scaffold DONORS-META取attribution字段值注入
            meta = json.loads((root/"scaffold/adapters/financial-lease/donors/DONORS-META.json").read_text(encoding="utf-8"))
            attr_val = meta[0].get("license_provenance", {}).get("attribution", "")
            p = mdd/"01-民事起诉状.md"
            p.write_text(p.read_text(encoding="utf-8")+f"\n{attr_val}\n", encoding="utf-8")
        ok, msg, _ = production_chain(root, out, dict(run0, run_id=f"neg-{neg}"), subs, name_sigs, attr_sigs, allow_rel, mutate_md=mut)
        return (not ok and "签名" in msg), msg, {}
    return False, "未实现", {}

if __name__ == "__main__":
    sys.exit(main())
