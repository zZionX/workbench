# 可选记录示例

这些片段用于帮助 agent 整理对话，不是用户必须填写的表单。
只选需要的字段，可改名、合并或拆分；不用复制本文件生成一套空文档。

## 任务记录

```markdown
# 任务名称
目标与范围：
相关代码/材料：
已确认要求与约束：
当前事实及证据：
假设 / 建议 / 待定项：
验收标准：
测试或调研计划（复杂时独立为 PLAN.md）：
重要决定 / 口径变更（日期、原因、影响）：
```

## 单次运行

可用 `manifest.yaml`；不需要机器读取时，也可用简短 `RUN.md`。
下面是字段示意，不是完整的复现信息清单。实际环境/负载等按任务补充，
敏感值用占位符；未提交改动保存脱敏快照或 patch，而不只写“dirty”。

```yaml
run_id: "<unique-id>"
started_at: "<ISO-8601 with timezone>"
ended_at: null
execution_status: "running" # running / succeeded / failed / interrupted
exit_code: null
experiment_validity: "not_assessed" # not_assessed / valid / invalid
validity_reason: "<reason or pending check>"
code: {repo: "<path>", commit: "<sha>", patch: "<relative path or none>"}
model: "<identity and revision>"
environment: "<hardware and dependency snapshot path>"
workload: "<data identity, shape/load and config path>"
measurement: "<method, warmup, samples/repeats and seed if relevant>"
command: "command.sh"
config: "config.yaml"
metrics: "metrics.json"
logs: ["stdout.log", "stderr.log"]
external_job: null # platform / job ID / query and cancel method, if applicable
external_artifacts: [] # durable URI / checksum / retention, if applicable
```

## 长程监督（按需写入已有状态）

```markdown
权威状态路径 / 监督器位置 / 负责人：
当前阶段与上次通过的验收证据：
真实进展信号、停滞阈值与硬期限：
下一处需要决策的条件 / 自动推进边界：
活跃作业归属、查询、取消与资源租约：
允许重试的原因、剩余次数与成本预算：
最近一次事件 ID、处理者、处置与验证证据：
等待能力实测、失效兜底、最晚回查时间与触发方：
```

有机器状态文件时链接它，只补充其中没有的决策和交接信息。见[监督手册](../knowledge/long-running-task-supervision.md)。

## 结果报告

```markdown
# 结果
结论与证据路径：
基线 / 候选 / 正确性 / 可比性（调优适用）：
确认根因 / 排除项 / 尚存假设（排障适用）：
事实 / 推断 / 建议及来源（调研适用）：
失败或无效实验及原因：
适用范围、未验证项与风险：
下一步：
```

## 交接

保持短小；可以是 `HANDOFF.md`，也可以是项目状态中的一节。
若当前目标等已在其他文件中维护，链接权威入口，不重复复制整份内容。

```markdown
# 接手入口
更新时间与当前目标：
权威状态 / 计划 / 报告位置：
已确认结论及关键证据：
活跃任务（平台、ID、查询方式、最近状态核查时间）：
失败 / 暂停方向及原因：
未决问题与下一步：
```

新会话启动示例：

```text
基于 workbench/ 的约定继续 <项目/任务>。
先读项目入口及 <交接文件>，核查实际代码和活跃任务状态，
按需查阅相关经验与证据，再继续下一步；不要把旧会话状态当作实时状态。
```

## 经验卡片

```markdown
# 方法或问题名称
标签 / 症状：
状态：已验证 / 候选 / 已过时
适用条件与验证日期：
关键判断与可重复步骤：
来源任务 / run ID / 证据链接：
失败教训、反例及适用边界：
何时应重新验证：
修正记录（如有）：
```
