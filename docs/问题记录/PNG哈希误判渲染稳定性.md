---
id: "pitfall.png-hash-render-stability"
title: "用 PNG 文件哈希判断渲染稳定性，导致一连串错误结论"
summary: "PNG 每次写入都带不同的元数据字节；哈希不同不代表像素不同。比较渲染结果必须解压 IDAT 比对原始像素。"
type: "explanation"
kind: "pitfall"
status: "resolved"
owner: "@simiely"
topics: ["development"]
source_type: "code"
source: "tests/test_guards.py"
last_reviewed: "2026-12-05"
symptom: "同一帧连续渲染 3 次，PNG 文件 SHA256 全部不同，据此判定『渲染不稳定』，并进一步推导出 Blender 缺陷、需要固化几何等错误结论。"
cause: "PNG 文件除像素外还含写入时间戳等元数据，每次渲染写文件字节必然不同；用文件哈希等于把元数据差异当成画面差异。"
detect: "比对文件大小——若大小一致而哈希不同，先怀疑元数据；解压 PNG 的 IDAT（zlib）拿到 filter 后原始行数据再逐字节比。"
avoid: "判断渲染/截图是否稳定，永远比对解码后的像素数组，或比对结构化特征（顶点位置哈希、实例数量），不要对容器文件做哈希。"
recover: "改用 zlib.decompress(IDAT) 后的 raw 数据比对：历史 20+ 组『不稳定』案例全部像素一致；真实 1920×1080/512 采样下 3 次渲染仅 1 字节差 1（GPU 浮点噪声）。"
applies_to: ["docs.experience-summary"]
severity: "high"
scope: "general"
triggers:
  - "when_writing: 判断同一帧多次渲染结果是否一致时"
  - "after_change: 用文件哈希做图像或截图对比时"
symptoms: ["同帧渲染哈希不同", "误判渲染不稳定", "得出一堆无法复现的结论"]
silence: "silent"
related: []
---

# 问题：PNG 哈希误判渲染稳定性

**TL;DR**：PNG 文件哈希不同 ≠ 画面不同。比像素，别比容器。

## 现象

诊断粒子跳动时，用桥在同一帧连续渲染 3 次：

```
RENDER 0 sha 1eae169b122d7c07
RENDER 1 sha f5d17b79529376fc
RENDER 2 sha 6e1c9b4f8bd3d525
```

据此判定"渲染期几何不稳定"，并一路推导出"Blender 5.3 Simulation Zone 渲染上下文
不读缓存"的"根因"，甚至准备把粒子固化成静态几何。

## 根因

PNG 文件里除了像素，还有写入时间等元数据。每次 `write_still` 都重新生成文件，
**文件字节必然不同**——即使像素完全相同。

## 验证

三张图文件大小都是 5568 字节。解压 IDAT：

```python
# 遍历 PNG chunk，收集 IDAT，zlib.decompress → 原始行数据
raw = zlib.decompress(idat)
all(v == raw for v in raws)  # True
```

对比所有历史测试（A_default 到 Z_static_false、烘焙前后、换引擎、关灯…）：
**全部像素一致**。此前所有"不稳定"结论作废。

真实设置（1920×1080 / Cycles GPU / 512 采样）连渲 3 次：
2 次完全一致，第 3 次只有 1 字节差 1（第 310 行）——正常浮点噪声。

## 预防

| 做法 | 判定 |
|---|---|
| `sha256(open(png,'rb').read())` | ❌ 错，包含元数据 |
| `zlib.decompress(IDAT)` 后逐字节比 | ✅ 正确 |
| 比对求值几何特征（位置哈希、实例数、顶点数） | ✅ 适合几何层 |
| 文件大小相同但哈希不同 | ⚠️ 先怀疑元数据，别急着下结论 |

## 附带教训

错误结论会层层放大：一个错误的判据 → "渲染不稳定" → "Blender 缺陷" →
"要固化几何"。**判据本身要先验证**，尤其当结论越来越"重大"时，回头查判据。

另：诊断脚本改了场景渲染设置（分辨率、采样）后必须恢复，否则后续"原始设置"
测试其实跑在临时设置上。
