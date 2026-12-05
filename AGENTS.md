# AGENTS.md · 项目规则

> 📌 **文档基线**：2026-12-04 · repo-kit 2.10.0 / spec 3.0.0 + cherrivalier_particle_panel v2.5.11（commit `facd535`）
> **更新文档/代码后，请更新此行**（日期 + 新 commit hash），并在 CHANGELOG 追加版本

## 技术栈

- Blender **2.80 ~ 5.x**（验证环境：Blender 5.2.2 LTS，内置 Python 3.13）
  - 各插件的**最低版本看自己的 `bl_info["blender"]`**：快渲 4.0+、居中 2.93+、排序器 3.0+、联调桥 4.2+、粒子控制台 5.3+
- 自研插件：纯 Python + Blender 内置 `bpy` / `mathutils`；**无任何第三方依赖**
- **单文件 legacy addon**（完整 `bl_info`，不用 `blender_manifest.toml`）
- 交付路径：`addons/<插件名>.py`，**文件名 = 模块名**（`workbench_quick_render.py` → `workbench_quick_render`）
- **粒子控制台有「生成区」**：`cherrivalier_particle_panel.py` 里
  `# ==== BEGIN GENERATED` 与 `# ==== END GENERATED` 之间那 1446 行是
  `tools/export_nodes.py` 的产物，**勿手改**。改了节点树就重跑导出器（只替换这一段）
- **唯一例外（包目录形态 · 第三方）**：`addons/sketchup_importer.zip` 与 `addons/io_scene_max/` 都是**第三方插件**，
  不适用上面「单文件」两条。`sketchup_importer.zip`（含 cp37~cp314 多版 `.pyd` + `SketchUpAPI.dll`）需 `.gitignore` 里的
  `!addons/sketchup_importer.zip` 放行才能进仓；`io_scene_max/`（Import MAX，含 `blender_manifest.toml`）是官方扩展包目录，无需放行。

## 粒子控制台的引用规则（v2.5.8 起，`tests/test_guards.py` 强制）

插件是 3500 行单文件（41% 是生成区），真正的风险不在"代码乱"，在**样板重复**和
**规范只写在注释里**。这四条有自动挡板，改之前先读：

1. **页面取参数只准引用具名常量**（`BOUNDARY_ITEMS` / `FORCE_ITEMS` …）。
   禁止 `GROUPS[i]` / `GROUPS[-1]` 之类位置下标 —— 往列表加一组就静默顶掉别的页面。
2. **设 UI 元数据 / 挂属性驱动 / 幂等连线**只准走 `_set_prop_ui` /
   `_add_prop_driver` / `_relink`。禁止再手抄 `driver_add` 样板
   （历史上抄过 4 份、UI 样板 3 份）。
3. **旧工程迁移只准挂 `ensure_migrations()` 一个入口**；各 `ensure_*` 只做自己的事、
   **互相之间不得调用**。新增迁移在总入口加一行即可全覆盖。
   历史教训：v2.5.1~v2.5.5 把新迁移塞进 `ensure_emit_scale()`，它就名不副实了
   （名字是"发射缩放"，实际当总入口用），加参数组时容易漏覆盖。
4. **面板层零 IO**、**生成区勿手改**（重跑 `tools/export_nodes.py`）。

跑法：`python tests/test_guards.py`（不依赖 Blender）。另有
`tests/_audit_tangle.py` 做重复度/体量体检，重构前先量。

## 关键坑（务必先读，都是代码里看不出来的）

- ★ **组节点必须先赋 `node_tree` 再设 inputs**：新建的 `GeometryNodeGroup` 在没挂组时
  `inputs` 为空（size 0），直接设值抛 `IndexError`。用 API 建节点树还要注意组之间的依赖顺序。
- ★ **模拟区必须显式 `pair_with_output()`**：新建 `GeometryNodeSimulationInput` 未配对时
  `inputs` 为空，建完 `GeometryNodeSimulationOutput` 也**不会自动配对**，
  整个 Simulation Zone 失效但**不报错**。
- ★ **枚举属性不能按 RNA 默认值过滤**：`Switch.input_type` 的 RNA 默认是 `'GEOMETRY'`，
  但 `nodes.new()` 实际给 `'FLOAT'`。按「等于默认就跳过」导出，枚举会静默退化 ——
  **节点数、连线数、接口全对，求值却恒为 0**。把节点树翻译成代码的工具，枚举一律无条件导出。
- **float socket 的 `.type` 是 `'VALUE'` 不是 `'FLOAT'`**：按 `'FLOAT'` 过滤会漏掉密度、
  生命周期、半径等**全部**浮点默认值，症状是「节点都在、参数全是默认值」。
