"""无头护栏：静态规则 +「实时预览状态」回归。

跑法：
    blender -b --python tests/test_guards.py

为什么需要它：
  · Blender 的 `Panel.draw()` 跑在「禁止写 ID」的上下文里，而无头模式下**无法**触发真实
    绘制（`wm.redraw_timer` 的 poll 会失败），所以这类问题只能靠静态规则兜住。
  · 换文件后的状态纠正逻辑（`_on_file_load`）可以在无头下直接调用，属于真回归。

判据：任何一项失败都会打印 FAIL 并以退出码 1 结束。
"""

import ast
import re
import sys
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parent.parent
ADDONS = ROOT / "addons"
TARGET = "workbench_quick_render"
FAILS = []


def check(name, ok, detail=""):
    if ok:
        print("PASS " + name)
    else:
        text = "FAIL " + name + (("  —  " + detail) if detail else "")
        print(text)
        FAILS.append(name)


def _sources():
    for path in sorted(ADDONS.glob("*.py")):
        yield path, path.read_bytes()


def _blank_after_bl_info(src):
    """bl_info 字典结束行的下一行必须是空行（快速扫描器读到空行就停）。"""
    lines = src.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("bl_info"):
            for j in range(i, len(lines)):
                if lines[j].startswith("}"):
                    return j + 1 < len(lines) and lines[j + 1].strip() == ""
            return False
    return True


def _registry_names(tree):
    """收集 `classes` / `_CLASSES` 里列出的类名。"""
    names = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in ("classes", "_CLASSES"):
                    for elt in getattr(node.value, "elts", ()):
                        if isinstance(elt, ast.Name):
                            names.add(elt.id)
    return names


def _draw_methods(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name in ("draw", "draw_header"):
                    yield node.name, item


ID_ROOTS = {"bpy", "context", "scene", "settings", "obj", "ob"}


def _root_name(node):
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else ""


def test_static():
    for path, raw in _sources():
        name = path.name
        check(name + " 无 BOM", not raw.startswith(b"\xef\xbb\xbf"))

        src = raw.decode("utf-8")
        try:
            tree = ast.parse(src)
        except SyntaxError as exc:
            check(name + " 语法", False, str(exc))
            continue
        check(name + " 语法", True)
        check(name + " bl_info 后紧跟空行", _blank_after_bl_info(src))

        registered = _registry_names(tree)
        if registered:
            missing = [
                node.name
                for node in ast.walk(tree)
                if isinstance(node, ast.ClassDef)
                and any(tag in node.name for tag in ("_OT_", "_PT_", "_MT_", "_UL_"))
                and node.name not in registered
            ]
            check(name + " 操作符均已登记", not missing, "漏登记：" + "、".join(missing))

        for cls, fn in _draw_methods(tree):
            for sub in ast.walk(fn):
                if isinstance(sub, ast.Assign):
                    targets = sub.targets
                elif isinstance(sub, (ast.AugAssign, ast.AnnAssign)):
                    targets = [sub.target]
                else:
                    continue
                for target in targets:
                    if isinstance(target, ast.Attribute) and _root_name(target) in ID_ROOTS:
                        check(
                            "%s::%s.%s 未写 ID" % (name, cls, fn.name),
                            False,
                            "第 %d 行 %s" % (sub.lineno, ast.unparse(target)),
                        )


class _FakeLayout:
    """只记录调用，不碰真实 UI。"""

    def __init__(self, log):
        self.log = log
        self.enabled = True
        self.scale_y = 1.0

    def separator(self):
        self.log.append(("separator",))

    def box(self):
        return _FakeLayout(self.log)

    def column(self, align=False):
        return _FakeLayout(self.log)

    def row(self, align=False):
        return _FakeLayout(self.log)

    def operator(self, idname, **kwargs):
        self.log.append(("operator", idname, kwargs.get("text")))

    def label(self, text="", icon=""):
        self.log.append(("label", text, icon))

    def prop(self, owner, name, **kwargs):
        self.log.append(("prop", name))


def _button_text(mod, settings, active):
    mod._PREVIEW["active"] = active
    log = []
    mod._draw_preview_box(_FakeLayout(log), bpy.context.scene, settings)
    for item in log:
        if item[0] == "operator" and item[1] == "wqr.toggle_preview":
            return item[2]
    return None


def test_output_defaults(mod):
    scene = bpy.context.scene
    scene.wqr.output_dir = "//output/快渲/"
    scene.wqr.file_name = "快渲"
    scene.wqr.output_defaults_migrated = False
    mod._migrate_output_defaults()
    check("旧输出目录迁移到 //output/", scene.wqr.output_dir == "//output/")
    check("旧文件名迁移到当日日期", scene.wqr.file_name == mod.DEFAULT_FILE_NAME)
    check(
        "默认文件名格式 YYYY_MM_DD_",
        bool(re.fullmatch(r"\d{4}_\d{2}_\d{2}_", mod.DEFAULT_FILE_NAME)),
        mod.DEFAULT_FILE_NAME,
    )

    scene.wqr.output_dir = "//renders/"
    scene.wqr.file_name = "shot"
    scene.wqr.output_defaults_migrated = False
    mod._migrate_output_defaults()
    check("自定义输出目录不被迁移", scene.wqr.output_dir == "//renders/")
    check("自定义文件名不被迁移", scene.wqr.file_name == "shot")


def test_runtime():
    state = addon_utils.check(TARGET)
    if not state[1]:
        addon_utils.enable(TARGET, default_set=False, persistent=False)
    mod = sys.modules[TARGET]

    scene = bpy.context.scene
    scene.wqr.preview_on = True
    mod._on_file_load()
    check("换文件后 preview_on 归零", scene.wqr.preview_on is False)
    check("换文件后运行时已作废", mod._PREVIEW["active"] is False)

    extra = bpy.data.scenes.new("WQR_GUARD_SCENE")
    extra.wqr.preview_on = True
    mod._clear_preview_flags()
    check("多个场景一起归零", extra.wqr.preview_on is False)
    bpy.data.scenes.remove(extra)

    test_output_defaults(mod)

    check(
        "面板按钮：未预览时显示开启文案",
        _button_text(mod, scene.wqr, False) == "实时预览到视口",
    )
    check(
        "面板按钮：预览中显示停止文案",
        _button_text(mod, scene.wqr, True) == "停止预览（还原）",
    )
    mod._PREVIEW["active"] = False

    check(
        "面板画完不改 preview_on（draw 只读）",
        scene.wqr.preview_on is False,
    )


def main():
    test_static()
    test_runtime()
    print("")
    print("FAILS", len(FAILS), FAILS)
    if FAILS:
        sys.exit(1)


main()
