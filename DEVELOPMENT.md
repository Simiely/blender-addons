# DEVELOPMENT.md · 仓库说明与索引

> 本文件是**门面 + 索引**：只放仓库级信息与入口，细节走链接。
> 拆分记录：2026-09-30 超过 200 行阈值 → 拆出 [`docs/架构.md`](./docs/架构.md) 与
> [`docs/问题记录/`](./docs/问题记录/)。

## 项目概览

个人 Blender 插件集：**一个仓库管全部插件**。每个自研插件是**单文件 legacy addon**，
放在 `addons/`，文件名即模块名。

> **例外**：`sketchup_importer` 与 `io_scene_max` 是**包目录形态**（第三方插件），
> 前者以 `sketchup_importer.zip` 进仓（需解压），后者以 `io_scene_max/` 文件夹进仓。见下文「两类插件形态」。

### 为什么是单文件（设计取舍）

- **用户体验优先**：安装只需在偏好设置里点「从磁盘安装 → 安装旧式插件」选一个 `.py`，
  不用解压、不用挑文件夹、不用管包里有没有 `__init__.py`
- **单文件够用**：无第三方依赖 ⇒ 不需要 `wheels/`；插件之间目前无共享代码 ⇒ 不需要 `common/`
- **代价（重要）**：legacy 单文件**不能**上 Blender 官方 Extensions 平台，也**不能**做成可订阅的
  私人扩展源 —— 这两条路都要求包里至少有 `blender_manifest.toml` + `__init__.py`。
  见文末「升级路径」

### 与业内做法的对照

| 做法 | 代表 | 采用 | 原因 |
|---|---|---|---|
| 每个插件一个独立仓库 | Blender 官方外围插件 | ✗ | 插件变多后 issue / 版本 / 文档分散，跨插件复用困难 |
| 一个仓库多个**包目录** | 官方 `blender-addons`、`BlenderAddonPackageTool`（`addons/<name>/__init__.py` + `common/`） | ✗ | 本仓库插件无共享代码，包目录徒增安装步骤 |
| **一个仓库多个单文件 `.py`** | —— | ✓ | 兼顾「统一管理」与「单文件即装」；真出现共享代码再按生长式原则升级 |
| 自建可订阅扩展源 | 社区私有扩展源（`index.json` + 静态托管） | 暂缓 | 需先把插件转成 manifest 形式，见「升级路径」 |

### 两类插件形态（务必分清）

仓库里现在有两种形态，**安装方式不同**，写文档 / 回答用户时不能混为一谈：

| | 自研插件（4 个） | SketchUp Importer | Import MAX |
|---|---|---|---|
| 形态 | 单文件 `.py` | 包目录，多版本 `.pyd` + `.dll` | 包目录：`blender_manifest.toml` + `import_max.py` |
| 交付 | 直接下载 `.py` | `sketchup_importer.zip`，**需解压** | `io_scene_max/`（文件夹，可打包 zip） |
| 安装 | 「从磁盘安装 → 安装旧式插件」选 `.py`，或丢进 `scripts/addons/` | 解压到 `scripts/addons/`，或直接对 zip 走「从磁盘安装」 | 复制文件夹到 `scripts/addons/`（或扩展目录），重启后启用 |
| 依赖 | 纯 `bpy` / `mathutils` | SketchUpAPI.dll（随包分发） | 无额外依赖 |
| 归属 | 本仓库自研 | **第三方 5.x 兼容修改版**，非自研 | **第三方插件（nrgsille io_scene_max v1.9.2）**，非自研 |

