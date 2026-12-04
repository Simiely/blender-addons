# CHANGELOG.md

仓库级变更记录，**按插件分节**。版本号跟各插件 `bl_info["version"]` 一致。

---

## cherrivalier_particle_panel v2.3.0（2026-12-04）

**新增「整体放慢」：所有粒子参数不变，只降低每帧推进量。**

### 用法

参数控制器面板顶部新增一排按钮：`原速` / `慢 1.3x` / `慢 1.6x` / `慢 1.7x`。

点一下会自动：

- `scene.render.fps` 按比例放大（30 → 60 / 120 / 240）
- `scene.frame_end` 与「烘焙_结束帧」同步放大（1000 → 2000 / 4000 / 8000）
- 清缓存，重新播放即生效

**粒子参数一个都不动**，物理时长不变（30fps × 1000 帧 = 240fps × 8000 帧，都是约 33 秒）。

### 实测倍数（不是理论值）

拟合出的关系是 `位移 = 1.18 + 31.8 / fps`，那个常数项来自"不随步长缩放"的部分
（随机初速度是离散采样的），所以慢放有上限：

| 档位 | fps | 帧数 | 60 帧后 x 宽 | **实测慢放** |
|---|---|---|---|---|
| 原速 | 30 | 1000 | 2.235 | 1.00x |
| 慢 1.3x | 60 | 2000 | 1.712 | **1.31x** |
| 慢 1.6x | 120 | 4000 | 1.451 | **1.54x** |
| 慢 1.7x | 240 | 8000 | 1.321 | **1.69x** |
| （理论极限） | ∞ | — | 1.180 | 1.90x |

按钮上的倍数按实测标注，不虚标。**想超过 1.9x 必须改渲染帧映射**（另一条路，
轨迹不变但有重复帧）。

### 实现要点

- 基准值记在控制器上（`时间_基准fps` / `时间_基准帧数`），首次使用时从场景抓取，
  之后来回切换都能准确还原
- 切换会清缓存（fps 变了，模拟步长变了，旧缓存全部失效）
- 面板显示当前档位与对应的 fps，避免"以为切了其实没切"

### 验证

- 四档逐个实测，倍数与标注一致（1.00 / 1.31 / 1.54 / 1.69）
- 切回原速后 fps=30、frame_end=1000、烘焙止帧=1000，完全还原
- 基准值正确落盘（fps=30 / 帧数=1000）
- 无头回归 22 项全过

### 注意

`慢 1.7x` 档要算 8000 帧，配合当前密度（100）峰值实例数约 20 万，
重算约 25 秒、缓存体积约 12 GB。只在确实需要极限慢放时用。

---

## cherrivalier_particle_panel v2.2.0（2026-12-04）

**改进：阻尼改完自动应用，不用再点按钮。**

### 问题

面板数值写在「自定义属性」上，节点用的是 socket，是两份独立的数据。原来必须点
「应用阻尼并清缓存」才会把属性同步到 socket，很容易漏 —— 症状是 **UI 显示 100、
节点里还是 0**，画面不动，用户会以为参数没生效，甚至怀疑控件录入有问题。

（连带背景：v2.0.0 清理自动烘焙时删掉了一个每 2 秒同步一次的定时器，
此后完全依赖手动点按钮，这个坑就更明显了。）

### 修复

加 0.5 秒轮询 + 0.8 秒去抖的自动应用：

- 拖动过程中不打断：值还在变就重置计时，不写 socket
- 停手 0.8 秒后：写 socket + 清缓存 + 标记缓存过期
- **烘焙进行中跳过**（不能清掉正在烤的）
- 面板状态行显示「已改，正在自动应用…」/「已同步到节点」
- 手动按钮保留，文案改为「立即应用（手动）」

### 踩坑

`bpy.app.driver_namespace` 会在**加载文件时被清空**。用它做「插件版本号」自检
（让重载后遗留的旧定时器自注销）就会失败 —— 定时器读到 `None`，以为自己是旧插件残留，
直接返回 `None` 自我注销，表现是「代码看着没错但永远不执行」。

修法：挂一个 `@bpy.app.handlers.persistent` 的 `load_post`，在文件加载后把版本号补回去。

### 验证

| 场景 | 结果 |
|---|---|
| 改属性 37，跑一次定时器 | socket 0.00185，`pending` 转 `False` |
| 连续改 37→50→80 | socket 停在 37 对应的值（去抖生效，不打断） |
| 停手后再跑 | socket 0.00400（80 对应） |
| 无头回归 22 项 | 全过 |

### 说明

- 阻尼一改，模拟缓存必然作废（Simulation Zone 是逐帧累积的，改了参数前面每一帧都不同），
  所以自动应用会连带清缓存。**已烘焙的缓存会丢**，这是参数变更的必然结果
- 仍**不自动烘焙**：清完缓存后要靠播放或手动点「烘焙」重算

---

## cherrivalier_particle_panel v2.1.1（2026-12-04）

**修复：阻尼「约 N 帧」估算差一个量级，会让人误以为阻尼没生效。**

### 问题

面板在 k=0.005（面板值 100）时显示「约 24 帧减速到 5%」，但实测要约 **140 帧**才基本停住。
公式 `0.12 / k` 偏小近 6 倍。用户调到 100 后按面板预期该立刻停住，实际还在缓慢扩散，
于是误判为「阻尼没效果」。

