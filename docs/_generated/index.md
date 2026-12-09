---
id: docs.generated.index
title: 生成索引
summary: 从 frontmatter 自动生成的导航；勿手改。
type: reference
kind: index
status: active
owner: "@platform"
source_type: doc
source: schema/taxonomy.json
last_reviewed: 2026-11-11
related: []
---

# 生成索引

> 生成文件，勿手改。运行 `python tools/repo-kit/generate.py --root . --write` 重建。

## 按 type

### tutorial

| 页面 | kind | status | owner | tier | source |
|---|---|---|---|---|---|
| [插件使用指南](../使用指南.md) | note | active | @simiely | normal | `README.md` |

### reference

| 页面 | kind | status | owner | tier | source |
|---|---|---|---|---|---|
| [Cherrivalier 粒子控制台 · 使用方案](../Cherrivalier粒子控制台使用方案.md) | note | active | @simiely | normal | `addons/cherrivalier_particle_panel.py` |
| [知识总结 · Blender 插件技术事实与不变量](../知识总结.md) | note | active | @simiely | normal | `addons/workbench_quick_render.py` |
| [仓库关系与第三方来源](../仓库关系与来源.md) | note | active | @simiely | normal | `README.md` |

### explanation

| 页面 | kind | status | owner | tier | source |
|---|---|---|---|---|---|
| [架构说明 · 工作台快渲](../架构.md) | note | active | @simiely | normal | `addons/workbench_quick_render.py` |
| [经验总结 · Blender 插件失败模式与做法](../经验总结.md) | note | active | @simiely | normal | `CHANGELOG.md` |
| [发布与升级路径](../发布与升级路径.md) | decision | active | @simiely | normal | `DEVELOPMENT.md` |

## Reports

| 页面 | status | owner | tier | source |
|---|---|---|---|---|
| [技术债与重构计划 · workbench_quick_render](../技术债与重构计划.md) | active | @simiely | normal | `addons/workbench_quick_render.py` |

## Pitfalls

| 坑 | severity | 症状 | applies_to | status |
|---|---|---|---|---|
| [插件装好了，偏好设置里却找不到](../问题记录/插件扫描不到-bl_info空行.md) | high | 插件文件已经放进 addons 目录，但偏好设置里完全找不到；addon_utils.enable() 却可能仍返回成功。 | `docs.architecture` | resolved |
| [改已存在驱动的 expression 后不重新解析，is_valid 停在 False、按 0 求值](../问题记录/驱动表达式改完不重新解析.md) | high | 给杀死的驱动加变量后，边界裁切突然失效、杀死距离恒为 0，但控制台不报任何错；读 driver.is_valid 才是 False。 | `docs.architecture`, `docs.experience-summary` | resolved |
| [多方向「就近认主」比较与开关接反，更近的那股反而被丢弃](../问题记录/就近认主比较接反.md) | high | 场景里有两个 CTRL_发射方向 空，改其中任意一个都不该是「只有一个在起作用」，但实测第二股方向为空、粒子全朝第一股方向飞。 | `docs.architecture`, `docs.experience-summary` | resolved |
| [Object Info 用 ORIGINAL 而几何 Position 是局部坐标，整体平移后方向全错](../问题记录/ObjectInfo空间与局部坐标不一致.md) | high | 把整个粒子系统（发射体/区域/方向空/载体/锚点）一起平移后，粒子飞向完全不同的方向；只平移一部分反而看着正常。 | `docs.architecture`, `docs.experience-summary` | resolved |
| [用 PNG 文件哈希判断渲染稳定性，导致一连串错误结论](../问题记录/PNG哈希误判渲染稳定性.md) | high | 同一帧连续渲染 3 次，PNG 文件 SHA256 全部不同，据此判定『渲染不稳定』，并进一步推导出 Blender 缺陷、需要固化几何等错误结论。 | `docs.experience-summary` | resolved |
| [取消实时预览后，枚举属性没还原、数值属性却还原了](../问题记录/预览还原-枚举属性丢失.md) | high | 关掉实时预览后，光照/颜色等枚举属性停在预览状态，数值/布尔属性正常回退。 | `docs.architecture` | resolved |
| [关掉预览再打开，调好的外观又被重置了](../问题记录/预览记忆-保存顺序与优先级.md) | high | 用户在预览里调好外观，关掉再打开又回到出厂预设 0.3，两次调整都被冲掉。 | `docs.architecture` | resolved |
| [打开预览时套用预设，把用户的原始值永久覆盖了](../问题记录/预览预设-快照顺序.md) | high | 打开预览自动套预设后，关掉预览无法恢复用户原来的腔体值，原值被永久覆盖。 | `docs.architecture` | resolved |
| [定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次](../问题记录/定时器里unlink-link让视口粒子跳动.md) | high | 视口停在帧 86 不动，粒子仍每 0.5 秒跳一次；渲染或脚本强制求值却完全稳定。 | `docs.architecture`, `docs.experience-summary` | resolved |
| [换了 cavity 类型，预设值就跳回旧数字](../问题记录/腔体-两组系数预设.md) | medium | 从世界腔体切到屏幕腔体时，面板上的脊/谷系数跳回旧值，不是刚套用的预设值。 | `docs.architecture` | resolved |
| [面板 draw 里写场景属性，每次重绘刷一条 AttributeError](../问题记录/绘制上下文写ID.md) | medium | 打开预览仍开着的 .blend 后，面板每次重绘都刷 AttributeError: Writing to ID classes in this context is not allowed，状态也纠正不回来。 | `docs.architecture` | resolved |
| [无头测试断言浮点属性永远失败](../问题记录/无头测试-浮点断言.md) | medium | 无头测试给 RNA FLOAT 属性赋 0.4 后断言等于 0.4，稳定失败，实际读到 0.4000000059604645。 | `docs.architecture` | resolved |
| [无头 -b 模式下能不能测视口相关的功能](../问题记录/无头-视口可测性.md) | medium | 误以为 -b 下没有视口，把测试写成“预览时 _viewport_spaces() 返回空”，结果测试通过但什么都没验证。 | `docs.architecture` | resolved |
| [面板上的「抗锯齿」，别的参数能记住，它记住不了](../问题记录/外观参数-分散在两个Struct上.md) | medium | 抗锯齿调完关预览再开就回原值，其他 16 项外观都能记住；面板上看不出差别。 | `docs.architecture` | resolved |

