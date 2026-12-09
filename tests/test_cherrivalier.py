"""Cherrivalier 粒子控制台 · 无头回归测试

用法
----
    blender -b --python tests/test_cherrivalier.py

结果同时打印并写入 `tests/_report_cherrivalier.txt`（自落盘，不依赖 shell 重定向）。

覆盖
----
初始化 → 对象/节点组/驱动数 → socket 校验 → 参数驱动 → 阻尼
→ 发射量缩放 → 速度系数任意值 → 发射模式 → 布局 → 跑帧求值
→ 边界内收/噪波（结构 + 驱动 + 粒子数）→ 力场风力/径向力（结构 + 弧线定量）
→ 收尾清理

注意
----
- 全部在新建的空文件里跑（`read_homefile(use_empty=True)`），不动任何工程
- 断言值用二进制可精确表示的数（0.25/0.5/1.5），避免 float32 误差
"""

import os
import shutil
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
    if not check("创建 7 个对象", len(created) == 7, created):
        fails.append("objects")
    if not check("含两个范围可视化球",
                 m.RANGE_WIND_NAME in created and m.RANGE_RADIAL_NAME in created):
        fails.append("range_balls")
    if not check("无 .001 重名", not [n for n in created if ".001" in n]):
        fails.append("dup")
    if not check("4 个节点组", len(bpy.data.node_groups) == 4,
                 sorted(g.name for g in bpy.data.node_groups)):
        fails.append("ng")
    ng = m.node_group()
    drv = len(ng.animation_data.drivers) if ng and ng.animation_data else 0
    if not check("外层 21 条驱动", drv == 21, drv):
        fails.append("drivers")
    inner = bpy.data.node_groups.get(m.GROUP_INNER)
    sub = len(inner.animation_data.drivers) if inner and inner.animation_data else 0
    if not check("子组 1 条缩放驱动", sub == 1, sub):
        fails.append("scale_driver")
    if not check("重复初始化被拒", m.build_system()[0] is False):
        fails.append("idempotent")

    # 后面所有定量测试的前提都是「初速度水平」：方向原点现在是发射体，
    # 而新建方向空默认在 +Z，垂直初速度会让力场弧线、边界粒子数的基线全变。
    # 只挪 0.01 米：方向归一化后就是纯 +X，而力场中心仍贴着发射体
    #（风半径 2.0，挪远了粒子一出生就在力场外，弧线测不出来）。
    d0 = m._direction_objects()[0]
    em0 = ng.nodes["物体信息"].inputs["Object"].default_value
    t0 = em0.matrix_world.translation
    d0.matrix_world.translation = (t0.x + 0.01, t0.y, t0.z)
    m.ensure_multi_direction()
    m.clear_cache()

    log("=== 3. socket 校验 ===")
    problems = m.check_sockets()
    if not check("无错位", problems == [], problems):
        fails.append("sockets")

    log("=== 4. 参数驱动生效 ===")
    c = m.ctrl()
    p = m.params()
    node = ng.nodes["简易粒子系统"]
    p["形状_密度"] = 200.0
    p.update_tag()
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
    p[m.SCALE_KEY] = 0.25
    p.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    if not check("系数0.25 -> 密度socket=50",
                 abs(node.inputs[3].default_value - 50.0) < 1e-4, node.inputs[3].default_value):
        fails.append("emit_scale")
    p[m.SCALE_KEY] = 1.0
    p.update_tag(refresh={'DATA'})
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
    if not check("2% 按钮真正写 0.02", abs(p[m.SCALE_KEY] - 0.02) < 1e-6, p[m.SCALE_KEY]):
        fails.append("btn_2pct")
    bpy.ops.cpc.set_time_scale(scale=10.0)
    if not check("10 倍不被夹", abs(p[m.SCALE_KEY] - 10.0) < 1e-6, p[m.SCALE_KEY]):
        fails.append("btn_10x")
    before = p[m.SCALE_KEY]
    ok_neg, msg_neg = m.set_time_scale(-1.0)
    if not check("非正数被拒且属性不变",
                 (not ok_neg) and p[m.SCALE_KEY] == before, msg_neg):
        fails.append("nonpositive")
    ok_zero, msg_zero = m.set_time_scale(0.0)
    if not check("0 被拒且属性不变",
                 (not ok_zero) and p[m.SCALE_KEY] == before, msg_zero):
        fails.append("zero")
    ui = p.id_properties_ui(m.SCALE_KEY).as_dict()
    if not check("速度滑块 UI 元数据已迁移",
                 ui.get("soft_max") == 4.0 and ui.get("precision") == m.SCALE_UI["precision"]
                 and ui.get("min", 1e9) <= 2e-6
                 and abs(float(ui.get("default", 0.0)) - 1.0) < 1e-6, ui):
        fails.append("scale_ui")
    if not check("面板数值精度 3 位小数", m.SCALE_UI["precision"] == 3,
                 m.SCALE_UI["precision"]):
        fails.append("precision")
    bpy.ops.cpc.set_time_scale(scale=1.0)

    log("=== 5. 阻尼 ===")
    p["运动_空气阻力"] = 10.0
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
    p["运动_空气阻力"] = 0.0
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
    if not check("30 帧有粒子", n > 3000, n):
        fails.append("eval")

    # v2.5.0：慢放时发射量同步减少，粒子不堆积
    def _count(scale):
        p[m.SCALE_KEY] = scale
        p.update_tag(refresh={'DATA'})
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
    p[m.SCALE_KEY] = 1.0
    p.update_tag(refresh={'DATA'})

    log("=== 7.5 边界内收 / 噪波（v2.5.4）===")
    bkeys = (m.INWARD_KEY, m.NOISE_AMP_KEY, m.NOISE_SCALE_KEY)
    if not check("三个新参数默认 0/0/5",
                 all(k in p.keys() for k in bkeys)
                 and [p[k] for k in bkeys] == [0.0, 0.0, 5.0],
                 [p.get(k) for k in bkeys]):
        fails.append("bnd_props")
    for k in bkeys:
        u = p.id_properties_ui(k).as_dict()
        if not check("UI 元数据 %s" % k,
                     u.get("precision") == 1 and u.get("max") == m.BOUNDARY_UI[k]["max"],
                     u.get("max")):
            fails.append("bnd_ui")
    missing = [x for x in m.BOUNDARY_NODES if x not in ng.nodes]
    if not check("7 个边界节点齐全", not missing, missing):
        fails.append("bnd_nodes")
        return fails
    ops = {"噪波展宽": "MULTIPLY", "噪波中心": "SUBTRACT", "噪波加权": "MULTIPLY",
           "内收合成": "ADD", "内收距离": "MULTIPLY", "边界距离": "ADD"}
    if not check("噪波节点类型 / 运算正确",
                 ng.nodes["噪波纹理"].bl_idname == "ShaderNodeTexNoise"
                 and ng.nodes["噪波纹理"].noise_dimensions == '3D'
                 and all(ng.nodes[k].operation == v for k, v in ops.items())):
        fails.append("bnd_ops")
    fade = ng.nodes["区域淡出"]
    if not check("区域淡出 Value 改接 边界距离",
                 len(fade.inputs[0].links) == 1
                 and fade.inputs[0].links[0].from_node.name == "边界距离"):
        fails.append("bnd_rewire")
    if not check("噪波由粒子位置驱动",
                 ng.nodes["噪波纹理"].inputs[0].links
                 and ng.nodes["噪波纹理"].inputs[0].links[0].from_node.name == "粒子位置"):
        fails.append("bnd_pos")
    if not check("内收/噪波按杀死距离归一化",
                 ng.nodes["内收距离"].inputs[1].links
                 and ng.nodes["内收距离"].inputs[1].links[0].from_node.name == "杀死距离"):
        fails.append("bnd_norm")
    by_path = {f.data_path: f.driver.expression for f in ng.animation_data.drivers}
    want = dict((s[1], s[3]) for s in m.BOUNDARY_DRIVER_SPECS)
    if not check("3 条新驱动齐全且表达式正确",
                 all(by_path.get(p) == e for p, e in want.items()),
                 {p: by_path.get(p) for p in want}):
        fails.append("bnd_drivers")

    p[m.INWARD_KEY] = 60.0
    p[m.NOISE_AMP_KEY] = 40.0
    p[m.NOISE_SCALE_KEY] = 12.5
    p.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    for label, node, idx, expect in (
            ("噪波强度 40% -> socket 0.4", "噪波加权", 1, 0.4),
            ("噪波缩放 12.5 -> Scale", "噪波纹理", 2, 12.5)):
        got = ng.nodes[node].inputs[idx].default_value
        if not check(label, abs(got - expect) < 1e-4, got):
            fails.append("bnd_driver_value")
    # v2.5.13 起内收改由「内收系数」的 Value 输出承载（内收合成.inputs[1] 已被连线接管）
    got = ng.nodes["内收系数"].outputs[0].default_value
    if not check("内收 60% -> 内收系数 0.6", abs(got - 0.6) < 1e-4, got):
        fails.append("bnd_driver_value")
    n_nodes, n_drv = len(ng.nodes), len(ng.animation_data.drivers)
    m.ensure_boundary_noise()
    if not check("迁移幂等：不重复加节点/驱动",
                 len(ng.nodes) == n_nodes and len(ng.animation_data.drivers) == n_drv):
        fails.append("bnd_idempotent")

    # 定量用与前期实测一致的 k=5 / 100 帧场景：此时加大杀死强度已经饱和，
    # 正好能验证「内收 / 噪波还能继续多杀」。同时量实例尺寸，因为内收的主要
    # 可见效果是让粒子按 1-u 淡出变小（实例数要到 u≈98 才陡降）。
    # 初速度归零：边界测试关心的是「区域内缓慢扩散」的基线，水平喷射会在
    # 100 帧内从侧壁冲出去，粒子数被运动而非裁切决定。
    p["运动_初速度"] = 0.0
    p["边界_杀死强度"] = 5.0
    p.update_tag(refresh={'DATA'})

    def _bmeasure(u, a, ns, frames=100):
        p[m.INWARD_KEY] = u
        p[m.NOISE_AMP_KEY] = a
        p[m.NOISE_SCALE_KEY] = ns
        p.update_tag(refresh={'DATA'})
        m.clear_cache()
        sc.frame_set(0)
        bpy.context.view_layer.update()
        for f in range(1, frames + 1):
            sc.frame_set(f)
            bpy.context.view_layer.update()
        dg3 = bpy.context.evaluated_depsgraph_get()
        dg3.update()
        # 实例句柄出了迭代器就失效，必须在同一个循环里取 scale
        total, ssum = 0, 0.0
        for i in dg3.object_instances:
            if i.is_instance and i.parent and i.parent.original == ob:
                total += 1
                ssum += i.matrix_world.to_scale()[0]
        return total, (ssum / total if total else 0.0)

    n_base, s_base = _bmeasure(0.0, 0.0, 5.0)
    n_in, s_in = _bmeasure(60.0, 0.0, 5.0)
    n_all, s_all = _bmeasure(100.0, 0.0, 5.0)
    n_noise, s_noise = _bmeasure(60.0, 100.0, 5.0)
    log("    实例数: 原状=%d 内收60=%d 内收100=%d 内收60+噪波100=%d"
        % (n_base, n_in, n_all, n_noise))
    log("    平均尺寸: 原状=%.6f 内收60=%.6f 噪波=%.6f"
        % (s_base, s_in, s_noise))
    if not check("默认值仍是原版行为（有粒子）", n_base > 10000, n_base):
        fails.append("bnd_base")
    if not check("杀死强度饱和后内收 60 仍能多杀", n_in < n_base, n_in):
        fails.append("bnd_inward")
    if not check("内收 60 使区内粒子淡出变小",
                 s_base > 0 and s_in < s_base * 0.6, "%.6f/%.6f" % (s_in, s_base)):
        fails.append("bnd_fade")
    if not check("向内收 100 全部杀死", n_all < n_base * 0.02, n_all):
        fails.append("bnd_all")
    if not check("噪波强度确实改变边界结果", abs(n_noise - n_in) > 10,
                 abs(n_noise - n_in)):
        fails.append("bnd_noise")
    p["边界_杀死强度"] = 1.22
    p[m.INWARD_KEY] = 0.0
    p[m.NOISE_AMP_KEY] = 0.0
    p[m.NOISE_SCALE_KEY] = 5.0
    p["运动_初速度"] = 1.0     # 恢复水平喷射，供后面的力场弧线测试用
    p.update_tag(refresh={'DATA'})

    log("=== 7.6 力场：风力 + 径向力（v2.5.5）===")
    fkeys = m.FORCE_KEYS
    if not check("四个力场参数默认 0/0/2/2",
                 all(k in p.keys() for k in fkeys)
                 and [p[k] for k in fkeys] == [0.0, 2.0, 0.0, 2.0],
                 [p.get(k) for k in fkeys]):
        fails.append("force_props")
    for k in fkeys:
        u = p.id_properties_ui(k).as_dict()
        if not check("UI 元数据 %s" % k,
                     u.get("precision") == 1 and u.get("max") == m.FORCE_UI[k]["max"],
                     u.get("max")):
            fails.append("force_ui")
    miss = [x for x in m.FORCE_NODES if x not in ng.nodes]
    if not check("11 个力场节点齐全", not miss, miss):
        fails.append("force_nodes")
        return fails
    fops = {"风向": None, "风力幅度": "MULTIPLY", "风力": "SCALE",
            "力径向": "SUBTRACT", "力距离": "LENGTH", "径向单位": "NORMALIZE",
            "径向幅度": "MULTIPLY", "径向力": "SCALE", "力合成": "ADD"}
    ok_ops = all((ng.nodes[k].operation == v) if v else
                 (ng.nodes[k].bl_idname == "FunctionNodeRotateVector")
                 for k, v in fops.items())
    if not check("力场节点类型 / 运算正确", ok_ops):
        fails.append("force_ops")
    grp = ng.nodes[m.GROUP_NODE]
    acc = next((s for s in grp.inputs if s.name == "加速度矢量（累积）"), None)
    if not check("力合成接到 加速度矢量（累积）",
                 acc is not None and len(acc.links) == 1
                 and acc.links[0].from_node.name == "力合成"):
        fails.append("force_hook")
    if not check("风向取发射方向物体的旋转",
                 ng.nodes["风向"].inputs[1].links
                 and ng.nodes["风向"].inputs[1].links[0].from_node.name == m.NODE_DIRECTION):
        fails.append("force_wind_dir")
    if not check("径向中心取发射方向物体的位置",
                 ng.nodes["力径向"].inputs[1].links
                 and ng.nodes["力径向"].inputs[1].links[0].from_node.name == m.NODE_DIRECTION):
        fails.append("force_center")
    fby_path = {f.data_path: f.driver.expression for f in ng.animation_data.drivers}
    fwant = dict((s[1], s[3]) for s in m.FORCE_DRIVER_SPECS)
    if not check("4 条力场驱动齐全",
                 all(fby_path.get(p) == e for p, e in fwant.items()),
                 {p: fby_path.get(p) for p in fwant}):
        fails.append("force_drivers")

    p[m.WIND_KEY] = 3.5
    p[m.WIND_RANGE_KEY] = 7.5
    p[m.RADIAL_KEY] = -2.5
    p[m.RADIAL_RANGE_KEY] = 4.5
    p.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    for label, node, idx, expect in (
            ("风力 3.5 -> 幅度 socket 3.5", "风力幅度", 0, 3.5),
            ("风力范围 7.5 -> FromMax", "风衰减", 2, 7.5),
            ("径向力 -2.5 -> 幅度 socket -2.5", "径向幅度", 0, -2.5),
            ("径向范围 4.5 -> FromMax", "径向衰减", 2, 4.5)):
        got = ng.nodes[node].inputs[idx].default_value
        if not check(label, abs(got - expect) < 1e-4, got):
            fails.append("force_driver_value")

    # 影响范围可视化：两个线框球，半径跟随范围参数
    pdir = m._direction_objects()[0]
    for bname, rkey in ((m.RANGE_WIND_NAME, m.WIND_RANGE_KEY),
                        (m.RANGE_RADIAL_NAME, m.RADIAL_RANGE_KEY)):
        b = bpy.data.objects.get(bname)
        if not check("%s 存在且是球形 Empty" % bname,
                     b is not None and b.type == 'EMPTY'
                     and b.empty_display_type == 'SPHERE', b and b.empty_display_type):
            fails.append("range_ball")
            continue
        if not check("%s 挂在 %s 下" % (bname, m.DIRECTION), b.parent is pdir,
                     b.parent.name if b.parent else None):
            fails.append("range_parent")
        d = None
        if b.animation_data:
            for f in b.animation_data.drivers:
                if 'empty_display_size' in f.data_path:
                    d = f.driver
        okd = bool(d and d.expression.strip() == 'v' and len(d.variables) == 1
                   and d.variables[0].targets[0].id == p
                   and d.variables[0].targets[0].data_path == '["%s"]' % rkey)
        if not check("%s 半径驱动到 %s" % (bname, rkey), okd,
                     d.expression if d else "缺失"):
            fails.append("range_driver")
    p[m.WIND_RANGE_KEY] = 6.5
    p.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    got = bpy.data.objects[m.RANGE_WIND_NAME].empty_display_size
    if not check("风力范围 6.5 -> 球半径 6.5", abs(got - 6.5) < 1e-4, got):
        fails.append("range_live")
    p[m.WIND_RANGE_KEY] = 2.0
    p.update_tag(refresh={'DATA'})

    nf, df = len(ng.nodes), len(ng.animation_data.drivers)
    m.ensure_force_field()
    if not check("力场迁移幂等",
                 len(ng.nodes) == nf and len(ng.animation_data.drivers) == df
                 and len([o for o in bpy.data.objects if o.name in m.RANGE_NAMES]) == 2):
        fails.append("force_idempotent")

    # 定量：风向 = 发射方向物体旋转的 +Z（默认即世界 +Z），与水平初速度垂直
    # ⇒ 打开风力后 meanZ 必然偏离线性（二阶差分显著非零），这就是弧线
    center = m._direction_objects()[0].location.copy()

    def _fmeasure(wind, radial, frames=(5, 10, 15, 20, 25, 30)):
        p[m.WIND_KEY] = wind
        p[m.RADIAL_KEY] = radial
        p.update_tag(refresh={'DATA'})
        m.clear_cache()
        sc.frame_set(0)
        bpy.context.view_layer.update()
        rows = []
        for f in range(1, frames[-1] + 1):
            sc.frame_set(f)
            bpy.context.view_layer.update()
            if f not in frames:
                continue
            dg4 = bpy.context.evaluated_depsgraph_get()
            dg4.update()
            n = sz = sd = 0.0
            for i in dg4.object_instances:
                if i.is_instance and i.parent and i.parent.original == ob:
                    t = i.matrix_world.translation
                    sz += t.z
                    sd += (t - center).length
                    n += 1
            rows.append((f, sz / n if n else 0.0, sd / n if n else 0.0))
        return rows

    def _second(vals):
        d1 = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
        return [d1[i + 1] - d1[i] for i in range(len(d1) - 1)]

    base = _fmeasure(0.0, 0.0)
    windy = _fmeasure(3.0, 0.0)
    z0 = [r[1] for r in base]
    z1 = [r[1] for r in windy]
    d2_0 = _second(z0)
    d2_1 = _second(z1)
    log("    meanZ 原状=%s" % [round(v, 4) for v in z0])
    log("    meanZ 风力3=%s" % [round(v, 4) for v in z1])
    log("    二阶差分 原状=%s 风力3=%s"
        % ([round(v, 5) for v in d2_0], [round(v, 5) for v in d2_1]))
    lin0 = sum(abs(x) for x in d2_0)
    lin1 = sum(abs(x) for x in d2_1)
    if not check("原状轨迹是直线（二阶差分≈0）", lin0 < 0.01, round(lin0, 5)):
        fails.append("force_base_line")
    if not check("风力让轨迹弯成弧线（二阶差分显著）",
                 lin1 > 0.02 and lin1 > lin0 * 5, "%.5f vs %.5f" % (lin1, lin0)):
        fails.append("force_arc")

    radial = _fmeasure(0.0, 3.0)
    d0 = base[-1][2]
    d2 = radial[-1][2]
    log("    距中心平均距离 原状=%.4f 径向力3=%.4f" % (d0, d2))
    if not check("径向力把粒子推离中心", d2 > d0 * 1.02, "%.4f -> %.4f" % (d0, d2)):
        fails.append("force_radial")

    for k in fkeys:
        p[k] = m.FORCE_UI[k]["default"]
    p.update_tag(refresh={'DATA'})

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
    for nm in ([m.CTRL_NAME, m.EMITTER, m.REGION,
                m._direction_objects()[0].name, m.CARRIER_NAME] + list(m.RANGE_NAMES)):
        bpy.context.view_layer.objects.active = bpy.data.objects[nm]
        for pn in ("CPC_PT_add", "CPC_PT_params"):
            try:
                getattr(bpy.types, pn).draw(_D(), bpy.context)
            except Exception as ex:
                bad += 1
                log("    draw 异常 %s / %s: %s" % (nm, pn, ex))
    if not check("14 次绘制无异常", bad == 0):
        fails.append("draw")

    # 8.5 页面归属回归：断言每个页面画的是自己那组参数。
    # v2.5.5 往 GROUPS 末尾追加「力场」后，_page_region 的 GROUPS[-1] 指到了力场，
    # 显示区域页的杀死强度/噪波被顶掉（v2.5.7 修）。这里直接抓 prop() 的 text。
    if not check("0.5 秒定时器不再跑迁移",
                 "ensure_migrations" not in m._damp_auto.__code__.co_names,
                 m._damp_auto.__code__.co_names):
        fails.append("timer_migration")

    log("=== 8.5 页面归属回归 ===")

    class _R:
        def __init__(self, sink):
            self.sink = sink

        def __getattr__(self, k):
            if k == "prop":
                def _prop(*a, **kw):
                    self.sink.append(str(kw.get("text", "")))
                    return _R(self.sink)
                return _prop
            return lambda *a, **kw: _R(self.sink)

        def split(self, factor=0.5, align=False):
            return _R(self.sink)

        def box(self):
            return _R(self.sink)

        def column(self, align=False):
            return _R(self.sink)

        def row(self, align=True):
            return _R(self.sink)

        def progress(self, **kw):
            return None

        def operator(self, *a, **kw):
            return _R(self.sink)

        def menu(self, *a, **kw):
            return _R(self.sink)

    class _DR:
        def __init__(self, sink):
            self.layout = _R(sink)

    def _page_texts(ob_name):
        sink = []
        bpy.context.view_layer.objects.active = bpy.data.objects[ob_name]
        try:
            bpy.types.CPC_PT_params.draw(_DR(sink), bpy.context)
        except Exception as ex:
            log("    draw 异常 %s: %s" % (ob_name, ex))
            sink.append("__EXCEPTION__")
        return sink

    region_txt = _page_texts(m.REGION)
    dir_txt = _page_texts(m._direction_objects()[0].name)
    log("    显示区域页: %s" % region_txt)
    log("    发射方向页: %s" % dir_txt)
    for label in ("杀死强度", "向内收", "噪波强度", "噪波缩放"):
        if not check("显示区域页含「%s」" % label, label in region_txt):
            fails.append("ui_region")
    for label in ("风力", "风力范围", "径向力", "径向范围"):
        if not check("发射方向页含「%s」" % label, label in dir_txt):
            fails.append("ui_dir")
    if not check("显示区域页不混入力场参数",
                 not any(x in region_txt for x in ("风力", "径向力"))):
        fails.append("ui_leak")
    if not check("发射方向页不混入边界参数",
                 not any(x in dir_txt for x in ("杀死强度", "噪波强度"))):
        fails.append("ui_leak2")

    log("=== 8.6 多发射方向（v2.5.9）===")
    objs = m._direction_objects()
    if not check("默认只有一股方向", len(objs) == 1, [o.name for o in objs]):
        fails.append("mdir_base")
    scale_node = ng.nodes["矢量运算.002"]
    if not check("单股时走原始接法",
                 scale_node.inputs[0].links
                 and scale_node.inputs[0].links[0].from_node.name == "矢量运算.001"):
        fails.append("mdir_single")

    def _mdir_count():
        """返回 (粒子数, X 均值)。X 均值是"方向是否分头走"的稳健判据：
        单股方向让粒子整体朝一侧漂（均值明显偏离 0），对半分则相互抵消回 0。
        位置标准差不行 —— 发射盘自身宽度（≈1.6）会淹没速度带来的位移（≈0.3）。"""
        c.update_tag(refresh={'DATA'})
        m.clear_cache()
        sc.frame_set(0)
        bpy.context.view_layer.update()
        for f in range(1, 16):
            sc.frame_set(f)
            bpy.context.view_layer.update()
        dg5 = bpy.context.evaluated_depsgraph_get()
        dg5.update()
        sx = n = 0.0
        for i in dg5.object_instances:
            if i.is_instance and i.parent and i.parent.original == ob:
                sx += i.matrix_world.translation.x
                n += 1
        return int(n), (sx / n if n else 0.0)

    # 方向 = normalize(空位置 − 锚点)。把两个空摆在锚点两侧、同 Y/Z
    # ⇒ 两股方向就是纯 ±X，且势力分界正好落在发射盘中心，对半分最干净。
    main_dir_ob = m._direction_objects()[0]
    old_loc = main_dir_ob.location.copy()
    main_dir_ob.location = (-3.09, 0.83, -6.6)
    n1c, mx1 = _mdir_count()
    dup = bpy.data.objects.new(m.DIRECTION + ".001", None)
    dup.empty_display_type = 'ARROWS'
    dup.location = (2.91, 0.83, -6.6)
    bpy.context.scene.collection.objects.link(dup)
    dup.parent = main_dir_ob.parent   # 真实 Shift+D 会保留父级；根外方向已不再生效
    m.ensure_multi_direction()
    objs2 = m._direction_objects()
    if not check("复制后识别为 2 股", len(objs2) == 2, [o.name for o in objs2]):
        fails.append("mdir_two")
    src = (scale_node.inputs[0].links[0].from_node.name
           if scale_node.inputs[0].links else "-")
    if not check("2 股时改接就近选择链", src.startswith("多向.选择"), src):
        fails.append("mdir_chain")
    if not check("每股都有独立的 ObjectInfo",
                 ng.nodes.get("多向.OI.001") is not None
                 and ng.nodes["多向.OI.001"].inputs["Object"].default_value is dup):
        fails.append("mdir_oi")
    n1 = len(ng.nodes)
    m.ensure_multi_direction()
    if not check("多方向迁移幂等", len(ng.nodes) == n1, (n1, len(ng.nodes))):
        fails.append("mdir_idem")

    n2, mx2 = _mdir_count()
    log("    X 均值：单股 %.4f（%d 个）  双股 %.4f（%d 个）" % (mx1, n1c, mx2, n2))
    if not check("单股方向让粒子整体朝一侧漂", abs(mx1) > 0.05, round(mx1, 4)):
        fails.append("mdir_single_drift")
    if not check("双股把漂移抵消掉（分头走）",
                 abs(mx2) < abs(mx1) * 0.35, "%.4f vs %.4f" % (mx2, mx1)):
        fails.append("mdir_split")

    bpy.data.objects.remove(dup, do_unlink=True)
    main_dir_ob.location = old_loc
    m.ensure_multi_direction()
    src = (scale_node.inputs[0].links[0].from_node.name
           if scale_node.inputs[0].links else "-")
    if not check("删掉副本退回单股", src == "矢量运算.001", src):
        fails.append("mdir_revert")
    if not check("退回后链路节点清干净",
                 not [x for x in ng.nodes if x.name.startswith(m.MD_PREFIX)]):
        fails.append("mdir_clean")

    log("=== 8.7 缓存体积：不显示估算，只显示实测 ===")
    if not check("估算函数已废弃（恒 0）", m.estimate_bake_gb() == 0.0,
                 m.estimate_bake_gb()):
        fails.append("est_dead")
    for n, want in ((0, "0 B"), (512, "512 B"), (2048, "2 KB"),
                    (5 * 1024 ** 2, "5.0 MB"), (3 * 1024 ** 3 + 512 * 1024 ** 2, "3.50 GB")):
        if not check("fmt_bytes(%d) = %s" % (n, want), m.fmt_bytes(n) == want,
                     m.fmt_bytes(n)):
            fails.append("fmt_bytes")
    got = m.cache_size_bytes()
    if not check("cache_size_bytes 可用且非负", got >= 0, got):
        fails.append("cache_size")
    # 面板文案：烘前只提示，不得再出现「≈ x.xx GB」这种估算
    class _R3:
        def __init__(self, sink):
            self.sink = sink

        def __getattr__(self, k):
            if k in ("label", "prop"):
                def _rec(*a, **kw):
                    self.sink.append(str(kw.get("text", "")))
                    return _R3(self.sink)
                return _rec
            return lambda *a, **kw: _R3(self.sink)

        def split(self, factor=0.5, align=False):
            return _R3(self.sink)

        def box(self):
            return _R3(self.sink)

        def column(self, align=False):
            return _R3(self.sink)

        def row(self, align=True):
            return _R3(self.sink)

        def progress(self, **kw):
            return None

        def operator(self, *a, **kw):
            return _R3(self.sink)

        def menu(self, *a, **kw):
            return _R3(self.sink)

    class _DR3:
        def __init__(self, sink):
            self.layout = _R3(sink)

    sink = []
    bpy.context.view_layer.objects.active = bpy.data.objects[m.CARRIER_NAME]
    try:
        bpy.types.CPC_PT_params.draw(_DR3(sink), bpy.context)
    except Exception as ex:
        log("    draw 异常:", ex)
    est_txt = [t for t in sink if t.startswith("≈") or "约 " in t and "GB" in t]
    if not check("面板不再显示体积估算", not est_txt, est_txt):
        fails.append("no_estimate")
    if not check("烘前给出定性提示「会占较多缓存」",
                 any("会占较多缓存" in t or "较多磁盘缓存" in t for t in sink), sink):
        fails.append("pre_hint")

    log("=== 8.8 多系统解析（v2.5.26）===")
    tpl_ctrl = bpy.data.objects[m.CTRL_NAME]
    tpl_ng = m.node_group()
    tpl_density = tpl_ng.nodes["简易粒子系统"].inputs[3].default_value

    # 用操作符复制：复制完会自动选中新根，面板应跟着切到副本
    if check("整体复制执行", "FINISHED" in bpy.ops.cpc.duplicate_system()):
        copy_ctrl = m.ctrl()
        copy_ng = m.node_group()
        if not check("复制后面板指向副本控制器",
                     copy_ctrl is not None and copy_ctrl is not tpl_ctrl,
                     copy_ctrl.name if copy_ctrl else None):
            fails.append("multi_ctrl")
        if not check("复制后节点组独立",
                     copy_ng is not None and copy_ng is not tpl_ng,
                     copy_ng.name if copy_ng else None):
            fails.append("multi_ng")

        # 系统根被挂到外部空物体（180° 旋转中心）时，归属必须停在最近的「系统根」
        copy_root = m._find_root(copy_ctrl)
        pivot = bpy.data.objects.new("TEMP_旋转中心", None)
        bpy.context.scene.collection.objects.link(pivot)
        copy_root.parent = pivot
        got_root = m._root_of_object(copy_ctrl)
        if not check("外部父级下仍识别最近的系统根",
                     got_root is copy_root, got_root.name if got_root else None):
            fails.append("multi_nested_root")

        # 迁移重建原件多方向链时，不得把副本的 方向_*.001 卷进来
        # （单股时链会直连、没有 OI 节点，所以临时补第二股）
        tpl_root = m._find_root(tpl_ctrl)
        extra = bpy.data.objects.new("方向_9", None)
        bpy.context.scene.collection.objects.link(extra)
        extra[m.DIR_FLAG] = True
        extra.parent = tpl_root
        m.ensure_multi_direction()
        refs = []
        for n in tpl_ng.nodes:
            if (n.bl_idname == 'GeometryNodeObjectInfo'
                    and n.name.startswith(m.MD_PREFIX)):
                ob2 = n.inputs[0].default_value if n.inputs else None
                refs.append(ob2.name if ob2 else None)
        if not check("原件方向链只含原件方向",
                     refs and all(nm and not nm.endswith(".001") for nm in refs),
                     refs):
            fails.append("multi_dir_scope")
        bpy.data.objects.remove(extra, do_unlink=True)
        m.ensure_multi_direction()

        copy_root.parent = None
        bpy.data.objects.remove(pivot, do_unlink=True)

        copy_param = m._params_of_ctrl(copy_ctrl)
        copy_param["形状_密度"] = 123.0
        copy_param.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        got = copy_ng.nodes["简易粒子系统"].inputs[3].default_value
        if not check("改副本参数生效", abs(got - 123.0) < 1e-3, got):
            fails.append("multi_edit")
        got0 = tpl_ng.nodes["简易粒子系统"].inputs[3].default_value
        if not check("原件参数不受影响", abs(got0 - tpl_density) < 1e-3,
                     (got0, tpl_density)):
            fails.append("multi_isolate")

        # 选中副本的任意部件（载体）→ 解析到副本控制器
        copy_car = m.carrier()
        for o in bpy.context.selected_objects:
            o.select_set(False)
        copy_car.select_set(True)
        bpy.context.view_layer.objects.active = copy_car
        if not check("选中副本载体 -> 副本控制器", m.ctrl() is copy_ctrl,
                     m.ctrl().name if m.ctrl() else None):
            fails.append("multi_select_carrier")

        # 选中原件根 → 切回原件
        tpl_root = m._find_root(tpl_ctrl)
        for o in bpy.context.selected_objects:
            o.select_set(False)
        tpl_root.select_set(True)
        bpy.context.view_layer.objects.active = tpl_root
        if not check("选中原件根 -> 原件控制器", m.ctrl() is tpl_ctrl,
                     m.ctrl().name if m.ctrl() else None):
            fails.append("multi_select_root")

        # 选中非系统对象 → 维持上一次的系统（sticky）
        loose = bpy.data.objects.new("TEMP_非系统对象", None)
        bpy.context.scene.collection.objects.link(loose)
        for o in bpy.context.selected_objects:
            o.select_set(False)
        loose.select_set(True)
        bpy.context.view_layer.objects.active = loose
        if not check("选中非系统对象 -> 维持上次系统", m.ctrl() is tpl_ctrl,
                     m.ctrl().name if m.ctrl() else None):
            fails.append("multi_sticky")
        bpy.data.objects.remove(loose, do_unlink=True)

        # 副本名字都带 .001：路由必须按前缀认，并且能画出「当前系统」
        class _R2:
            def __init__(self, sink):
                self.sink = sink

            def __getattr__(self, k):
                if k == "label":
                    def _lab(*a, **kw):
                        self.sink.append(str(kw.get("text", "")))
                        return _R2(self.sink)
                    return _lab
                return lambda *a, **kw: _R2(self.sink)

        class _DR2:
            def __init__(self, sink):
                self.layout = _R2(sink)

        sink = []
        bpy.context.view_layer.objects.active = copy_ctrl
        for o in bpy.context.selected_objects:
            o.select_set(False)
        copy_ctrl.select_set(True)
        try:
            bpy.types.CPC_PT_params.draw(_DR2(sink), bpy.context)
            ok_draw = True
        except Exception as ex:
            log("    副本控制器页绘制异常: %s" % ex)
            ok_draw = False
        if not check("副本控制器页可绘制", ok_draw):
            fails.append("multi_draw")
        if not check("副本页显示「当前系统」",
                     any("当前系统" in t for t in sink), sink):
            fails.append("multi_label")

    log("=== 8.9 方向归属：根内私有 / 外层大系统共享（v2.5.27）===")
    tpl_root = m._find_root(tpl_ctrl)
    copy_root = m._find_root(m.ctrl())
    big = bpy.data.objects.new("TEMP_外层大系统", None)
    bpy.context.scene.collection.objects.link(big)
    copy_root.parent = big

    shared = bpy.data.objects.new("方向_共享", None)
    shared[m.DIR_FLAG] = True
    bpy.context.scene.collection.objects.link(shared)
    shared.parent = big
    m.ensure_multi_direction()
    if not check("外层方向只影响该外层下的系统",
                 shared in m._direction_objects(m.ctrl())
                 and shared not in m._direction_objects(tpl_ctrl),
                 [o.name for o in m._direction_objects(tpl_ctrl)]):
        fails.append("dir_scope_outer")

    tpl_root.parent = big
    m.ensure_multi_direction()
    if not check("两套系统都在外层下 → 共同共享",
                 shared in m._direction_objects(tpl_ctrl)
                 and shared in m._direction_objects(m.ctrl()),
                 [o.name for o in m._direction_objects(tpl_ctrl)]):
        fails.append("dir_scope_shared")

    priv = bpy.data.objects.new("方向_副本私有", None)
    priv[m.DIR_FLAG] = True
    bpy.context.scene.collection.objects.link(priv)
    priv.parent = copy_root
    m.ensure_multi_direction()
    if not check("根内新方向只进自己系统",
                 priv in m._direction_objects(m.ctrl())
                 and priv not in m._direction_objects(tpl_ctrl),
                 [o.name for o in m._direction_objects(tpl_ctrl)]):
        fails.append("dir_scope_private")

    copy_ng2 = m._ng_of_ctrl(m.ctrl())
    tpl_mark = str(m._tpl_ng().get("多方向_对象", ""))
    copy_mark = str(copy_ng2.get("多方向_对象", ""))
    if not check("副本方向链实时重建",
                 "方向_副本私有" in copy_mark and "方向_副本私有" not in tpl_mark,
                 (copy_mark, tpl_mark)):
        fails.append("dir_copy_rebuild")

    stray = bpy.data.objects.new("方向_孤立", None)
    stray[m.DIR_FLAG] = True
    bpy.context.scene.collection.objects.link(stray)
    m.ensure_multi_direction()
    if not check("两层都不在 → 不生效",
                 stray not in m._direction_objects(tpl_ctrl)
                 and stray not in m._direction_objects(m.ctrl()), stray.name):
        fails.append("dir_scope_orphan")

    bpy.data.objects.remove(stray, do_unlink=True)
    bpy.data.objects.remove(priv, do_unlink=True)
    bpy.data.objects.remove(shared, do_unlink=True)
    m.ensure_multi_direction()
    copy_root.parent = None
    tpl_root.parent = None
    bpy.data.objects.remove(big, do_unlink=True)

    log("=== 8.10 根改名 → 子项自动跟随（v2.5.28）===")
    m._set_active_ctrl(tpl_ctrl)
    tpl_root = m._find_root(tpl_ctrl)
    tpl_root.name = "粒子系统_集中"
    m.ensure_system_names()
    names = {o.name for o in bpy.data.objects}
    expect = ["CTRL_粒子参数_集中", "CoreFX_粒子_集中", "CTRL_发射圆盘_集中",
              "CTRL_显示区域_集中", "GEO_粒子小球_集中",
              "CTRL_风力范围_集中", "CTRL_径向范围_集中", "方向_1_集中"]
    missing = [n for n in expect if n not in names]
    if not check("已知角色子项全部跟随根名", not missing, missing):
        fails.append("rename_children")

    tpl_ctrl2 = bpy.data.objects.get("CTRL_粒子参数_集中")
    if not check("控制器改名后模板解析仍有效",
                 m._tpl_ctrl() is tpl_ctrl2 and tpl_ctrl2 is not None,
                 m._tpl_ctrl().name if m._tpl_ctrl() else None):
        fails.append("rename_tpl_ctrl")

    n_obj = len(bpy.data.objects)
    m.ensure_force_field()
    m.ensure_direction_anchor()
    if not check("改名后迁移不重建范围球/锚点", len(bpy.data.objects) == n_obj,
                 (n_obj, len(bpy.data.objects))):
        fails.append("rename_migrate")

    tpl_root.name = "粒子系统_爆炸"
    m.ensure_system_names()
    names = {o.name for o in bpy.data.objects}
    if not check("再次改名替换后缀而不是叠加",
                 "CTRL_粒子参数_爆炸" in names and "CTRL_粒子参数_集中" not in names,
                 sorted(n for n in names if n.startswith(m.CTRL_NAME))):
        fails.append("rename_twice")

    tpl_root.name = "粒子系统_根"
    m.ensure_system_names()
    names = {o.name for o in bpy.data.objects}
    if not check("根改回默认名 → 子项回到默认名",
                 "CTRL_粒子参数" in names and "CTRL_粒子参数_爆炸" not in names,
                 sorted(n for n in names if n.startswith(m.CTRL_NAME))):
        fails.append("rename_reset")

    tpl_root.name = "粒子系统_测试"
    m.ensure_system_names()
    for o in bpy.context.selected_objects:
        o.select_set(False)
    tpl_ctrl.select_set(True)
    bpy.context.view_layer.objects.active = tpl_ctrl
    if check("自定义根名整体复制", "FINISHED" in bpy.ops.cpc.duplicate_system()):
        new_root = m._find_root(m.ctrl())
        if not check("副本根沿用「<根名>_副本」",
                     new_root is not None and new_root.name == "粒子系统_测试_副本",
                     new_root.name if new_root else None):
            fails.append("rename_dup_root")
        if not check("副本子项也跟随根名",
                     bpy.data.objects.get("CTRL_粒子参数_测试_副本") is not None,
                     [o.name for o in bpy.data.objects
                      if o.name.startswith(m.CTRL_NAME)]):
            fails.append("rename_dup_child")
    m._set_active_ctrl(tpl_ctrl)

    log("=== 8.11 保存前补齐缓存目录（v2.5.28）===")
    if not check("save_pre 处理器已注册", m._on_save_pre in bpy.app.handlers.save_pre):
        fails.append("save_pre_reg")
    mod = m.modifier()
    old_dir = mod.bake_directory
    tmp_dir = os.path.join(os.path.dirname(REPORT), "_tmp_bake_dirs")
    mod.bake_directory = tmp_dir
    m.fix_meta_dirs(mod)
    subs = ["meta", "blobs"] + [os.path.join(str(b.bake_id), s)
                                for b in mod.bakes for s in ("meta", "blobs")]
    missing = [s for s in subs if not os.path.isdir(os.path.join(tmp_dir, s))]
    if not check("缺失的 meta/blobs 目录会补齐", not missing, missing):
        fails.append("bake_dirs")
    mod.bake_directory = old_dir
    shutil.rmtree(tmp_dir, ignore_errors=True)

    log("=== 8.12 清缓存后进度状态归零（v2.5.29）===")
    c = m.ctrl()
    m.set_progress(10, 10, "完成", c)
    c[m.SIG_KEY] = "stale"
    before = m.get_progress(c)
    if not check("预设进度为完成", before[3] == "完成" and before[0] == 1.0, before):
        fails.append("progress_setup")
    m.clear_cache(c)
    prog, cur, _total, state = m.get_progress(c)
    if not check("清缓存后状态归零",
                 state == "空闲" and prog == 0.0 and cur == 0,
                 (prog, cur, _total, state)):
        fails.append("progress_reset")
    if not check("清缓存后签名清空", c.get(m.SIG_KEY) == "", c.get(m.SIG_KEY)):
        fails.append("sig_reset")

    log("=== 8.13 参数载体独立（v2.5.31）===")
    ctrls = m._system_ctrls()
    holders = [m._params_of_ctrl(co) for co in ctrls]
    if not check("每套系统都有参数载体",
                 len(holders) >= 2 and all(h is not None for h in holders),
                 [h.name if h else None for h in holders]):
        fails.append("holder_missing")
    else:
        if not check("参数载体不可选中", all(h.hide_select for h in holders)):
            fails.append("holder_selectable")
        bad = []
        for co, h in zip(ctrls, holders):
            _ob, mod = m._carrier_of(co)
            ng = mod.node_group if mod else None
            ids = set()
            if ng and ng.animation_data:
                for fc in ng.animation_data.drivers:
                    for v in fc.driver.variables:
                        for t in v.targets:
                            if t.id is not None:
                                ids.add(t.id)
            if h not in ids:
                bad.append((co.name, h.name))
        if not check("外层驱动目标指向参数载体", not bad, bad):
            fails.append("holder_drivers")

        a, b = ctrls[0], ctrls[1]
        pa, pb = holders[0], holders[1]
        for ob in list(bpy.context.selected_objects):
            ob.select_set(False)
        bpy.context.view_layer.objects.active = a
        a.select_set(True)
        b.select_set(True)
        old_b = float(pb.get(m.SCALE_KEY, 1.0))
        pa[m.SCALE_KEY] = 0.5
        pa.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        if not check("多选控制器时参数载体互不影响",
                     abs(float(pa.get(m.SCALE_KEY, 1.0)) - 0.5) < 1e-4
                     and abs(float(pb.get(m.SCALE_KEY, 1.0)) - old_b) < 1e-4,
                     (pa.get(m.SCALE_KEY), pb.get(m.SCALE_KEY), old_b)):
            fails.append("holder_isolation")

    log("=== 8.14 关键帧迁移到参数载体（v2.5.32）===")
    c = m.ctrl()
    p = m.params()
    if p.animation_data and p.animation_data.action:
        p.animation_data_clear()
    c["形状_密度"] = 10.0
    c.keyframe_insert('["形状_密度"]', frame=1)
    c["形状_密度"] = 20.0
    c.keyframe_insert('["形状_密度"]', frame=10)
    m.ensure_param_animation()
    linked = bool(p.animation_data and p.animation_data.action)
    if not check("参数载体挂上独立 Action", linked,
                 p.animation_data.action.name if linked else None):
        fails.append("anim_link")
    holders = [m._params_of_ctrl(co) for co in m._system_ctrls()]
    acts = [h.animation_data.action for h in holders
            if h is not None and h.animation_data and h.animation_data.action]
    if not check("有动画的参数载体 Action 全部独立",
                 len({a.name for a in acts}) == len(acts),
                 [a.name for a in acts]):
        fails.append("anim_shared")
    p2 = next((h for h in holders
               if h is not None and h is not p and h.animation_data
               and h.animation_data.action), None)
    bpy.context.scene.frame_set(10)
    bpy.context.view_layer.update()
    if not check("第 10 帧参数载体跟随关键帧", abs(float(p.get("形状_密度", 0.0)) - 20.0) < 1e-4,
                 p.get("形状_密度")):
        fails.append("anim_eval10")
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    if not check("第 1 帧参数载体跟随关键帧", abs(float(p.get("形状_密度", 0.0)) - 10.0) < 1e-4,
                 p.get("形状_密度")):
        fails.append("anim_eval1")
    # 改基础的关键帧，副本不应联动
    if p2 is not None and p2.animation_data is not None:
        bpy.context.scene.frame_set(10)
        p["形状_密度"] = 30.0
        p.keyframe_insert('["形状_密度"]', frame=10)
        bpy.context.view_layer.update()
        if not check("改基础关键帧不影响副本",
                     abs(float(p2.get("形状_密度", 0.0)) - 20.0) < 1e-4,
                     p2.get("形状_密度")):
            fails.append("anim_cross")
    bpy.context.scene.frame_set(0)

    log("=== 8.15 方向原点=发射体、多方向按钮（v2.5.36）===")
    # 前面的副本改过名、挪过方向空，这里重建干净场景再测，避免相互污染
    bpy.ops.wm.read_homefile(use_empty=True)
    okb, msgb = m.build_system()
    co_now = m._tpl_ctrl()          # 别用 ctrl()：read_homefile 后它可能是失效旧指针
    ng_main = m._tpl_ng()
    if not check("重建空场景系统", okb and co_now is not None and ng_main is not None,
                 msgb):
        fails.append("v2536_build")
    else:
        m._set_active_ctrl(co_now)
        em_ob = ng_main.nodes["物体信息"].inputs["Object"].default_value
        if not check("不再创建「方向锚点」空物体",
                     bpy.data.objects.get(m.ANCHOR_NAME) is None):
            fails.append("anchor_gone")

        # 迁移函数本身：清零绑定后跑一次，必须接回发射体
        oi = ng_main.nodes.get("OI_方向锚点")
        oi.inputs["Object"].default_value = None
        ret = m.ensure_direction_anchor()
        # 用 == 而非 is：RNA 每读一次 .default_value 都可能给新 wrapper
        if not check("方向原点节点绑到发射体", ret and
                     oi.inputs["Object"].default_value == em_ob,
                     getattr(oi.inputs["Object"].default_value, "name", None)):
            fails.append("anchor_emitter")

        # 兜底：方向空与发射体重合时，必须被挪开（零向量会让粒子原地不动）
        dirs = m._direction_objects(co_now)
        base = em_ob.matrix_world.translation
        dirs[0].matrix_world.translation = (base.x, base.y, base.z)
        m.ensure_direction_anchor()
        dvec = m._direction_objects(co_now)[0].matrix_world.translation - base
        if not check("零向量方向被自动挪开", dvec.length > 1e-6, round(dvec.length, 3)):
            fails.append("dir_zero_fix")
        if not check("挪开后朝 +Z", dvec.normalized().z > 0.9,
                     round(dvec.normalized().z, 3)):
            fails.append("dir_zero_up")

        ok2, msg2 = m.add_direction()
        if not check("添加一股方向成功", ok2, msg2):
            fails.append("add_dir")
        if not check("识别为 2 股", len(m._direction_objects(co_now)) == 2,
                     [o.name for o in m._direction_objects(co_now)]):
            fails.append("add_dir_two")
        if not check("多方向链已接线",
                     any(n.name.startswith(m.MD_PREFIX) for n in ng_main.nodes)):
            fails.append("add_dir_chain")
        while len(m._direction_objects(co_now)) < m.MAX_DIRECTION:
            m.add_direction()
        ok3, msg3 = m.add_direction()
        if not check("超过 %d 股被拒" % m.MAX_DIRECTION, not ok3, msg3):
            fails.append("add_dir_cap")
        for o in m._direction_objects(co_now)[1:]:
            bpy.data.objects.remove(o, do_unlink=True)
        m.ensure_multi_direction()
        if not check("删掉多余方向退回单股",
                     len(m._direction_objects(co_now)) == 1
                     and not [n for n in ng_main.nodes
                              if n.name.startswith(m.MD_PREFIX)]):
            fails.append("add_dir_revert")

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
