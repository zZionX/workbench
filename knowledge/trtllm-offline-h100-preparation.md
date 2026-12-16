# TRT-LLM H100 离线准备

针对单 H100、SM90 和 TP1 的离线准备经验。实际 CLI、构建选项和 KV dtype 约定以目标版本为准。

- 按真实 Torch C++ ABI、CUDA、Python tag 和 GPU 架构选 wheel 或本机构建。源码闭包包括递归 submodule、Git LFS 对象和构建时拉取的依赖；无未提交修改不等于依赖齐全。
- 用隔离运行时保留系统 Torch。检查服务实际继承的解释器、编译器和二进制依赖，避免 import 过而运行时 JIT 失败。
- Ray driver 与 actor 都会占 CPU。若作业显示运行但无服务和产物，先查资源是否可调度，不直接归因为模型卡顿。
- 单进程 TP1 的兼容设置不能外推至 MPI、多卡或专家并行。集合操作即便只有一个 rank，也要保留上层约定的返回结构。
- 验证生效的 KV dtype，而不是以字符串参数或权重精度推断。tokenizer API 可能返回字典；校验 prompt IDs 时明确输出类型，并与 render 加 encode 交叉检查。
- 多模态迁移检查最终生效的 registry。重复注册可能覆盖上游修正；要对照图文顺序、特殊 token 和使用量，不能用松动的 token 容差掩盖语义改变。
- 传输用授权路径和节点侧完整性校验。成功的依赖安装、真实样本冒烟和全量评测是独立门槛。

相邻的功能排查见[多模态迁移](trtllm-multimodal-migration.md)。兼容修复仅作为功能证据，不直接计作性能优化。
