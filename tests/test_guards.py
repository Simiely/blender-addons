"""静态护栏：拦住插件里最容易复发的几类结构性错误。

不依赖 Blender，纯 Python 就能跑：

    python tests/test_guards.py

设计目的
--------
这是一批"改 A 静默弄坏 B"的问题的自动挡板。每条都对应一次真实踩坑：

1  GROUPS[下标] 取参      —— v2.5.5 加「力场」组顶掉了显示区域页（v2.5.7 修）
2  driver_add 样板散落    —— 一度抄了 4 份，改一处漏三处
3  id_properties_ui 散落  —— 一度抄了 3 份
4  迁移散落在多个 ensure_* —— ensure_emit_scale 名不副实，加迁移时漏覆盖
5  面板层写 ID / 做 IO     —— draw 里写数据会每次重绘刷一条错误且不可恢复
6  bl_info / BOM / 生成区  —— 仓库规范，装不上或生成区被误改

退出码：0 全过，1 有失败。报告同时写入 tests/_report_guards.txt。
"""
import ast
import pathlib
import re
import sys

PLUGIN = (pathlib.Path(__file__).resolve().parent.parent
          / "addons" / "cherrivalier_particle_panel.py")
REPORT = pathlib.Path(__file__).resolve().parent / "_report_guards.txt"
BEGIN = "# ==== BEGIN GENERATED"
END = "# ==== END GENERATED"

_lines = []
_fails = []


def log(msg):
    print(msg)
    _lines.append(msg)


def ck(name, cond, extra=""):
    tag = "  OK   " if cond else "  FAIL "
    log(tag + name + (("  |  " + str(extra)) if extra else ""))
    if not cond:
        _fails.append(name)
    return bool(cond)


