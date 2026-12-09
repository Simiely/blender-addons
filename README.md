# Blender 插件集（Blender Addons）

> 个人的 Blender 插件集合 —— **一个仓库管全部插件**。自研插件每个一个**单文件 `.py`**，下载即装、无第三方依赖。

![Blender](https://img.shields.io/badge/Blender-2.80%2B-blue)
![Python](https://img.shields.io/badge/Python-3.7%2B-green)
![License](https://img.shields.io/badge/License-GPL--3.0--or--later-orange)

## 插件一览

| # | 插件 | 说明 | 版本 | 兼容 | 安装文件 |
|---|---|---|---|---|---|
| 1 | **工作台快渲**<br>Workbench Quick Look | 设好相机后直接出工作台（Workbench）风格的预览图 / 动画。**全程不切换渲染引擎**，Cycles 的设置原封不动 | v1.6.2 | 4.0+ | [`workbench_quick_render.py`](./addons/workbench_quick_render.py) |
| 2 | **对象轴与居中工具**<br>Empty Align Center | 居中（自身+子集）/ 轴居中贴底 / 轴居中贴底并落地。均含子集、不限类型，**物体网格不动只改原点** | v1.5.4 | 2.93+ | [`empty_align_center.py`](./addons/empty_align_center.py) |
| 3 | **网格排序器**<br>Mesh Face Sorter | 按**面数从高到低**排列场景中所有网格体，便于逐个检查与处理 | v1.7.0 | 3.0+ | [`mesh_face_sorter.py`](./addons/mesh_face_sorter.py) |
| 4 | **SketchUp Importer** | 导入 `.skp` 模型到 Blender。**第三方插件的 5.x 兼容修改版**（上游 fork：[`Simiely/Sketchup_Importer`](https://github.com/Simiely/Sketchup_Importer) ← [`RedHaloStudio/Sketchup_Importer`](https://github.com/RedHaloStudio/Sketchup_Importer)），含 cp37~cp314 多版二进制 | v0.27.0 | 2.80+ | [`sketchup_importer.zip`](./addons/sketchup_importer.zip) ⚠️ **需解压** |
| 5 | **Import MAX**<br>Import Autodesk MAX | 导入 `.max`（Autodesk 3ds Max）场景：网格 + 材质，第三方插件的 Blender 4.2+ 兼容版 | v1.9.2 | 4.2+ | [`io_scene_max/`](./addons/io_scene_max) ⚠️ **包目录·第三方** |
| 6 | **AI 联调桥**<br>AI Bridge | 常驻 socket 桥：AI agent（WorkBuddy / 脚本）直连 Blender 执行 Python。**随 Blender 自启、端口可切换、侧栏显示连接/执行状态、操作日志写入文本块**；协议兼容 `blender-tips` 的 `send.py` | v1.1.0 | 4.2+ | [`blender_ai_bridge.py`](./addons/blender_ai_bridge.py) |
| 7 | **Cherrivalier 粒子控制台**<br>Cherrivalier Particle Console | 几何节点粒子系统的可视化控制台：参数面板 / 阻尼 / 发射模式 / 缓存烘焙 / 整体放慢 / 边界内收与噪波 / 力场弧线与范围可视化；纯代码一键重建整套节点树，无资产包依赖；选中哪套系统就操作哪套（含副本），方向根内私有、外层大系统共享，原件/副本各自实时重建，整套整理 / 复制 / 逐套启停；v2.5.28 根改名后子项自动跟随（CTRL_粒子参数_集中 / 方向_1_集中…），保存前自动补齐磁盘缓存目录；v2.5.29 清缓存后进度状态归零；v2.5.30 多选控制器时参数只写当前系统；v2.5.31 改用专属参数载体 Object，UI 直接显示工程真实值；v2.5.32 迁移旧关键帧到参数载体；v2.5.33 每套系统独立 Action、副本 UI 范围修正；v2.5.34 定时器不再跑迁移，避免渲染每 0.5 秒刷新；v2.5.35 生成区补齐边界总控与方向锚点共 5 个节点，初始化不再依赖迁移二次补；v2.5.36 方向原点改用发射体（删掉「方向锚点」空），面板可直接加方向股 | v2.5.36 | **5.3+** | [`cherrivalier_particle_panel.py`](./addons/cherrivalier_particle_panel.py) |

> **状态说明**：✅ 稳定可用　⚠️ **包目录形态**（SketchUp Importer 需解压；Import MAX 是扩展包目录，
> 安装方式与单文件插件不同，见下文）

## 安装

### 方式一：从磁盘安装（推荐，仅限单文件 `.py`）

1. 下载 `addons/` 下对应插件的 `.py` 文件
2. Blender → 编辑 → 偏好设置 → **插件**
3. 右上角下拉 → **从磁盘安装** → **安装旧式插件（Install Legacy Add-on）**
4. 选中那个 `.py` → 勾选启用

> 方式一适用于 **1、2、3、6 号**（都是单文件 legacy addon）。

### 方式二：放进脚本目录（通用于全部插件）

把 `.py` 复制到 Blender 的 `scripts/addons/`，重启 Blender，再在偏好设置里勾选启用。

Windows 用户路径通常是：
```
C:\Users\<你的用户名>\AppData\Roaming\Blender Foundation\Blender\<版本号>\scripts\addons\
```

> ⚠️ **不要凭记忆填路径**：设置了 `BLENDER_USER_SCRIPTS` 环境变量、或用便携版时，用户目录会被重定向。
> 以 Blender 自己解析的结果为准：`bpy.utils.user_resource('SCRIPTS', path='addons')`。
> 最稳的做法仍是「方式一：从磁盘安装」——它会装到当前会话实际使用的目录。

### ⚠️ SketchUp Importer（4 号）必须单独处理

它是**包目录形态**（一个文件夹里含 `.pyd` / `.dll`），不是单文件，走不了上面两种方式：

1. 下载 [`sketchup_importer.zip`](./addons/sketchup_importer.zip)
2. **解压**到 Blender 的 `scripts/addons/` 目录 —— 解压后应得到 `addons/sketchup_importer/` 文件夹
3. 重启 Blender → 偏好设置 → 插件 → 勾选 **SketchUp Importer**
4. 使用：文件 → 导入 → **SketchUp Importer (.skp)**

> 也可以直接在偏好设置里用「从磁盘安装」直接选那个 `.zip`，Blender 会自动完成解压。

### ⚠️ Import MAX（5 号）是包目录插件

它和 SketchUp Importer 一样是**包目录形态**（含 `blender_manifest.toml` + `import_max.py`），不是单文件：

1. 把 `addons/io_scene_max/` **整个文件夹**复制到 Blender 的 `scripts/addons/`（或扩展目录 `extensions/user_default/`）
2. 重启 Blender → 偏好设置 → 插件 → 搜索 `Autodesk MAX` → 勾选 **Import Autodesk MAX (.max)**
3. 使用：文件 → 导入 → **Autodesk MAX (.max)**

> 它是第三方插件（nrgsille 的 io_scene_max v1.9.2），非本仓库自研；含官方扩展 manifest，
> 也可把 `io_scene_max/` 打包成 zip 走「扩展 → 从磁盘安装」。

## 插件位置速查

装好后，插件面板都在 **3D 视口按 `N` → 右侧边栏**：

| 插件 | 侧栏标签 |
|---|---|
| 工作台快渲 | `快渲` |
| 对象轴与居中工具 | `Tool` |
| 网格排序器 | `网格排序器` |
| SketchUp Importer | 无面板，走 文件 → 导入 菜单 |
| Import MAX | 无面板，走 文件 → 导入 → Autodesk MAX (.max) |
| AI 联调桥 | `AI 联调` |
| Cherrivalier 粒子控制台 | `粒子` |

## 快速开始

### 1. 工作台快渲（Workbench Quick Look）

**它解决的问题**：设好相机后想按**工作台引擎**的样子出图，但每次都要「切到工作台 → 渲染 → 切回 Cycles」，来回折腾。

1. 3D 视口按 `N` → 侧栏找到 **「快渲」** 标签
2. 三个按钮：
   - **看一眼（不存盘）** —— 立刻出一张图给你看，不改动任何设置
   - **渲染当前帧** / **渲染动画** —— 存到 `//output/`（相对当前 `.blend` 文件）；文件名默认当天日期，如 `2026_12_03_`
3. **实时预览到视口**（建议先开这个）：打开后改「工作台外观」里的任何参数，3D 视口**立刻跟着变**；
   关掉会把场景外观还原，**但会记住你调好的样子** —— 下次打开预览自动还原，不用重调。
   面板上「工作台外观」里的**每一个**控件都在记忆范围内（含阴影、腔体、描边、**抗锯齿**）
4. **腔体预设**：出厂 `脊 = 谷 = 0.3`，只在**还没记住任何外观**时生效。
   想让它永久留在场景里，点 **「套用这个预设」**
5. 不想留记忆了？点记忆那行右侧的垃圾桶图标（**忘记记住的外观**），下次开预览重新用出厂预设

### 2. 对象轴与居中工具（Empty Align Center）

**它解决的问题**：模型导入后原点乱飞、子物体跟着漂；想「贴底」「落地」却得手动算偏移。

三种模式，都支持**含子集**、**不限对象类型**：

- **居中** —— 把选中对象的原点移到自身包围盒中心
- **轴居中贴底** —— 原点移到包围盒底面中心（X/Y 居中，Z 贴底）
- **轴居中贴底并落地** —— 贴底后直接落到当前地面高度（Z = 0）

> 关键设计：**只改原点，物体网格数据完全不动**。所以是「整理」而不是「变形」——
> 网格没动，贴图UV、修改器、动画都不会因此错位。

### 3. 网格排序器（Mesh Face Sorter）

**它解决的问题**：场景里几十个网格体，想找出「哪个面数最高、最该先减」时只能一个个数。

一键把场景中所有网格体**按面数从高到低重排**，从上往下数就是优先级。
适合配合减面类插件分批处理。

### 4. SketchUp Importer

导入 `.skp` 文件。官方插件在 Blender 5.x 上的兼容问题已在此版修复（含 cp313/cp314 二进制）。

若导入报错，注意菜单路径是 **文件 → 导入 → SketchUp Importer**，不是 Blender 原生的 `.fbx` 导入器。

### 5. AI 联调桥（AI Bridge）

**它解决的问题**：AI 想直接改当前打开的工程时，原来每次都要「Scripting 工作区打开桥脚本 → Run Script」。
装成插件后**随 Blender 自启**，不用再手动加载。

1. 启用插件 → 3D 视口按 `N` → 侧栏 **「AI 联调」**
2. 默认监听 `127.0.0.1:9877`；面板可改端口 → **应用端口并重启**（多开 Blender 时各用各的端口）
3. 状态区显示：**等待连接 / 已连接 / 执行中**、排队数、最近活动时间
4. **复制 AI 连接提示词**：把当前端口的协议、客户端代码、硬约束复制到剪贴板，直接发给 AI
5. **操作日志**：每次请求写入文本块 `AI_BRIDGE_LOG.md`（随 `.blend` 保存），
   含时间 / 耗时 / 摘要 / 场景增减 / stdout 尾部；面板可「打开日志 / 复制 / 清空」

> 协议：请求 = UTF-8 Python 源码 + `<END>`；响应 = `OK\n<stdout>` 或 `ERR\n<traceback>` + `<END>`。
> 单条硬超时 120 秒。执行发生在 Blender 主线程，**执行期间界面会冻结**（长任务请改走 `blender -b`）。
> 脚本里写 `# @summary: ...` 可作为日志标题，`# @name: ...` 标记来源（配套 `send.py` 会自动附加文件名）。

### 6. Cherrivalier 粒子控制台（Cherrivalier Particle Console）

**它解决的问题**：粒子系统的参数散在几何节点编辑器里 —— 改密度要点进节点、调阻尼要记
`0.0005` 这种数、清缓存还得回时间轴。这个面板把 20 个参数、阻尼、发射方式、整体放慢、
边界内收 / 噪波、力场弧线、缓存烘焙收到一个侧栏里，并且**能在一个空文件里从零建出整套系统**（纯代码重建节点树，
不依赖 `.blend` 资产包或文本块）。

> 📖 **完整使用技巧**：[`docs/Cherrivalier粒子控制台使用方案.md`](./docs/Cherrivalier粒子控制台使用方案.md)
> —— 面板速查（参数 / 阻尼 / 放慢 / 力场 / 多方向 / 烘焙）、常见故障对照，以及底层节点参考。

**部署只需一个文件**：把
[`addons/cherrivalier_particle_panel.py`](./addons/cherrivalier_particle_panel.py)
放进 Blender 的 `scripts/addons/` 目录，偏好设置 → 插件 → 搜「Cherrivalier」勾选即可。
**不要复制整个 `addons/` 目录** —— 那里面还有别的插件（含 AI 联调桥），跟本插件无关。
插件无外部依赖、无资产包、无绝对路径，干净环境实测初始化正常。

1. 装好后 3D 视口按 `N` → 侧栏 **「粒子」** → 看到 **`Cherrivalier 粒子`** 即已加载
2. **空文件起步**：面板顶部会出现「初始化粒子系统」，点一下建出 4 个节点组、粒子载体、
   6 个控制部件（发射圆盘 / 显示区域 / 发射方向 / 参数控制器 + 两个力场范围球）、22 条参数驱动
   （21 条外层 + 1 条挂在子组）与实例小球（约 80 ms）
3. **日常调参**：选中 `CTRL_粒子参数` → 改密度 / 初速度 → **从第 0 帧**播放看效果。
   阻尼改动由去抖定时器自动写入节点并清缓存，不需要手动「应用」
4. **阻尼**：面板刻度 `0–100`，内部映射到节点 `0–0.005`。`0` 匀速、`10` 约 240 帧减速到 5%、
   `40+` 百帧内刹停。**阻尼不省时间** —— 想让粒子快速铺开必须同时提高初速度
5. **整体放慢**：滑块 + 五档按钮（100% / 50% / 25% / 10% / 2%），**速度可手输任意正数**
   （`<1` 减速、`1` 原速、`>1` 加速，必须 > 0）。子组里的 SCALE 节点缩放**每帧位移**，
   密度驱动同步乘上同一系数缩放**发射量**，所以慢放时粒子不会堆积；
   场景 fps 与帧范围不变，任意倍率、没有上限（实测 0.01–4× 严格线性，
   10× 以上粒子会冲出显示区域被删）。`运动_时间缩放` 可以直接 K 关键帧
   （改完清缓存、回 0 帧连续播放）
6. **边界内收 / 噪波**（选中 `CTRL_显示区域` → 「边界」）：
   - `杀死强度` 只管飞出显示区域顶面的粒子；加大到顶面就饱和，区内粒子杀不掉
   - `向内收` 0–100：把杀死线往区域内部推进，`0` = 原状、`100` = 全部淡出消失
   - `噪波强度` 0–100：把平直的杀死线变成 3D 噪波起伏面，形成不规则的渐进边界
   - `噪波缩放`（默认 5）：噪波空间频率，越大越密；`0` = 全场恒定
   - 内收与噪波强度按 `杀死距离 = 1/杀死强度` 归一化，改杀死强度不用重调这两项；
     三者默认 `0 / 0 / 5` 时与原版行为完全一致。噪波取粒子位置，是静态空间场
   - 实测（k=5 / f100）：21734 → 内收 60 = 19536 → 内收 100 = 0 个实例
7. **力场（轨迹弧线）**（选中 `CTRL_发射方向` → 「力场」）：
   - `风力`（可负）：沿本物体**旋转的 +Z** 推；`风力范围` 是以本物体**位置**为中心的半径
   - `径向力`：正=推离中心、负=吸引向中心；`径向范围` 同上。两股力可叠加
   - 衰减是 SMOOTHSTEP：距离 0 处满力，到「范围」归零
   - **力与速度同向时只变速不成弧**：初速度方向由本物体的**位置**决定、风向由**旋转**决定，
     两者独立；要出弧就把这个空转一下，或直接用径向力（天然会弯）
   - 默认 `0 / 0`（范围 2.0）= 不施力，与原版一致。改完清缓存
   - **多发射方向**：选中 `CTRL_发射方向` → 面板「添加一股方向」（或按 `Ctrl+D` 复制），
     最多 4 股，满了按钮置灰。粒子出生时**就近认主**，离哪个空近就往哪飞。
     方向 = **从发射盘指向该空**（发射盘本身就是方向原点，不需要额外的锚点），
     挪动它就改方向。删掉多余的空自动退回单股。注意空的位置同时决定方向和"势力范围"，
     要对半分就把它俩摆在发射盘两侧
   - **影响范围看得见**：`CTRL_风力范围` / `CTRL_径向范围` 两个线框球挂在发射方向物体下，
     半径实时跟随「范围」参数；选中球也能直接改半径。空物体不进渲染，纯视口提示
   - 实测 f30：原状 meanZ 二阶差分 0.00093（直线），开风力后 0.05720（61 倍弯曲）
8. **烘焙**：只在需要时间轴跳帧时做。必须**从第 0 帧起烤**（从中间起烤会让所有帧错位且不报错），
   区间外不续算；体积预估 `密度 × 0.157 GB × 帧数 / 1080`，超 0.5 GB 会先确认

> **模拟缓存不会因为改参数失效** —— 不点清缓存，看到的永远是旧画面。这是 Simulation Zone
> 的硬性行为，不是插件 bug。磁盘烘焙缓存不是运行必需，K 关键帧反而不要烘焙锁死结果。
>
> 面板上没有 `0/1` 数值框：布局是 `单列 / 双列` 互斥按钮、发射模式是下拉菜单、
> 阻尼是滑块（自动应用）、整体放慢是滑块 + 五档、烘焙是状态化按钮（旁边显示预估体积）。
>
> 兼容 **Blender 5.3+**（依赖 `Socket.type == 'VALUE'` 与 `SimulationInput.pair_with_output()`）。

## 目录结构

```
blender-addons/
├── README.md          # 本文件：插件索引 + 安装 + 快速开始
├── AGENTS.md          # AI / 协作规则与关键坑
├── DEVELOPMENT.md     # 仓库设计取舍 + 各插件架构与问题记录
├── CHANGELOG.md       # 版本变更记录（按插件分节）
├── .gitignore
├── addons/            # 插件本体
│   ├── workbench_quick_render.py        # 单文件
│   ├── empty_align_center.py            # 单文件
│   ├── mesh_face_sorter.py              # 单文件
│   ├── blender_ai_bridge.py             # 单文件 · AI 联调桥
│   ├── cherrivalier_particle_panel.py   # 单文件 · 粒子控制台（含生成区）
│   ├── sketchup_importer.zip            # 包目录，需解压（第三方修改版）
│   └── io_scene_max/                   # 包目录（第三方 Import MAX，含 blender_manifest.toml）
├── docs/              # 生长出来的详细文档（超过阈值才拆，不提前设计）
│   ├── Cherrivalier粒子控制台使用方案.md   # 使用技巧（面板速查 + 底层参考）
│   ├── 架构.md
│   ├── 技术债与重构计划.md
│   ├── 经验总结.md
│   ├── 知识总结.md
│   └── 问题记录/
├── tools/             # 维护工具（不参与 Blender 加载）
│   └── export_nodes.py          # 节点树 → Python 代码导出器
└── tests/             # 无头回归 + 静态护栏
    ├── test_cherrivalier.py     # 粒子控制台 149 项（需 Blender）
    └── test_guards.py           # 静态护栏 20 项（纯 Python，无需 Blender）
```

## 文档规范

本仓库按 [knowledge-base](https://github.com/Simiely/knowledge-base) 的**单项目文档规范**维护：

- **四件套各管一类读者**：`README`（用户与访客）/ `AGENTS`（AI 与未来的自己）/ `DEVELOPMENT`（开发者）/ `CHANGELOG`（所有人）
- **生长式拆分**：`docs/`、`rules/` 目录**长出来的**，超过拆分阈值才建，不提前设计
- **文档基线**记在 [AGENTS.md](./AGENTS.md) 顶部（日期 + commit hash），支持断点续传

## 相关仓库

本仓库为插件的**唯一维护处**。原独立仓库已**归档只读**，作为**历史快照**保留；
其插件文件与本仓库对应文件**逐字节一致**，历史代码与文档留作参考：

| 原仓库 | 处理结果 | 对应内容 |
|---|---|---|
| `blender-empty-align-center` | 📦 已归档（只读） | `addons/empty_align_center.py` |
| `blender-mesh-face-sorter` | 📦 已归档（只读） | `addons/mesh_face_sorter.py` |
| `blender-skp-importer` | 📦 已归档（只读） | `addons/sketchup_importer.zip`；其内含的 **Import MAX（io_scene_max）** 也已并入 `addons/io_scene_max/` |

### 第三方插件的上游来源（非本仓库原创）

`addons/` 里有两个**第三方插件**（不是自研），来源必须标明，避免与自研插件混淆：

| 本仓文件 | 上游仓库 | 说明 |
|---|---|---|
| `addons/sketchup_importer.zip` | [`Simiely/Sketchup_Importer`](https://github.com/Simiely/Sketchup_Importer)（**fork**） | 该 fork 的上游为 [`RedHaloStudio/Sketchup_Importer`](https://github.com/RedHaloStudio/Sketchup_Importer)，原始上游 `martijnberger/sketchup_importer`。**非本仓库原创**，本仓库只做 5.x 兼容修复并打包为 zip |
| `addons/io_scene_max/` | `nrgsille/io_scene_max`（v1.9.2） | 第三方 Import MAX 插件，含官方扩展 manifest，**非本仓库原创** |

> `Simiely/Sketchup_Importer` **不并入本仓库、也不归档** —— 它只是**上游依赖**，保持独立、按需同步。

> **为什么改成归档**：插件代码已全部在本仓库，原仓库只是历史快照、不再发版 —— 归档封存它，避免「哪边是新版」的困惑。
> 归档**不会删除已发布的 Release**（下载链接仍可用），只是不能再发新版。

## 不在本仓库范围

本仓库**只收 Blender 插件（addon）**。下面两个仓库名字里带 `blender-`，但**都不是插件** ——
它们**不并入、不归档**，各自独立维护：

| 仓库 | 是什么 | 说明 |
|---|---|---|
| [`blender-tips`](https://github.com/Simiely/blender-tips) | Blender **技能 / 技巧速查库** | 文档库（不是插件），随 Blender 版本长期生长 |
| [`blender-render-console`](https://github.com/Simiely/blender-render-console) | **PC 软件** | Windows 桌面程序（无头调 Blender 渲染、进度与断点续跑），属 PC 工具，不走插件集 |

> 判断标准：**能不能以 addon 形式装进 Blender**。装不进去的，就不属于本仓库。