### 修复

`damp_frames()` 改为 `0.7 / k`（按实测重标）：

| 面板值 | k | 旧显示 | 新显示 | 实测（x 宽饱和帧） |
|---|---|---|---|---|
| 10 | 0.0005 | 240 帧 | 1400 帧 | 未测 |
| 30 | 0.0015 | 80 帧 | 467 帧 | ~300 帧 |
| 100 | 0.005 | 24 帧 | **140 帧** | ~150 帧 |

文案同步改为「约 N 帧后基本停住」——原「减速到 5%」从未实测验证过。

### 说明

- 测试里去掉硬编码断言（原来写死 `≈ 240`），改为按 `0.7 / damp_k()` 验证，
  以后调整标定不会假失败
- 阻尼本身一直是有效的：实测 x 方向扩散（密度 100 / 初速 1.0）
  `0 → 10.99`、`30 → 3.80`、`100 → 2.70`（300 帧），差距 3–4 倍

### 附带发现（未改代码）

「出界删除」只对真正飞出显示区域的粒子生效。阻尼调到 100 后 x 宽收到 2.70
（小于显示区域 3.52），粒子不再出界 → 删除不触发 → 实例数会继续累积到寿命上限。
**减速越强，堆积越多**，这是两个机制的耦合，调参时要注意。

---

## cherrivalier_particle_panel v2.1.0（2026-12-04）

**修复：出界粒子真正被删除，实例数从线性增长改为收敛（峰值 -91%）。**

### 问题

粒子飞出显示区域后，`区域淡出` 只把它的尺寸压到 0，**实例仍在数据里**。
密度 100、寿命 1000 帧时实例数线性增长：200 帧 6.3 万，按此推算 1000 帧约 31 万 ——
视口拖时间轴明显变卡，而这批粒子肉眼早已看不见。

### 根因

原节点链只改缩放，不删点：

```
外部距离 → 杀死距离 → 区域淡出 → 尺寸 × 区域 → 物体实例化.缩放系数
简易粒子系统.点 ─────────────────────────────→ 物体实例化.Geometry
```

模拟区出口那个 `Delete Geometry` 只按 `lifetime == 0` 删（`NOT(Map Range(lifetime))`），
管不到「出界但未到寿命」的粒子。

### 修复

在点几何流上插入判据与删除：

```
区域淡出 < 0.02  →  FunctionNodeCompare (LESS_THAN)「出界判定」
                 →  GeometryNodeDeleteGeometry (POINT)「删除出界粒子」
简易粒子系统.点  →  删除出界粒子  →  物体实例化.Geometry
```

删的是已经淡到几乎透明的点，**视觉无变化**。

### 效果（实测，密度 100 / 寿命 1000 / 初速 1.0）

| 帧 | 改前 | 改后 |
|---|---|---|
| 60 | 19,435 | 19,435（尚未出界） |
| 100 | 31,979 | 28,257 |
| 200 | 63,283 | 28,644 |
| 500 | 线性增长（约 15 万） | **28,758** |

100 帧后即收敛在 **2.87 万**，峰值从约 31 万降到 2.9 万（**-91%**）。

### 说明

- 只减**实例数**，不减**烘焙体积** —— 模拟区内部的点仍在。要减体积必须在 Simulation Zone
  内部删点，那需要给组加对象输入（算距离），会改变 18 个 socket 的索引，
  进而影响 10 条驱动的 `inputs[N]` 路径，风险远大于收益
- 阈值 `0.02` 偏保守，出界过程完整保留淡出；调到 `0.2` 会出现瞬间消失
- 生成区随之更新：NG_CoreFX 从 26 节点增至 28 节点（147 节点 / 206 连线）

---

## cherrivalier_particle_panel v2.0.0（2026-12-04）

**新增插件：Cherrivalier 粒子控制台** —— 几何节点粒子系统的可视化控制台。

把散落在节点编辑器里的 11 个参数、阻尼、发射方式、缓存烘焙收到一个侧栏面板；
空文件可一键初始化整套系统。

### 功能

- **参数面板**：11 个参数分 6 组（形状 / 尺寸 / 运动 / 阻尼 / 时间 / 边界），支持单列 / 双列切换。
  双列按「组对」渲染并给行数少的一侧补空行，保证组标题左右对齐
- **阻尼（空气阻力）**：面板 `0–100` 刻度映射到节点 `0–0.005`（有效区间只有这么窄，填 0.02 就完全刹停）。
  四档快捷按钮（关 / 弱 / 中 / 强 = 0 / 5 / 10 / 30），实时显示「约 N 帧减速到 5%」
- **参数预设**：3 个槽位，存 13 项参数（含烘焙区间）为 JSON 写入控制器的自定义属性，随 `.blend` 保存
- **发射模式菜单**：表面 / 体积 / 毛发，按 `发射体/毛发` + `在体积中散布` 两个 socket 的实际值反推当前模式；
  手动改过则显示「自定义组合」。切换自动清缓存
- **缓存烘焙**：烘焙按钮与体积预估同行（`[烘焙] ≈ 1.57 GB [清除]`），超过 0.5 GB 弹二次确认，
  过程中 ESC 可中断。缓存是 Simulation Zone 的硬约束：必须从第 0 帧起烤，区间外不续算
