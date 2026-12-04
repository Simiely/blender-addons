"""Cherrivalier 粒子控制台 · 无头回归测试

用法
----
    blender -b --python tests/test_cherrivalier.py

结果同时打印并写入 `tests/_report_cherrivalier.txt`（自落盘，不依赖 shell 重定向）。

覆盖
----
初始化 → 对象/节点组/驱动数 → socket 校验 → 参数驱动 → 阻尼
→ 发射量缩放 → 速度系数任意值 → 发射模式 → 布局 → 跑帧求值 → 收尾清理

注意
----
- 全部在新建的空文件里跑（`read_homefile(use_empty=True)`），不动任何工程
- 断言值用二进制可精确表示的数（0.25/0.5/1.5），避免 float32 误差
"""

import os
import sys

import bpy

REPORT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_report_cherrivalier.txt")
_lines = []


def log(msg):
    print(msg)
    _lines.append(msg)


def check(name, cond, extra=""):
    tag = "  OK   " if cond else "  FAIL "
    log(tag + name + (("  |  " + str(extra)) if extra else ""))
    return bool(cond)


def run():
    import addon_utils
    import cherrivalier_particle_panel as m

    # 显式注册：不依赖"用户偏好里恰好启用了插件"（--factory-startup 下不会自动启用）
    m.register()

    fails = []

    # 干净环境
    bpy.ops.wm.read_homefile(use_empty=True)
    log("=== 1. 空场景基线 ===")
    if not check("node_group() 为 None", m.node_group() is None):
        fails.append("baseline")
    if not check("check_sockets 返回空", m.check_sockets() == []):
        fails.append("baseline")
    if not check("carrier() 为 None", m.carrier() is None):
        fails.append("baseline")

    log("=== 2. 一键初始化 ===")
    ok, msg = m.build_system()
    if not check("build_system 成功", ok, msg):
        fails.append("build")
        return fails
    created = [o.name for o in bpy.data.objects if o.name.startswith(("CTRL_", "CoreFX_", "GEO_"))]
    if not check("创建 6 个对象", len(created) == 6, created):
        fails.append("objects")
    if not check("无 .001 重名", not [n for n in created if ".001" in n]):
        fails.append("dup")
    if not check("4 个节点组", len(bpy.data.node_groups) == 4,
                 sorted(g.name for g in bpy.data.node_groups)):
        fails.append("ng")
    ng = m.node_group()
    drv = len(ng.animation_data.drivers) if ng and ng.animation_data else 0
    if not check("外层 12 条驱动", drv == 12, drv):
        fails.append("drivers")
    inner = bpy.data.node_groups.get(m.GROUP_INNER)
    sub = len(inner.animation_data.drivers) if inner and inner.animation_data else 0
    if not check("子组 1 条缩放驱动", sub == 1, sub):
        fails.append("scale_driver")
    if not check("重复初始化被拒", m.build_system()[0] is False):
        fails.append("idempotent")

    log("=== 3. socket 校验 ===")
    problems = m.check_sockets()
    if not check("无错位", problems == [], problems):
        fails.append("sockets")

    log("=== 4. 参数驱动生效 ===")
    c = m.ctrl()
    node = ng.nodes["简易粒子系统"]
    c["形状_密度"] = 200.0
    c.update_tag()
    bpy.context.view_layer.update()
    if not check("密度 200 -> socket 200", abs(node.inputs[3].default_value - 200.0) < 1e-4,
                 node.inputs[3].default_value):
        fails.append("driver")

    # v2.5.0：发射量随整体放慢缩放（密度驱动挂 scale 变量）
    dens_fc = [f for f in ng.animation_data.drivers
               if '简易粒子系统' in f.data_path and 'inputs[3].default_value' in f.data_path]
    if not check("密度驱动存在", bool(dens_fc)):
        fails.append("dens_fc")
    else:
        drv = dens_fc[0].driver
        if not check("密度驱动含 scale 变量", 'scale' in [v.name for v in drv.variables],
                     [v.name for v in drv.variables]):
            fails.append("emit_var")
        if not check("密度表达式 v * scale", drv.expression.strip() == 'v * scale', drv.expression):
            fails.append("emit_expr")
    c[m.SCALE_KEY] = 0.25
    c.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    if not check("系数0.25 -> 密度socket=50",
                 abs(node.inputs[3].default_value - 50.0) < 1e-4, node.inputs[3].default_value):
        fails.append("emit_scale")
    c[m.SCALE_KEY] = 1.0
    c.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()

    # v2.5.1：速度系数任意正数，操作符不再把 2% 夹成 5%
    rna_scale = bpy.ops.cpc.set_time_scale.get_rna_type().properties["scale"]
    if not check("操作符无 0.05 硬下限", rna_scale.hard_min < 0.001,
                 round(rna_scale.hard_min, 6)):
        fails.append("scale_min")
    if not check("操作符无 4.0 硬上限", rna_scale.hard_max > 10.0,
                 round(rna_scale.hard_max, 2)):
        fails.append("scale_max")
    bpy.ops.cpc.set_time_scale(scale=0.02)
    if not check("2% 按钮真正写 0.02", abs(c[m.SCALE_KEY] - 0.02) < 1e-6, c[m.SCALE_KEY]):
        fails.append("btn_2pct")
    bpy.ops.cpc.set_time_scale(scale=10.0)
    if not check("10 倍不被夹", abs(c[m.SCALE_KEY] - 10.0) < 1e-6, c[m.SCALE_KEY]):
        fails.append("btn_10x")
    before = c[m.SCALE_KEY]
    ok_neg, msg_neg = m.set_time_scale(-1.0)
    if not check("非正数被拒且属性不变",
                 (not ok_neg) and c[m.SCALE_KEY] == before, msg_neg):
        fails.append("nonpositive")
    ok_zero, msg_zero = m.set_time_scale(0.0)
    if not check("0 被拒且属性不变",
                 (not ok_zero) and c[m.SCALE_KEY] == before, msg_zero):
        fails.append("zero")
    ui = c.id_properties_ui(m.SCALE_KEY).as_dict()
    if not check("速度滑块 UI 元数据已迁移",
                 ui.get("soft_max") == 4.0 and ui.get("precision") == m.SCALE_UI["precision"]
                 and ui.get("min", 1e9) <= 2e-6
                 and abs(float(ui.get("default", 0.0)) - 1.0) < 1e-6, ui):
        fails.append("scale_ui")
    if not check("面板数值精度最多 2 位", m.SCALE_UI["precision"] <= 2,
                 m.SCALE_UI["precision"]):
        fails.append("precision")
    bpy.ops.cpc.set_time_scale(scale=1.0)

    log("=== 5. 阻尼 ===")
    c["运动_空气阻力"] = 10.0
    m.apply_damping()
    sock = m.socket_of("空气阻力")
    if not check("面板 10 -> socket 0.0005", abs(sock.default_value - 0.0005) < 1e-9,
                 sock.default_value):
        fails.append("damp")
    # 不硬编码具体帧数：按当前标定公式验证，改标定不会假失败
    expect = 0.7 / m.damp_k()
    if not check("帧数估算 = 0.7/k", abs(m.damp_frames() - expect) < 1e-6,
                 round(m.damp_frames(), 1)):
        fails.append("damp_frames")
    c["运动_空气阻力"] = 0.0
    m.apply_damping()

    log("=== 6. 发射模式 / 布局 ===")
    em = m.socket_of(m.EMIT_SOCKET)
    vol = m.socket_of(m.VOL_SOCKET)
    if check("体积发射写入", "FINISHED" in bpy.ops.cpc.set_emit_mode(mode="VOLUME")):
        if not check("体积: emit=True vol=True",
                     bool(em.default_value) is True and bool(vol.default_value) is True):
            fails.append("emit_volume")
    if check("表面发射写入", "FINISHED" in bpy.ops.cpc.set_emit_mode(mode="SURFACE")):
        if not check("表面: emit=True vol=False",
                     bool(em.default_value) is True and bool(vol.default_value) is False):
            fails.append("emit_surface")
    if not check("布局切换", "FINISHED" in bpy.ops.cpc.set_layout(two_col=False)
                 and "FINISHED" in bpy.ops.cpc.set_layout(two_col=True)):
        fails.append("layout")

    log("=== 7. 求值 ===")
    sc = bpy.context.scene
    sc.frame_set(0)
    bpy.context.view_layer.update()
    for f in range(1, 31):
        sc.frame_set(f)
        bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    ob = bpy.data.objects[m.CARRIER_NAME]
    n = sum(1 for i in dg.object_instances
            if i.is_instance and i.parent and i.parent.original == ob)
    if not check("30 帧有粒子", n > 10000, n):
        fails.append("eval")

    # v2.5.0：慢放时发射量同步减少，粒子不堆积
    def _count(scale):
        c[m.SCALE_KEY] = scale
        c.update_tag(refresh={'DATA'})
        sc.frame_set(0)
        bpy.context.view_layer.update()
        for f in range(1, 31):
            sc.frame_set(f)
            bpy.context.view_layer.update()
        dg2 = bpy.context.evaluated_depsgraph_get()
        dg2.update()
        return sum(1 for i in dg2.object_instances
                   if i.is_instance and i.parent and i.parent.original == ob)

    n_slow = _count(0.1)
    ratio = n_slow / n if n else 0
    if not check("0.1 档粒子数约为 1/10", 0.06 < ratio < 0.15,
                 "%.3f (%d/%d)" % (ratio, n_slow, n)):
        fails.append("emit_count")
    c[m.SCALE_KEY] = 1.0
    c.update_tag(refresh={'DATA'})

    log("=== 8. 面板绘制（假 layout 冒烟）===")
    class _Op:
        name = ""
        kind = ""
        value = 0.0
        slot = ""
        two_col = True
        mode = ""

    class _L:
        def __getattr__(self, k):
            return lambda *a, **kw: _L()

        def split(self, factor=0.5, align=False):
            return _L()

        def box(self):
            return _L()

        def column(self, align=False):
            return _L()

        def row(self, align=True):
            return _L()

        def progress(self, **kw):
            return None

        def operator(self, *a, **kw):
            return _Op()

        def menu(self, *a, **kw):
            return _L()

    class _D:
        layout = _L()

    bad = 0
    for nm in (m.CTRL_NAME, m.EMITTER, m.REGION, m.DIRECTION, m.CARRIER_NAME):
        bpy.context.view_layer.objects.active = bpy.data.objects[nm]
        for pn in ("CPC_PT_add", "CPC_PT_params"):
            try:
                getattr(bpy.types, pn).draw(_D(), bpy.context)
            except Exception as ex:
                bad += 1
                log("    draw 异常 %s / %s: %s" % (nm, pn, ex))
    if not check("10 次绘制无异常", bad == 0):
        fails.append("draw")

    log("=== 9. 清理 ===")
    try:
        m.clear_cache()
        check("清缓存", True)
    except Exception as ex:
        check("清缓存", False, ex)
        fails.append("clear")

    return fails


def main():
    try:
        fails = run()
    except Exception as ex:
        import traceback
        traceback.print_exc()
        _lines.append("EXCEPTION: %s" % ex)
        fails = ["exception"]

    log("")
    log("结果: %s" % ("全部通过" if not fails else "失败 %d 项 %s" % (len(fails), fails)))
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(_lines))
    print("报告已写入 %s" % REPORT)
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
