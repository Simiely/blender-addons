---
id: docs.generated.pitfalls
title: 踩坑索引
summary: 从 kind=pitfall 页面自动生成的失败模式索引；勿手改。
type: reference
kind: index
status: active
owner: "@platform"
source_type: doc
source: schema/taxonomy.json
last_reviewed: 2026-11-11
related: []
---

# 踩坑索引

> 生成文件，勿手改。运行 `python tools/repo-kit/generate.py --root . --write` 重建。
> 每个坑的权威内容在它自己的页面；本页只做导航。

## 未解决（0）

（无）

## 已解决（12）

| 严重度 | 坑 | 症状 | scope |
|---|---|---|---|
| high | [插件装好了，偏好设置里却找不到](../问题记录/插件扫描不到-bl_info空行.md) | 插件文件已经放进 addons 目录，但偏好设置里完全找不到；addon_utils.enable() 却可能仍返回成功。（+2 别名） | `general` |
| high | [改已存在驱动的 expression 后不重新解析，is_valid 停在 False、按 0 求值](../问题记录/驱动表达式改完不重新解析.md) | 给杀死的驱动加变量后，边界裁切突然失效、杀死距离恒为 0，但控制台不报任何错；读 driver.is_valid 才是 False。（+3 别名） | `version:5.3` |
| high | [用 PNG 文件哈希判断渲染稳定性，导致一连串错误结论](../问题记录/PNG哈希误判渲染稳定性.md) | 同一帧连续渲染 3 次，PNG 文件 SHA256 全部不同，据此判定『渲染不稳定』，并进一步推导出 Blender 缺陷、需要固化几何等错误结论。（+3 别名） | `general` |
| high | [取消实时预览后，枚举属性没还原、数值属性却还原了](../问题记录/预览还原-枚举属性丢失.md) | 关掉实时预览后，光照/颜色等枚举属性停在预览状态，数值/布尔属性正常回退。（+2 别名） | `general` |
| high | [关掉预览再打开，调好的外观又被重置了](../问题记录/预览记忆-保存顺序与优先级.md) | 用户在预览里调好外观，关掉再打开又回到出厂预设 0.3，两次调整都被冲掉。（+2 别名） | `project:blender-addons` |
| high | [打开预览时套用预设，把用户的原始值永久覆盖了](../问题记录/预览预设-快照顺序.md) | 打开预览自动套预设后，关掉预览无法恢复用户原来的腔体值，原值被永久覆盖。（+2 别名） | `project:blender-addons` |
| high | [定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次](../问题记录/定时器里unlink-link让视口粒子跳动.md) | 视口停在帧 86 不动，粒子仍每 0.5 秒跳一次；渲染或脚本强制求值却完全稳定。（+3 别名） | `version:5.3` |
| medium | [换了 cavity 类型，预设值就跳回旧数字](../问题记录/腔体-两组系数预设.md) | 从世界腔体切到屏幕腔体时，面板上的脊/谷系数跳回旧值，不是刚套用的预设值。（+2 别名） | `project:blender-addons` |
| medium | [面板 draw 里写场景属性，每次重绘刷一条 AttributeError](../问题记录/绘制上下文写ID.md) | 打开预览仍开着的 .blend 后，面板每次重绘都刷 AttributeError: Writing to ID classes in this context is not allowed，状态也纠正不回来。（+2 别名） | `general` |
| medium | [无头测试断言浮点属性永远失败](../问题记录/无头测试-浮点断言.md) | 无头测试给 RNA FLOAT 属性赋 0.4 后断言等于 0.4，稳定失败，实际读到 0.4000000059604645。（+2 别名） | `general` |
| medium | [无头 -b 模式下能不能测视口相关的功能](../问题记录/无头-视口可测性.md) | 误以为 -b 下没有视口，把测试写成“预览时 _viewport_spaces() 返回空”，结果测试通过但什么都没验证。（+2 别名） | `version:5.2` |
| medium | [面板上的「抗锯齿」，别的参数能记住，它记住不了](../问题记录/外观参数-分散在两个Struct上.md) | 抗锯齿调完关预览再开就回原值，其他 16 项外观都能记住；面板上看不出差别。（+2 别名） | `project:blender-addons` |