- **一键初始化**：空文件里建出 4 个节点组 + 粒子载体 + 4 个控制部件 + 12 条参数驱动 + 实例小球

### 为什么节点树用代码构建（而不是带 .blend 资产）

插件是单文件 legacy addon，带不了资产包。所以把 145 个节点、203 条连线翻译成
1233 行 Python（由 `tools/export_nodes.py` 从 `.blend` 生成），初始化时用
`nodes.new()` / `links.new()` 逐行重建。

**实测等价性**：在原工程里把修改器指向代码重建的节点组，30 帧粒子数与重建前完全一致
（50117 vs 50117），节点数 / 连线数 / 接口 / 关键属性（`Switch.input_type`、
`StoreNamedAttribute` 的 name/domain/data_type）逐项对上。

比起带 699 KB 资产包，代价是文件变大（2670 行），收益是：无二进制依赖、
可 diff、可从磁盘直接安装。

### 三个必须知道的陷阱（导出器里已固化处理）

1. **组节点必须先赋 `node_tree` 再设 inputs**
   新建的 `GeometryNodeGroup` 在没挂组时 `inputs` 为空（size 0），直接设值抛 `IndexError`。
   而且组之间有依赖顺序（空气粘度 → 简易粒子系统 → 物体实例化 → NG_CoreFX）。

2. **模拟区必须显式 `pair_with_output()`**
   新建 `SimulationInput` 未配对时 `inputs` 为空，建完 `SimulationOutput` 也**不会自动配对**，
   整个 Simulation Zone 失效且不报错。

3. **枚举属性不能按 RNA 默认值过滤**（最致命）
   `Switch.input_type` 的 RNA 默认是 `'GEOMETRY'`，但 `nodes.new()` 实际给的是 `'FLOAT'`。
   按「等于默认就跳过」导出，3 个 Switch 会静默退化成 FLOAT ——
   **节点数、连线数、接口全部一致，求值却恒为 0**，比报错难查得多。
   所以枚举一律无条件导出。

4. 附带一条：float socket 的 `.type` 是 `'VALUE'` 而不是 `'FLOAT'`，
   按 `'FLOAT'` 过滤会漏掉密度、生命周期、半径等全部浮点默认值。

### 性能

- 建树（145 节点）：**87 ms**，只在「初始化系统」时发生一次
- 运行时求值：与源码组织方式无关（60 帧 0.3 ms）
- 面板重绘不碰磁盘：`is_baked()` 先读内存态 `data_blocks`，需要探盘时只 `scandir`
  `blobs/` 取第一个条目，并按目录 mtime 缓存 —— 实测 200 次 `is_baked + needs_bake`
  平均 **0.053 ms**，`os.walk` 调用 0 次

### 验证

- **`tests/test_cherrivalier.py` 22 项全过**：空场景基线 → 初始化 → 对象/节点组/驱动数
  → socket 校验 → 参数驱动 → 阻尼 → 预设往返 → 发射模式 → 布局 → 30 帧求值
  → 10 次面板冒烟 → 清缓存
- **冷启动复查**（新进程）：addon 加载成功，3 个面板类 + 12 个操作符 + 1 个菜单注册到位
- **现有工程接入**：26 节点 / 12 驱动 / 粒子数不变，面板 10 次绘制零异常
- **迁入检查清单 9 项**逐条通过（无 BOM、`bl_info` 后空行、`_CLASSES` 无遗漏、
  无本地绝对路径 / 凭据、无头能加载、`draw` 内无 ID 写）

### 已知限制

- 新建系统用标准 32 顶点圆盘；旧工程里若改过发射体形状，同样参数下粒子数会有差异
- 初始化中途失败（极端情况）没有回滚，可能留下部分对象
- 烘焙区间超过场景帧范围时不提示
- 兼容 **Blender 5.3+** —— 依赖 `Socket.type == 'VALUE'` 与
  `GeometryNodeSimulationInput.pair_with_output()`

---

## workbench_quick_render v1.6.2（2026-12-03）

**调整：默认输出目录与文件名。**

- 输出目录默认 `//output/快渲/` → `//output/`。
- 输出目录属性在 Blender 4.5+ 启用 `PATH_SUPPORTS_BLEND_RELATIVE`，
  `//` 路径不再报 “does not support blend relative” 警告。
- 文件名默认 `快渲` → 当天日期 `YYYY_MM_DD_`（如 `2026_12_03_`）；
  PNG 序列仍为 `<文件名>_0001.png`，MP4 为 `<文件名>.mp4`。
- 旧文件里精确匹配旧默认的 `output_dir` / `file_name` 在打开时一次性迁移；
  用户自定义值不动。
- `bl_info["version"]` 1.6.1 → 1.6.2。

## workbench_quick_render v1.6.1（2026-12-02）

**修复：面板每次重绘刷一条 `AttributeError`（绘制上下文写 ID）。**

### 问题

打开一个「存过档时实时预览还开着」的文件，控制台每次重绘刷一条：

```
File "...\workbench_quick_render.py", line 964, in draw
    settings.preview_on = False
AttributeError: Writing to ID classes in this context is not allowed: Scene
```

### 根因（不是版本兼容问题）

`preview_on` 是**随 `.blend` 存**的场景属性。开着预览保存后，下次打开时：

