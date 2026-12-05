---
id: "pitfall.objectinfo-space-mismatch"
title: "Object Info 用 ORIGINAL 而几何 Position 是局部坐标，整体平移后方向全错"
summary: "几何节点的 Position 是载体局部空间；Object Info 用 ORIGINAL 给世界坐标。混用后平移载体即错位。"
type: "explanation"
kind: "pitfall"
status: "resolved"
owner: "@simiely"
topics: ["development"]
source_type: "code"
source: "addons/cherrivalier_particle_panel.py"
last_reviewed: "2026-12-05"
symptom: "把整个粒子系统（发射体/区域/方向空/载体/锚点）一起平移后，粒子飞向完全不同的方向；只平移一部分反而看着正常。"
cause: "几何节点里 `Position` 读的是修改器对象的局部空间；`Object Info` 设 `ORIGINAL` 返回世界坐标。两者相减算方向/距离时坐标系不一致，载体一移动就整体错位（实测帧 10 差 84%，帧 50 差 99%）。"
detect: "关掉初速度/随机/力，只留出生位置——平移差异为 0 说明出生正确；再只开初速度，差异立刻出现 ⇒ 定位到方向链的坐标系。"
avoid: "同一套节点里所有 Object Info 必须用同一个 transform_space；与几何 Position 配合时应统一 RELATIVE（相对载体），不要混 ORIGINAL。"
recover: "ensure_object_spaces() 把所有相关 Object Info 统一成 RELATIVE；新建方向空时也显式设 RELATIVE。修复后整体平移差异 0.00%。"
applies_to: ["docs.architecture", "docs.experience-summary"]
severity: "high"
scope: "version:5.3"
triggers:
  - "when_writing: 在几何节点里用 Object Info 的位置做方向或距离计算时"
  - "after_change: 整体移动粒子系统后方向/轨迹明显不是平移关系时"
symptoms: ["整体平移后粒子方向全变", "只移动部分对象反而正常", "方向随载体位置漂移"]
silence: "silent"
related: ["pitfall.multidirection-nearest-inverted:see-also"]
---

# 问题：Object Info 空间与几何 Position 不一致

**TL;DR**：`Position` 是**载体局部坐标**，`Object Info(ORIGINAL)` 是**世界坐标**。
混着用来算方向，载体一动就全错。

## 现象

把整个粒子系统（发射体、区域、两个方向空、锚点、载体）**一起平移** 12 单位：

- 期望：粒子跟着整体走，相对分布不变
- 实际：粒子飞向完全不同的方向（帧 10 有 84% 粒子位置不同，帧 50 有 99%）

奇怪的是：**只移动其中一个对象**时反而看着正常。

## 根因

几何节点里两个坐标来源不一致：

| 来源 | 坐标系 |
|---|---|
| `GeometryNodeInputPosition`（粒子位置）| **载体局部空间** |
| `Object Info` + `transform_space='RELATIVE'` | 相对载体 |
| `Object Info` + `transform_space='ORIGINAL'` | **世界空间** |

本工程当时是混的：

```
物体信息.001 (方向_1)   → RELATIVE
OI_方向锚点  (锚点)    → ORIGINAL   ← 混用
多向.OI.001  (方向_2)  → ORIGINAL
```

方向 = `normalize(方向_1.Location − 锚点.Location)`：
- 平移时 `RELATIVE` 那侧自动扣掉载体位移
- `ORIGINAL` 那侧不扣
- 差值多算/少算一份平移量 ⇒ 方向偏 ⇒ 速度偏 ⇒ 轨迹全变

更隐蔽的是**距离判断**：`DISTANCE(粒子局部位置, 方向空世界坐标)` —— 载体移动后
局部坐标不动、世界坐标变了 ⇒ 就近认主选错方向。

## 定位过程（逐层剥）

| 隔离手段 | 差异 |
|---|---|
| 断开噪波通道 | 99%（不是噪波）|
| 只移动发射体组 | 0%～2.9%（不是它）|
| 只移动方向组 | 99%（是它）|
| 速度全清零，只留出生 | **0%**（出生正确）|
| 只开初速度（方向）| **84%** ← 元凶 |
| 只开随机初速度 | 0% |
| 只开径向力 | 0% |

## 修复

```python
# ensure_object_spaces()
for n in ng.nodes:
    if n.bl_idname != 'GeometryNodeObjectInfo':
        continue
    if <是本系统的引用节点>:
        n.transform_space = 'RELATIVE'
```

并在新建方向空时显式设 `RELATIVE`（不能依赖 RNA 默认的 `ORIGINAL`）。

## 判据

- 整体平移（含所有方向空与锚点）后，粒子相对发射体的分布差异 **0.00%**
- 三股方向时同样 0.00%

## 教训

1. 几何节点里「位置」至少有三个坐标系：世界、载体局部、相对某物体。**混用必错**。
2. 这类 bug 只在**整体移动**时暴露；单点微调看起来一切正常。
3. 定位靠「逐项开启能力」：出生 → 初速度 → 随机 → 力，一层层测出谁引入差异。
