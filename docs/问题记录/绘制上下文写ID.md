---
id: "pitfall.draw-write-id"
title: "面板 draw 里写场景属性，每次重绘刷一条 AttributeError"
summary: "draw 上下文禁止写 ID 数据（自 2010 年起，与 Blender 版本无关）；状态纠正应放 load_post 或 Operator。"
type: "explanation"
kind: "pitfall"
status: "resolved"
owner: "@simiely"
topics: ["development"]
source_type: "code"
source: "addons/workbench_quick_render.py"
last_reviewed: "2026-12-03"
symptom: "打开预览仍开着的 .blend 后，面板每次重绘都刷 AttributeError: Writing to ID classes in this context is not allowed，状态也纠正不回来。"
cause: "preview_on 是随 .blend 保存的 Scene 属性，运行时 _PREVIEW 在换文件时清空；draw() 试图改回 Scene 属性，但 draw 回调禁止写 ID 数据。"
detect: "在 draw / draw_header 内搜索对 bpy.*、context.*、scene.*、settings.* 的赋值；tests/test_guards.py 已有静态规则，真 GUI 用临时面板加 wm.redraw_timer 强制重绘观察控制台。"
avoid: "draw 只读；状态纠正放 load_post handler 或 Operator。按钮文案、图标、depress、启用状态读运行时状态，不读持久化标志。"
recover: "把状态纠正搬到 _on_file_load() 并加 @bpy.app.handlers.persistent；删除 draw 内的写 ID 分支；用静态规则和真 GUI 探针回归。"
applies_to: ["docs.architecture"]
severity: "medium"
scope: "general"
triggers:
  - "when_writing: 修改 Panel.draw、draw_header 或写场景属性时"
symptoms: ["每次重绘控制台刷 AttributeError", "面板状态与运行时状态不一致"]
silence: "error"
related: []
---

# 问题：面板 `draw()` 里写场景属性，每次重绘刷一条 AttributeError

**TL;DR**：`draw()` 里**不许写 ID 数据**（Scene / Object 等）。这条规矩不是新版本才有的，
2010 年就写进了 `bpy_class_call`。要纠正状态，放 `load_post` handler 或 Operator 里做。

## 现象

打开一个「存过档时实时预览还开着」的 `.blend`，控制台每次面板重绘都刷一条：

```
File "...\workbench_quick_render.py", line 964, in draw
    settings.preview_on = False
AttributeError: Writing to ID classes in this context is not allowed: Scene
```

不崩、不影响渲染，但日志一直刷，而且**状态永远纠正不回来**（下一帧还错）。

## 根因

`preview_on` 是随 `.blend` 存的场景属性，而运行时状态 `_PREVIEW` 在换文件时被清空 ——
两者对不上，代码就在 `draw()` 里顺手改回来。但 `draw()` 跑在「禁止写」的上下文里。

源码依据（`bpy_rna.cc`）：

```c
static bool rna_id_write_error(PointerRNA *ptr, PyObject *key) {
  ID *id = ptr->owner_id;
  if (id) {
    const short idcode = GS(id->name);
    /* May need more ID types added here. */
    if (!ELEM(idcode, ID_WM, ID_SCR, ID_WS)) { ...报错... }
  }
  return false;
}
```

三个要点：

1. **只看 `ptr->owner_id`** —— 写的东西如果挂在 ID 上就被拦，不挂 ID 就不拦
2. **Screen / Window / Workspace 被显式放行**（`ID_SCR` / `ID_WM` / `ID_WS`）。所以
   `space.shading`（挂在 Screen 上）在 `draw()` 里**可以写**，这正是「实时预览」能工作的原因；
   而 `scene.display.shading`、`scene.wqr.*` 挂在 Scene 上，**不能写**
3. **不是 5.3 新增**：`rna_disallow_writes` 从 2010 年起就在 `bpy_class_call()` 里对
   非 Operator 回调置位；5.3 的 Python API 变更日志没有任何相关条目，官方 issue #89253
   （2021）用的就是同一句报错

## 解决

- 状态纠正搬到 `_on_file_load()`（`load_post` handler）里，一次把各场景的 `preview_on` 归零
- `draw()` 只读：按钮文案 / 图标 / `depress` / 子控件启用状态一律读运行时 `_PREVIEW["active"]`
- 这样即使撤销把属性还原成 `True`，界面也不会说谎（显示的是真实运行状态）

## 两个实测细节

- **`@bpy.app.handlers.persistent` 必须加**：不加装饰器的 `load_post` 处理器在文件加载
  过程中就被清掉，实测一次都不会被调用，看起来像「处理器没生效」
- **在 `load_post` 里写属性不会标脏**：写完后 `bpy.data.is_dirty` 仍为 `False`，
  不会让刚打开的文件出现「未保存」星号

## 预防

- 加外观控件 / 状态标志时，先问一句：这个东西写下去，`owner_id` 是不是 Scene / Object？
  是的话**绝不能**在 `draw()` 里写
- `tests/test_guards.py` 有静态规则：`draw` / `draw_header` 内出现对
  `bpy.*` / `context.*` / `scene.*` / `settings.*` 的赋值直接判失败
- 无头模式**测不出**这个问题（`wm.redraw_timer` 在 `-b` 下 `poll()` 失败），
  只能靠静态规则 + 真 GUI 探针（注册临时面板、在它的 `draw` 里调用被测 `draw`、
  再用 `wm.redraw_timer` 强制重绘）

机制与通用判据见 [[K-0084]]；本条只保留本项目的触发条件与症状。