1. `load_post` 里 `_reset_preview_state()` 只清了运行时 `_PREVIEW`，**没清持久化的 `preview_on`**
2. `Panel.draw()` 发现「标志说开着、运行时说没开」，就在绘制回调里把它改回来
3. 而 `draw()` 一直是不许写 ID 的 —— Blender 的 `rna_disallow_writes` 从 2010 年起就在 `bpy_class_call` 里对非 Operator 回调置位，与 5.3 无关，5.3 的 Python API 变更日志也没有相关改动

也就是说：**这个分支自 v1.1.0 加进来就违规**，只是只有当文件里留着 `preview_on = True` 时才会走到，所以潜伏了两个多月。

### 修复

- 新增 `_clear_preview_flags()`：把各场景的 `preview_on` 归零，由 `_on_file_load` 调用（handler 里写是合法的）。实测写完 `bpy.data.is_dirty` 仍为 `False`，不会把刚打开的文件标脏
- `WQR_PT_panel.draw()` 删掉那个 `else` 分支 —— **draw 彻底只读**
- `_draw_preview_box()` 的按钮文案 / 图标 / `depress` / 子控件启用状态改读运行时 `_PREVIEW["active"]`，不再读持久化标志。这样撤销把属性还原成 `True` 时界面也不会说谎

### 为什么不采用「延迟执行」

待办里记的方案 A 是 `bpy.app.timers.register(lambda: setattr(...))`。它能消掉报错，但状态依然不一致，每次重绘都可能再排一个定时器，属于治标。改成在 `load_post` 里一次性纠正，才是语义正确的位置。

### 保持不变

`_push_shading()` 仍在 draw 里执行。它写的是 `space.shading`，挂在 Screen 上，而 `rna_id_write_error()` 对 `ID_WM` / `ID_SCR` / `ID_WS` 是**显式放行**的 —— 与写 `Scene` 不是一回事。实测预览开启后连续 6 次重绘零报错。

### 验证

- **真实 GUI 重绘**（注册临时面板调用 `WQR_PT_panel.draw`，`wm.redraw_timer` 强制重绘）：
  - v1.6.0：稳定复现同一条 `AttributeError`，重绘 6 次报 6 次
  - v1.6.1：同样故障态下 6 次重绘**零报错**；预览开启状态下再 6 次，仍零报错
- **端到端**：开着预览存档 → 重开文件 → `preview_on` 归零、`is_dirty` 为 `False`；开关预览一个来回，标志与运行时状态始终一致
- **新增 `tests/test_guards.py`**：22 项全过。静态规则（无 BOM、`bl_info` 后空行、操作符均已登记、`draw`/`draw_header` 内不得写 ID）+ 运行时回归（换文件归零、多场景归零、按钮文案跟随运行时状态）
- 反向验证：把静态护栏指向 v1.6.0，精确命中第 964 行；指向 v1.6.1 无命中

### 说明

- 无头模式**无法**触发真实绘制（`wm.redraw_timer` 的 `poll()` 在 `-b` 下失败），所以这类问题只能靠「静态规则 + 真 GUI 探针」两道关，不能靠 `blender -b` 跑测试
- `@bpy.app.handlers.persistent` 是必须的：不加装饰器的 `load_post` 处理器在文件加载过程中就被清掉，实测一次都不会被调用
- 文档：[`docs/架构.md`](./docs/架构.md) 第 1 条机制改写为「draw 只读 + 推送只写 `space.shading`」，
  并新增「已知限制」表（多场景快照错位 / 撤销被推回 / 只在重绘时同步 / 依赖 Screen 放行），
  明确标为「知道就行，暂不修」——避免下次被当成新 bug 重查

---

## blender_ai_bridge v1.1.0（2026-10-29）

**新增插件：AI 联调桥** —— 把 `blender-tips` 里的 9877 文本块桥做成常驻插件。

### 功能

- **随 Blender 自启**：启用后由 `bpy.app.timers` 延迟 1 秒起监听，默认 `127.0.0.1:9877`；
  `bpy.app.background`（无头渲染）下跳过，不占端口
- **端口可切换**：面板改端口 →「应用端口并重启」；Windows 使用 `SO_EXCLUSIVEADDRUSE`，
  端口占用会明确报错（`WinError 10048`），不会静默抢监听
- **状态显示**：等待连接 / 已连接 / 执行中 + 排队数 + 最近活动时间；
  执行前先刷状态再执行（主线程执行期间界面冻结，无法实时跳秒）
- **复制 AI 连接提示词**：按当前端口生成协议、客户端代码与硬约束，一键进剪贴板
- **持久化日志**：每次请求写入文本块 `AI_BRIDGE_LOG.md`（随 `.blend` 保存），
  含时间 / 耗时 / `@summary` 摘要 / 脚本名 / objects·materials·collections 增减 / stdout 尾部 20 行；
  上限 3000 行；面板可打开 / 复制 / 清空
- 协议与 `blender-tips` 的 `scripts/blender-remote-control/send.py` 兼容
  （请求 `code + <END>`，响应 `OK|ERR + <END>`）

### 稳定性（审核中修复）

- **`sys.exit()` 不再能退出 Blender**：执行改用 `except BaseException` 兜底，返回 ERR + traceback
- **停桥会放行队列**：排队任务立刻收到 `ERR bridge stopped before execution`，不再卡到 120 秒超时
- **定时器注册失败会复位状态**：`busy / pending` 不再永久卡死队列
- **空闲不再 1Hz 重绘**：`_ui_tick` 快照不含空闲秒数，只在状态变化时重绘

