# 长程任务工具操作手册

仅在选择使用配套执行器时阅读。开发、调试、短测和能直接等待的命令跳过本手册。

适用 Linux / macOS、Python 3.9+ 标准库、本地可靠文件锁及原子重命名。示例用 tmux 3.x，也能在另一个持久终端直接运行监督命令。真实运行用私有、持久、单机可写的目录，别把命令、凭据或日志提交到公开仓库。工具不会调用模型、联网、修改 Codex 设置或创建定时任务。**计划中的程序拥有启动者的权限**，先审阅命令和脚本，不能拿不可信的计划或运行目录直接执行。

## 1. 在新机器上跑通链路

在 workbench 根目录执行。若从别处启动，把 `skill` 换成本技能目录的绝对路径。示例计算 1 至 6 的平方和，只写入新建的临时目录。真实任务不要将唯一证据放在临时目录。

```bash
skill="$PWD/.agents/skills/long-task"
tool="$skill/scripts/supervise.py"
plan="$skill/examples/plan.json"
demo=$(mktemp -d)
run="$demo/ok"
tmux new-session -d -s "wb-ok-$$" python3 "$tool" run "$run" "$plan"
python3 "$tool" wait "$run" --timeout 60
```

预期约 6–8 秒内返回 `pending.event=ALL_COMPLETED`。核对两项 `passed`、两个阶段的退出码和 `$run/attempt-0002/result.json` 的 91。用下方的 ACK 与 finish 收尾。再测一次中途故障。

```bash
run="$demo/fail"
tmux new-session -d -s "wb-fail-$$" env WB_DEMO_FAIL=1 python3 "$tool" run "$run" "$plan"
python3 "$tool" wait "$run" --timeout 60
python3 "$tool" status "$run"
tail -n 10 "$run/attempt-0001/argv.log"
```

约 4–6 秒应返回 `BLOCKED`，日志有 `injected demo failure`，第二阶段未启动。记录输出的 `pending.id`，仅在确认示例已退出后移除故障注入并重试。变量需在同一 shell 中保留，Codex 分次调用工具时将路径、事件 ID 和 owner 换成实际值。

```bash
id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["pending"]["id"])' "$run/state.json")
owner="smoke-$$"
python3 "$tool" ack "$run" "$id" --owner "$owner"
env -u WB_DEMO_FAIL python3 "$tool" resolve "$run" "$id" retry --owner "$owner" --note "已确认注入故障且本机子进程退出，取消注入"
python3 "$tool" status "$run"
cat "$run/attempt-0003/result.json"
```

此处短测直接在前台重试。真实长任务的 `resolve … next/retry` **本身就是下一段监督器**，应像 `run` 一样在独立终端运行。先核对旧事件已被消费、看到了新尝试或新事件，再启动等待器。若立即读回旧事件，先查启动结果，不能再次提交。报告与资源检查通过后，用**本次** `ALL_COMPLETED` 的 ID 完成验收。

```bash
id=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["pending"]["id"])' "$run/state.json")
owner="smoke-$$"
python3 "$tool" ack "$run" "$id" --owner "$owner"
python3 "$tool" resolve "$run" "$id" finish --owner "$owner" --note "示例两阶段已核验，平方和 91，无外部资源"
```

以上自动读 ID 仅用于单人演练。正式操作用**刚刚分析过的具体 ID**，防止认领另一事件。等待器返回的是 JSON，命令退出码 0 表示协议调用成功，必须检查 `phase`、`notice`、`pending.event`。命令报错或状态不可读时先查路径、权限、存储和监督器，不能当作正常窗口到期。

## 2. 验证 Codex 确实在等

- 记录宿主、`codex --version`、终端接口、请求与实际等待时长、工具返回次数、是否同一终端 ID 和是否继续处理。让 Codex 在当前回合亲自跑上述短测。直接在普通 shell 跑只能验证脚本。
- 先在独立环境启动监督器，**单独**用终端工具运行 `python3 "$tool" wait "$run" --timeout 3600`。若有 `exec_command`，冒烟时可用很短的初始 yield（如 300 ms）拿到 session ID，再空输入 `write_stdin` 请求 60000 ms，确认两种事件都能提前返回。有外层执行工具时也要观察外层是否先返回。
- 真实任务优先按下次必须决策/核查、资源租约和实测上限设窗。同一终端仍运行就继续等该 ID。收到 `WINDOW_END` 表示**等待器**已退出，健康时新开一个等待器。二者都不重启任务。终端丢失时先读 `status`，已有事件不会因等待器消失而清空。
- 用无副作用的本地任务再做一次跨窗口测试。让工作时间超过当前单次工具窗口，观察是否能续等并在退出后继续决策。若宿主没有可恢复终端，可在允许的命令时限内分段执行 `wait`。记录实际限制，禁止把短测外推为整夜可靠性。
- 退出回合、服务断连、机器关机后这里没有自动唤醒。需要跨回合值守时，另验外部触发、处理者 ACK、超时告警和备用联系人。当前回合可继续时保持等待。

## 3. 接入实际任务

复制并审阅 [计划示例](../examples/plan.json)，将新计划与适配脚本放在私有任务目录。使用全新运行路径 `python3 "$tool" run <run-dir> <plan.json>`。计划按顺序执行。所有字段先校验，运行中使用保存在状态里的计划快照。工作目录为原计划所在目录，代码、输入和环境不会被冻结，需另存版本与变更。重跑之前比对版本，变更口径时开新计划并显式引用可复用的检查点。

