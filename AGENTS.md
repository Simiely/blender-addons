# AGENTS.md · 项目规则

> 📌 **文档基线**：2026-12-09 · repo-kit 2.10.0 / spec 3.0.0（**L3**）· cherrivalier_particle_panel v2.5.36（commit `450bc52`）
> **更新文档/代码后，请更新此行**（日期 + 新 commit hash），并在 CHANGELOG 追加版本

## 技术栈

- Blender **2.80 ~ 5.x**（验证环境：Blender 5.2.2 LTS，内置 Python 3.13）
  - 各插件的**最低版本看自己的 `bl_info["blender"]`**：快渲 4.0+、居中 2.93+、排序器 3.0+、联调桥 4.2+、粒子控制台 5.3+
- 自研插件：纯 Python + Blender 内置 `bpy` / `mathutils`；**无任何第三方依赖**
- **单文件 legacy addon**（完整 `bl_info`，不用 `blender_manifest.toml`）
- 交付路径：`addons/<插件名>.py`，**文件名 = 模块名**（`workbench_quick_render.py` → `workbench_quick_render`）
- **粒子控制台有「生成区」**：`cherrivalier_particle_panel.py` 里
  `# ==== BEGIN GENERATED` 与 `# ==== END GENERATED` 之间那 1473 行是
  `tools/export_nodes.py` 的产物，**勿手改**。改了节点树就重跑导出器（只替换这一段）
- **唯一例外（包目录形态 · 第三方）**：`addons/sketchup_importer.zip` 与 `addons/io_scene_max/` 都是**第三方插件**，
  不适用上面「单文件」两条。`sketchup_importer.zip`（含 cp37~cp314 多版 `.pyd` + `SketchUpAPI.dll`）需 `.gitignore` 里的
  `!addons/sketchup_importer.zip` 放行才能进仓；`io_scene_max/`（Import MAX，含 `blender_manifest.toml`）是官方扩展包目录，无需放行。

## 粒子控制台的引用规则（v2.5.8 起，`tests/test_guards.py` 强制）

插件是 5400 行单文件（27% 是生成区），真正的风险不在"代码乱"，在**样板重复**和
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
   重跑后只会剩两处**已知无关 diff**，都不必合入：① `简易粒子系统` 的 OUTPUT socket
   被排到 INPUT 前（`node.inputs/outputs` 索引不变，纯 review 噪声）；
   ② 外层 `简易粒子系统` 节点的 `inputs[16] 空气阻力` 初值写成 `0.0`
   （`apply_damping()` 初始化时本来就会把它写成 0，最终求值一致）。

跑法：`python tests/test_guards.py`（不依赖 Blender）。另有
`tests/_audit_tangle.py` 做重复度/体量体检，重构前先量。

## 关键坑（务必先读）

按主题见 @规则索引，主文件只留最高频的 3 条：

- ★ **组节点必须先赋 `node_tree` 再设 inputs**；新建的组节点 `inputs` 为空，直接设值抛 `IndexError`。
- ★ **模拟区必须显式 `pair_with_output()`**；否则 Simulation Zone 静默失效不报错。
- ★ **枚举属性不能按 RNA 默认值过滤**；`Switch.input_type` 的 RNA 默认与实际 new 值不同，跳过会静默退化。

其余全部细节（含粒子控制台引用规则、联调桥、周期性回调、迁入检查清单）见
[@rules/core-pitfalls.md](./rules/core-pitfalls.md) 与
[@rules/ai-bridge-and-periodic.md](./rules/ai-bridge-and-periodic.md)。

### AI 联调桥与周期性回调（详见 @rules/ai-bridge-and-periodic.md）

- 联调桥：主线程冻结 / `except BaseException` / `SO_EXCLUSIVEADDRUSE` / 队列放行等坑。
- 周期性回调：集合成员操作必须真幂等（unlink/link 会让模拟缓存脏）。
- 验证判据：比渲染结果要解码 PNG，别用文件哈希。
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


## 任务系统与知识引用（L3）

本仓是 L3 活跃仓库：**下一步做什么由 `tasks/` 回答**，不靠对话记忆。

- 任务：`python tools/task.py list | show --id T-… | claim --id T-… --owner <名字> | release --id T-… | done --id T-… --evidence "…"`
- 自检 `python tools/task.py doctor`；提交前 `python tools/preflight.py --task T-… --knowledge <knowledge-base>/用户库/知识点`
  （本仓不内嵌知识库，必须传外部路径；只想跳过索引检查可加 `--no-index`）
- `tasks/_template.md` 是模板；`tasks/config.json` 的 `release_checks` 只跑全量 `check_repo`
  （本仓是部分历史克隆，不用 `--changed-since`）
- 跨项目知识点**只引用不复制**：frontmatter 写 `knowledge: [K-0083]`，正文可写 `[[K-0083]]`。
  已有映射：K-0083 bl_info 空行 / K-0084 draw 只读 / K-0085 控件分属多 Struct / K-0086 无头有 window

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

> 本文件超过 150 行后，把「关键坑」按主题拆到 `rules/` 下，此处只留核心约束 + @引用列表。
> 已拆出 `rules/ai-bridge-and-periodic.md`（联调桥与周期性回调坑）。