### 验证

- 无头冷启动：隔离用户目录 → `save_userpref` → 新进程复查 `addon_utils.check() = (True, True)`
- 边界：空脚本 / 中文+emoji / 5000 行输出 / `sys.exit()` / 执行中停桥 / 删除日志块后自动重建
- 并发：5 客户端 × 3 批全部 OK，clients / 队列归零，线程数无增长
- 端口：占用时明确报错；快速启停 5 次端口复用正常

---

## 仓库 · 2026-10-13 · **移除 2 个 WIP 插件**

- **删除两个 WIP 插件**：`addons/intersect_quads_builder.py`（交点四边面生成器 v0.2.0）与
  `addons/blender_car_mesh_optimizer.py`（车模网格减面 v3.4.0）。两者自 2026-10-02 迁入起一直是
  WIP、会直接改动网格数据，用户决定不再保留
- **同步清理引用**：
  - README：「插件一览」7 行 → 5 行（Import MAX 由 7 号改 5 号）、插件位置速查、
    快速开始第 5/6 节整节删除、目录结构、「相关仓库」表
  - DEVELOPMENT：「两类插件形态」自研 5 个 → 3 个、仓库结构、插件清单、各插件一句话
  - AGENTS：兼容版本行
- **本机同步卸载**：删除 `scripts/addons/` 下两个 `.py` 及对应 `__pycache__`，并取消偏好设置里的启用
- 本条之前的记录**原样保留**，不改写已发布的变更历史

---

## 仓库 · 2026-10-08 · **解除归档：3 个原独立仓库改为「历史留档」**

- **解冻 3 个原独立仓库**：`blender-empty-align-center`、`blender-mesh-face-sorter`、`blender-skp-importer`。
  归档会让仓库**完全只读**（issue / PR / Releases 全部冻结），改为**保留、公开、不再维护**
- 3 个仓库 README 顶部横幅由「📦 本仓库已归档」改为「📦 本仓库为历史留档」
- 清理归档期间留下的**测试残留**：`blender-skp-importer` 的 `_sizetest_2mb.bin`（2 MB）、
  `blender-mesh-face-sorter` 的 `20260704Final` / `20260710Final`（两个 1 字节空文件）
- 清空 `blender-mesh-face-sorter` 的 **homepage 死链**（指向的 GitHub Pages 从未启用，`GET /pages` 返回 404）
- README「相关仓库」表更新为「🔓 已解冻 · 历史留档」，并新增**「不在本仓库范围」**小节，
  明确 `blender-tips`（技能库）与 `blender-render-console`（PC 软件）**不属于本仓库**

---

## 仓库 · 2026-10-08

**仓库整理与上游收敛**：

- **并入 Import MAX（io_scene_max v1.9.2）**：原 `blender-skp-importer` 内含的 3ds Max 导入器（第三方插件，含 `blender_manifest.toml` + `import_max.py`）迁入 `addons/io_scene_max/`，与 SketchUp Importer 同属「包目录形态 · 第三方」一类
- **修正「相关仓库」说明**：原 5 个独立仓库中 `blender-car-mesh-optimizer` / `blender-intersect-quads-builder` 实际已删除（内容此前已并入本仓库），`blender-empty-align-center` / `blender-mesh-face-sorter` / `blender-skp-importer` 现已归档；README 不再谎称「5 个均已归档」
- **归档 3 个原独立仓库**：`blender-empty-align-center`、`blender-mesh-face-sorter`、`blender-skp-importer` 设为只读归档，本仓库成为唯一维护处
- **`blender-mesh-face-sorter` 转为公开**：保持只读归档，作为公开参考快照；插件后续维护统一在 blender-addons（单一可编辑来源）

---

## 仓库 · 2026-10-02

**插件集扩容**：把原先散落在 5 个独立仓库的插件全部收敛进本仓库，从「1 个插件」变成「6 个」。

### 迁入的插件

| 模块 | 名称 | 版本 | 来自原仓库 | 状态 |
|---|---|---|---|---|
| `empty_align_center` | 对象轴与居中工具 | 1.5.4 | `blender-empty-align-center` | ✅ 稳定 |
| `mesh_face_sorter` | Blender 网格排序器 | 1.7.0 | `blender-mesh-face-sorter` | ✅ 稳定 |
| `sketchup_importer` | SketchUp Importer | 0.27.0 | `blender-skp-importer` | ✅ 稳定（第三方修改版） |
| `intersect_quads_builder` | 交点四边面生成器 | 0.2.0 | `blender-intersect-quads-builder` | ⚠️ WIP |
| `blender_car_mesh_optimizer` | Car Mesh Optimizer | 3.4.0 | `blender-car-mesh-optimizer` | ⚠️ WIP |

### 本次改动

- **README 重写**：「插件一览」扩为 6 行表格，加了**状态列**（✅/⚠️ WIP）、
  **兼容版本列**、**插件位置速查表**（侧栏标签名），安装方式按「单文件 / 需解压」分开写，
  每个插件补了「它解决的问题」段落