> **SketchUp Importer 的准确来源**：本仓 `addons/sketchup_importer.zip` 取自
> [`Simiely/Sketchup_Importer`](https://github.com/Simiely/Sketchup_Importer)（**fork**，
> 上游 [`RedHaloStudio/Sketchup_Importer`](https://github.com/RedHaloStudio/Sketchup_Importer) ←
> 原始 `martijnberger/sketchup_importer`）。该 fork 仓**不是本仓库的一部分**：
> 它作为**上游依赖**独立存在、不并入、不归档。

**为什么 zip 要放行 `.gitignore`**：原 `.gitignore` 有 `*.zip`，本意是排除 Blender 打包产物
（`build/` 下的东西）。但 SketchUp 插件必须以 zip 进仓，故加否定规则
`!addons/sketchup_importer.zip` 并注明理由。**新增 zip 类交付物时要留意这条。**

## 仓库结构

```
blender-addons/
├── README.md                  # 门面：插件索引 + 安装 + 快速开始
├── AGENTS.md                  # AI / 协作规则与关键坑（顶部有文档基线行）
├── DEVELOPMENT.md             # 本文件：仓库说明与索引
├── CHANGELOG.md               # 版本变更记录（按插件分节）
├── .gitignore                 # 含 !addons/sketchup_importer.zip 例外
├── addons/                    # 插件本体
│   ├── workbench_quick_render.py        # 单文件 · 稳定
│   ├── empty_align_center.py            # 单文件 · 稳定
│   ├── mesh_face_sorter.py              # 单文件 · 稳定
│   ├── blender_ai_bridge.py             # 单文件 · AI 联调桥（socket 服务，随 Blender 自启）
│   ├── sketchup_importer.zip            # 包目录 · 需解压 · 第三方修改版
│   └── io_scene_max/                   # 包目录 · 第三方（Import MAX，含 blender_manifest.toml）
├── tests/                     # 无头护栏（blender -b --python tests/xxx.py）
│   └── test_guards.py         # 静态规则 + 实时预览状态回归
└── docs/
    ├── 架构.md                # 工作台快渲的架构说明（数据流 / 分层 / 还原语义）
    ├── 技术债与重构计划.md     # 审计结论与受控重构记录（v1.6.0 已按此执行）
    ├── 经验总结.md             # 跨插件的失败模式与做法（现象→根因→做法→判据）
    ├── 知识总结.md             # 技术事实与不变量（加载 / draw / 外观 / 无头 / 输出）
    └── 问题记录/              # 一坑一篇
        ├── 插件扫描不到-bl_info空行.md
        ├── 预览还原-枚举属性丢失.md
        ├── 预览预设-快照顺序.md
        ├── 预览记忆-保存顺序与优先级.md
        ├── 外观参数-分散在两个Struct上.md
        ├── 腔体-两组系数预设.md
        ├── 绘制上下文写ID.md
        ├── 无头测试-浮点断言.md
        └── 无头-视口可测性.md
```

`docs/` 与 `rules/` 是**长出来的**，不要提前设计：
`DEVELOPMENT.md` > 200 行 → `docs/`；`AGENTS.md` > 150 词 → `rules/`。

## 插件清单

| 插件 | 文件 | 版本 | 形态 | 状态 | 架构与实现 |
|---|---|---|---|---|---|
| **工作台快渲**<br>Workbench Quick Look | [`workbench_quick_render.py`](./addons/workbench_quick_render.py) | v1.6.2 | 单文件 | ✅ | [`docs/架构.md`](./docs/架构.md) |
| **对象轴与居中工具**<br>Empty Align Center | [`empty_align_center.py`](./addons/empty_align_center.py) | v1.5.4 | 单文件 | ✅ | 见下 |
| **网格排序器**<br>Mesh Face Sorter | [`mesh_face_sorter.py`](./addons/mesh_face_sorter.py) | v1.7.0 | 单文件 | ✅ | 见下 |
| **AI 联调桥**<br>AI Bridge | [`blender_ai_bridge.py`](./addons/blender_ai_bridge.py) | v1.1.0 | 单文件 | ✅ | 见下 |
| **Cherrivalier 粒子控制台**<br>Cherrivalier Particle Console | [`cherrivalier_particle_panel.py`](./addons/cherrivalier_particle_panel.py) | v2.5.36 | 单文件 | ✅ | 见下 |
| **SketchUp Importer** | [`sketchup_importer.zip`](./addons/sketchup_importer.zip) | v0.27.0 | 包目录 | ✅ | 第三方修改版 |
| **Import MAX**<br>Import Autodesk MAX | [`io_scene_max/`](./addons/io_scene_max) | v1.9.2 | 包目录 | ✅ | 第三方修改版（见下） |

> 详细安装方式见 [README](./README.md#安装)。

### 各插件 · 一句话

- **工作台快渲**：设好相机后一键出工作台（Workbench）风格的预览图 / 动画，
  **全程不切换渲染引擎**。三个按钮（看一眼 / 渲染当前帧 / 渲染动画）+ 一个「实时预览」开关 +
  **预览外观记忆**（含抗锯齿）+ 腔体预设 0.3。v1.6.0 做过一轮**受控重构**
  （渲染编排收敛 + 面板拆分），行为与 v1.5.0 完全一致，
  审计与判据见 [`docs/技术债与重构计划.md`](./docs/技术债与重构计划.md)；
  v1.6.1 修掉「面板重绘写 Scene 属性」的老毛病（`draw` 内写 ID 自 2010 年起就被禁，
  与 Blender 版本无关），详见 [`docs/问题记录/绘制上下文写ID.md`](./docs/问题记录/绘制上下文写ID.md)。

- **对象轴与居中工具**：居中（自身+子集）/ 轴居中贴底 / 轴居中贴底并落地，均含子集、不限类型。
  关键设计是**只改原点、网格数据完全不动** —— 属于「整理」而非「变形」，
  所以不会破坏 UV / 修改器 / 动画。

- **网格排序器**：按面数从高到低重排场景中所有网格体，让「先减哪个」一目了然。
  适合配合减面类插件分批处理。

- **AI 联调桥**：把原来的「文本块 + 手动 Run Script」socket 桥做成**常驻插件**。
  启用后随 Blender 自启监听 `127.0.0.1:9877`（可改端口），把收到的 Python 源码经
  `bpy.app.timers` 调度到主线程执行，结果回传 `OK/ERR + <END>`。面板显示
  连接 / 执行 / 排队状态，可一键复制「AI 连接提示词」；每次请求写入文本块
  `AI_BRIDGE_LOG.md`（随 `.blend` 保存）。**关键约束：执行期间主线程被占、界面冻结**，
  因此长任务（>60s）应改走 `blender -b`，而不是这个桥。

- **SketchUp Importer**：导入 `.skp`。官方插件在 Blender 5.x 上的兼容问题已修复，
  包内含 cp37~cp314 多版 `.pyd`。**非自研**，是第三方插件的兼容修改版。

- **Cherrivalier 粒子控制台**：几何节点粒子系统的可视化控制台 —— 参数面板（20 项分 7 组，
  单/双列）、阻尼滑块（面板 0–100 映射节点 0–0.005，改后由去抖定时器自动应用）、
  发射模式菜单、缓存烘焙（烘前定性确认、烘后按磁盘实测报体积），空文件可一键初始化整套系统。
  **实现要点**：主体是 172 个几何节点，单文件带不了资产包，所以把节点树翻译成 1473 行
  Python（`tools/export_nodes.py` 生成，位于 `# ==== BEGIN/END GENERATED` 之间），
  初始化时用 `nodes.new()` 重建，与原节点树求值完全等价。
  三个必须记住的坑：① 组节点要先赋 `node_tree` 再设 inputs；② 模拟区必须
  `pair_with_output()`；③ **枚举属性不能按 RNA 默认值过滤**（`Switch.input_type`
  的 RNA 默认是 `GEOMETRY`、实际 new 出来是 `FLOAT`，跳过会静默退化 ——
  结构全对但求值恒 0）。面板 `draw` 零 IO：`is_baked` 先读内存态，探盘只 `scandir`
  首条目并按 mtime 缓存（实测 0.053 ms/次）。
  **出界粒子在实例化前被删**（`区域淡出 < 0.02 → Delete Geometry`），
  另有「整体放慢」：子组内 SCALE 节点直接缩放每帧位移（滑块任意正数 + 5 档按钮），
  实测位移与系数严格线性（`位移 = 1.221 + 1.014 × 系数`，1.22 是发射盘初始分布），
  任意倍率、没有上限 —— v2.3.0 的 fps 方案（上限 1.9x）已移除。
  v2.5.0 起**发射量与位移共用同一个系数**：外层密度驱动表达式 `v * scale`，
  `scale` 作为第二个 `SINGLE_PROP` 变量绑到 `["运动_时间缩放"]`，
  否则粒子走得慢却照常出生会堆积；实测 0.1 / 0.02 档 f30 实例数
  正好是 1.0 档的 0.100 / 0.020 倍。旧工程由幂等的 `ensure_emit_scale()`
  在 `register()` / `load_post` / 定时器 / 设系数时自动补变量，不用重建系统。
  v2.5.1 起系数**任意正数**（操作符去掉 min/max，只挡 ≤0），`ensure_scale_ui()`
  补自定义属性 UI 元数据让滑块可拖；实测 0.01–4× 严格线性，10× 起因出界删除偏离。
  给现有节点组加参数**别往 interface 中间插 socket**（驱动索引会全错位），
  用独立 Value 节点 + driver。
  v2.5.4 起**边界可内收 + 噪波化**：在 `外部距离 → 区域淡出.Value` 之间插 7 个节点，
  把 Value 换成 `外部距离 + (内收 + 噪波) × 杀死距离`，即
  `区域淡出 = clamp(1 - k*d - u - a*(2*noise-1), 0, 1)`；
  `u/a` 由 0~100 的面板参数经 driver 表达式 `v / 100` 归一化，随 `1/k` 自动缩放。
  噪波取粒子位置的 3D Noise Texture，`噪波缩放` 驱动它的 Scale 输入。
  v2.5.13 再把两路强度拆成**正交总控**：`内收系数 → ×裁切总控 → 内收合成.in1`、
  `噪波加权 → ×噪波总控 → 内收合成.in0`，两路默认 1.0，画面与 v2.5.11 完全一致。
  `ensure_boundary_noise()` 幂等迁移挂在统一入口 `ensure_migrations()` 上，
  默认 0/0/5 时附加距离恒为 0，旧工程加载后画面不变。
  实测 k=5 / f100：21734 → 内收 60 = 19536 → 内收 100 = 0 个实例，
  平均尺寸 0.006876 → 0.002879。
  v2.5.5 起**轨迹可画弧线**：`简易粒子系统` 上一直空着的 `加速度矢量（累积）`
  每帧 `A += a·dt` 再累加进位置 ⇒ 天然二次增长。新增 11 个节点把两股力合成后喂给它 ——
  风力沿 `CTRL_发射方向` 旋转的 +Z，径向力以该物体位置为中心（正推/负吸），
  各自带「强度 + 影响范围」（SMOOTHSTEP 距离衰减）。
  注意**力与速度同向时只变速不成弧**：风向取旋转、初速度取位置，是两套独立的量。
  实测 f30：原状 meanZ 二阶差分 0.00093（直线），开风力后 0.05720（61 倍）。
  v2.5.6 起**影响范围可视化**：`CTRL_风力范围` / `CTRL_径向范围` 两个球形 Empty，
  `empty_display_size` 挂 driver 跟随范围参数、父级挂在 `CTRL_发射方向` 下自动跟随中心。
  空物体不进渲染、不参与模拟，纯视口提示。注意**附属物的创建要放在幂等迁移的快速路径之前**，
  否则存量工程永远补不上。
  实例数 100 帧后收敛在 2.9 万，而非线性增长到 31 万（峰值 -91%）。
  v2.5.9 起**多发射方向**：每股方向一个箭头空，粒子出生时就近认主 ——
  `多向.OI/偏移/方向/距离` + 链式 `Compare(LESS_THAN)` + `Switch(VECTOR)`，
  最多 4 股，只在方向集合变化时整条重建（`多方向_对象` 标记走快速路径）。
  v2.5.36 起**方向原点 = 发射体**（`CTRL_发射圆盘`），不再单独建 `方向锚点` 空：
  发射体本来就在系统根下、整体平移时跟着走，省掉一个要手动对位的物体。
  ⚠️ **空与发射体重合时方向向量为 0**，`normalize` 之后粒子原地不动 ——
  新建系统把 `方向_1` 放 `(0,0,3)`，迁移时发现重合会自动上移到 +Z 3 米；
  老工程的锚点若不在发射体位置，删锚点前会把每股方向空等效平移，方向向量保持不变。

- **Import MAX**（第三方）：导入 `.max`（Autodesk 3ds Max）场景，含网格与材质；
  菜单路径 文件 → 导入 → Autodesk MAX (.max)。非自研，是 nrgsille 的 io_scene_max v1.9.2 兼容版。


## 问题索引

> 一坑一篇，格式与 [knowledge-base](https://github.com/Simiely/knowledge-base) 经验条目一致
> —— 提炼到经验库时零转换搬运。

| 问题 | 一句话 |
|---|---|
| [插件装好了，偏好设置里却找不到](./docs/问题记录/插件扫描不到-bl_info空行.md) | `bl_info` 后面必须紧跟空行，否则插件不被扫描收录 |
| [取消预览后枚举属性没还原](./docs/问题记录/预览还原-枚举属性丢失.md) | 快照对字符串枚举做了 `tuple()`，异常又被静默吞掉 |
| [打开预览套预设，覆盖了用户的原始值](./docs/问题记录/预览预设-快照顺序.md) | 必须先快照、后套用；另给一个「永久写入」按钮 |
| [关预览再开，调好的外观被重置](./docs/问题记录/预览记忆-保存顺序与优先级.md) | 记忆要在还原前存，且优先级必须高于出厂预设 |
| [「抗锯齿」记住了别的参数，它记不住](./docs/问题记录/外观参数-分散在两个Struct上.md) | 面板上的外观控件分属 `scene.display.shading` 与 `scene.display` 两个 Struct，要分别收集 |
| [换 cavity 类型，预设值跳回旧数字](./docs/问题记录/腔体-两组系数预设.md) | 腔体有世界 / 屏幕两组系数，预设要一次全写 |
| [面板每次重绘刷一条 AttributeError](./docs/问题记录/绘制上下文写ID.md) | `draw()` 里不许写 ID 数据（自 2010 年起，与版本无关）；状态纠正放 `load_post` |
| [无头测试断言浮点属性永远失败](./docs/问题记录/无头测试-浮点断言.md) | RNA `FLOAT` 是 32 位，断言值要用可精确表示的十进制数 |
| [无头下能不能测视口功能](./docs/问题记录/无头-视口可测性.md) | 能。`-b` 下仍有 window / screen，只有 OpenGL 渲染不行 |
| [定时器里 unlink/link 让视口粒子跳](./docs/问题记录/定时器里unlink-link让视口粒子跳动.md) | 集合成员变动会让模拟缓存脏；周期性回调必须真幂等 |
| [PNG 哈希误判渲染稳定性](./docs/问题记录/PNG哈希误判渲染稳定性.md) | PNG 元数据每次都不同；比渲染结果要解压 IDAT 比像素 |
| [改驱动表达式后不重新解析](./docs/问题记录/驱动表达式改完不重新解析.md) | 改旧 driver 的 expression 要再赋一次同值，否则 is_valid=False 按 0 求值 |
| [多方向就近认主接反](./docs/问题记录/就近认主比较接反.md) | Compare 的 True/False 接反，更近的那股方向永远选不上 |
| [Object Info 空间与局部坐标不一致](./docs/问题记录/ObjectInfo空间与局部坐标不一致.md) | 几何 Position 是局部坐标，Object Info 用 ORIGINAL 是世界坐标，混用后整体平移方向全错 |

## 每次改动的动作清单

| 场景 | 动作 |
|---|---|
| 改了功能 | `docs/架构.md` 追加 / 更新对应说明 |
| 踩坑并解决 | `docs/问题记录/` 加一篇（一坑一篇）→ 收尾时提炼到经验库 |
| 发版 | 插件内 `bl_info["version"]` 升版本 + `CHANGELOG.md` 加节 + README 一览表更新 |
| **动结构 / 重构** | 先读 `docs/技术债与重构计划.md` 第五节「动手前的固定动作」：跑基线 → 改 → 重跑（须 `FAILS 0`）→ `radon` 复核指标 |
| 约定 / 坑变化 | `AGENTS.md` 更新，或新增 `rules/` 文件 |
| 任何提交后 | 更新 `AGENTS.md` 顶部的**文档基线行**（日期 + 新 commit hash） |

## 升级路径：想上 Extensions 平台 / 想要「订阅式自动更新」

当前是 **legacy 单文件**形态，下面两条路线都需要先把插件改成
`addons/<插件名>/` 目录形式：

```
addons/workbench_quick_render/
├── __init__.py
└── blender_manifest.toml
```

`blender_manifest.toml` 必填字段（官方 schema `1.0.0`）：
`schema_version` / `id` / `version` / `name` / `tagline` / `maintainer` / `type` /
`blender_version_min` / `license`。

### 路线 A：打包成 zip 上官方 Extensions 平台

```bash
blender --command extension build --source-dir addons/workbench_quick_render --output-dir build
blender --command extension validate addons/workbench_quick_render
```

产出 `{id}-{version}.zip`，用户在「从磁盘安装」里选 zip 即可。

### 路线 B：自建可订阅扩展源（一个 URL 订阅全部插件）

1. 每个插件 build 成 zip，随 Release 发布（或用 CI 自动 build）
2. 把所有 zip 放进一个静态托管目录，生成索引：
   ```bash
   blender --command extension server-generate --repo-dir repo --html
   ```
   产出 `index.json`（Blender 靠它识别仓库）
3. 用户：偏好设置 → 扩展 → 添加远程仓库 → 填 `index.json` 的地址
   → 之后所有插件**自动收到更新**

代价：多一套 CI 与 Release 流程。**当前不做**，等插件数量与更新频率上来再说。