def run():
    raw = PLUGIN.read_bytes()
    src = raw.decode("utf-8")
    sl = src.splitlines()

    log("=== 0. 文件基本规范 ===")
    ck("无 BOM", not raw.startswith(b"\xef\xbb\xbf"))
    ck("无本地绝对路径",
       not re.search(r"[A-Za-z]:[\\\\/]|/Users/|/home/", src))

    i = src.index("bl_info = {") if "bl_info = {" in src else -1
    if ck("有 bl_info", i >= 0):
        lines = src[i:].splitlines()
        blank = next((j for j, l in enumerate(lines) if l.strip() == ""), None)
        ck("bl_info 后紧跟空行且前一行是 }",
           blank is not None and blank > 0 and lines[blank - 1].strip() == "}",
           lines[blank - 1].strip() if blank else "-")

    log("")
    log("=== 1. 生成区完整性 ===")
    a, b = src.find(BEGIN), src.find(END)
    ck("有 BEGIN/END 标记", a >= 0 and b > a)
    gen = src[a:b] if a >= 0 and b > a else ""
    ck("生成区内含 build_nodes", "def build_nodes():" in gen)
    ck("生成区非空（> 500 行）", gen.count("\n") > 500, gen.count("\n"))
    ck("生成区未被手改出语法错误",
       (lambda: (compile(gen, "<gen>", "exec") or True))() is not None
       if gen else False)

    log("")
    log("=== 2. 页面取参数：禁止位置下标 ===")
    # 只看非注释代码
    code_lines = [l.split("#", 1)[0] for l in sl]
    bad = [(n + 1, l.strip()) for n, l in enumerate(code_lines) if "GROUPS[" in l]
    ck("源码无 GROUPS[ 下标取参", not bad, bad[:3])

    log("")
    log("=== 3. 页面归属：必须引用具名参数表 ===")
    ck("_page_region 引用 BOUNDARY_ITEMS",
       "BOUNDARY_ITEMS" in _func_body(src, "_page_region"))
    ck("_page_direction 引用 FORCE_ITEMS",
       "FORCE_ITEMS" in _func_body(src, "_page_direction"))
    ck("_page_force_range 引用范围参数",
       "WIND_RANGE_KEY" in _func_body(src, "_page_force_range")
       and "RADIAL_RANGE_KEY" in _func_body(src, "_page_force_range"))

    log("")
    log("=== 4. 唯一实现：驱动 / UI 元数据 / 连线 ===")
    gen_src = src[:a] + src[b:] if a >= 0 and b > a else src
    tree = ast.parse(gen_src)
    owners = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            for sub in ast.walk(n):
                if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
                    if sub.func.attr == "driver_add":
                        owners.setdefault("driver_add", set()).add(n.name)
                    if sub.func.attr == "id_properties_ui":
                        owners.setdefault("id_properties_ui", set()).add(n.name)
    ck("driver_add 只出现在 _add_prop_driver",
       owners.get("driver_add", set()) == {"_add_prop_driver"},
       sorted(owners.get("driver_add", [])))
    ck("id_properties_ui 只出现在 _set_prop_ui",
       owners.get("id_properties_ui", set()) == {"_set_prop_ui"},
       sorted(owners.get("id_properties_ui", [])))
    ck("连线 helper 只有 _relink（旧 _bnd_link 已改名）",
       "_bnd_link" not in src and "_relink(" in src)

    log("")
    log("=== 5. 迁移入口：只准挂在 ensure_migrations ===")
    ensure_fns = re.findall(r"^def (ensure_\w+)\(", src, re.M)
    body = _func_body(src, "ensure_migrations")
    # 覆盖判据用「名字出现过」而不是「fn( 调用过」—— ensure_migrations 用元组批量串
    missing = [f for f in ensure_fns
               if f != "ensure_migrations"
               and not re.search(r"\b%s\b" % re.escape(f), body)]
    ck("每个 ensure_* 都被 ensure_migrations 覆盖", not missing, missing)
    # 迁移之间不得互相调用（只准由总入口串）
    cross = []
    for f in ensure_fns:
        if f == "ensure_migrations":
            continue
        bd = _func_body(src, f)
        for g in ensure_fns:
            if g != f and g != "ensure_migrations" and ("%s(" % g) in bd:
                cross.append("%s -> %s" % (f, g))
    ck("迁移之间无互相调用", not cross, cross)

    log("")
    log("=== 6. 面板层零 IO ===")
    panel_names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            if (n.name.startswith(("_page", "_draw", "_summary", "_layout",
                                   "_slow", "_select_button"))):
                panel_names.add(n.name)
    for n in ast.walk(tree):
        if isinstance(n, ast.ClassDef) and n.name.startswith("CPC_PT"):
            for m in n.body:
                if isinstance(m, ast.FunctionDef) and m.name in ("draw", "draw_header"):
                    panel_names.add(m.name)
    viol = []
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and n.name in panel_names:
            for sub in ast.walk(n):
                if isinstance(sub, ast.Attribute) and sub.attr in (
                        "frame_set", "ops", "open", "remove", "unlink"):
                    viol.append("%s:%s(L%d)" % (n.name, sub.attr, sub.lineno))
                if isinstance(sub, ast.Name) and sub.id in ("os", "sys"):
                    viol.append("%s:%s(L%d)" % (n.name, sub.id, sub.lineno))
    ck("面板层无 IO / 无写 ID", not viol, viol[:5])

    log("")
    log("=== 7. 操作符与类登记完整 ===")
    cls_names = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)
                 and n.name.startswith("CPC_")]
    reg = _func_body(src, "_CLASSES") or _slice(src, "_CLASSES", "def register")
    unlisted = [c for c in cls_names if c not in reg]
    ck("_CLASSES 覆盖全部 CPC_* 类", not unlisted, unlisted)
    ck("有 register / unregister",
       "def register():" in src and "def unregister():" in src)


def _func_body(src, name):
    """取出 `def name(` 到下一个顶层 def/class 之间的源码（用于文本级断言）。"""
    m = re.search(r"^def %s\(" % re.escape(name), src, re.M)
    if not m:
        return ""
    rest = src[m.start():]
    nxt = re.search(r"\n(?:def |class )", rest[1:])
    return rest[:nxt.start() + 1] if nxt else rest


def _slice(src, start_pat, end_pat):
    i = src.find(start_pat)
    j = src.find(end_pat, i)
    return src[i:j] if i >= 0 and j > i else ""


def main():
    log("静态护栏 · %s" % PLUGIN.name)
    log("")
    try:
        run()
    except Exception as ex:
        import traceback
        traceback.print_exc()
        _lines.append("EXCEPTION: %s" % ex)
        _fails.append("exception")
    log("")
    log("结果: %s" % ("全部通过" if not _fails else "失败 %d 项 %s"
                       % (len(_fails), _fails)))
    REPORT.write_text("\n".join(_lines), encoding="utf-8")
    print("报告已写入 %s" % REPORT)
    sys.exit(0 if not _fails else 1)


if __name__ == "__main__":
    main()