- **`.gitignore` 放行一个例外**：原有 `*.zip` 规则会连 `addons/sketchup_importer.zip` 一起排除
  （那条规则本意是排除 Blender 打包产物）。加了否定规则 `!addons/sketchup_importer.zip`
  并注明理由
- **`intersect_quads_builder` UI 本地化**：原 `bl_label` / `bl_category` / `bl_info["location"]`
  是英文（`Intersect Quads`），按 AGENTS.md「UI 标签用中文」约定改为
  「交点四边面生成器」/「交点四边面」，location 统一为 `3D 视图 > 侧边栏(N) > 交点四边面`。
  功能代码未动
- **旧仓库保留归档**：5 个原独立仓库**不删除**，README 顶部加「已迁至 blender-addons」跳转说明，
  保留只读

### 为什么把 WIP 也迁进来

用户明确要求「全部迁移进来，统一管理」。**统一管理不等于已可交付**——
所以 README 用 ⚠️ 标记 + 独立段落写明风险，并强调 WIP 插件会直接改动网格数据、
须先在测试文件验证。原仓库 README 里的「请勿安装」警示没有被弱化，而是搬到了本仓库 README。

---

## 仓库 · 2026-09-30

**建库**：把原先「一个插件一个仓库」的做法收敛为**一个仓库管全部插件**。

- 目录：`addons/` 下每个插件一个单文件 `.py`
- 文档：按 knowledge-base 的**单项目规范**配齐四件套（README / AGENTS / DEVELOPMENT / CHANGELOG）
- 首个迁入插件：`workbench_quick_render`（v1.3.0），由包目录形式拍平为单文件
- 原独立仓库 `blender-workbench-quick-render` 的规划取消（从未创建）

---

## workbench_quick_render v1.6.0（2026-09-30）

**按审计计划做一轮受控重构**（用户要求「架构清晰吗，不要想当然，需要搜索调研得出结论」
→ 先给判断与计划 → 批准后「按照计划 修复问题」）。

### 背景

v1.5.0 之后用 **AST 调用图 + radon + difflib + 无头探测**做了一次客观审计（不是「我觉得乱」）：
分层单向、反向依赖 0、循环 0、死代码 0 —— **结构本身没问题**。
但量出 3 处「改动成本热点」，见 [`docs/技术债与重构计划.md`](./docs/技术债与重构计划.md)。

当时的结论是**不改**：4 个渲染 Operator 里有 3 个在无头下**结构性不可测**
（`render.opengl` 在 `-b` 下必失败），重构等于在没有护栏的地方动刀。
本版先补护栏，再动刀。

### 消除的 3 项技术债

**债 1 · 渲染流程骨架重复 → `_render_with_restore()`**

- 原来 4 个渲染 Operator 各写一遍「快照 → 渲染 → `try/finally` 还原」，
  公共骨架 14 条语句 ×4，两两相似度最高 **0.74**（业内重复率标准 <5%）
- 新增 `_render_with_restore(scene, body, restore_engine=False)`：统一编排，
  `body` 里**只放那一行真正无法无头测试的渲染调用**
- 关键切法：**没有**把整个流程抽成一个 `_run_render()` —— 那样会把不可测的那行一起包进去、
  等于**扩大**不可测面积。现在的做法把不可测面积从「4 份骨架」压到「4 行调用」

**债 2 · `_PREVIEW` 重置手写 3 遍 → `_reset_preview_state()`**

- 原来 4 个字段在 3 处各写一遍（闲置 / 卸载 / 换文件），加字段漏改一处**不会报错**
  —— v1.5.0 新增 `"display"` 字段时正好踩过这里
- 现在统一走 `_reset_preview_state()`（连「打开失败」算上共 4 条路径），
  函数文档里写明「往 `_PREVIEW` 加字段必须同步改本函数」

**债 3 · `draw()` 116 行 / 圈复杂度 15 → 拆成 5 个盒子函数**

- 依据 Blender 官方 Best Practice：*"If you need more code for the layout declaration
  than for the actual properties, then you are doing it wrong."*
  官方 `io_scene_fbx` / `io_scene_gltf2` 同样把 `draw()` 拆成多个辅助函数
- 拆为 `_draw_status_box` / `_draw_render_box` / `_draw_preview_box` /
  `_draw_shading_box` / `_draw_footer` + 一个 `_prop()` 守卫；
  `draw()` 只剩分发 + 末尾的预览同步钩子
- 意外收获：拆出的函数**只调 `layout` 的方法** ⇒ 可以用假 layout（记录调用了哪些控件）
  在无头下测 —— 面板布局从「不可测」变成「可断言」

### 验证

- **新增 `test_ops.py`（69 项）**，第一次把渲染 Operator 纳入护栏：
  - 3 个 `render.opengl` Operator 在无头下**必然失败**，恰好用来断言失败路径的
    `finally` 还原（分辨率百分比 / 帧范围 / 输出路径全部写回）
  - `wqr.render_engine` 在无头下**能真跑通**：渲染 1 帧到临时目录、断言产出了文件、
    断言引擎切回原值
  - `_reset_preview_state` / `_render_with_restore`（含异常路径与 `restore_engine`）单元覆盖
  - 5 个盒子函数 + `_prop` 的控件存在性断言
- 回归全绿：`test_preview.py` 90 + `test_final.py` 21 + `test_api.py` 13 + `test_ops.py` 69
  = **193 项，全部 `FAILS 0 []`**（v1.5.0 时是 124 项）

