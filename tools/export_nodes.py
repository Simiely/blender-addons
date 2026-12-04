"""节点树导出器 · nodes → Python 代码

把 .blend 里的几何节点组翻译成可执行的建树代码，并替换插件文件中
`# ==== BEGIN GENERATED` 与 `# ==== END GENERATED` 之间的内容。

用法
----
    blender -b <scene.blend> --python tools/export_nodes.py -- <plugin.py>

    省略 <plugin.py> 时只把代码打印到 stdout，不写文件。

为什么需要它
------------
插件是单文件 Python，但粒子系统的主体是 156 个几何节点 —— 那是 Blender 的
数据，不是代码。必须翻译成 Python 才能塞进单文件。节点树一旦改动
（加节点、改连线、调参数），就要重新跑一次本脚本，否则插件初始化出来的
还是旧系统。

没有原始 .blend 也能重跑：无头 Blender 里 `m.build_nodes()` 建树 → 用 API
改节点 → `export_nodes.build_code()` 导出到临时文件 → 与插件生成区 diff，
只合入预期 hunk。完整替换会把 `interface.items_tree` 的 OUTPUT socket 排到
INPUT 前面，产生一大片无关 diff（输入索引不受影响，但 review 很吵）。

三个必须处理的坑（都是实测踩过的，改代码时别删）
------------------------------------------------
1. **组节点必须先赋 `node_tree` 再设 inputs**
   新建的 `GeometryNodeGroup` 在没挂组时 `inputs` 为空（size 0），
   直接设值抛 IndexError。所以本脚本按依赖顺序建组，且先挂组再设值。

2. **模拟区必须显式 `pair_with_output()`**
   新建 `SimulationInput` 未配对时 `inputs` 为空，建完 Output 也不会自动配对。
   漏了它，整个 Simulation Zone 失效但**不报错**。

3. **枚举属性不能按 RNA 默认值过滤**（最致命）
   `Switch.input_type` 的 RNA 默认是 `'GEOMETRY'`，但 `nodes.new()` 实际给的是
   `'FLOAT'`。若按"等于默认就跳过"导出，这些枚举会静默退化 ——
   节点数、连线数、接口全对，**求值却恒为 0**，极难定位。
   所以枚举一律无条件导出。

4. 附带一条：float socket 的 `.type` 是 `'VALUE'` 不是 `'FLOAT'`。
   按 'FLOAT' 过滤会漏掉密度、生命周期、半径等全部浮点默认值。
"""

import sys
import bpy

# 按依赖先后排列：被引用的组必须先建
NG_ORDER = ("空气粘度", "简易粒子系统", "物体实例化", "NG_CoreFX")

# 不能当普通属性导出的 RNA 字段
EXCL = {
    "rna_type", "name", "label", "location", "location_absolute", "width", "height",
    "dimensions", "inputs", "outputs", "internal_links", "parent", "select",
    "show_options", "show_preview", "hide", "mute", "show_texture", "use_custom_color",
    "color", "type", "bl_idname", "bl_label", "bl_description", "bl_icon",
    "bl_static_type", "bl_width_default", "bl_width_min", "bl_width_max",
    "bl_height_default", "bl_height_min", "bl_height_max", "warning_prop",
    "show_expanded",
}

BEGIN = "# ==== BEGIN GENERATED"
END = "# ==== END GENERATED"


def sock_value(sock):
    """取 socket 默认值；不支持的类型返回 None（表示跳过）"""
    t = getattr(sock, "type", None) or getattr(sock, "socket_type", "")
    if t in ("FLOAT", "VALUE", "INT", "BOOLEAN"):
        return repr(sock.default_value)
    if t in ("VECTOR", "RGBA"):
        return repr(list(sock.default_value))
    if t in ("STRING", "MENU"):
        return repr(sock.default_value)
    return None


