# 经验索引

这里保存跨任务有复用价值的方法，不堆放原始日志或每一次尝试的流水账。
检索时可按模型、症状、框架、硬件或方法关键词寻找相关条目。

条目保留方法、适用条件和有限观察。换版本、模型、负载或运行环境时应重验；控制面和功能检查不代表性能验收。

| 经验 | 标签 / 问题特征 | 适用条件 | 条目链接 |
| --- | --- | --- | --- |
| 长程任务 | 事件等待、停滞检测、阶段验收、断点续跑 | 已授权的多阶段执行，能核对进展和产物 | [监督策略](long-running-task-supervision.md) · [技能与演练](../.agents/skills/long-task/SKILL.md) |
| Ray 作业生命周期 | 归属、超时、传输、物理释放 | 控制面和单机实验，不是模型性能 | [生命周期](ray-job-lifecycle-and-artifact-verification.md) |
| vLLM 离线准备 | wheel、ABI、IPC、tokenizer | 目标解释器、驱动、GPU 冒烟须重验 | [vLLM 准备](vllm-offline-h100-preparation.md) |
| TRT-LLM 离线准备 | SM90、依赖、TP1、模板顺序 | 单卡特定后端，不外推到多卡 | [TRT-LLM 准备](trtllm-offline-h100-preparation.md) |
| 有效吞吐和整轮恢复 | 分子分母、完整轮重用 | 不放宽正确性或完成门槛 | [有效集合](vllm-effective-set-recovery.md) |
| 无效轮与复测 | 截断、SSE、同负载整轮复测 | 保留失败，不拼接或择优删除 | [无效轮](vllm-invalid-round-tuning.md) |
| TRT-LLM 量测与恢复 | 结构有效、缺失计数、服务退出 | 专项通过不代表全量通过 | [量测与恢复](trtllm-measurement-and-recovery.md) |
| 多模态迁移 | 模板、parser、FP8、输出上限 | 单卡功能门禁先于调优 | [迁移检查](trtllm-multimodal-migration.md) |
| 混合前缀缓存对照 | 真实命中、状态恢复、并发重调 | 同预算配对；区分冷、热与压力 | [缓存配对](hybrid-prefix-cache-paired-testing.md) |
| 模型包 CPU 审计 | 张量、dtype、tokenizer | 不占 GPU，不能代替推理验收 | [模型包审计](offline-model-package-audit.md) |
| 离线传输与 BF16 | 持久化、校验、真实输入冒烟 | 传输验收与模型门禁独立 | [BF16 门禁](offline-artifact-delivery-and-bf16-gate.md) |
| 缓存状态与数值几何 | 批形、恢复、字节校验 | 有限样本不证明逐 token 等价 | [数值诊断](cache-state-vs-numerical-geometry.md) |
| TRT-LLM Graph Off | 显式空值、运行时与真实 capture | 仅限核对过的版本与 Python 后端行为 | [Graph 配置](trtllm-graph-off-explicit-null.md) |
| 服务延迟诊断 | CPU 配额、网络与引擎拆分 | 同窗口、同链路才可比较 | [延迟诊断](serving-latency-diagnosis.md) |
| P99 约束选优 | 非幂次细扫、重复过线、同预算 | 门槛及收益适用范围需明确 | [P99 调优](p99-constrained-tuning.md) |
| 跨节点复现 | 固定配置、交错配对、实测资源 | 不把复测当独立数据集或生产保证 | [复现方法](cross-node-benchmark-reproduction.md) |

综合阅读见[框架总结](../projects/INDEX.md)。

## 入库与维护

- 先用一个简短 Markdown 文件保存；条目多后可拆成优化、排障、调研和 runbook 等目录。
- 每条经验注明来源任务/运行、验证日期、适用条件、证据和限制。它应帮助下一次选检查或行动，而不只是复述“最后成功了”。
- 负面经验也有价值，但区分方向被证伪、某实现失败和无效实验；保留继续尝试或重新验证的条件。
- 假设与待验证建议可保存，但必须明确标记，不能混同已验证方法。
- 新证据出现时允许修正或标记过时，记录原因和替代入口；历史报告不随之改写为当时未得到的结论。
