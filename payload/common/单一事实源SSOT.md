# 单一事实源（SSOT）与跨文书一致性门

本包的所有 L1、L2 文书只能引用同一份案件 SSOT。文书不得各自重算金额、另行推断日期或改写主体关系。

## 一、字段最小结构

每个字段必须包含：

| 字段 | 含义 |
|---|---|
| `value` | 当前值；未知时为 `null` |
| `status` | `verified`、`single-source`、`ocr-only`、`conflict`、`missing` 或 `not-applicable` |
| `source_locator` | 文件代号及页码、段落或表格单元格；不得只写文件夹名 |
| `reviewer` | 完成原页复核的人员或席位 |
| `updated_at` | 最近更新时间 |
| `used_by_claims` | 使用该字段的诉请编号 |
| `used_by_documents` | 使用该字段的文书代号 |

`ocr-only` 仅表示候选读数。关键主体、金额、日期、合同编号和证据编号必须回看原页后才能升级为 `verified`；单一可靠来源且暂无冲突时可标 `single-source`。

## 二、P0 硬门

1. **P0-1 材料与路由**：关键材料不可读、主路由冲突或混合结构未标 HOLD 时，状态为 `HOLD-MATERIAL-READABILITY` 或 `HOLD-ROUTE`。
2. **P0-2 在先程序**：发现生效裁判、调解、撤诉、仲裁或执行材料线索时，必须完成当事人和合同关系双维检索。未能证明本次诉请与在先程序相互隔离时，状态为 `HOLD-PRIOR-PROCEEDING`。
3. **P0-3 一致性**：主体、诉请、金额、基准日、证据编号、管辖或在先程序字段为 `missing`、`conflict` 或 `ocr-only` 时，不得形成 READY 提交版。
4. **P0-4 法院样板**：L1 必须绑定已冻结的 `court_profile_id`。没有适配样板时可以生成审阅稿，但交付状态保持 HOLD。

执行材料只作为在先程序线索，不生成执行申请、恢复执行、追加执行主体或其他执行程序文书。

## 三、生产模式与历史基准模式

### 1. `production-intake`

用于现实客户来件。P0-2 在先程序门完整生效；无法证明本次诉请与在先程序相互隔离时必须 HOLD。

### 2. `retrospective-benchmark`

用于以已办案件验证 Skill：

1. 冻结首次起诉前的材料时间截面 `cutoff`，仅该截面内材料进入模拟客户输入集；
2. 按 `common/benchmark-temporal-audit.schema.json` 逐文件完成时间审计；审计计数必须覆盖全部输入，截点后和时间不确定文件均为零；
3. 判决、调解及执行材料进入独立 answer-key 清单，不进入起草 SSOT；
4. 输入集与答案集分别形成完整 manifest sha256，且内容 sha256 重叠数必须为零；仅改名复制的答案文件仍视为污染并 HOLD；
5. L1/L2 冻结并形成 `draft_freeze_sha256` 后，方可打开 answer-key 做反向核验；
6. 不因案件已办结而淘汰，但任何裁判认定、裁判金额或后见信息提前进入文书均为基准污染并判 FAIL。

历史基准模式不关闭生产模式的程序门。两种模式应分别记录结论，不得用基准模式 READY 证明现实案件可以再次起诉。

## 四、文书值比对

若 `verified` 或 `single-source` 字段在任一文书中出现，提取值必须与 SSOT 完全一致。材料不支持精确到分或精确到日时，不得补造精度。

`doc-values` 必须遵守 `common/doc-values.schema.json`：每份文书分别提供 `artifact_sha256` 和 `fields` 映射。只提供全局 `values` 无法证明起诉状、证据目录及 L2 文书彼此一致，必须 HOLD。SSOT 值为对象或数组而文书仅使用其中一部分时，必须通过相对 JSON Pointer 的 `ssot_path` 或 `checks` 精确回指；不得把结构化值压成无法定位的字符串。

可运行：

```bash
python3 scripts/验证SSOT.py --ssot /获授权案件工作区/CASE-01/03-事实证据底稿/ssot.json
```

如另有文书值提取结果：

```bash
python3 scripts/验证SSOT.py \
  --ssot /获授权案件工作区/CASE-01/03-事实证据底稿/ssot.json \
  --doc-values /获授权案件工作区/CASE-01/05-质量复核/doc-values.json
```

作者：李时瑀律师