## 全部页面

| id | 标题 | type | kind | status |
|---|---|---|---|---|
| `docs.architecture` | [架构说明 · 工作台快渲](../架构.md) | explanation | note | active |
| `docs.cherrivalier-guide` | [Cherrivalier 粒子控制台 · 使用方案](../Cherrivalier粒子控制台使用方案.md) | reference | note | active |
| `docs.experience-summary` | [经验总结 · Blender 插件失败模式与做法](../经验总结.md) | explanation | note | active |
| `docs.knowledge-summary` | [知识总结 · Blender 插件技术事实与不变量](../知识总结.md) | reference | note | active |
| `docs.release-paths` | [发布与升级路径](../发布与升级路径.md) | explanation | decision | active |
| `docs.repo-relations` | [仓库关系与第三方来源](../仓库关系与来源.md) | reference | note | active |
| `docs.tech-debt` | [技术债与重构计划 · workbench_quick_render](../技术债与重构计划.md) | explanation | report | active |
| `docs.usage-guide` | [插件使用指南](../使用指南.md) | tutorial | note | active |
| `pitfall.bl-info-blank-line` | [插件装好了，偏好设置里却找不到](../问题记录/插件扫描不到-bl_info空行.md) | explanation | pitfall | resolved |
| `pitfall.cavity-preset-groups` | [换了 cavity 类型，预设值就跳回旧数字](../问题记录/腔体-两组系数预设.md) | explanation | pitfall | resolved |
| `pitfall.draw-write-id` | [面板 draw 里写场景属性，每次重绘刷一条 AttributeError](../问题记录/绘制上下文写ID.md) | explanation | pitfall | resolved |
| `pitfall.driver-expression-reparse` | [改已存在驱动的 expression 后不重新解析，is_valid 停在 False、按 0 求值](../问题记录/驱动表达式改完不重新解析.md) | explanation | pitfall | resolved |
| `pitfall.headless-float-assert` | [无头测试断言浮点属性永远失败](../问题记录/无头测试-浮点断言.md) | explanation | pitfall | resolved |
| `pitfall.headless-viewport` | [无头 -b 模式下能不能测视口相关的功能](../问题记录/无头-视口可测性.md) | explanation | pitfall | resolved |
| `pitfall.multidirection-nearest-inverted` | [多方向「就近认主」比较与开关接反，更近的那股反而被丢弃](../问题记录/就近认主比较接反.md) | explanation | pitfall | resolved |
| `pitfall.objectinfo-space-mismatch` | [Object Info 用 ORIGINAL 而几何 Position 是局部坐标，整体平移后方向全错](../问题记录/ObjectInfo空间与局部坐标不一致.md) | explanation | pitfall | resolved |
| `pitfall.png-hash-render-stability` | [用 PNG 文件哈希判断渲染稳定性，导致一连串错误结论](../问题记录/PNG哈希误判渲染稳定性.md) | explanation | pitfall | resolved |
| `pitfall.preview-enum-restore` | [取消实时预览后，枚举属性没还原、数值属性却还原了](../问题记录/预览还原-枚举属性丢失.md) | explanation | pitfall | resolved |
| `pitfall.preview-restore-order` | [关掉预览再打开，调好的外观又被重置了](../问题记录/预览记忆-保存顺序与优先级.md) | explanation | pitfall | resolved |
| `pitfall.preview-snapshot-order` | [打开预览时套用预设，把用户的原始值永久覆盖了](../问题记录/预览预设-快照顺序.md) | explanation | pitfall | resolved |
| `pitfall.shading-antialiasing` | [面板上的「抗锯齿」，别的参数能记住，它记住不了](../问题记录/外观参数-分散在两个Struct上.md) | explanation | pitfall | resolved |
| `pitfall.timer-unlink-link-sim-cache` | [定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次](../问题记录/定时器里unlink-link让视口粒子跳动.md) | explanation | pitfall | resolved |