- ★ **给现有节点组加参数，别往 interface 中间插 socket**：`interface.new_socket(..., insert_index=N)`
  插进已有 socket 中间，**所有按索引寻址的驱动全部错位**（密度写进错误参数，且不报错）。
  加参数走独立 `ShaderNodeValue` 节点 + driver，不动 interface。
  事故实录见 CHANGELOG v2.4.0。
- ★ **driver 表达式引用的每个变量都要显式 `.variables.new()`**：把表达式改成 `v * scale`
  却只建了 `v`，driver 会静默失效（密度停在旧值，界面不报错）。表达式和变量表必须一起维护；
  插件用 `EXTRA_DRIVER_VARS` 按表达式里出现的名字自动注入，别手写死一条分支。
- ★ **操作符 `FloatProperty(min=..., max=...)` 会静默 clamp Python 赋值**：
  `row.operator(...).scale = 0.02` 遇上 `min=0.05`，实际写入 0.05 —— 按钮写着 2%、
  值却是 5%，**不报错、高亮判断也对不上**。纯乘性 / 纯数学的参数别设人为上下限；
  真要挡非法值，在动作层函数里显式校验并返回可读错误（`set_time_scale()` 只挡 ≤0）。
- **自定义属性要显式设 `id_properties_ui()`**：不设时 Blender 给的 soft_min/soft_max 是
  `±3.4e38`，`prop(..., slider=True)` 根本拖不动，`default` 还是 `0.0`（重置成默认值会把系统打到异常状态）。
  旧工程靠幂等迁移补元数据，判据要包含 `default`，否则已迁移过的工程不会刷新。
- ★ **UI 元数据迁移会覆盖你手工改的显示设置**：`ensure_scale_ui()` 每 0.5 秒按
  `SCALE_UI` 默认值刷新速度系数的 `id_properties_ui()`（含 `precision`）。
  只在工程里把精度改成 2 位，回读时会发现它**静默变回默认值**。要改显示，必须同时改插件常量；
  迁移函数的幂等判据也要把 `precision` 算进去，否则已迁移过的工程不会刷新。
  测试别写死 `precision == 4`，改成读常量。
- **对旧工程的迁移函数必须幂等**：挂在 `register()` / `load_post` / 定时器上的迁移会被反复调用。
  先查「变量是否已存在」再改，否则会重复加变量、或把表达式叠成 `v * scale * scale`。
  另注意 `bpy.app.driver_namespace` 在加载 `.blend` 时会清空，定时器要用 `load_post` 补版本号
  并让旧版本定时器按版本号自注销。

- ★ **`bl_info` 后面必须紧跟一个空行**。Blender 的快速扫描器从 `bl_info` 往下读，**读到第一个空行就停**，再 `ast.parse` 一遍。若紧跟多行 docstring，会被截成三引号未闭合 → 语法错误 → **插件根本不出现在偏好设置列表里**（但 `addon_utils.enable()` 依然成功，极具迷惑性）。说明文字一律用 `#` 注释写在 `bl_info` **前面**。
- ★ **脚本文件绝不能带 BOM**。会炸 `SyntaxError: invalid non-printable character U+FEFF`。
- **快照还原时不要对字符串枚举做 `tuple()`**：`'STUDIO'` 会被拆成字符元组，还原时 `setattr` 抛 `TypeError`；若这个异常被 `except: pass` 吞掉，现象是「枚举属性没还原、数值属性还原了」，极难定位。
- **还原类操作不要静默吞失败**：把写失败的属性名收集起来 `self.report({'WARNING'}, ...)` 报出去。
- **测试 RNA `FLOAT`（C 32 位 float）时，断言值要用二进制可精确表示的数**：`0.25 / 0.5 / 0.75 / 1.5 / 1.75 / 2.0`。写 `0.3` / `0.4` 必失败（实际是 `0.4000000059604645`）；或两边都 `round(x, 4)`。
- **测试里不要硬编码版本号**（如 `assert version == (1, 2, 0)`）——升版本就报假失败。改成读源码里声明的版本再比对。
- **无头 `-b` 下仍然有 window / screen**：`space.shading`、`region_3d.view_perspective` 这类「看着要 GUI」的东西**可以在无头下真测**。只有 **OpenGL 渲染**不行（`Cannot use OpenGL render in background mode`），但 `poll()` 仍可调用，可用来判断按钮会不会灰。
- **`scene.display.shading`（渲染属性 → 工作台）与 `space.shading`（视口着色）是两块独立数据**，改前者不影响后者 —— 这正是「实时预览」要同步的东西。
- **`bpy.ops.render.opengl(view_context=False)` 与 `scene.render.engine` 无关**：它按**场景设置**渲染（活动相机 + `scene.display.shading`），Cycles 下 `poll()` 依然为 `True`。
- ★ **「记住临时改过的值」类功能：保存必须在还原之前，且优先级必须高于出厂预设。**
  以预览外观记忆为例 —— 顺序反了会存到还原后的空值；优先级反了则用户调好的值每次开预览都会被预设冲掉，等于白调。