def emit_group(g, lines, stats):
    """把一个节点组翻译成代码行"""
    lines.append("    # ---- %s（%d 节点）----" % (g.name, len(g.nodes)))
    lines.append("    ng = bpy.data.node_groups.new(%r, 'GeometryNodeTree')" % g.name)
    lines.append("    out[%r] = ng" % g.name)

    # 接口
    for item in g.interface.items_tree:
        if getattr(item, "item_type", "") != "SOCKET":
            continue
        lines.append("    s = ng.interface.new_socket(%r, in_out=%r, socket_type=%r)"
                     % (item.name, item.in_out, item.socket_type))
        if item.in_out == "INPUT":
            v = sock_value(item)
            if v is not None:
                lines.append("    s.default_value = %s" % v)

    # 节点
    for n in g.nodes:
        stats["nodes"] += 1
        lines.append("    n = ng.nodes.new(%r)" % n.bl_idname)
        lines.append("    n.name = %r" % n.name)
        lines.append("    n.location = (%r, %r)" % (round(n.location.x, 1),
                                                    round(n.location.y, 1)))
        for p in n.bl_rna.properties:
            if p.identifier in EXCL or p.is_readonly:
                continue
            try:
                v = getattr(n, p.identifier)
            except Exception:
                continue
            if isinstance(v, bpy.types.ID):
                continue
            d = getattr(p, "default", None)
            # 坑 3：枚举无条件导出
            if p.type != "ENUM" and v == d:
                continue
            if p.type in ("ENUM", "FLOAT", "INT", "BOOLEAN", "STRING"):
                lines.append("    n.%s = %r" % (p.identifier, v))
                stats["props"] += 1

        # 颜色渐变要单独重建元素
        if n.bl_idname == "ShaderNodeValToRGB":
            stats["ramps"] += 1
            elems = [(e.position, list(e.color)) for e in n.color_ramp.elements]
            lines.append("    n.color_ramp.interpolation = %r" % n.color_ramp.interpolation)
            lines.append("    for _e in list(n.color_ramp.elements)[1:]:")
            lines.append("        n.color_ramp.elements.remove(_e)")
            for i, (pos, col) in enumerate(elems):
                if i == 0:
                    lines.append("    e = n.color_ramp.elements[0]")
                else:
                    lines.append("    e = n.color_ramp.elements.new(%r)" % pos)
                lines.append("    e.position = %r; e.color = %r" % (pos, col))

        # 坑 1：组节点先挂 node_tree
        if n.bl_idname == "GeometryNodeGroup" and n.node_tree is not None:
            lines.append("    n.node_tree = out[%r]" % n.node_tree.name)

        # socket 默认值
        for i, s in enumerate(n.inputs):
            if s.is_linked:
                continue
            v = sock_value(s)
            if v is None:
                if s.type == "OBJECT" and s.default_value:
                    stats["objects"].append((n.name, s.name, s.default_value.name))
                continue
            lines.append("    n.inputs[%d].default_value = %s" % (i, v))
            stats["sockets"] += 1

    # 坑 2：模拟区配对
    for si in [x for x in g.nodes if x.bl_idname == "GeometryNodeSimulationInput"]:
        outs = [x for x in g.nodes if x.bl_idname == "GeometryNodeSimulationOutput"]
        if outs:
            lines.append("    ng.nodes[%r].pair_with_output(ng.nodes[%r])"
                         % (si.name, outs[0].name))
            stats["pairs"] += 1

    # 连线
    for l in g.links:
        fi = [i for i, s in enumerate(l.from_node.outputs) if s == l.from_socket][0]
        ti = [i for i, s in enumerate(l.to_node.inputs) if s == l.to_socket][0]
        lines.append("    ng.links.new(ng.nodes[%r].outputs[%d], ng.nodes[%r].inputs[%d])"
                     % (l.from_node.name, fi, l.to_node.name, ti))
        stats["links"] += 1


def build_code():
    """返回 (代码字符串, 统计字典)"""
    lines = [
        "def build_nodes():",
        '    """用 API 重建整套节点树。返回 {组名: 节点组}。',
        "",
        "    本函数由 tools/export_nodes.py 从 .blend 生成，**请勿手改**。",
        '    """',
        "    out = {}",
    ]
    stats = {"nodes": 0, "links": 0, "props": 0, "sockets": 0,
             "ramps": 0, "pairs": 0, "objects": []}
    for name in NG_ORDER:
        g = bpy.data.node_groups.get(name)
        if g is None:
            lines.append("    # !! 未找到节点组 %s" % name)
            continue
        emit_group(g, lines, stats)
    lines.append("    return out")
    return "\n".join(lines), stats


def replace_section(path, code):
    """替换目标文件里 BEGIN/END 之间的内容"""
    with open(path, encoding="utf-8") as f:
        src = f.read()
    i = src.find(BEGIN)
    j = src.find(END)
    if i < 0 or j < 0 or j < i:
        raise SystemExit("目标文件缺少 %r / %r 标记" % (BEGIN, END))
    head = src[:i]
    tail = src[j:]
    new = head + BEGIN + "\n# 由 tools/export_nodes.py 生成，勿手改\n\n" + code + "\n\n" + tail
    with open(path, "w", encoding="utf-8") as f:
        f.write(new)
    return len(src), len(new)


def main():
    argv = sys.argv
    target = None
    if "--" in argv:
        rest = argv[argv.index("--") + 1:]
        if rest:
            target = rest[0]

    code, stats = build_code()

    print("节点 %d | 连线 %d | 属性 %d | socket %d | 渐变 %d | 模拟区配对 %d"
          % (stats["nodes"], stats["links"], stats["props"], stats["sockets"],
             stats["ramps"], stats["pairs"]))
    if stats["objects"]:
        print("需要运行时绑定的对象引用（构建后单独赋值）：")
        for node, sock, obj in stats["objects"]:
            print("  %s.%s -> %s" % (node, sock, obj))

    if target:
        old, new = replace_section(target, code)
        print("已写入 %s（%d -> %d 字符）" % (target, old, new))
    else:
        print("\n--- 未指定目标文件，仅输出 ---\n")
        print(code)


if __name__ == "__main__":
    main()
