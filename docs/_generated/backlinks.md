---
id: docs.generated.backlinks
title: 反向链接
summary: 从 related 与 pitfall 的 applies_to 自动派生的反向链接；勿手改。
type: reference
kind: index
status: active
owner: "@platform"
source_type: doc
source: schema/taxonomy.json
last_reviewed: 2026-11-11
related: []
---

# 反向链接

> 生成文件，勿手改。方向性关系只存一侧，本页是派生结果；对称关系按规范边去重。
> `applies_to` 是 pitfall 的专用字段，可指向页面 id 或技能 name；技能没有页面可链，故只出现在目标列。

| 目标 id / 技能 | 来源 id | 关系 | 来源页面 |
|---|---|---|---|
| `docs.architecture` | [插件装好了，偏好设置里却找不到](../问题记录/插件扫描不到-bl_info空行.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/插件扫描不到-bl_info空行.md` |
| `docs.architecture` | [换了 cavity 类型，预设值就跳回旧数字](../问题记录/腔体-两组系数预设.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/腔体-两组系数预设.md` |
| `docs.architecture` | [面板 draw 里写场景属性，每次重绘刷一条 AttributeError](../问题记录/绘制上下文写ID.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/绘制上下文写ID.md` |
| `docs.architecture` | [改已存在驱动的 expression 后不重新解析，is_valid 停在 False、按 0 求值](../问题记录/驱动表达式改完不重新解析.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/驱动表达式改完不重新解析.md` |
| `docs.architecture` | [无头测试断言浮点属性永远失败](../问题记录/无头测试-浮点断言.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/无头测试-浮点断言.md` |
| `docs.architecture` | [无头 -b 模式下能不能测视口相关的功能](../问题记录/无头-视口可测性.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/无头-视口可测性.md` |
| `docs.architecture` | [多方向「就近认主」比较与开关接反，更近的那股反而被丢弃](../问题记录/就近认主比较接反.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/就近认主比较接反.md` |
| `docs.architecture` | [Object Info 用 ORIGINAL 而几何 Position 是局部坐标，整体平移后方向全错](../问题记录/ObjectInfo空间与局部坐标不一致.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/ObjectInfo空间与局部坐标不一致.md` |
| `docs.architecture` | [取消实时预览后，枚举属性没还原、数值属性却还原了](../问题记录/预览还原-枚举属性丢失.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/预览还原-枚举属性丢失.md` |
| `docs.architecture` | [关掉预览再打开，调好的外观又被重置了](../问题记录/预览记忆-保存顺序与优先级.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/预览记忆-保存顺序与优先级.md` |
| `docs.architecture` | [打开预览时套用预设，把用户的原始值永久覆盖了](../问题记录/预览预设-快照顺序.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/预览预设-快照顺序.md` |
| `docs.architecture` | [面板上的「抗锯齿」，别的参数能记住，它记住不了](../问题记录/外观参数-分散在两个Struct上.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/外观参数-分散在两个Struct上.md` |
| `docs.architecture` | [定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次](../问题记录/定时器里unlink-link让视口粒子跳动.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/定时器里unlink-link让视口粒子跳动.md` |
| `docs.experience-summary` | [改已存在驱动的 expression 后不重新解析，is_valid 停在 False、按 0 求值](../问题记录/驱动表达式改完不重新解析.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/驱动表达式改完不重新解析.md` |
| `docs.experience-summary` | [多方向「就近认主」比较与开关接反，更近的那股反而被丢弃](../问题记录/就近认主比较接反.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/就近认主比较接反.md` |
| `docs.experience-summary` | [Object Info 用 ORIGINAL 而几何 Position 是局部坐标，整体平移后方向全错](../问题记录/ObjectInfo空间与局部坐标不一致.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/ObjectInfo空间与局部坐标不一致.md` |
| `docs.experience-summary` | [用 PNG 文件哈希判断渲染稳定性，导致一连串错误结论](../问题记录/PNG哈希误判渲染稳定性.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/PNG哈希误判渲染稳定性.md` |
| `docs.experience-summary` | [定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次](../问题记录/定时器里unlink-link让视口粒子跳动.md) | applies-to（反向：has-pitfall；来自 applies_to 字段） | `docs/问题记录/定时器里unlink-link让视口粒子跳动.md` |
| `docs.knowledge-summary` | [经验总结 · Blender 插件失败模式与做法](../经验总结.md) | see-also | `docs/经验总结.md` |
| `pitfall.driver-expression-reparse` | [多方向「就近认主」比较与开关接反，更近的那股反而被丢弃](../问题记录/就近认主比较接反.md) | see-also | `docs/问题记录/就近认主比较接反.md` |
| `pitfall.multidirection-nearest-inverted` | [Object Info 用 ORIGINAL 而几何 Position 是局部坐标，整体平移后方向全错](../问题记录/ObjectInfo空间与局部坐标不一致.md) | see-also | `docs/问题记录/ObjectInfo空间与局部坐标不一致.md` |
| `pitfall.png-hash-render-stability` | [定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次](../问题记录/定时器里unlink-link让视口粒子跳动.md) | see-also | `docs/问题记录/定时器里unlink-link让视口粒子跳动.md` |
| `pitfall.preview-restore-order` | [取消实时预览后，枚举属性没还原、数值属性却还原了](../问题记录/预览还原-枚举属性丢失.md) | see-also | `docs/问题记录/预览还原-枚举属性丢失.md` |
| `pitfall.preview-snapshot-order` | [关掉预览再打开，调好的外观又被重置了](../问题记录/预览记忆-保存顺序与优先级.md) | see-also | `docs/问题记录/预览记忆-保存顺序与优先级.md` |
| `pitfall.shading-antialiasing` | [换了 cavity 类型，预设值就跳回旧数字](../问题记录/腔体-两组系数预设.md) | see-also | `docs/问题记录/腔体-两组系数预设.md` |
| `pitfall.timer-unlink-link-sim-cache` | [改已存在驱动的 expression 后不重新解析，is_valid 停在 False、按 0 求值](../问题记录/驱动表达式改完不重新解析.md) | see-also | `docs/问题记录/驱动表达式改完不重新解析.md` |
