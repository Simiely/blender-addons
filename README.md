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

6 个插件都是「启用 → 3D 视口按 `N` → 侧栏找对应标签」的同一套流程。每个插件的上手步骤、
关键参数与实测数据见 [`docs/使用指南.md`](./docs/使用指南.md)（由本节拆分而来）。

| 插件 | 入口 | 一句话 |
|---|---|---|
| 工作台快渲 | 侧栏「快渲」 | 不切引擎，按工作台外观出预览图 / 动画 |
| 对象轴与居中工具 | 对象菜单 | 只改原点、不动网格的居中 / 贴底 / 落地 |
| 网格排序器 | 面板 | 按面数从高到低重排，先减哪个一目了然 |
| SketchUp Importer | 文件 → 导入 | 导入 `.skp` |
| AI 联调桥 | 侧栏「AI 联调」 | AI 直连 Blender 执行 Python（`127.0.0.1:9877`） |
| Cherrivalier 粒子控制台 | 侧栏「粒子」 | 几何节点粒子系统的可视化调参 + 一键初始化整套系统 |

## 目录结构

完整目录树（含 `tasks/`、`schema/`、`metrics/`、`rules/` 的职责）见
[`DEVELOPMENT.md`](./DEVELOPMENT.md#仓库结构)。

## 文档规范

本仓库按 [knowledge-base](https://github.com/Simiely/knowledge-base) 的**单项目文档规范**维护：

- **四件套各管一类读者**：`README`（用户与访客）/ `AGENTS`（AI 与未来的自己）/ `DEVELOPMENT`（开发者）/ `CHANGELOG`（所有人）
- **生长式拆分**：`docs/`、`rules/` 目录**长出来的**，超过拆分阈值才建，不提前设计
- **文档基线**记在 [AGENTS.md](./AGENTS.md) 顶部（日期 + commit hash），支持断点续传

## 相关仓库

本仓库是插件的**唯一维护处**。原独立仓库已归档只读（历史快照，插件文件与本仓库逐字节一致）；
`addons/` 里两个第三方插件（SketchUp Importer / Import MAX）的上游来源与归属，
见 [`docs/仓库关系与来源.md`](./docs/仓库关系与来源.md)。

## 不在本仓库范围

本仓库**只收 Blender 插件（addon）**。下面两个仓库名字里带 `blender-`，但**都不是插件** ——
它们**不并入、不归档**，各自独立维护：

| 仓库 | 是什么 | 说明 |
|---|---|---|
| [`blender-tips`](https://github.com/Simiely/blender-tips) | Blender **技能 / 技巧速查库** | 文档库（不是插件），随 Blender 版本长期生长 |
| [`blender-render-console`](https://github.com/Simiely/blender-render-console) | **PC 软件** | Windows 桌面程序（无头调 Blender 渲染、进度与断点续跑），属 PC 工具，不走插件集 |

> 判断标准：**能不能以 addon 形式装进 Blender**。装不进去的，就不属于本仓库。