## 按适用范围

### `docs.architecture`

- [插件装好了，偏好设置里却找不到](../问题记录/插件扫描不到-bl_info空行.md)（high）
- [改已存在驱动的 expression 后不重新解析，is_valid 停在 False、按 0 求值](../问题记录/驱动表达式改完不重新解析.md)（high）
- [取消实时预览后，枚举属性没还原、数值属性却还原了](../问题记录/预览还原-枚举属性丢失.md)（high）
- [关掉预览再打开，调好的外观又被重置了](../问题记录/预览记忆-保存顺序与优先级.md)（high）
- [打开预览时套用预设，把用户的原始值永久覆盖了](../问题记录/预览预设-快照顺序.md)（high）
- [定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次](../问题记录/定时器里unlink-link让视口粒子跳动.md)（high）
- [换了 cavity 类型，预设值就跳回旧数字](../问题记录/腔体-两组系数预设.md)（medium）
- [面板 draw 里写场景属性，每次重绘刷一条 AttributeError](../问题记录/绘制上下文写ID.md)（medium）
- [无头测试断言浮点属性永远失败](../问题记录/无头测试-浮点断言.md)（medium）
- [无头 -b 模式下能不能测视口相关的功能](../问题记录/无头-视口可测性.md)（medium）
- [面板上的「抗锯齿」，别的参数能记住，它记住不了](../问题记录/外观参数-分散在两个Struct上.md)（medium）

### `docs.experience-summary`

- [改已存在驱动的 expression 后不重新解析，is_valid 停在 False、按 0 求值](../问题记录/驱动表达式改完不重新解析.md)（high）
- [用 PNG 文件哈希判断渲染稳定性，导致一连串错误结论](../问题记录/PNG哈希误判渲染稳定性.md)（high）
- [定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次](../问题记录/定时器里unlink-link让视口粒子跳动.md)（high）


## 按 scope

### `general`（5）

- [插件装好了，偏好设置里却找不到](../问题记录/插件扫描不到-bl_info空行.md)（high）
- [用 PNG 文件哈希判断渲染稳定性，导致一连串错误结论](../问题记录/PNG哈希误判渲染稳定性.md)（high）
- [取消实时预览后，枚举属性没还原、数值属性却还原了](../问题记录/预览还原-枚举属性丢失.md)（high）
- [面板 draw 里写场景属性，每次重绘刷一条 AttributeError](../问题记录/绘制上下文写ID.md)（medium）
- [无头测试断言浮点属性永远失败](../问题记录/无头测试-浮点断言.md)（medium）

### `project:blender-addons`（4）

- [关掉预览再打开，调好的外观又被重置了](../问题记录/预览记忆-保存顺序与优先级.md)（high）
- [打开预览时套用预设，把用户的原始值永久覆盖了](../问题记录/预览预设-快照顺序.md)（high）
- [换了 cavity 类型，预设值就跳回旧数字](../问题记录/腔体-两组系数预设.md)（medium）
- [面板上的「抗锯齿」，别的参数能记住，它记住不了](../问题记录/外观参数-分散在两个Struct上.md)（medium）

### `version:5.2`（1）

- [无头 -b 模式下能不能测视口相关的功能](../问题记录/无头-视口可测性.md)（medium）

### `version:5.3`（2）

- [改已存在驱动的 expression 后不重新解析，is_valid 停在 False、按 0 求值](../问题记录/驱动表达式改完不重新解析.md)（high）
- [定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次](../问题记录/定时器里unlink-link让视口粒子跳动.md)（high）
