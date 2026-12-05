# rules/ai-bridge.md · AI 联调桥与周期性回调坑

> 从 `AGENTS.md` 迁出的细节（2026-12-05）。主文件只留指针，此处是完整约束。

## AI 联调桥（`blender_ai_bridge.py`）专属坑

- ★ **执行期间主线程被占，界面必然冻结**：这是 `bpy` 单线程限制，不是 bug。
  「执行中」状态必须在**真正执行前**刷出（先置 `busy` + `tag_redraw`，下一拍再执行），
  面板**无法**显示实时跳秒。超过 60 秒的任务改走 `blender -b`。
- ★ **执行脚本必须用 `except BaseException` 兜底**：脚本里 `sys.exit()` 抛的是 `SystemExit`，
  `except Exception` 接不住，会让**整个 Blender 退出**（已实测）。改执行逻辑时别退回 `except Exception`。
- ★ **Windows 监听必须用 `SO_EXCLUSIVEADDRUSE`**：`SO_REUSEADDR` 允许两个进程绑同一端口并静默抢监听，
  多开 Blender 时「端口被占用」不会报错。非 Windows 才退回 `SO_REUSEADDR`。
- **停桥必须同时放行队列**：只取消「正在执行」的那条，排队客户端会一直卡到 120 秒超时。
- **日志文本块会让 `.blend` 变 dirty**：这是「日志随工程保存」的预期代价；
  日志块名 `AI_BRIDGE_LOG.md`，上限 3000 行，超出截断。
- **`_CLASSES` 是唯一注册清单**：新增 Operator / Panel 必须同步加进去，否则面板直接报错。
- **面板重绘只在状态变化时触发**：不要把「空闲秒数」放进 `_ui_tick` 的快照，
  否则闲置时也 1Hz 重绘所有区域（大工程纯浪费）。


## 周期性回调 / 验证判据

- ★ **周期性回调里集合成员操作必须真幂等**：`unlink` 再 `link` 回原集合仍会让依赖图把模拟缓存标记脏，视口模拟反复重算（实测每 0.5s 跳一次）。先判 `list(ob.users_collection) != [target]` 再动。详见[问题记录](../docs/问题记录/定时器里unlink-link让视口粒子跳动.md)。
- ★ **比渲染结果要解码 PNG**：文件哈希含写入时间戳，同帧渲染哈希必不同；解压 IDAT 比原始像素才是判据。详见[问题记录](../docs/问题记录/PNG哈希误判渲染稳定性.md)。
