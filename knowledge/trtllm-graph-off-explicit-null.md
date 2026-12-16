# TRT-LLM Graph Off：核对显式空值是否生效

在所核对的 TRT-LLM 1.3 Python 后端配置中，`TorchLlmArgs.cuda_graph_config` 有默认工厂：省略配置会创建默认对象，不是 eager 模式。显式 `null` 在该路径下经配置解析保留为 `None`，禁用生成 Graph。不同版本、后端或启动入口不一定相同。

验证三层：

1. 序列化后的 JSON/YAML 显式包含 `cuda_graph_config: null`，配置合并或序列化未丢弃该字段。
2. 生效运行时参数为 `None`；不仅是文件中有 `null`。
3. 实际生成没有 capture 或 replay。通用 warmup 的 capture 开始/结束标记不能单独证明真的建图。

把修正后的配置身份和早先名义上的 Off 分开。保留旧测量，但不用于有效对照。Prefix Cache Off 是另一选项；vLLM eager 是另一实现路径。这条经验不承诺关闭或开启 Graph 的任何通用速度差。