| 阶段字段 | 约定 |
| --- | --- |
| `name`、`argv`、`verify` | 唯一阶段名、前台命令参数数组、独立验收命令参数数组，均必填。不经过 shell 展开。验收要读本尝试的产物、核对完整性与指标，失败返回非零。 |
| `timeout_s`、`verify_timeout_s` | 每次执行硬期限必填，验收期限默认 300 秒。均为正数。总预算还要计算所有尝试、退避、验收和暂停时间。 |
| `stall_s` | 可选。启用后，从启动起在该秒数内必须有递增的正整数进度。向同目录临时文件写已完成单元数，再原子替换 `WB_PROGRESS`。计数不变、重复日志和存活心跳不续期。包含冷启动和正常长尾余量。无可信计数时省略，另设专用检查。 |
| `retry_codes`、`max_retries` | 默认不自动重放。只为已确认无重复副作用的瞬时退出码同时设置两项，如 `[75]` 和 `2`。每阶段共享总次数，退避 1、2、4…最多 64 秒。验收失败、超时和信号退出不会自动重试。 |
| `max_repairs` | 默认 0。每阶段允许处理者在完成诊断后显式 `retry` 的次数，单独计数。授权与外部成本预算仍须核实。 |
| `decision_after` | 默认 false。为 true 时，非末阶段验收通过后暂停等决策。固定且已授权的依赖可自动推进。末阶段始终要求总验收。 |

每个尝试有独立目录和 `argv.log`、`verify.log`。命令继承启动者环境，并获得 `WB_RUN_ID`、`WB_STAGE`、`WB_ATTEMPT`（本次绝对路径）、`WB_PREVIOUS`（上一通过阶段的绝对路径，首阶段为空）和 `WB_PROGRESS`。命令参数、事件备注与日志禁止放凭据。不要把这些本地运行文件发布出去。

**停止语义**：仅适用允许超时停止的前台程序。停滞或超时时向工具直接创建的本地子进程发 TERM，3 秒后仍未退出则 KILL。工具不递归清理孙进程、服务或远端作业。需要优雅退出、租约或级联清理的程序须由适配器或平台负责。应用内的截止时间应早于外层，预留清理时间。无此保障时改用原生调度器。

**远端适配**：提交前保存幂等键和意图，保存平台返回的作业 ID。适配器应能仅按 ID 接管，以有界退避查状态、更新进度、回收产物并校验真实终态。提交超时先查询原标识。查不到、失联、清理未确认时阻塞，禁止对提交命令配置自动重试。工具本身不带集群驱动、成本计量或全局租约。

## 4. 事件与恢复

`state.json` 是单次运行的权威快照。它用同目录原子替换保存计划、尝试、已通过阶段、待处理事件及处理历史。一次只允许一个写者，遇到需要判断的事件就持久化并退出，等待器无需与它同时启动。心跳通常每 5 秒更新，等待器约每秒检查一次。时间戳为 Unix 秒，耗时与停滞用单调时钟。

| 观察 | 处理 |
| --- | --- |
| `RUNNING` / `WINDOW_END` | 核对阶段和最近进展。健康则续等。 |
| `HEARTBEAT_STALE` | 持锁但快照至少 30 秒未更新。排查进程、磁盘、休眠或调度延迟，不强行夺锁。 |
| `SUPERVISOR_LOST` | 快照仍在运行但写锁消失。核对原进程、外部作业和产物，执行 `python3 "$tool" recover "$run"` 转为持久的 `INTERRUPTED`。此操作不启动或终止工作负载。 |
| `BLOCKED` / `RETRY_EXHAUSTED` / `INVALID` / `STALLED` / `TIMEOUT` / `INTERRUPTED` | 认领，查退出码、进展和日志。只在原工作已结束或安全接管、修复已复测且预算允许时 `retry`。仅缺验收时先就地重验，保留证据，必要时用新计划接续，避免重算。 |
| `DECISION_REQUIRED` | 认领并评估上一阶段证据。原计划下一步仍适用才 `next`。需要换计划时以 `stop` 留下交接。 |
| `ALL_COMPLETED` | 认领，核验最终交付和资源释放，记录证据后 `finish`。 |
| `STOPPED` / `FINISHED` | 已交接停止 / 已总验收，不再等待。 |

`wait` 只读，未解决的事件会重复返回同一 ID。每个处理者使用唯一、可追溯的 `--owner`，先 `ack` 再操作，处理完成才 `resolve`。同一 owner 重复 ACK 幂等，其他 owner 或旧事件不能推进。owner 是协作标记，不提供身份认证。已认领者断线时，先确认其不再处理，再根据交接以原 owner 继续。不要因重复投递重复修复。文件锁只在同一运行目录有效，不能排除外部系统或另一个目录提交了同一作业。

`stop` 仅关闭暂停的监督记录，不能取消活跃作业。监督进程或主机异常退出后，直接子进程和远端作业可能仍在运行。核对作业归属、当前状态与已有产物，不能只凭旧 PID 杀进程或自动重投。若存储、执行器和等待者同时不可用，需独立于该故障域的外部监控。
