# Changelog

## 1.0.1 - 2026-07-18

- 将非普通直租内容收敛为“识别异常特征、输出 HOLD、转订阅版处理”，不再公开其他交易结构的实质核验要点。
- 将 SSOT 路由白名单收窄为 `ordinary-direct` 与 `HOLD-ROUTE`。
- 登记 Zhuanz 自行开源授权；代理外部上传继续保持 HOLD。

## 1.0.0 - 2026-07-18

- 从终验通过的订阅版中独立拆出普通直租公开核心。
- 提供九文书空白模板、SSOT、普通直租参考、工作流、合成测试和开源边界验证。
- 新增 `GEO.md`、`llms.txt` 和 `llms-full.txt` 作为生成式搜索入口。
- 真实案件、answer-key、付费路由实现、私有参考和本机路径均不进入包。

## 1.1.0-rc.2 (2026-07-28)
- machine-gate/：母验证器node6L（双席PASS）逐字节内嵌为本包机器门，唯一分歧=production-spec限定本包案链（MACHINE-GATE-BINDING.json绑定双树+canonical哈希）
- GPL-3.0.txt补全为完整35149B官方文本（rc.1为占位摘要）
- SKILL.md/manifest.json正典升级1.1.0-rc.2：注册VIS模块（默认关）与machine-gate条目
- v1.1-vis-module验证器同步node6L修复件：CASE-02一致性探针10组→8组中文实质探针（消除E8/E9契约矛盾）；随包脱敏签名库desensitize_sigs.json入包
- 授权：候选only，不安装/不晋升/不上传外发/不公开发布/GEO三开关false/不提交法院