### 指标（radon 实测，改造前 → 后）

| 指标 | 改造前 | 改造后 |
|---|---|---|
| 圈复杂度 > 10 的函数 | 2 个（`WQR_PT_panel` 16、`draw` 15） | **0 个**（`radon cc -n C` 无输出） |
| `WQR_PT_panel.draw` | 116 行 / CC 15 | 约 18 行 / **CC 3** |
| `WQR_OT_still.execute` 类 | CC 6 | **CC 4** |
| 4 个渲染 `execute` 合计行数 | 114 | 94 |
| 渲染骨架两两相似度 | 0.50 ~ 0.74 | 0.17 ~ 0.73（多数 ≤0.48） |
| `_snapshot(scene)` 调用点 | 5 | 2 |
| `scene.wqr.restore_settings` 读取点 | 4 | 1 |
| `_PREVIEW` 触点 | 27 | 11 |
| 可维护性指数 MI | 13.26 (B) | **15.56 (B)** |

> 层间矩阵复核：`L4 UI → L2` 由 23 次降为 15 次（编排收敛）；反向依赖仍 0、死代码仍 0。

### 说明

- 这一版**只动结构、不动行为**：所有用户可见的行为（按钮文案、还原语义、记忆优先级）
  与 v1.5.0 **完全一致**，测试断言也是照 v1.5.0 的行为写的
- 审计与重构的判据（「该不该重构」三条：触发条件是否出现 / 改完能否被自动化接住 /
  收益是「防未来」还是「解当下痛点」）已提炼进技能 `python-arch-audit`

---

## workbench_quick_render v1.5.0（2026-09-30）

**外观记忆补全：抗锯齿也存得住**（用户追问：「阴影那些列出来可以选择的参数，都是可以记忆的对吗」，
并明确要求「工作台外观的参数，都是可以存到的；打开实时预览就能调用上次记录的」）。

### 问题

v1.4.0 的记忆只覆盖 `scene.display.shading` 上的 16 个属性，而**「抗锯齿」`render_aa`
根本不长在 shading 上** —— 它是 `scene.display` 本体的属性（`View3DShading` 里查无此物）。
结果：面板上「抗锯齿」看着和别的控件一样，**却既不进记忆、也不参与还原**。

### 新增

- 常量 `_DISPLAY_ATTRS = ("render_aa",)`：`scene.display` 本体的外观清单
- 函数 `_snapshot_display(display)`：冻结 display 层外观
- 记忆体改成**两层结构**：`{"shading": {...}, "display": {"render_aa": "..."}}`
  （`_dump_profile(scene)` 生成，`_load_profile()` 解析）
- 实时预览的 `_PREVIEW` 状态新增 `"display"` 字段，与 `"shading"` 一起快照、一起还原

### 兼容

- `_load_profile()`**认旧格式**：v1.4.0 及更早存下的整份 dict 会被自动包成
  `{"shading": <旧数据>, "display": {}}` ⇒ 老 `.blend` 打开后记忆照样生效，不会因为升级而失效

### 验证

- `test_preview.py` **90 项全过**（比 v1.4.0 多 6 项），新增断言：
  开关一次后 `render_aa` 正确还原、重开预览时 `render_aa` 从记忆还原成 `'16'`、
  记忆体确为两层键（`["display", "shading"]`）、旧格式能被规范化并正常套用
- 回归 `test_final.py` 21 项、`test_api.py` 13 项，均 `FAILS 0 []`

### 说明

- 抗锯齿**不影响视口显示**（视口的 AA 由 Blender 偏好设置控制），它只决定
  `render.opengl` 出图的边缘平滑度 ⇒ 记忆它的意义是「下次出图沿用上次的取舍」，而非实时可见
- 教训：**往面板加外观控件前，先确认这个属性挂在哪个 Struct 上**，再决定进 `_SHADING_ATTRS` 还是 `_DISPLAY_ATTRS`

---

## workbench_quick_render v1.4.0（2026-09-30）

**预览外观记忆**（用户反馈：「关闭预览之后，再次预览，之前的设置又会清零，
希望是可以自动保存关闭预览之前的设置」）。

### 问题

原来关预览会把场景外观还原到打开之前，而下次开预览又走 0.3 出厂预设 ——
**用户在预览期间辛苦调好的样子两次都被冲掉**。

### 新增

- 属性 `remember_preview`（**默认开**）：关预览时自动把当时的「工作台外观」存下来
- 属性 `preview_profile` / `preview_profile_time`：记忆本体（JSON 字符串）与时间戳，
  挂在 `Scene` 上 ⇒ **随 `.blend` 保存**，关掉 Blender 再打开也还在
- 操作符 `wqr.forget_preview_profile`：忘记记住的外观
- 面板在预览框内新增一行状态：「已记住 09-30 12:30」+ 垃圾桶按钮；未记住时显示「还没记住外观（用出厂预设）」

### 行为（优先级）

打开预览时按这个顺序取外观：

1. **有记忆** → 套用记忆里的外观（用户上次调好的样子）
2. 无记忆 且勾了「无记忆时套用预设」→ 套用腔体预设 0.3
3. 都没有 → 用当前场景外观（等于不额外改动）