- ★ **工作台外观参数分属两个 Struct，收集清单必须分两份**：绝大多数在 `scene.display.shading`（`View3DShading`），
  但「抗锯齿」`render_aa` 在 `scene.display`（`SceneDisplay`）**本体**上 —— 只收 shading 就会漏掉它，
  而且**完全不报错**（它根本没进收集清单，连「写失败」都不会出现）。加外观控件前先两边各 `hasattr` 测一次：
  `hasattr(scene.display, name)` / `hasattr(scene.display.shading, name)`。
- ★ **渲染类 Operator 一律走 `_render_with_restore(scene, body)`**，别在 `execute` 里自己写
  `_snapshot` / `try...finally`。新渲染方式只要把「**那一行渲染调用**」放进 `body` 闭包即可；
  需要无条件还原引擎（如引擎式渲染）就传 `restore_engine=True`。
  这样做是为了把**唯一无法无头测试的那行调用**单独隔离出来 —— 抽成一个大函数反而会**扩大**不可测面积。
- ★ **`_PREVIEW` 的 4 个字段只从 `_reset_preview_state()` 一处清空**，别在 `unregister` / 换文件 /
  打开失败各写一遍。往 `_PREVIEW` 加字段时**必须同步改这个函数**（漏改不报错，表现为残留旧快照）。
- ★ **`draw()` / `draw_header()` 里绝不写 ID 数据**（`scene.*` / `object.*` / `bpy.data.*`）。
  绘制上下文里 `rna_disallow_writes` 会置位，写 Scene 属性当场抛
  `AttributeError: Writing to ID classes in this context is not allowed`，而且**每次重绘都刷一条**、
  状态永远纠正不回来。判据看 `owner_id`：写的东西挂在 Scene / Object 上就不行。
  这条**自 2010 年就有，与 Blender 版本无关**（别当成 5.x 兼容问题修）。
  `space.shading` 挂在 Screen 上，而 `ID_SCR` / `ID_WM` / `ID_WS` 被 `rna_id_write_error()` 显式放行
  —— 所以在 draw 里推视口外观是合法的。要纠正状态，放 `load_post` handler
  （必须 `@persistent`，否则加载过程中就被清掉、根本不会被调用）或 Operator 里。
- ★ **生成区改动的正确姿势**：不要凭印象手写节点代码。在无头 Blender 里
  `m.build_nodes()` 建树 → 用 API 加/改节点 → 调 `export_nodes.build_code()` 导出到临时文件 →
  与现有生成区 diff，**确认差异只落在预期 hunk** 再合入。完整重跑导出器会把
  `interface.items_tree` 的 OUTPUT socket 排到 INPUT 前面（顺序变了但输入索引不变），
  产生一大片无关 diff；取需要的 hunk 更稳。
- ★ **归一化参数用驱动表达式，不要加除法节点**：面板给 0~100 的百分比，
  driver 表达式写 `v / 100` 就能直接得到 0~1 系数，省 2 个节点、少一处索引依赖。
  `install_drivers()` 会按元组里的表达式原样写入，别忘在测试里断言表达式。
- ★ **旧工程的节点树可能和生成区不一致**：用户工程经过多次手工修复，实测
  `NG_CoreFX` 只有 26 节点（生成区是 28），缺 `出界判定` / `删除出界粒子`，
  粒子靠缩放到 0 消失。迁移函数必须**按节点名取、缺了才补、不假设树完整**，
  并且只改自己那条链路；别把「生成区应有的节点」当成迁移前置条件。
- ★ **`DepsgraphObjectInstance` 出了迭代器就失效**：`[i for i in dg.object_instances ...]`
  存下来再取 `i.matrix_world` 会抛
  `ReferenceError: StructRNA of type DepsgraphObjectInstance has been removed`。
  计数、取 scale 必须在**同一个 for 循环里**一次算完。
