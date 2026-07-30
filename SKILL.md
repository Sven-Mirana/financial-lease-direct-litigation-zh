---
name: financial-lease-direct
display_name: 融资租赁合同纠纷（直租）Skill开源包
version: 2026-07-28-desktop-delivery
author: 李时瑀律师
license: GPL-3.0-only
---

# 融资租赁合同纠纷（直租）Skill开源包

## 用途

九大文书板块（01-09）＋提交法院文书格式一致性＋同案冻结07底稿的诉讼可视化四视图（默认关）＋封装前脱敏＋GEO。

## 核心契约

- 九文书主链：恰 9 DOCX＋9 PDF＋全页 PNG；Markdown/JSON 仅审计侧件不得替代 DOCX；法院四件（01/02/05/06）过法院格式门（中文字体字号/行距/页边距/页眉页脚/页码；02=六列真 OOXML 表＋首行跨页重复表头＋行禁拆；零乱码零非必要英文标签）。
- 诉讼可视化（VIS）：默认关闭；唯一输入=同案独立 `frozen-07`＋`A01-A09` 精确锚集；四视图（01主体关系图/02关键事件时间线/03要件证据矩阵/04阶段计划与风险）SVG＋PNG；不回写文本链；TEXT 未过/冻结07缺失/哈希不符/跨案/锚集失配/关闭态有产物一律 fail-closed。
- 封装前脱敏：签名库仅存 (length, SHA-256) 零明文，金丝雀运行时拼接，可见层四层扫描（MD/DOCX 全 XML/PDF 文本/SVG 文本）。
- GEO：实体与可执行自测保留；activation/public_projection/release 均 false 待权利人另批。

## 内容布局

- `payload/`：内容本体（源快照逐字节复制，树哈希绑定见 PACKAGE-RECEIPT.json）。
- `evidence/`：生产 AS-RUN 与负例收据。
- 顶层九实体：SKILL.md / README.md / LICENSE / NOTICE / AUTHOR.json / LICENSE-PROVENANCE.json / PACKAGE-MANIFEST.json / SHA256SUMS.txt / PACKAGE-RECEIPT.json。

## 授权边界

本地桌面交付。不含安装、正式晋升、上传/外发、公开发布、GEO 激活/投影/发布或法院提交授权。
