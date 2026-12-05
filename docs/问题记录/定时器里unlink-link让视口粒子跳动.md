---
id: "pitfall.timer-unlink-link-sim-cache"
title: "定时器里 unlink/link 集合成员，让视口粒子每 0.5 秒跳一次"
summary: "幂等检查必须覆盖集合成员操作；即使 unlink 后 link 回原集合，也会让依赖图把模拟缓存标记脏。"
type: "explanation"
kind: "pitfall"
status: "resolved"
owner: "@simiely"
topics: ["development"]
source_type: "code"
source: "addons/cherrivalier_particle_panel.py"
last_reviewed: "2026-12-05"
symptom: "视口停在帧 86 不动，粒子仍每 0.5 秒跳一次；渲染或脚本强制求值却完全稳定。"
cause: "_damp_auto 定时器每 0.5s 调 ensure_migrations → ensure_force_field → _ensure_range_balls，后者无条件把两个可视化范围球 unlink 再 link，即使它们本就在目标集合。集合成员变动让 Simulation Zone 的缓存被标记 dirty、反复从头重算。"
detect: "逐段禁代码做控制变量：① 注销定时器 → 不跳；② 恢复定时器但只去掉 unlink/link → 不跳。两步即定位到具体代码行。"
avoid: "定时器和 load_post 里调用的函数必须真幂等：改集合成员前先判 `list(ob.users_collection) != [target]`；同源同目标就整体跳过。别假设『unlink 后 link 回原处=什么都没做』。"
recover: "在 unlink/link 外加 if 守卫；已在目标集合就不动。修复后连续调用两次集合成员不变，视口停止跳动。"
applies_to: ["docs.architecture", "docs.experience-summary"]
severity: "high"
scope: "version:5.3"
triggers:
  - "when_writing: 定时器或 load_post 里维护对象集合归属时"
  - "after_change: 视口模拟反复重算但脚本求值稳定时"
symptoms: ["视口停帧仍周期跳动", "模拟缓存反复失效", "脚本求值稳定但视口不稳"]
silence: "silent"
related: ["pitfall.png-hash-render-stability:see-also"]
---

# 问题：定时器里 unlink/link 让视口粒子跳

**TL;DR**：集合成员操作不是幂等的——`unlink` 再 `link` 回原集合，仍会让依赖图把模拟缓存标记脏。

## 现象

`Cherrivalier 粒子控制台` v2.5.11，Blender 5.3，视口停在帧 86：

- 粒子每 **0.5 秒**跳一次，节奏固定
- 通过 AI 桥做同帧渲染、全量粒子位置求值 5 次 → **完全一致**
- 缓存 0–200 帧完整，`needs_bake=False`，重新烘焙也无效

## 根因（代码位置）

`_damp_auto` 定时器（`first_interval=0.5, persistent=True`）每 0.5 秒调用：

```
_damp_auto → ensure_migrations → ensure_force_field → _ensure_range_balls
```

`_ensure_range_balls()` 原本无条件执行：

```python
if c is not None:
    for col in list(ob.users_collection):
        col.objects.unlink(ob)   # 即使 ob 已在 c 中
    c.objects.link(ob)
```

两个可视化范围球（`CTRL_风力范围` / `CTRL_径向范围`）挂在发射方向控制器下，
被粒子节点组的 `Object Info` 引用。每次 unlink/link 都改变集合成员关系，
依赖图据此把模拟缓存标记为脏 → Simulation Zone 从头重算 → 视口粒子跳。

**为什么桥侧测不到**：脚本强制求值走的是即时 depsgraph 求值，不体现"脏标记 →
下一帧重算"的时间维度；只有实时视口刷新才会显现。

## 定位方法（控制变量）

不要猜，逐段禁代码：

1. 注销 `_damp_auto` 定时器 → 用户观察：**不跳了**
2. 恢复定时器，只把 `_ensure_range_balls()` 的 unlink/link 去掉 → **不跳了**

两步确定到具体代码行。

## 修复

```python
if c is not None:
    # 已在目标集合且不在别处就别动
    if list(ob.users_collection) != [c]:
        for col in list(ob.users_collection):
            col.objects.unlink(ob)
        c.objects.link(ob)
```

判据：连续调用两次 `_ensure_range_balls()`，`ob.users_collection` 不变。

## 预防

- 周期性回调（timer / `load_post` / `depsgraph_update`）里维护对象归属，
  **先判后动**：`list(ob.users_collection) != [target]` 才操作。
- 别把"unlink 后 link 回原集合"当成无操作——成员关系变了，依赖图就会脏。
- 视口类"反复重算"问题，用"禁代码 + 真人观察"定位，别只靠脚本求值。