- ★ **热升级运行中的 addon 模块**：`importlib.reload` 前先用旧模块的 `unregister()`
  注销旧类 / 旧定时器 / 旧 `load_post`，reload 后再 `register()`，
  否则 `bpy.types` 里残留旧面板类，且 `unregister()` 里比对的是新函数对象、摘不掉旧 handler。
  热改 `SCALE_UI` 之类的常量会被 0.5 秒定时器按模块常量刷回，必须同时改模块。
- ★ **迁移里的「快速路径」会吞掉新增的附属物**：幂等迁移通常写成
  「结构齐全就直接 return」。以后再往那次迁移里加**新的附属产物**（对象、驱动、UI 元数据）
  时，附属物的创建/补挂**必须放在快速路径 return 之前**，否则存量工程永远走快速路径、
  附属物永远补不上。v2.5.6 的影响范围球就踩了这个（球的创建挪到 `ensure_force_field()`
  的快速路径之前才生效）。
- ★ **UI 组合别用 `GROUPS[±1]` 这类位置下标**：往组列表**末尾追加一项**就会静默改掉
  别的页面 —— v2.5.5 加「力场」组后 `_page_region` 的 `GROUPS[-1]` 指到了力场，
  显示区域页的杀死强度/噪波被顶掉（v2.5.7 修）。页面要按**模块常量/名字**引用参数表
  （`BOUNDARY_ITEMS` / `FORCE_ITEMS`），并加一条**页面归属回归**：
  用记录型假 layout 抓 `prop(text=...)`，断言每个页面画的是自己那组、且互不混入。
- ★ **视口显示类的属性可以直接挂 driver**：`Object.empty_display_size` 是普通 float RNA 属性，
  `ob.driver_add("empty_display_size")` 可用且**实时跟随**。用
  `empty_display_type='SPHERE'` 的 Empty 当"范围指示器"很合适 —— 空物体不进渲染、
  不参与模拟，挂在父级下还能自动跟随位置。
- ★ **「定帧下粒子在抖 / 渲染一直刷新」先查 `needs_bake()`，别先怀疑插件**。
  Simulation Zone 的状态**只在顺序播放或烘焙后才可靠**；定帧用 Cycles 渲染时每次同步
  都要重解全部帧，症状就是抖动 + 渲染不停重启。实测判据：
  ① 定帧下连续求值 5 次看位置 Δ 是否为 0（是 0 ⇒ 插件无非确定性）
  ② 给 `_damp_auto` 加计数器跑几秒，看 `dirty/apply/redraw` 是否为 0（是 0 ⇒ 后台干净）
  ③ 查 `baked_blocks()` / `needs_bake()` / 运动模糊开关
  另注意发射种子是 `随机种 + Scene Time.Frame`，**子帧求值会得到不同粒子集**，
  运动模糊开着会加剧。插件侧只能做提示（`_bake_alert`），消不掉物理本身。
- ★ **`GeometryNodeSwitch.input_type` RNA 默认是 `'GEOMETRY'`**，而 `nodes.new()` 给的可能是
  `'FLOAT'`；要用矢量分支**必须显式 `node.input_type = 'VECTOR'`**，否则接上去求值恒 0。
  这是「枚举不能按 RNA 默认值过滤」那条的又一实例。
  另：`Switch` / `Compare` 的 socket **按名字取**（`inputs["Switch"]` / `["False"]` / `["True"]` /
  `outputs["Result"]`）—— `input_type` 一变下标就可能漂。
- ★ **数量由用户动态加减的东西，别塞进生成区**：生成区只能是固定节点树。
  像「多发射方向」这种用户随时加/删对象的，整条链放在迁移层按当前对象**重建**，
  用一个标记（如 `ng["多方向_对象"]`）走快速路径。见 `ensure_multi_direction()`。
- ★ **`node.inputs[i]` 每次返回新的 socket 包装对象，不能用 `is` / `==` 比较两个 socket**。
  `[i for i, s in enumerate(node.inputs) if s is target]` 永远是空列表 → `IndexError`。
  找 socket 只能**按名字或按下标**，拿到下标后再取 `node.inputs[idx]` 用。
  同理 `node.outputs[i]`、`interface.items_tree` 的元素也是包装对象。
- ★ **改代码前先量**：判断「要不要重构」不要凭感觉，跑 `analyze_arch.py`（AST 调用图）+ `radon cc/mi`
  + 重复度，并按三条判据决策（触发条件是否出现 / 改完能否被自动化接住 / 收益是「防未来」还是「解当下痛点」）。
  完整方法见技能 `python-arch-audit`，本仓库的例子见 [`docs/技术债与重构计划.md`](./docs/技术债与重构计划.md)。

### AI 联调桥（`blender_ai_bridge.py`）专属坑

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

## 约定

