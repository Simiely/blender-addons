---
id: "pitfall.bl-info-blank-line"
title: "插件装好了，偏好设置里却找不到"
summary: "bl_info 后紧跟多行 docstring，快速扫描器截出未闭合三引号，addon_utils 不收录该插件。"
type: "explanation"
kind: "pitfall"
status: "resolved"
owner: "@simiely"
topics: ["development"]
source_type: "code"
source: "addons/workbench_quick_render.py"
last_reviewed: "2026-12-03"
symptom: "插件文件已经放进 addons 目录，但偏好设置里完全找不到；addon_utils.enable() 却可能仍返回成功。"
cause: "Blender 快速扫描器从 bl_info 往下读到第一个空行就停，再把截出的片段 ast.parse；bl_info 后紧跟多行 docstring 时会截成未闭合三引号，扫描失败，插件不进入模块列表。"
detect: "用 [m.__name__ for m in addon_utils.modules()] 检查目标模块是否存在；不要只用 addon_utils.enable() 判断，扫描失败时它仍可能成功。"
avoid: "bl_info 字典后立刻空一行；说明文字写成 # 注释放在 bl_info 前面，不要写成紧随其后的 docstring。"
recover: "补上 bl_info 与后续代码之间的空行，把说明改成前置注释；重载脚本后确认 addon_utils.modules() 能扫到目标模块。"
applies_to: ["docs.architecture"]
severity: "high"
scope: "general"
triggers:
  - "when_writing: 新增或重命名 Blender 插件、调整 bl_info 时"
  - "before_task: 插件不出现在偏好设置列表时"
symptoms: ["插件列表里没有该插件", "addon_utils 扫不到模块但 enable 仍成功"]
silence: "silent"
related: []
---

# 问题：插件装好了，偏好设置里却找不到

**TL;DR**：`bl_info` 后面紧跟了多行 docstring，快速扫描器把代码截成三引号未闭合，`ast.parse` 失败，
`addon_utils.modules()` 直接不收录它。

- **问题**：插件文件放进 `scripts/addons/` 后，偏好设置的插件列表里**完全看不到它**
- **根因**：Blender 的**快速扫描器**从 `bl_info` 那一行往下读，**读到第一个空行就停**，
  再把这截片段 `ast.parse` 一遍。若 `bl_info` 后面紧跟多行 docstring，截出来的是未闭合的三引号 → 语法错误
- **解决**：`bl_info` 后面**立刻空一行**；说明文字改成 `#` 注释挪到 `bl_info` **前面**

```python
# 说明文字写在这里（注释），不要写成 docstring
bl_info = {
    "name": "...",
    "version": (1, 3, 0),
}                      # ← 这之后必须立刻空行

import os
import bpy
```

- **预防**：验证时用 `[m.__name__ for m in addon_utils.modules()]` 确认**被扫到**，
  别只用 `addon_utils.enable()` 判断 —— **后者在扫描失败时依然会成功**，极具迷惑性。
  ```
  modules_count 18 → 19   # 修好前后对比
  ```

机制与通用判据见 [[K-0083]]；本条只保留本项目的触发条件与症状。
