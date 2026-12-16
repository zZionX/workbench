# vLLM H100 离线准备

范围是环境、基础推理和生命周期准备，不是生产吞吐或最优配置。

1. 固定 Python ABI、Torch/CUDA、目标 GPU 和驱动。用哈希锁定的 wheelhouse 安装到隔离环境，检查 resolver、实际 import 和依赖一致性，不覆盖系统 Torch。
2. 核对 wheel 的 `RECORD` 和安装后的文件。可重现的安装变换、上游记录错误或多包共用文件会导致差异；每项例外都要单独证明，不放过未知改动。
3. 在目标环境做小型已知答案 GPU 测试，区分 import、实际 kernel 执行和完整模型加载。若需离线 JIT，预先确认编译器、工具链和环境搜索路径；不假定运行时能联网。
4. IPC 启动失败时检查实际 Unix socket 路径长度。用短的受控临时目录放 socket，运行记录另存；不要把所有产物跟着 IPC 迁入临时目录。
5. CPU 压测端不必装 GPU 栈来计 token。固定 tokenizer 和模板，核对 render 加 encode 与服务用量；离线计数是代理值，图片 token 和特殊 token 须单验。
6. 核查实际启用的 FP8 模块、Attention KV dtype 和混合状态 dtype。用小型文本、图像和 SSE fixture 核对 EOS 与 usage；长上下文和抢占恢复要用实测输入和事件，不能由配置或长输入通过推断。

保留安装、模型加载、输出正确性与清理的独立回执。换驱动、解释器或后端后重做原生探针；一次已测组合不能推广到所有 H100 环境。
