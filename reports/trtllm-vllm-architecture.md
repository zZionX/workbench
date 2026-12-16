# TensorRT-LLM 与 vLLM：从同类机制入手比较

这是架构调研，以 TRT-LLM 的 PyTorch 执行路径与 vLLM V1 为比较范围。早期 TensorRT engine 构建流程只用于理解旧资料，不宜拿旧启动参数解释现代运行时。具体支持矩阵、默认配置与实际分派随版本变化；本文不构成实测排名。

## 比较哪些层

| 维度 | 共性 | 比较前核对 |
| --- | --- | --- |
| 执行主循环 | 请求进入调度，按迭代组批并执行自回归推理 | 确认可执行模型路径、worker 和通信拓扑。新版 TRT-LLM 的 PyTorch 路径也会调用专用 kernel，不应概括成静态 engine 对 Python。 |
| 准入与调度 | 批总序列数、每步 token 预算及显存共同限制实际工作 | 分开客户端并发、活跃序列与调度步长；对齐 chunked prefill、暂停/抢占和排队定义。 |
| KV 与前缀 | 分页式 KV 让物理管理与请求逻辑分离 | 对齐实际容量、块粒度、缓存键、冷热与淘汰策略；混合模型还需独立核对状态快照及恢复边界。 |
| 低精度和运行时 | 都可依赖专用 kernel、量化、编译、CUDA Graph 等优化 | 核对权重、激活、KV 和状态的实际 dtype、scale 约定、算子库和 shape；同名配置不保证数学语义相同。 |
| 并行和系统化部署 | 都有并行、投机解码和解耦服务方向 | 对齐实际 rank 分组、通信与额外预算。投机要计草稿、接受率、fallback 和显存；拆分部署要计传输、排队和维护复杂度。 |

没有离线 engine 构建并不等于没有冷启动成本。把权重加载、布局转换、JIT/autotune、预热、Graph capture 与达到 ready 的总时间分别记录。加载器成功不保证所有 dtype、模型和后端组合可用。

## 两条比较线

- **机制基线：** 尽量对齐设备、模型修订、模板/tokenizer、精度、样本和输入/输出工作量，核对实际生效的 kernel、缓存容量与 Graph 状态。只切动真正待测的因素。
- **优化系统：** 保持硬件、质量和 SLO 约束一致，允许框架各自合理调优。结论只能是这些约束下测试配置的比较，不是框架或某个算子的固有速度差。

先做原生正确性验证，再按 prefill、decode、长短混批、缓存压力和前缀复用拆解。公开接口名称只能指引源码审查；需要运行时和实测证据来确认实际启用。性能实验见[基准与调优](trtllm-vllm-benchmarking-and-tuning.md)。

公开来源：[TensorRT-LLM 文档](https://nvidia.github.io/TensorRT-LLM/)与[源码](https://github.com/NVIDIA/TensorRT-LLM)，[vLLM 文档](https://docs.vllm.ai/)与[源码](https://github.com/vllm-project/vllm)。复核实现时选择与环境匹配的版本，不把当前文档的默认值回填给旧结果。