- 注释用中文；UI 标签 / 按钮 / 面板名 / `bl_info` 用中文
- 版本号写在 `bl_info["version"]`，三段元组（如 `(1, 3, 0)`）
- 插件的 `bl_idname` 统一用小写模块前缀（`wqr.preview`、`wqr.render_still`）
- 涉及临时改场景状态的操作（引擎、输出路径、格式、分辨率、帧范围）一律 `try/finally` 还原
- **新增 Operator 后记得同步加进 `_CLASSES`**，否则 `register()` 不会注册它（面板上直接报错）
- 面板里取属性用一层 `hasattr` 包住，跨版本差异不至于把面板画崩
- 新增插件：加 `.py` → README「插件一览」加行 → CHANGELOG 加节 → DEVELOPMENT 加章节
- **公开仓库红线**：不收录凭据（token / 密码）、个人信息、**本地绝对路径**、未公开的项目细节

## 迁入插件的检查清单

从别的仓库往 `addons/` 搬文件时，**逐条过一遍**（每条都对应一个真实踩过的坑）：

| 检查 | 怎么查 | 不合格的后果 |
|---|---|---|
| **无 BOM** | 文件头不是 `EF BB BF` | `SyntaxError: invalid non-printable character U+FEFF`，插件直接不加载 |
| **`bl_info` 后紧跟空行** | 找 `bl_info` 字典的**结束行** `}`，下一行须为空 | 快速扫描器读到空行才停，紧跟多行 docstring 会被截成三引号未闭合 → 插件**根本不出现在偏好设置列表**，但 `enable()` 照样成功（极具迷惑性） |
| 语法能过 | `ast.parse(src)` | 注册时炸 |
| `_CLASSES` 无遗漏 | 每个 Operator 类名都在 `_CLASSES` 里 | `register()` 不注册它，面板直接报错 |
| **UI 标签是中文** | `bl_label` / `bl_category` / `bl_info["location"]` | 违反本仓库约定（`bl_category` 才是侧栏显示名，`bl_label` 只是窗口标题） |
| **无本地绝对路径 / 凭据** | 搜 `C:\` `D:\` `/Users/` `ghp_` | 公开仓库红线 |
| 无头能加载 | 见下方命令 | 装完才发现根本 import 不了 |
| **`draw` 内无 ID 写** | `blender -b --python tests/test_guards.py`，或人工搜 `draw` 里的 `scene.` 赋值 | 每次重绘刷一条 `AttributeError`，状态永远纠正不回来 |

```bash
# 语法检查（全部插件）
for f in addons/*.py; do python -m py_compile "$f" && echo "OK $f"; done
```

**注意 `bl_info` 空行那条**：检查时要定位 `bl_info = {` 之后**第一个以 `}` 开头的行**
（字典结束），看它的**下一行**是否为空。直接看 `bl_info = {` 的下一行是错的 ——
那是字典内容的第一行（`"name": ...`），会得到假阳性。

### 无头验证：启用状态必须冷启动复查

`blender -b --python x.py` 里调 `addon_utils.enable(..., persistent=True)`，
**进程退出后启用状态会丢失**。必须在脚本里显式 `bpy.ops.wm.save_userpref()` 才真正写入
`config/userpref.blend`。验证也要**开新进程冷启动**再 `addon_utils.check()` ——
同进程内查是假阳性。


## 常用命令

```bash
# 语法检查
python -m py_compile addons/workbench_quick_render.py

# 无头启用验证（确认插件能被扫到并注册成功）
blender -b --python-expr "import addon_utils; addon_utils.enable('workbench_quick_render', default_set=False); print('OK')"

# 跑无头回归测试
blender -b --python <测试脚本>

# 仓库护栏：静态规则（draw 不写 ID / bl_info 空行 / 无 BOM / 操作符已登记）+ 预览状态回归
blender -b --python tests/test_guards.py
```

> 测试脚本要**自己把结果落盘**（`open(report.txt, 'w', encoding='utf-8')` 逐行 flush），
> 不要指望 shell 重定向抓输出。
>
> **`draw()` 里的问题无头测不出来**：`wm.redraw_timer` 在 `-b` 下 `poll()` 会失败。
> 这类问题靠 `tests/test_guards.py` 的静态规则挡，必要时另开真 GUI 探针
> （注册临时面板 → 在它的 `draw` 里调用被测 `draw` → `wm.redraw_timer` 强制重绘）。

## 详细规则（按需 @引用）

> 本文件超过 150 词后，把「关键坑」按主题拆到 `rules/` 下，此处只留核心约束 + @引用列表。
> 目前尚未触发拆分阈值。