关预览时：**先保存记忆，再还原场景外观**。所以「关掉还原」这条老规矩没变，
但下次打开能拿回自己的样子。

### 修复

- **闲置时不得写记忆**：`_stop_preview` 只在 `state["active"]` 为真时才保存 ——
  否则「预览没开时误触 / 卸载插件」会把还原后的值当成记忆存进去，污染下一次预览
- **记忆损坏要优雅回退**：`preview_profile` 不是合法 JSON 时返回 `None`，走预设分支，不抛异常

### 验证

- `test_preview.py` **84 项全过**，新增 20 项覆盖：默认值、图标 `TRASH`、
  首次开预览走预设、调好外观→关（场景还原 + 记忆已存）→再开（**外观 == 调好的样子**，
  且不是预设 0.3、也不是还原后的原值）、忘记记忆后回到预设、关掉「记住外观」不保存、
  闲置调用不污染、损坏 JSON 优雅回退
- 回归 `test_final.py` 21 项、`test_api.py` 13 项，均 `FAILS 0 []`

---

## workbench_quick_render v1.3.0（2026-09-30）

**把腔体预设值 0.3 写进插件默认值**（用户要求「需要你帮我写出默认0.3」）。

### 新增

- 属性 `apply_cavity_preset`（默认开）、`cavity_preset_ridge`（**默认 0.3**）、`cavity_preset_valley`（**默认 0.3**）
- 函数 `_apply_cavity_preset(scene)`：一次写**世界与屏幕两组**系数（`cavity_*` + `curvature_*`），
  并顺带打开 `show_cavity`
- 操作符 `wqr.apply_cavity_preset`（面板按钮「套用这个预设」）

### 行为

- 打开「实时预览」时，若勾着「开预览时套用」，会**自动**把腔体设成预设值
- **顺序很关键**：先快照、后套用 ⇒ 关掉预览能把外观（含腔体）还原到打开前的原值
- 「套用这个预设」按钮**不走快照**，点它写入的值会永久留在场景里

### 验证

- 无头回归三套全过（`FAILS 0 []`）：预览开关 + 腔体预设 72 项、面板与输出往返 22 项、快照还原 13 项
- 测试里不硬编码版本号（改为读源码声明的版本），避免升版本后报假失败

### 说明

- 实测纠正一个常见误解：Blender 5.2 里腔体相关默认值**都是 1.0**（不是 0.3），
  `show_cavity` 默认**关**，`cavity_type` 默认 `SCREEN`；用户看到的 0.3 是某个工程文件里存的值

---

## workbench_quick_render v1.2.0（2026-09-30）

**补齐 cavity（腔体）参数**（用户问「cavity 也可以设置吗，默认都是0.3」）。

### 新增

- 把 4 个系数加进 `_SHADING_ATTRS`：`cavity_ridge_factor` / `cavity_valley_factor`（世界）、
  `curvature_ridge_factor` / `curvature_valley_factor`（屏幕）
  ⇒ 自动参与实时预览同步与还原
- 面板按 `cavity_type` 条件显示：「世界 脊 / 谷」只在该显示时出现，「屏幕 脊 / 谷」同理
- 顺带把「阴影强度」也做成显示阴影时才出现的滑条

---

## workbench_quick_render v1.1.0（2026-09-30）

**加「实时预览」开关**（用户要求：打开后改参数能立刻反映到界面，取消则还原到打开前的设置）。

### 新增

- 属性 `preview_on` / `preview_camera`；操作符 `wqr.toggle_preview`
- 打开 = 把 `scene.display.shading` 同步到所有 3D 视口的 `space.shading`（并切 SOLID + 可选相机视角）
- 打开期间每次面板 `draw()` 末尾推送一次（**只写有差异的值**，避免重绘死循环）
- 关闭 = 视口快照 + 外观快照一起还原；`unregister()` 若开关还开着也会自动还原
- 另挂 `load_post` 处理器作废快照（换文件后快照会失真）

### 修复

- **取消预览后枚举属性不还原**：快照时对字符串枚举做了 `tuple()`，还原时 `setattr` 抛 `TypeError`
  又被 `except: pass` 吞掉。改为只对非 `str/bool/int/float` 做 `tuple()`，
  并新增 `_assign_attrs()` 把写失败的属性名报出去

---

## workbench_quick_render v1.0.0（2026-09-30）

**首个版本**：设好相机后一键出工作台（Workbench）风格的预览图 / 动画，**不用切引擎再切回来**。

### 新增

- 面板 `WQR_PT_panel`（3D 视口 → 侧栏 `N` → **「快渲」** 标签）
- 操作符：
  - `wqr.preview` 看一眼（不存盘）
  - `wqr.render_still` 渲染当前帧（PNG）
  - `wqr.render_anim` 渲染动画（MP4 / PNG 序列）
  - `wqr.render_engine` 引擎式渲染（切 Workbench，`try/finally` 保证切回）
  - `wqr.open_folder` 打开输出目录
- 输出设置自动还原：路径、格式、分辨率、帧范围渲染后回退，不污染 Cycles 的正式输出设置
- 输出目录默认 `//output/快渲/`

### 依据

- `bpy.ops.render.opengl(view_context=False)` 用**场景设置**渲染，与 `scene.render.engine` 无关
- 内置菜单那三个「视口渲染」入口在 `bl_ui/space_view3d.py` 里没有任何引擎判断
