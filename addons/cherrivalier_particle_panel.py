bl_info = {
    "name": "Cherrivalier 粒子控制台",
    "author": "Cherrivalier🐟",
    "version": (2, 5, 36),
    "blender": (5, 3, 0),
    "location": "3D 视图 > 侧边栏 > 粒子",
    "description": "Cherrivalier 粒子控制台：几何节点粒子系统的可视化调参、一键初始化、整体放慢与缓存烘焙",
    "category": "Object",
}

# ------------------------------------------------------------------
# 本文件是独立安装的单文件 Blender addon：不依赖 .blend 文本块、不带资产包，
# 节点树全部由「生成区」里的代码在初始化时重建（use_module 已关闭）。
#
# 分层约定（改代码时请遵守）：
#   ① 配置   名称表、参数表、socket 名 —— 参数表 GROUPS 是唯一来源
#   ② 访问   取对象 / 取节点组 / 按名字取 socket
#   ③ 状态   只读判断（是否已烘焙、签名、进度）；允许缓存，由动作层失效
#   ④ 动作   烘焙 / 清缓存 / 写参数 / 绑定 / 新建
#   ⑤ 操作符 只做包装，不写业务逻辑
#   ⑥ 面板   只读状态层 + 渲染，禁止任何 IO（os / frame_set / bpy.ops）
#   ⑦ 注册   类列表、定时器、启动校验
#
# 引用规则（v2.5.7 起强制，有 tests/test_guards.py 挡着）：
#   · 页面取参数**只准引用具名常量**（BOUNDARY_ITEMS / FORCE_ITEMS …），
#     禁止 GROUPS[i] / GROUPS[-1] 之类的位置下标 —— 往列表里加一组就会静默顶掉别的页面
#   · 「设 UI 元数据 / 挂属性驱动 / 幂等连线」只准走
#     _set_prop_ui / _add_prop_driver / _relink，不准再手抄 driver_add 样板
#   · 旧工程迁移只准挂在 ensure_migrations() 一个入口，别往 ensure_* 里互相调
#   · 面板层零 IO、生成区勿手改（重跑 tools/export_nodes.py）
# ------------------------------------------------------------------

import bpy
import os
import time
from bpy.props import StringProperty, FloatProperty, BoolProperty

# ------------------------------------------------------------------
CTRL_NAME = "CTRL_粒子参数"
# v2.5.31：参数存到专属、不会被选中的 Object 上。
# 这样面板可以 layout.prop 真实数据（UI 显示工程里的值），又不会触发 Blender
# “多选对象时批量编辑”的副作用（驱动只接受 Object，不能用 NodeTree/Scene）。
PARAM_NAME = "PARAM_粒子参数"
PARAM_FLAG = "粒子参数载体"
CARRIER_NAME = "CoreFX_粒子"
MOD_NAME = "CoreFX"
NG_NAME = "NG_CoreFX"
GROUP_NODE = "简易粒子系统"
OUT_NODE = "组输出"
COLL_NAME = "粒子系统"
SIG_KEY = "烘焙_状态签名"

EMITTER = "CTRL_发射圆盘"
DIRECTION = "CTRL_发射方向"        # 旧名：仅用于识别未迁移的老工程
DIR_PREFIX = "方向_"               # 新命名：方向_1 / 方向_2 …
DIR_FLAG = "发射方向"              # 布尔标记：Shift+D 复制会连属性一起带过去
DIR_PRIMARY = "发射方向_主"         # 主方向标记：决定谁是力场中心；改名不影响
ANCHOR_NAME = "方向锚点"           # 方向原点（可移动 Empty；整体移动时方向不变）
SYSTEM_ROOT = "粒子系统_根"          # 整包根：所有对象挂在它下面，方便整体选择/移动/复制
SYSTEM_ROOT_FLAG = "系统根"          # 根的标记：禁用时根名会加「[关] 」前缀，不能靠名字找
SYSTEM_NAME_PREFIX = "粒子系统_"      # 根名去掉它 → 子项名后缀（粒子系统_集中 → *_集中）
ROOT_NAME_KEY = "系统根_名称"         # 上次同步时的根名：没变就不动子项，避免覆盖手动改名
DISABLED_TAG = "[关] "               # 禁用前缀：Outliner 与视口都能一眼看到
COLOR_OFF = (0.85, 0.22, 0.18, 1.0)  # 禁用时对象颜色（Outliner 颜色列 / 视口线框）
COLOR_ON = (1.0, 1.0, 1.0, 1.0)
REGION = "CTRL_显示区域"

# 节点组里承载引用对象的节点名
NODE_EMITTER = "物体信息"
NODE_REGION = "OI_显示区域"
NODE_DIRECTION = "物体信息.001"

# ---- 力场（v2.5.5）：让轨迹画出弧线 ----
# 现有运动是「初速度 + 随机 + 阻尼」的直线积分；`简易粒子系统` 上有个一直空着的
# 「加速度矢量（累积）」输入，每帧累加进速度 ⇒ 位置呈二次增长，天然出弧线。
# 这里把两股力合成后喂给它，中心都取 `CTRL_发射方向`（复用现有控制部件）：
#   风力   = 该物体旋转的本地 +Z 方向 × 风力 × 衰减(距离)     —— 有范围的定向风
#   径向力 = normalize(粒子位置 - 中心) × 径向力 × 衰减(距离)  —— 正=推离、负=吸引
# 衰减用 SMOOTHSTEP：距离 0 处满力，到「范围」归零。
# 注意：力与速度同向时只变速不成弧；要出弧需让风向与初速度错开（转一下那个空），
# 或直接用径向力 —— 它天然带垂直分量，一定会弯。
WIND_KEY = "力_风强度"
WIND_RANGE_KEY = "力_风范围"
RADIAL_KEY = "力_径向强度"
RADIAL_RANGE_KEY = "力_径向范围"
FORCE_KEYS = (WIND_KEY, WIND_RANGE_KEY, RADIAL_KEY, RADIAL_RANGE_KEY)
FORCE_NODES = ("风向", "风衰减", "风力幅度", "风力",
               "力径向", "力距离", "径向单位", "径向衰减", "径向幅度", "径向力",
               "力合成")

# 影响范围可视化：两个线框球空物体，半径由 driver 跟随「风力范围 / 径向范围」。
# 用 Empty 而不是网格 —— 空物体不进渲染，只在视口里提示作用边界。
# 挂在 CTRL_发射方向 下面，力场中心移到哪球就跟到哪。
RANGE_WIND_NAME = "CTRL_风力范围"
RANGE_RADIAL_NAME = "CTRL_径向范围"
RANGE_NAMES = (RANGE_WIND_NAME, RANGE_RADIAL_NAME)

# ---- 多发射方向（v2.5.9）----
# `CTRL_发射方向` 的每个同名副本（.001/.002…）都是一股方向；粒子出生时**就近认主**。
# 方向定义沿用现有约定 normalize(空位置 − 锚点合并XYZ)，所以主空行为与从前一致。
# 数量是用户动态加减的，生成区只能是固定节点树 ⇒ 整条链放在迁移层 ensure_multi_direction()。
MAX_DIRECTION = 4
MD_PREFIX = "多向."

# 各页要画的参数表。面板页**按名字引用这两个常量**，别写 GROUPS[-1] 之类的下标 ——
# v2.5.5 往 GROUPS 末尾追加「力场」组后，_page_region 的 GROUPS[-1] 就指到了力场，
# 显示区域页的杀死强度/噪波被顶掉（v2.5.7 修）。加组/调顺序都不会再影响页面。
BOUNDARY_ITEMS = [("边界_裁切总控", "整体强度·裁切"),
                  ("边界_杀死强度", "杀死强度"), ("边界_内收", "向内收"),
                  ("边界_噪波总控", "整体强度·噪波"),
                  ("边界_噪波强度", "噪波强度"), ("边界_噪波缩放", "噪波缩放")]
FORCE_ITEMS = [(WIND_KEY, "风力"), (WIND_RANGE_KEY, "风力范围"),
               (RADIAL_KEY, "径向力"), (RADIAL_RANGE_KEY, "径向范围")]

GROUPS = [
    ("形状", [("形状_密度", "密度"), ("形状_生命周期", "生命周期"),
              ("形状_随机种子", "随机种子")]),
    ("尺寸", [("形状_最小尺寸", "最小尺寸"), ("形状_最大尺寸", "最大尺寸")]),
    ("运动", [("运动_初速度", "初速度"), ("运动_随机初速度", "随机初速度")]),
    ("阻尼", [("运动_空气阻力", "空气阻力")]),
    ("时间", [("时间_起始帧", "起始帧"), ("时间_结束帧", "结束帧")]),
    ("边界", BOUNDARY_ITEMS),
    ("力场", FORCE_ITEMS),
]

# 参数表是唯一来源：面板显示和缓存签名都从这里推导
SIG_KEYS = [key for _title, _items in GROUPS for key, _label in _items]

# 阻尼：面板 0..100 → 节点组 0..0.005（实测 0.02 以上就完全刹停，有效区间极窄）
DAMP_KEY = "运动_空气阻力"
DAMP_STEP = 20000.0
DAMP_NAME = "空气阻力"

# socket 一律按名字取。这里只是"期望位置"，用于启动校验，不参与绑定。
EXPECTED_SOCKETS = {
    "密度": 3, "随机种": 4, "起始帧": 5, "结束帧": 6, "生命周期": 7,
    "初速度矢量（恒定）": 9, DAMP_NAME: 16,
}

# 烘焙体积超过这个值就弹二次确认（GB）
BAKECONFIRM_GB = 0.5

# 发射模式：(key, 菜单文字, 发射体/毛发, 在体积中散布)
EMIT_MODES = (
    ("SURFACE", "表面发射", True, False),
    ("VOLUME", "体积发射", True, True),
    ("HAIR", "毛发 / 曲线", False, False),
)
EMIT_SOCKET = "发射体/毛发"
VOL_SOCKET = "在体积中散布"

# ---- 从零搭建系统所需的规格（纯代码，无资产依赖）----
BALL_OBJ = "GEO_粒子小球"

# 参数 → 驱动的绑定规格：(属性名, 节点路径, 变量名, 表达式)
# 整体放慢：直接缩放"每帧位置增量"，轨迹形状不变、只是变慢，任意倍率。
# 实现是往位置更新链里插一个 SCALE 节点（V × 系数 → Set Position.Offset），
# 系数由本参数经 driver 驱动。不改 fps、不改帧数、不动任何接口。
TIME_STEPS = (
    (1.00, "100%"),
    (0.50, "50%"),
    (0.25, "25%"),
    (0.10, "10%"),
    (0.02, "2%"),
)
SCALE_KEY = "运动_时间缩放"
SCALE_NODE = "缩放系数"
GROUP_INNER = "简易粒子系统"  # 系数节点在子组里，驱动要挂在子组上

# 边界「整体强度」拆成两路独立总控（v2.5.13）：
#   裁切总控 → 乘「内收项」（与杀死强度同组：杀死强度是该通道的斜率）
#   噪波总控 → 乘「噪波项」并把「噪波缩放」一起缩放
# 两路严格正交：调任一路不会影响另一组。默认都为 1.0 = 与原行为完全等价。
BOOST_CUT_KEY = "边界_裁切总控"
BOOST_NOISE_KEY = "边界_噪波总控"

# 速度系数的自定义属性 UI 元数据。原本没设，Blender 给的是 ±3.4e38 软范围，
# 滑块根本没法拖。这里只限「非正」（min=1e-6），上限放到 1e6 让手输任意正数；
# soft_max 只影响滑块拖动范围，不影响直接输入的值。
SCALE_UI = {
    "min": 1e-6, "max": 1e6,
    "soft_min": 0.0, "soft_max": 4.0,
    "step": 0.1, "precision": 3, "default": 1.0,
    "description": "速度系数：<1 减速 / 1 原速 / >1 加速；可输入任意正数，位移与发射量同步缩放",
}

# 驱动表达式里除主变量外还需要注入的变量（名字 → 控制器属性）
# 目前只有密度用到 scale：发射量随时间缩放一起变，避免慢放堆积
EXTRA_DRIVER_VARS = {"scale": SCALE_KEY,
                     "boost_cut": BOOST_CUT_KEY,
                     "boost_noise": BOOST_NOISE_KEY}

# ---- 边界内收 + 噪波（v2.5.4）----
# 原链路：区域淡出 = clamp(1 - k*外部距离, 0, 1)。区域内外部距离恒为 0，
# 所以 k 再大也只能删飞出顶面的粒子（实测约 8900 个就饱和），杀不到区域内部。
# 新链路把 Value 换成「外部距离 + (内收 + 噪波) * 杀死距离」：
#   区域淡出 = clamp(1 - k*d - u - a*(2*noise-1), 0, 1)
#   u = 边界_内收/100，a = 边界_噪波强度/100，noise ∈ [0,1] 来自粒子位置的 3D 噪波
# 内收 / 噪波强度按「杀死距离 = 1/k」归一化 ⇒ 改杀死强度不用重调这两个参数。
# 默认 0/0/5 时附加量恒为 0，链路对求值完全中性，老工程加载后画面不会变。
INWARD_KEY = "边界_内收"
NOISE_AMP_KEY = "边界_噪波强度"
NOISE_SCALE_KEY = "边界_噪波缩放"

BOUNDARY_KEYS = (INWARD_KEY, NOISE_AMP_KEY, NOISE_SCALE_KEY,
                 BOOST_CUT_KEY, BOOST_NOISE_KEY)
BOUNDARY_NODES = ("噪波纹理", "噪波展宽", "噪波中心", "噪波加权",
                  "噪波总控", "内收系数", "裁切总控",
                  "内收合成", "内收距离", "边界距离")

BOUNDARY_UI = {
    INWARD_KEY: {
        "min": 0.0, "max": 100.0, "soft_min": 0.0, "soft_max": 100.0,
        "step": 1.0, "precision": 1, "default": 0.0,
        "description": "向内收：0=原边界，100=杀死线推进到区域内部（区内粒子全删）；按杀死距离归一化",
    },
    NOISE_AMP_KEY: {
        "min": 0.0, "max": 100.0, "soft_min": 0.0, "soft_max": 100.0,
        "step": 1.0, "precision": 1, "default": 0.0,
        "description": "噪波强度：把杀死边界变成起伏不平的噪波面，0=平直边界；按杀死距离归一化",
    },
    NOISE_SCALE_KEY: {
        "min": 0.0, "max": 1000.0, "soft_min": 0.0, "soft_max": 50.0,
        "step": 0.1, "precision": 1, "default": 5.0,
        "description": "噪波缩放：数值越大噪波越密（空间频率越高），0=全场恒定",
    },
    BOOST_CUT_KEY: {
        "min": 0.0, "max": 10.0, "soft_min": 0.0, "soft_max": 5.0,
        "step": 0.1, "precision": 2, "default": 1.0,
        "description": "裁切整体强度：乘在「向内收」上，和杀死强度同组；1=原样、2=翻倍、0=内收失效",
    },
    BOOST_NOISE_KEY: {
        "min": 0.0, "max": 10.0, "soft_min": 0.0, "soft_max": 5.0,
        "step": 0.1, "precision": 2, "default": 1.0,
        "description": "噪波整体强度：同时乘「噪波强度」与「噪波缩放」；1=原样、2=更明显也更密、0=噪波消失",
    },
}

# 三个新参数各自的驱动。表达式里的 /100 把面板百分比换成归一化系数，
# 这样不用额外加除法节点。
BOUNDARY_DRIVER_SPECS = (
    # 噪波缩放跟着噪波总控一起缩放（总控越大，噪波又强又密）
    (NOISE_SCALE_KEY, 'nodes["噪波纹理"].inputs[2].default_value', "v", "v * boost_noise"),
    (NOISE_AMP_KEY, 'nodes["噪波加权"].inputs[1].default_value', "v", "v / 100"),
    # 内收改由独立 Value 节点承载，再乘裁切总控（v2.5.13）
    (INWARD_KEY, 'nodes["内收系数"].outputs[0].default_value', "v", "v / 100"),
    (BOOST_CUT_KEY, 'nodes["裁切总控"].inputs[1].default_value', "v", "v"),
    (BOOST_NOISE_KEY, 'nodes["噪波总控"].inputs[1].default_value', "v", "v"),
)

# 力场四个参数的自定义属性 UI 元数据。强度允许负数（反向），范围必须 > 0。
FORCE_UI = {
    WIND_KEY: {
        "min": -100.0, "max": 100.0, "soft_min": -20.0, "soft_max": 20.0,
        "step": 0.1, "precision": 1, "default": 0.0,
        "description": "风力：沿发射方向物体的旋转 +Z 推；正=同向、负=反向。只在「风力范围」内生效",
    },
    WIND_RANGE_KEY: {
        "min": 0.1, "max": 1000.0, "soft_min": 0.1, "soft_max": 20.0,
        "step": 0.1, "precision": 1, "default": 2.0,
        "description": "风力范围：以发射方向物体的位置为中心的半径，越远越弱，到此归零",
    },
    RADIAL_KEY: {
        "min": -100.0, "max": 100.0, "soft_min": -20.0, "soft_max": 20.0,
        "step": 0.1, "precision": 1, "default": 0.0,
        "description": "径向力：正=推离中心、负=吸引向中心。天然带垂直分量，一定会让轨迹弯成弧",
    },
    RADIAL_RANGE_KEY: {
        "min": 0.1, "max": 1000.0, "soft_min": 0.1, "soft_max": 20.0,
        "step": 0.1, "precision": 1, "default": 2.0,
        "description": "径向范围：以发射方向物体的位置为中心的半径，越远越弱，到此归零",
    },
}

# 风力幅度 = 风力 × 风衰减，径向幅度 = 径向力 × 径向衰减，所以强度只驱动 MULTIPLY 的 in0
FORCE_DRIVER_SPECS = (
    (WIND_KEY, 'nodes["风力幅度"].inputs[0].default_value', "v", "v"),
    (WIND_RANGE_KEY, 'nodes["风衰减"].inputs[2].default_value', "v", "v"),
    (RADIAL_KEY, 'nodes["径向幅度"].inputs[0].default_value', "v", "v"),
    (RADIAL_RANGE_KEY, 'nodes["径向衰减"].inputs[2].default_value', "v", "v"),
)

DRIVER_SPECS = (
    # 密度乘上时间缩放：慢放时发射量同步减少，否则粒子走得慢却照常出生 → 堆积
    ("形状_密度", 'nodes["简易粒子系统"].inputs[3].default_value', "v", "v * scale"),
    ("形状_生命周期", 'nodes["简易粒子系统"].inputs[7].default_value', "v", "v"),
    ("形状_随机种子", 'nodes["简易粒子系统"].inputs[4].default_value', "v", "v"),
    ("运动_初速度", 'nodes["矢量运算.002"].inputs[3].default_value', "v", "v"),
    ("时间_起始帧", 'nodes["简易粒子系统"].inputs[5].default_value', "v", "v"),
    ("时间_结束帧", 'nodes["简易粒子系统"].inputs[6].default_value', "v", "v"),
    ("形状_随机种子", 'nodes["尺寸随机"].inputs[3].default_value', "v", "v + 37"),
    ("形状_最小尺寸", 'nodes["尺寸映射"].inputs[3].default_value', "val", "val"),
    ("形状_最大尺寸", 'nodes["尺寸映射"].inputs[4].default_value', "val", "val"),
    ("形状_随机种子", 'nodes["速度随机"].inputs[3].default_value', "v", "v + 73"),
    ("运动_随机初速度", 'nodes["随机速度幅度"].inputs[3].default_value', "v", "v"),
    ("边界_杀死强度", 'nodes["杀死距离"].inputs[1].default_value', "v", "v"),
    (SCALE_KEY, 'nodes["缩放系数"].outputs[0].default_value', "v", "v", GROUP_INNER),
) + BOUNDARY_DRIVER_SPECS + FORCE_DRIVER_SPECS

DEFAULT_PARAMS = {
    "形状_密度": 500.0,
    "形状_生命周期": 1000.0,
    "形状_随机种子": 133.0,
    "形状_最小尺寸": 0.005,
    "形状_最大尺寸": 0.01,
    "运动_初速度": 1.0,
    "运动_随机初速度": 0.2,
    BOOST_CUT_KEY: 1.0,
    BOOST_NOISE_KEY: 1.0,
    "边界_杀死强度": 1.22,
    INWARD_KEY: 0.0,
    NOISE_AMP_KEY: 0.0,
    NOISE_SCALE_KEY: 5.0,
    WIND_KEY: 0.0,
    WIND_RANGE_KEY: 2.0,
    RADIAL_KEY: 0.0,
    RADIAL_RANGE_KEY: 2.0,
    "时间_起始帧": 0.0,
    "时间_结束帧": 1000.0,
}

DEFAULT_EXTRA = {
    "烘焙_起始帧": 0.0, "烘焙_结束帧": 1080.0,
    "面板_双列": 1.0, "运动_空气阻力": 0.0,
    SCALE_KEY: 1.0,
}

_busy = {"flag": False}

# 烘焙进度（存在控制器上，重开文件也能看到上次状态）
PROG_KEY = "烘焙_进度"
CUR_KEY = "烘焙_当前"
STAT_KEY = "烘焙_状态"
TOTAL_KEY = "烘焙_总数"


def log(*args):
    print("[Cherrivalier]", *args)


def set_progress(cur, total, state=None, ctrl_ob=None):
    c = ctrl_ob if ctrl_ob is not None else ctrl()
    if not c:
        return
    c[CUR_KEY] = int(cur)
    c[TOTAL_KEY] = int(total)
    c[PROG_KEY] = 0.0 if total <= 0 else min(1.0, max(0.0, cur / float(total)))
    if state is not None:
        c[STAT_KEY] = state


def get_progress(ctrl_ob=None):
    c = ctrl_ob if ctrl_ob is not None else ctrl()
    if not c:
        return 0.0, 0, 0, "空闲"
    return (float(c.get(PROG_KEY, 0.0)), int(c.get(CUR_KEY, 0)),
            int(c.get(TOTAL_KEY, 0)), str(c.get(STAT_KEY, "空闲")))


def redraw_ui():
    try:
        for area in bpy.context.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
    except Exception:
        pass


# ---------------- 当前系统解析（v2.5.25）----------------
# 面板 / 动作按「选中对象所属的系统」工作：选中哪套系统的任意部件就操作哪套；
# 没选中系统对象时沿用上一次的系统（sticky）；都没有才回退到原始系统。
# 原始系统（固定名）只留给初始化与旧工程迁移，副本不参与迁移。
_AUTO = object()
_active_system = {"ctrl": None}


def _tpl_ctrl():
    """原始系统的控制器（固定名）。初始化 / 迁移只认它。

    控制器跟着根名改了名（CTRL_粒子参数_集中）时，用模板节点组的驱动反查；
    否则迁移会在改名后突然失效。
    """
    try:
        ob = bpy.data.objects.get(CTRL_NAME)
        if ob is not None:
            return ob
    except Exception:
        pass
    ng = _tpl_ng()
    return _ctrl_from_ng(ng) if ng is not None else None


def _tpl_ng():
    try:
        return bpy.data.node_groups.get(NG_NAME)
    except Exception:
        return None


def _root_of_object(ob):
    """对象所属系统的根（带「系统根」标记）；不属于系统返回 None。

    注意：系统根自己可能还被挂在外部空物体下（比如用户用一个空物体做
    180° 旋转中心）。归属要在**最近的**「系统根」处停下，不能一路走到顶。
    """
    if ob is None:
        return None
    o = ob
    while o is not None:
        if o.get(SYSTEM_ROOT_FLAG):
            return o
        o = o.parent
    return None


def _ctrl_from_ng(ng):
    """从节点组的属性驱动反查控制器（按名字前缀，副本也认）。

    v2.5.31 起驱动目标多为 PARAM_参数载体，按同名后缀反查对应 CTRL。
    """
    try:
        ad = ng.animation_data
        if not ad:
            return None
        for fc in ad.drivers:
            for v in fc.driver.variables:
                for t in v.targets:
                    ob = getattr(t, "id", None)
                    if ob is None:
                        continue
                    nm = getattr(ob, "name", "")
                    if nm.startswith(CTRL_NAME):
                        return ob
                    if nm.startswith(PARAM_NAME):
                        ctrl_name = nm.replace(PARAM_NAME, CTRL_NAME, 1)
                        found = bpy.data.objects.get(ctrl_name)
                        if found is not None:
                            return found
    except Exception:
        pass
    return None


def _ctrl_of_object(ob):
    """对象 → 所属系统的控制器。根 / 任意部件 / 载体都认。"""
    if ob is None:
        return None
    if ob.name.startswith(CTRL_NAME):
        return ob
    root = _root_of_object(ob)
    if root is not None:
        stack = list(root.children)
        while stack:
            o = stack.pop()
            if o.name.startswith(CTRL_NAME):
                return o
            # 控制器被改名时：从载体节点组的驱动反查
            for m in o.modifiers:
                ng = getattr(m, "node_group", None)
                if (m.type == 'NODES' and ng is not None
                        and ng.name.startswith(NG_NAME)):
                    co = _ctrl_from_ng(ng)
                    if co is not None:
                        return co
            stack.extend(o.children)
    for m in ob.modifiers:
        ng = getattr(m, "node_group", None)
        if (m.type == 'NODES' and ng is not None
                and ng.name.startswith(NG_NAME)):
            return _ctrl_from_ng(ng)
    return None


def _valid_ctrl(ob):
    if ob is None:
        return None
    try:
        cur = bpy.data.objects.get(ob.name)
    except Exception:
        return None
    return cur if cur is ob else None


def _resolve_ctrl():
    """当前系统 = 活动对象 > 其他选中对象 > 上次的系统 > 原始系统。"""
    try:
        candidates = [bpy.context.active_object] + list(bpy.context.selected_objects)
    except Exception:
        candidates = []
    seen = set()
    for ob in candidates:
        if ob is None or ob.name in seen:
            continue
        seen.add(ob.name)
        co = _ctrl_of_object(ob)
        if co is not None:
            _active_system["ctrl"] = co
            return co
    co = _valid_ctrl(_active_system["ctrl"])
    if co is not None:
        return co
    return _tpl_ctrl()


def _set_active_ctrl(ob):
    """外部动作（如整体复制）主动切换当前系统。"""
    _active_system["ctrl"] = _valid_ctrl(ob)


def _system_ctrls():
    """所有粒子系统的控制器（原件 + 副本），按名字排序，原件在前。"""
    out = []
    for ob in bpy.data.objects:
        if ob.name.startswith(CTRL_NAME):
            out.append(ob)
    out.sort(key=lambda o: o.name)
    return out


def _is_ancestor_of(a, b):
    """a 是否是 b 的（严格）祖先。"""
    p = b.parent if b is not None else None
    while p is not None:
        if p is a:
            return True
        p = p.parent
    return False


def _direction_affects(ob, root):
    """方向是否作用于 root 这套系统。

    - 方向在某个系统根下：只作用于那套系统（私有）
    - 方向没有系统根祖先，但挂在包含 root 的外层父级下：共享
    - 两层都不在：不生效
    """
    if root is None:
        return _root_of_object(ob) is None
    sr = _root_of_object(ob)
    if sr is not None:
        return sr is root
    p = ob.parent
    while p is not None:
        if p is root or _is_ancestor_of(p, root):
            return True
        p = p.parent
    return False


def _ng_of_ctrl(co):
    ob, m = _carrier_of(co)
    return m.node_group if m is not None else None


def ctrl():
    try:
        return _resolve_ctrl()
    except Exception:
        return None


def _params_of_ctrl(co):
    """控制器 → 这套系统专属的参数承载 Object。"""
    if co is None:
        return None
    ob = _find_system_object(co, PARAM_NAME)
    if ob is not None:
        return ob
    fixed = PARAM_NAME if co.name == CTRL_NAME else co.name.replace(CTRL_NAME, PARAM_NAME, 1)
    return bpy.data.objects.get(fixed)


def params():
    return _params_of_ctrl(ctrl())


def _all_params():
    return [p for p in (_params_of_ctrl(co) for co in _system_ctrls()) if p is not None]


def _tpl_params():
    return _params_of_ctrl(_tpl_ctrl())


def _modifier_of(ob):
    if ob is None:
        return None
    m = ob.modifiers.get(MOD_NAME)
    if m is not None and m.type == 'NODES':
        return m
    for m in ob.modifiers:
        if (m.type == 'NODES' and m.node_group is not None
                and m.node_group.name.startswith(NG_NAME)):
            return m
    return None


def carrier():
    ob, _m = _carrier_of(ctrl())
    return ob


def modifier():
    return _modifier_of(carrier())


def node_group():
    m = modifier()
    return m.node_group if m is not None else None


def group_node(ng=None):
    """外层节点组里承载模拟的那个组节点"""
    ng = ng or node_group()
    return ng.nodes.get(GROUP_NODE) if ng else None


def socket_of(name, ng=None):
    """按名字取组节点的输入 socket；取不到返回 None（不静默串位）"""
    grp = group_node(ng)
    if grp is None:
        return None
    try:
        return grp.inputs[name]
    except (KeyError, TypeError):
        return None


def check_sockets():
    """启动校验：被驱动的 socket 名字是否还在期望位置。返回问题列表。"""
    ng = _tpl_ng()
    grp = group_node(ng) if ng is not None else None
    if grp is None:
        return []
    problems = []
    names = [s.name for s in grp.inputs]
    for name, idx in EXPECTED_SOCKETS.items():
        if name not in names:
            problems.append("缺少 socket「%s」" % name)
        elif names.index(name) != idx:
            problems.append("socket「%s」位置变了：期望 [%d]，实际 [%d]"
                            % (name, idx, names.index(name)))
    return problems


def coll():
    try:
        return (bpy.data.collections.get(COLL_NAME)
                or bpy.context.scene.collection)
    except Exception:
        return None


# ---------------- 缓存相关 ----------------
def cache_dir():
    mod = modifier()
    if not mod or not mod.bake_directory:
        return ""
    return bpy.path.abspath(mod.bake_directory)


def bake_range(ctrl_ob=None):
    c = ctrl_ob if ctrl_ob is not None else ctrl()
    try:
        scene_end = int(bpy.context.scene.frame_end)
    except Exception:
        scene_end = 1080
    p = _params_of_ctrl(c)
    s = int(p.get("烘焙_起始帧", 0)) if p else 0
    e = int(p.get("烘焙_结束帧", scene_end)) if p else scene_end
    return (s, e) if e >= s else (s, s)


def signature(ctrl_ob=None):
    c = ctrl_ob if ctrl_ob is not None else ctrl()
    if not c:
        return ""
    p = _params_of_ctrl(c)
    vals = [round(float(p.get(k, 0.0)), 5) for k in SIG_KEYS] if p else [0.0] * len(SIG_KEYS)
    s, e = bake_range(c)
    # socket 的实际值也进签名：手改修改器面板后能被识别成"过期"
    sock = socket_of(DAMP_NAME, _ng_of_ctrl(c))
    damp = round(float(sock.default_value), 8) if sock is not None else 0.0
    return "|".join(str(v) for v in vals) + "|%d|%d|%.8f" % (s, e, damp)


def estimate_bake_gb():
    """【已废弃，别再用】粗估烘焙体积。

    历史标定（密度 10 × 1080 帧 ≈ 1.57 GB）来自早期简单场景，对多实例/多属性的
    工程严重失真，用户反馈「缓存计算不对、大小也不对」。v2.5.11 起面板不再显示
    估算数字，改为烘前提示「会占较多缓存」、烘后用 cache_size_bytes() 实测。
    留着这个函数只为兼容旧调用，恒返回 0。
    """
    return 0.0


def _dir_mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0.0


_size_probe = {"key": None, "val": 0}


def cache_size_bytes():
    """实测磁盘缓存占用（只统计每个 bake_id 的 blobs/ 与 meta/ 下的文件）。

    按目录 mtime 做键缓存，绘制安全（不像整树遍历那样每帧跑）。
    烘焙进行中直接返回上次的值，避免边写边扫。
    """
    mod = modifier()
    d = cache_dir()
    if not mod or not d or not os.path.isdir(d):
        return 0
    try:
        key = (d, tuple((b.bake_id,
                         _dir_mtime(os.path.join(d, str(b.bake_id), "blobs")),
                         _dir_mtime(os.path.join(d, str(b.bake_id), "meta")))
                        for b in mod.bakes))
    except Exception:
        key = None
    if key is not None and _size_probe["key"] == key:
        return _size_probe["val"]
    if _busy.get("flag"):
        # 烘焙中不扫；只有缓存属于当前这套系统时才复用上次的值
        return _size_probe["val"] if _size_probe["key"] == key else 0
    total = 0
    for b in mod.bakes:
        base = os.path.join(d, str(b.bake_id))
        for sub in ("blobs", "meta"):
            p = os.path.join(base, sub)
            if not os.path.isdir(p):
                continue
            for root, _dirs, files in os.walk(p):
                for f in files:
                    try:
                        total += os.path.getsize(os.path.join(root, f))
                    except OSError:
                        pass
    if key is not None:
        _size_probe["key"] = key
        _size_probe["val"] = total
    return total


def fmt_bytes(n):
    """字节数 → 人类可读。实测值专用，别再显示估算。"""
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "0 B"
    if n >= 1024.0 ** 3:
        return "%.2f GB" % (n / 1024.0 ** 3)
    if n >= 1024.0 ** 2:
        return "%.1f MB" % (n / 1024.0 ** 2)
    if n >= 1024.0:
        return "%.0f KB" % (n / 1024.0)
    return "%d B" % int(n)


def blend_size_bytes():
    """实测当前 .blend 文件体积；未保存或读不到返回 0。

    状态层做的 stat，面板只读结果 —— 面板层禁止直接碰 os（test_guards 会拦）。
    """
    fp = bpy.data.filepath
    if not fp:
        return 0
    try:
        return os.path.getsize(fp)
    except OSError:
        return 0


def baked_blocks():
    """已烘焙的帧数据块数量（内存态判断，不碰磁盘）"""
    mod = modifier()
    if not mod:
        return 0
    n = 0
    try:
        for b in mod.bakes:
            n += len(b.data_blocks)
    except Exception:
        return n
    return n


_disk_probe = {"key": None, "val": False}


def disk_baked():
    """磁盘上是否真有缓存文件。只探 blobs 目录第一个条目，不遍历整棵树。"""
    mod = modifier()
    d = cache_dir()
    if not mod or not d or not os.path.isdir(d):
        return False
    try:
        key = (d, tuple((b.bake_id, os.path.getmtime(os.path.join(d, str(b.bake_id))))
                        for b in mod.bakes))
    except OSError:
        key = None
    if key is not None and _disk_probe["key"] == key:
        return _disk_probe["val"]
    found = False
    for b in mod.bakes:
        try:
            with os.scandir(os.path.join(d, str(b.bake_id), "blobs")) as it:
                for _e in it:
                    found = True
                    break
        except OSError:
            continue
        if found:
            break
    _disk_probe["key"] = key
    _disk_probe["val"] = found
    return found


def invalidate_bake_state():
    _disk_probe["key"] = None
    _size_probe["key"] = None


def is_baked():
    if baked_blocks() > 0:
        return True
    return disk_baked()


def needs_bake(ctrl_ob=None):
    c = ctrl_ob if ctrl_ob is not None else ctrl()
    if not c:
        return False
    if not is_baked():
        return True
    return str(c.get(SIG_KEY, "")) != signature(c)


def fix_meta_dirs(mod=None):
    mod = mod if mod is not None else modifier()
    if not mod or not mod.bake_directory:
        return
    d = bpy.path.abspath(mod.bake_directory)
    for b in mod.bakes:
        for sub in (os.path.join(d, str(b.bake_id), "meta"),
                    os.path.join(d, str(b.bake_id), "blobs"),
                    os.path.join(d, "meta"), os.path.join(d, "blobs")):
            try:
                os.makedirs(sub, exist_ok=True)
            except Exception:
                pass


def bake_cache(start=None, end=None, ctrl_ob=None):
    co = ctrl_ob if ctrl_ob is not None else ctrl()
    ob, mod = _carrier_of(co)
    if not ob or not mod:
        return False
    sc = bpy.context.scene
    s, e = bake_range(co)
    if start is not None:
        s = int(start)
    if end is not None:
        e = int(end)
    if e < s:
        e = s
    _busy["flag"] = True
    try:
        mod.bake_target = 'DISK'
        if not mod.bake_directory:
            mod.bake_directory = "//bakes/particles"
        for b in mod.bakes:
            b.bake_mode = 'ANIMATION'
            # 必须关掉自定义范围：开着时操作符会忽略场景区间，
            # 直接按记录的 frame_start..frame_end 全段烤（实测点烤 0..2 却写了 1.57 GB）
            try:
                b.use_custom_simulation_frame_range = False
            except Exception:
                pass
            try:
                b.bake_target = 'DISK'
            except Exception:
                pass
        old = (sc.frame_start, sc.frame_end, sc.frame_current)
        sc.frame_start, sc.frame_end = s, e
        try:
            with bpy.context.temp_override(object=ob, active_object=ob,
                                           selected_objects=[ob],
                                           selected_editable_objects=[ob]):
                bpy.ops.object.simulation_nodes_cache_bake()
        finally:
            sc.frame_start, sc.frame_end = old[0], old[1]
            try:
                sc.frame_set(old[2])
            except Exception:
                pass
        c = co
        if c:
            c[SIG_KEY] = signature(c)
        return True
    except Exception as ex:
        log("烘焙失败:", ex)
        return False
    finally:
        invalidate_bake_state()
        _busy["flag"] = False


def clear_cache(ctrl_ob=None):
    co = ctrl_ob if ctrl_ob is not None else ctrl()
    ob, mod = _carrier_of(co)
    if not ob or not mod:
        return False
    try:
        with bpy.context.temp_override(object=ob, active_object=ob,
                                       selected_objects=[ob],
                                       selected_editable_objects=[ob]):
            bpy.ops.object.simulation_nodes_cache_delete()
        fix_meta_dirs(mod)
        invalidate_bake_state()
        c = co
        if c:
            if SIG_KEY in c.keys():
                c[SIG_KEY] = ""
            # v2.5.29：清缓存后进度/状态也要归零。
            # 只清签名会留下「进度：完成 / 100%」但磁盘缓存为 0 的矛盾状态，
            # 面板的烘焙页显示「未烘焙」、进度框却显示「完成」，容易误判。
            set_progress(0, 1, "空闲", c)
        return True
    except Exception as ex:
        log("清理失败:", ex)
        return False


# ---------------- 阻尼（空气阻力）----------------
def damp_k(ctrl_ob=None):
    """节点组的真实阻尼系数（0..0.005）"""
    c = ctrl_ob if ctrl_ob is not None else ctrl()
    p = _params_of_ctrl(c)
    if not p:
        return 0.0
    return max(0.0, float(p.get(DAMP_KEY, 0.0))) / DAMP_STEP


def damp_frames():
    """实测标定：基本停住所需帧数 ≈ 0.7 / k

    早期写的 0.12/k 与实际差一个量级（k=0.005 时算出 24 帧，实测要约 150 帧
    才饱和）。这里按实测重标：k=0.005→140 帧、k=0.0015→467 帧。
    """
    k = damp_k()
    return 0.0 if k <= 0 else 0.7 / k


# ---------------- 属性 / 驱动的公共骨架 ----------------
# 这三个 helper 是「设 UI 元数据 / 挂属性驱动 / 幂等连线」的**唯一实现**。
# 新增参数组时复用它们，别再手抄一份 —— v2.5.7 之前驱动样板抄了 4 份、
# UI 元数据样板 3 份，改一处容易漏三处。规范见 AGENTS「驱动与属性元数据」。

def _set_prop_ui(c, key, ui):
    """幂等设自定义属性的 UI 元数据；已是目标值就跳过（定时器每 0.5 秒会调）。

    ui 可含 min/max/soft_min/soft_max/step/precision/default/description。
    快速路径只比 ui 里**出现过**的 max/precision/default 三项 ——
    step 是 float32（0.1 存成 0.10000000149），比不齐会永不收敛。
    """
    if key not in c.keys():
        c[key] = float(ui.get("default", 0.0))
    try:
        d = c.id_properties_ui(key).as_dict()
        same = True
        if "max" in ui and d.get("max") != ui["max"]:
            same = False
        if "precision" in ui and d.get("precision") != ui["precision"]:
            same = False
        if "default" in ui and abs(float(d.get("default", -1.0))
                                   - float(ui["default"])) >= 1e-6:
            same = False
        if same:
            return True
        c.id_properties_ui(key).update(**ui)
        return True
    except Exception as ex:
        log("属性 UI 元数据设置失败:", key, ex)
        return False


def _add_prop_driver(owner, c, prop, path, var="v", expr="v", extra=None):
    """给 owner 的 path 挂一条 SINGLE_PROP 驱动；已有同路径驱动则跳过。

    owner 可以是节点组，也可以是对象（范围球挂的是对象属性）。
    extra: 表达式里额外引用的变量 {变量名: 控制器属性名}（如密度的 scale）。
    幂等且**不覆盖已有驱动**，避免冲掉用户手改过的表达式。
    """
    try:
        ad = owner.animation_data
        if ad and any(fc.data_path == path for fc in ad.drivers):
            return True
        fc = owner.driver_add(path)
        d = fc.driver
        d.type = 'SCRIPTED'
        while len(d.variables):
            d.variables.remove(d.variables[0])
        v = d.variables.new()
        v.name = var
        v.type = 'SINGLE_PROP'
        v.targets[0].id = c
        v.targets[0].data_path = '["%s"]' % prop
        for name, eprop in (extra or {}).items():
            if name == var or name not in expr:
                continue
            ev = d.variables.new()
            ev.name = name
            ev.type = 'SINGLE_PROP'
            ev.targets[0].id = c
            ev.targets[0].data_path = '["%s"]' % eprop
        d.expression = expr
        return True
    except Exception as ex:
        log("驱动创建失败:", path, ex)
        return False


def _relink(ng, a, ai, b, bi):
    """单输入 socket 的幂等连线：先摘掉旧线再接，避免重复线 / 残留旧路径。"""
    inp = b.inputs[bi]
    for l in list(inp.links):
        ng.links.remove(l)
    ng.links.new(a.outputs[ai], inp)


def ensure_damping_param():
    """初始化阻尼参数：建属性、设范围、清掉历史驱动（现由 apply_damping 直接写）"""
    c, ng = _tpl_params(), _tpl_ng()
    if not c or not ng:
        return False
    if socket_of(DAMP_NAME, ng) is None:
        return False
    if DAMP_KEY not in c.keys():
        c[DAMP_KEY] = 0.0
    _set_prop_ui(c, DAMP_KEY, {
        "min": 0.0, "max": 100.0, "soft_min": 0.0, "soft_max": 100.0,
        "description": "空气阻力：0=匀速不衰减，10≈240帧减速，100≈极快刹停"})
    ad = ng.animation_data
    if ad:
        for fc in list(ad.drivers):
            if "inputs[%d].default_value" % EXPECTED_SOCKETS[DAMP_NAME] in fc.data_path:
                ad.drivers.remove(fc)
                log("已移除旧阻尼驱动:", fc.data_path)
    return True


def apply_damping(ctrl_ob=None):
    """把面板值写进节点组；返回是否真的改了（改了就必须清缓存）"""
    co = ctrl_ob if ctrl_ob is not None else ctrl()
    sock = socket_of(DAMP_NAME, _ng_of_ctrl(co))
    if sock is None:
        return False
    want = damp_k(co)
    if abs(float(sock.default_value) - want) < 1e-9:
        return False
    sock.default_value = want
    invalidate_bake_state()
    return True


# ---------------- 整体放慢 ----------------
def time_scale(ctrl_ob=None):
    c = ctrl_ob if ctrl_ob is not None else ctrl()
    p = _params_of_ctrl(c)
    try:
        v = float(p.get(SCALE_KEY, 1.0)) if p else 1.0
    except (TypeError, ValueError):
        v = 1.0
    return v if v > 0 else 1.0


def ensure_scale_ui():
    """旧工程迁移：给每套参数载体的速度系数补 UI 元数据（滑块能拖、手输不被夹）。"""
    ok = False
    for p in _all_params():
        if _set_prop_ui(p, SCALE_KEY, SCALE_UI):
            ok = True
    return ok


def ensure_emit_scale():
    """旧工程迁移：密度驱动挂上 scale 变量，让发射量随整体放慢一起缩放。

    幂等：变量已在就直接返回。纯内存检查，定时器每 0.5 秒调一次没有开销。
    这样旧工程不用重建系统、不用手改驱动，加载新插件后自动获得 v2.5.0 行为。
    **只做这一件事**：其他迁移请挂到 ensure_migrations()，别塞进这里。
    """
    ng = _tpl_ng()
    c = _tpl_params()
    if not ng or not c or not ng.animation_data:
        return False
    path = 'nodes["简易粒子系统"].inputs[3].default_value'
    for fc in ng.animation_data.drivers:
        if path not in fc.data_path:
            continue
        d = fc.driver
        names = [v.name for v in d.variables]
        if 'scale' in names:
            return True
        main = names[0] if names else 'v'
        ev = d.variables.new()
        ev.name = 'scale'
        ev.type = 'SINGLE_PROP'
        ev.targets[0].id = c
        ev.targets[0].data_path = '["%s"]' % SCALE_KEY
        d.expression = "%s * scale" % main
        return True
    return False


PARAM_KEYS = list(SIG_KEYS) + list(DEFAULT_EXTRA.keys())


def ensure_param_holder():
    """v2.5.31 迁移：为每套系统建专属参数载体，把参数从 CTRL 搬过去并重绑驱动。

    幂等。参数载体不可选中，所以 UI 直接画它的 ID 属性也不会触发 Blender
    的“多选对象批量编辑”；驱动只接受 Object 目标，参数必须留在 Object 上。
    """
    for co in _system_ctrls():
        p = _params_of_ctrl(co)
        if p is None:
            nm = (PARAM_NAME if co.name == CTRL_NAME
                  else co.name.replace(CTRL_NAME, PARAM_NAME, 1))
            ok, _msg = add_control('PARAM', name=nm)
            p = bpy.data.objects.get(nm) if ok else None
        if p is None:
            continue
        for key in PARAM_KEYS:
            if key in co.keys() and key not in p.keys():
                p[key] = co[key]
        # 重绑所有指向旧控制器参数属性的驱动（含子组）
        for ng in bpy.data.node_groups:
            ad = ng.animation_data
            if not ad:
                continue
            for fc in ad.drivers:
                for v in fc.driver.variables:
                    for t in v.targets:
                        try:
                            if t.id is not co:
                                continue
                            path = str(t.data_path)
                            if any(('["%s"]' % k) in path for k in PARAM_KEYS):
                                t.id = p
                        except Exception:
                            pass
    return True


ACTION_FLAG = "参数_动作"


def ensure_param_animation():
    """v2.5.33：每个参数载体使用**自己的 Action 副本**，关键帧互不影响。

    旧工程的关键帧仍在 CTRL_粒子参数 上；参数迁到 PARAM 后驱动读 PARAM，
    必须把 Action 挂到 PARAM。但若多个 PARAM 共用同一个 Action，
    改基础的关键帧会连带改副本（v2.5.32 的问题）。这里给每个 PARAM
    复制独立 Action，保留关键帧/插值/slot；幂等：已是我们建的副本就跳过。
    """
    for co in _system_ctrls():
        p = _params_of_ctrl(co)
        if p is None:
            continue
        ad_co = co.animation_data
        src = ad_co.action if ad_co else None
        if src is None:
            continue
        ad = p.animation_data_create()
        cur = ad.action
        marked = p.get(ACTION_FLAG, "")
        if cur is not None:
            if marked == cur.name and cur.users <= 1:
                continue
            if cur.users <= 1 and cur.name.startswith(p.name):
                p[ACTION_FLAG] = cur.name
                continue
            if cur.users <= 1 and not cur.name.startswith(p.name):
                # 用户自己挂的独立 Action，别覆盖
                continue
        dup = src.copy()
        dup.name = p.name + "Action"
        ad.action = dup
        try:
            if getattr(dup, "is_action_layered", False) and len(dup.slots):
                ad.action_slot = dup.slots[0]
        except Exception as ex:
            log("参数载体 action slot 绑定失败:", p.name, ex)
        p[ACTION_FLAG] = dup.name
    return True


def ensure_migrations():
    """旧工程迁移的**唯一总入口**。幂等；定时器 / load_post / register / build_system 都走这里。

    新增迁移时**只在这里加一行**，别往别的函数里塞。
    历史教训：v2.5.1~v2.5.5 把新迁移一个个塞进 ensure_emit_scale()，结果它名不副实
    （名字是"发射缩放"，实际当总入口用），读代码的人不知道该往哪挂，
    加参数组时就容易漏掉覆盖 —— v2.5.7 的页面错位正是这种"顺手塞"的连带后果。
    """
    for fn in (ensure_param_holder, ensure_param_animation,
               ensure_damping_param, ensure_scale_ui, ensure_emit_scale,
               ensure_boundary_boost, ensure_boundary_noise,
               ensure_force_field,
               ensure_object_spaces,
               ensure_direction_naming, ensure_system_names, ensure_direction_anchor,
               ensure_multi_direction, ensure_system_root):
        try:
            fn()
        except Exception as ex:
            log("迁移失败:", fn.__name__, ex)
    return True


def ensure_boundary_noise():
    """旧工程迁移：补「边界内收 + 噪波」的 7 个节点、10 条连线、3 个属性和驱动。

    幂等：节点/驱动/主连线齐全就直接返回，定时器每 0.5 秒调一次也没有开销。
    三个新属性默认 0/0/5，附加距离恒为 0，迁移后画面与迁移前完全一致。
    节点规格与「生成区」（tools/export_nodes.py 产出的代码）逐项对应，别只改一边。
    """
    c, ng = _tpl_params(), _tpl_ng()
    if not c or not ng:
        return False
    fade = ng.nodes.get("区域淡出")
    ext = ng.nodes.get("外部距离")
    kill = ng.nodes.get("杀死距离")
    pos = ng.nodes.get("粒子位置")
    if not all((fade, ext, kill, pos)):
        return False  # 不是本插件建的树，别乱动

    # ① 旧版「内收」驱动写在 内收合成.inputs[1] 上；v2.5.13 起改由「内收系数」承载。
    # 不删会与新的连线并存（socket 被连线接管后 default_value 失效，留着的驱动只是脏数据）。
    ad0 = ng.animation_data
    if ad0:
        for fc in list(ad0.drivers):
            if fc.data_path == 'nodes["内收合成"].inputs[1].default_value':
                ad0.drivers.remove(fc)
                log("旧内收驱动已移除（改由内收系数承担）")

    # ② 属性 + UI 元数据：只补缺失，不覆盖用户已经调过的值
    for key, ui in BOUNDARY_UI.items():
        _set_prop_ui(c, key, ui)

    # ③ 快速路径：结构完整就直接返回
    ad = ng.animation_data
    paths = {fc.data_path for fc in ad.drivers} if ad else set()
    main_ok = (len(fade.inputs[0].links) == 1
               and fade.inputs[0].links[0].from_node.name == "边界距离")
    if (all(n in ng.nodes for n in BOUNDARY_NODES) and main_ok
            and all(s[1] in paths for s in BOUNDARY_DRIVER_SPECS)):
        return True

    # ③ 建节点（缺哪个补哪个；已存在的只校正 operation / 默认值）
    def math_node(name, op, loc):
        n = ng.nodes.get(name)
        if n is None:
            n = ng.nodes.new("ShaderNodeMath")
            n.name = name
        n.location = loc
        n.warning_propagation = 'ALL'
        n.operation = op
        return n

    noise = ng.nodes.get("噪波纹理")
    if noise is None:
        noise = ng.nodes.new("ShaderNodeTexNoise")
        noise.name = "噪波纹理"
    noise.location = (650.0, -1600.0)
    noise.warning_propagation = 'ALL'
    noise.noise_dimensions = '3D'
    noise.noise_type = 'FBM'
    if not noise.inputs[2].is_linked:
        noise.inputs[2].default_value = BOUNDARY_UI[NOISE_SCALE_KEY]["default"]

    widen = math_node("噪波展宽", 'MULTIPLY', (880.0, -1600.0))
    widen.inputs[1].default_value = 2.0
    center = math_node("噪波中心", 'SUBTRACT', (1100.0, -1600.0))
    center.inputs[1].default_value = 1.0
    weight = math_node("噪波加权", 'MULTIPLY', (1320.0, -1600.0))
    # v2.5.13 两路总控：噪波项乘「噪波总控」，内收项乘「裁切总控」，两路严格正交。
    # 内收原先是直接驱动 内收合成.inputs[1] 的 default_value；要乘总控就必须
    # 先落到一个真实节点上，所以加「内收系数」（Value），驱动改写到它的输出。
    noise_boost = math_node("噪波总控", 'MULTIPLY', (1540.0, -1600.0))
    # Math 节点第二输入新建时是 0：驱动还没生效的话噪波会被乘成 0（看起来像"噪波突然没了"）。
    # 先给 1.0 保底，驱动挂上后由驱动覆盖。
    if not noise_boost.inputs[1].is_linked:
        noise_boost.inputs[1].default_value = 1.0
    coef = ng.nodes.get("内收系数")
    if coef is None:
        coef = ng.nodes.new("ShaderNodeValue")
        coef.name = "内收系数"
    coef.location = (1540.0, -1760.0)
    cut_boost = math_node("裁切总控", 'MULTIPLY', (1760.0, -1760.0))
    if not cut_boost.inputs[1].is_linked:
        cut_boost.inputs[1].default_value = 1.0
    inward = math_node("内收合成", 'ADD', (1980.0, -1600.0))
    dist = math_node("内收距离", 'MULTIPLY', (2200.0, -1600.0))
    boundary = math_node("边界距离", 'ADD', (2420.0, -1450.0))

    # ④ 连线：噪波 → 归一化 → 加权 → ×噪波总控 ┐
    #           内收系数 → ×裁切总控 ──────────┴→ 内收合成 → ×杀死距离 → +外部距离
    _relink(ng, pos, 0, noise, 0)
    _relink(ng, noise, 0, widen, 0)
    _relink(ng, widen, 0, center, 0)
    _relink(ng, center, 0, weight, 0)
    _relink(ng, weight, 0, noise_boost, 0)
    _relink(ng, noise_boost, 0, inward, 0)
    _relink(ng, coef, 0, cut_boost, 0)
    _relink(ng, cut_boost, 0, inward, 1)
    _relink(ng, inward, 0, dist, 0)
    _relink(ng, kill, 0, dist, 1)
    _relink(ng, ext, 0, boundary, 0)
    _relink(ng, dist, 0, boundary, 1)
    _relink(ng, boundary, 0, fade, 0)

    # ⑤ 补驱动（已存在的跳过，避免覆盖用户改过的表达式）
    for prop, path, var, expr in BOUNDARY_DRIVER_SPECS:
        _add_prop_driver(ng, c, prop, path, var, expr)
    try:
        c.update_tag(refresh={'DATA'})
        ng.update_tag()
    except Exception:
        pass
    log("边界内收/噪波链路已迁移（默认 0/0/5，画面不变）")
    return True


def _reparse(fc):
    """改完已存在驱动的表达式后强制重新解析。

    Blender 给「已有」driver 赋 expression 不会立刻重新编译：is_valid 停在 False、
    求值回落默认值 0，而且**不报错**。再赋一次同值才能触发（见问题记录
    「驱动表达式改完不重新解析」）。
    """
    d = fc.driver
    d.expression = d.expression
    try:
        fc.update()
    except Exception:
        pass


def _driver_of(ad, path):
    for fc in ad.drivers:
        if fc.data_path == path:
            return fc
    return None


def _drop_driver_var(ad, path, var):
    """把某条驱动里的指定变量摘掉（用于撤销 v2.5.12 的 boost）。返回是否改动过。"""
    fc = _driver_of(ad, path)
    if fc is None:
        return False
    d = fc.driver
    if var not in [v.name for v in d.variables]:
        return False
    for v in list(d.variables):
        if v.name == var:
            d.variables.remove(v)
    parts = [p.strip() for p in d.expression.split("*") if p.strip() and p.strip() != var]
    d.expression = " * ".join(parts) if parts else "v"
    _reparse(fc)
    return True


def _ensure_driver_var(ad, c, path, var, prop):
    """给已存在的驱动补一个额外变量并把表达式乘上它。返回是否改动过。

    新建驱动（driver_add）不受影响，这条只为「旧工程已有驱动」做升级。
    """
    fc = _driver_of(ad, path)
    if fc is None:
        return False
    d = fc.driver
    if var in [v.name for v in d.variables]:
        return False
    ev = d.variables.new()
    ev.name = var
    ev.type = "SINGLE_PROP"
    ev.targets[0].id = c
    ev.targets[0].data_path = '["%s"]' % prop
    base = d.expression.strip() or "v"
    d.expression = "%s * %s" % (base, var)
    _reparse(fc)
    return True


def ensure_boundary_boost():
    """v2.5.13 迁移：把 v2.5.12 的「单一整体强度」拆成两路正交总控。

    v2.5.12 把 boost 乘在「杀死距离」上（`v * boost`），一调就同时影响内收与噪波。
    v2.5.13：
        裁切总控 → 乘「内收项」（与杀死强度同组）
        噪波总控 → 乘「噪波项」，并让「噪波缩放」一起缩放
    两路默认 1.0，画面与 v2.5.11 完全一致。

    本函数只做三件清理/升级，节点链路由 ensure_boundary_noise 建：
      ① 删掉旧属性「边界_整体强度」
      ② 杀死强度驱动去掉 boost 变量（恢复纯 v）
      ③ 噪波缩放驱动补 boost_noise 变量（旧驱动已存在，_add_prop_driver 会跳过）

    必须排在 ensure_boundary_noise 之前：先清理，再按新规格补驱动。
    """
    c, ng = _tpl_params(), _tpl_ng()
    if not c or not ng:
        return False
    if socket_of(DAMP_NAME, ng) is None:
        return False  # 不是本插件建的树，别乱动

    # ① 旧属性
    if "边界_整体强度" in c.keys():
        del c["边界_整体强度"]
        log("旧「边界_整体强度」已移除（拆成裁切 / 噪波两路）")

    ad = ng.animation_data
    if not ad:
        return False

    # ② 杀死强度恢复纯 v
    if _drop_driver_var(ad, 'nodes["杀死距离"].inputs[1].default_value', "boost"):
        log("杀死强度驱动已恢复为 v（总控改由裁切 / 噪波两路接管）")

    # ③ 噪波缩放补 boost_noise（旧工程的这条驱动已存在，不会被 _add_prop_driver 重建）
    if _ensure_driver_var(ad, c, 'nodes["噪波纹理"].inputs[2].default_value',
                          "boost_noise", BOOST_NOISE_KEY):
        log("噪波缩放驱动已接入噪波总控")

    return True

def _ensure_range_balls(ctrl_ob=None):
    """建/挂两个「影响范围」可视化球（Empty，线框球），返回 (风球, 径向球)。

    空物体不进渲染，只在视口里提示作用边界；半径由 driver 跟随范围参数。
    父级挂在 CTRL_发射方向 上 ⇒ 力场中心移到哪，球就跟到哪。
    幂等：已存在就只补挂载关系，不重复建。
    """
    co = ctrl_ob if ctrl_ob is not None else _tpl_ctrl()
    dirs = _direction_objects(co)
    parent = dirs[0] if dirs else bpy.data.objects.get(DIRECTION)
    c = coll()
    out = []
    for name, kind in ((RANGE_WIND_NAME, 'RANGE_WIND'),
                       (RANGE_RADIAL_NAME, 'RANGE_RADIAL')):
        # 子项会跟着根名改成 CTRL_风力范围_集中，先在本系统里按前缀找；
        # 没有系统根的老工程才退回全局固定名
        ob = _find_system_object(co, name)
        if ob is None and (_root_of_object(co) or getattr(co, "parent", None)) is None:
            ob = bpy.data.objects.get(name)
        if ob is None:
            tmp = "__cpc_new_%s" % kind
            ok, msg = add_control(kind, name=tmp)
            if not ok:
                log("范围球创建失败:", msg)
                out.append(None)
                continue
            ob = bpy.data.objects.get(tmp)
            if ob is not None:
                ob.name = name     # 撞名时 Blender 自动加 .001，仍拿到正确对象
        if ob is None:
            out.append(None)
            continue
        if c is not None:
            # 幂等：已在目标集合且不在别处就别动。
            # unlink+link 会让视口的模拟缓存标记为脏，定时器每 0.5s 调用时会
            # 导致 Simulation Zone 反复重算 —— 视口里粒子看起来一直在跳。
            if list(ob.users_collection) != [c]:
                for col in list(ob.users_collection):
                    try:
                        col.objects.unlink(ob)
                    except RuntimeError:
                        pass
                try:
                    c.objects.link(ob)
                except RuntimeError:
                    pass
        try:
            ob.hide_set(False)
        except RuntimeError:
            pass
        if parent is not None and ob.parent is not parent:
            # 新建对象的 matrix_parent_inverse 是单位阵 ⇒ 直接落在父级原点
            ob.parent = parent
            ob.location = (0.0, 0.0, 0.0)
            ob.rotation_euler = (0.0, 0.0, 0.0)
        out.append(ob)
    return out


def _install_range_ball_drivers(c, balls):
    """给范围球挂 empty_display_size 驱动（半径 = 对应范围参数）"""
    for ob, prop in zip(balls, (WIND_RANGE_KEY, RADIAL_RANGE_KEY)):
        if ob is not None:
            _add_prop_driver(ob, c, prop, "empty_display_size")


def ensure_force_field():
    """旧工程迁移：补「风力 + 径向力」力场的 11 个节点、16 条连线、4 个属性和驱动。

    幂等：节点 / 驱动 / 主连线齐全就直接返回。默认 0/0/2/2 时两股力都是 0，
    附加加速度恒为 0，迁移后画面与迁移前完全一致。
    节点规格与「生成区」（tools/export_nodes.py 产出）逐项对应，别只改一边。
    """
    c, ng = _tpl_params(), _tpl_ng()
    if not c or not ng:
        return False
    pos = ng.nodes.get("粒子位置")
    oi = ng.nodes.get(NODE_DIRECTION)      # CTRL_发射方向：out1=Location out2=Rotation
    grp = ng.nodes.get(GROUP_NODE)
    if not all((pos, oi, grp)):
        return False
    acc_idx = next((i for i, s in enumerate(grp.inputs)
                    if s.name == "加速度矢量（累积）"), -1)
    if acc_idx < 0:
        return False  # 不是本插件建的树，别乱动
    # 坑：node.inputs[i] 每次返回新的 socket 包装对象，不能用 `is` 比较，只能按名字/下标
    acc = grp.inputs[acc_idx]

    # ① 属性 + UI 元数据：只补缺失，不覆盖用户已经调过的值
    for key, ui in FORCE_UI.items():
        _set_prop_ui(c, key, ui)

    # ② 影响范围可视化球 + 半径驱动。必须放在快速路径之前 ——
    # 否则「节点齐全但球没建」的老工程会一直走快速路径，球永远出不来。
    balls = _ensure_range_balls(c)
    _install_range_ball_drivers(c, balls)

    # ③ 快速路径
    ad = ng.animation_data
    paths = {fc.data_path for fc in ad.drivers} if ad else set()
    main_ok = (len(acc.links) == 1 and acc.links[0].from_node.name == "力合成")
    if (all(n in ng.nodes for n in FORCE_NODES) and main_ok
            and all(s[1] in paths for s in FORCE_DRIVER_SPECS)):
        return True

    # ④ 建节点（缺哪个补哪个）
    def vec(name, op, loc):
        n = ng.nodes.get(name)
        if n is None:
            n = ng.nodes.new("ShaderNodeVectorMath")
            n.name = name
        n.location = loc
        n.warning_propagation = 'ALL'
        n.operation = op
        return n

    def mat(name, op, loc):
        n = ng.nodes.get(name)
        if n is None:
            n = ng.nodes.new("ShaderNodeMath")
            n.name = name
        n.location = loc
        n.warning_propagation = 'ALL'
        n.operation = op
        return n

    def fad(name, loc, rng_key):
        n = ng.nodes.get(name)
        if n is None:
            n = ng.nodes.new("ShaderNodeMapRange")
            n.name = name
        n.location = loc
        n.warning_propagation = 'ALL'
        n.interpolation_type = 'SMOOTHSTEP'
        n.data_type = 'FLOAT'
        n.inputs[1].default_value = 0.0
        if not n.inputs[2].is_linked:
            n.inputs[2].default_value = FORCE_UI[rng_key]["default"]
        n.inputs[3].default_value = 1.0
        n.inputs[4].default_value = 0.0
        return n

    wind_dir = ng.nodes.get("风向")
    if wind_dir is None:
        wind_dir = ng.nodes.new("FunctionNodeRotateVector")
        wind_dir.name = "风向"
    wind_dir.location = (650.0, -1900.0)
    wind_dir.warning_propagation = 'ALL'
    if not wind_dir.inputs[0].is_linked:
        wind_dir.inputs[0].default_value = [0.0, 0.0, 1.0]

    wind_fade = fad("风衰减", (1100.0, -1900.0), WIND_RANGE_KEY)
    wind_amp = mat("风力幅度", 'MULTIPLY', (1320.0, -1900.0))
    wind = vec("风力", 'SCALE', (1540.0, -1900.0))
    offset = vec("力径向", 'SUBTRACT', (650.0, -2150.0))
    dist = vec("力距离", 'LENGTH', (880.0, -2150.0))
    unit = vec("径向单位", 'NORMALIZE', (1100.0, -2150.0))
    rad_fade = fad("径向衰减", (1320.0, -2150.0), RADIAL_RANGE_KEY)
    rad_amp = mat("径向幅度", 'MULTIPLY', (1540.0, -2150.0))
    rad = vec("径向力", 'SCALE', (1760.0, -2150.0))
    total = vec("力合成", 'ADD', (1980.0, -2000.0))

    # ⑤ 连线：距离 → 两路衰减；方向 → 两路力；合成后喂「加速度矢量（累积）」
    _relink(ng, oi, 2, wind_dir, 1)
    _relink(ng, pos, 0, offset, 0)
    _relink(ng, oi, 1, offset, 1)
    _relink(ng, offset, 0, dist, 0)
    _relink(ng, dist, 1, wind_fade, 0)
    _relink(ng, dist, 1, rad_fade, 0)
    _relink(ng, offset, 0, unit, 0)
    _relink(ng, wind_fade, 0, wind_amp, 1)
    _relink(ng, wind_dir, 0, wind, 0)
    _relink(ng, wind_amp, 0, wind, 3)
    _relink(ng, rad_fade, 0, rad_amp, 1)
    _relink(ng, unit, 0, rad, 0)
    _relink(ng, rad_amp, 0, rad, 3)
    _relink(ng, wind, 0, total, 0)
    _relink(ng, rad, 0, total, 1)
    _relink(ng, total, 0, grp, acc_idx)

    # ⑥ 补驱动（已存在的跳过，避免覆盖用户改过的表达式）
    for prop, path, var, expr in FORCE_DRIVER_SPECS:
        _add_prop_driver(ng, c, prop, path, var, expr)
    try:
        c.update_tag(refresh={'DATA'})
        ng.update_tag()
    except Exception:
        pass
    log("力场（风力 + 径向力）链路已迁移（默认 0/0/2/2，画面不变）")
    return True


def _direction_objects(ctrl_ob=None):
    """参与发射方向的空，最多 MAX_DIRECTION 个。

    两条识别路（任一成立即算），不再依赖固定名字：
      ① 自定义属性 `发射方向` 为真 —— **Shift+D 复制会把这个属性一起带过去**，
         复制出来的空自动成为新的一股，之后改名字也不影响识别；
      ② 旧名前缀 `CTRL_发射方向` —— 未迁移的老工程仍能识别。

    锚点（方向锚点）不是方向，显式排除。排序保证主方向在最前
    （它同时是力场中心与范围球的父级）。
    给定 ctrl_ob 时按归属过滤：自己根下的私有方向 + 包含自己的外层大系统
    下的共享方向；两层都不在的方向不生效。
    """
    found = []
    for ob in bpy.data.objects:
        if ob.type != 'EMPTY' or ob.name.startswith(ANCHOR_NAME):
            continue
        if (ob.get(DIR_FLAG) or ob.name == DIRECTION
                or ob.name.startswith(DIRECTION + ".")
                or ob.name.startswith(DIR_PREFIX)):
            found.append(ob)
    if ctrl_ob is not None:
        root = _root_of_object(ctrl_ob) or ctrl_ob.parent
        found = [ob for ob in found if _direction_affects(ob, root)]
    # 主方向优先（靠标记，不靠名字）；其余按名字排
    found.sort(key=lambda o: (0 if o.get(DIR_PRIMARY) else 1, o.name))
    return found[:MAX_DIRECTION]


def _own_directions(ctrl_ob):
    """这套系统私有的方向（在它自己的根下）；外层共享方向不算系统成员。

    整体复制 / 整理 / 启停只应处理私有方向，共享方向保持原引用，
    这样复制出来的系统仍然共用外层大系统里的那股方向。
    """
    if ctrl_ob is None:
        return []
    root = _root_of_object(ctrl_ob) or ctrl_ob.parent
    out = []
    for ob in _direction_objects(ctrl_ob):
        sr = _root_of_object(ob)
        if root is None:
            if sr is None:
                out.append(ob)
        elif sr is root:
            out.append(ob)
    return out


def ensure_object_spaces():
    """把参与方向/力场/边界的 Object Info 统一成 `RELATIVE`（相对载体）。

    坑：几何节点里 `Position`（粒子位置）是**载体的局部空间**，
    而 `Object Info` 若用 `ORIGINAL` 给的是**世界坐标**。两者混用后，
    整体平移载体时粒子局部坐标不动、方向空世界坐标却变了 ⇒
    距离判断错位 ⇒ 就近认主选错方向 ⇒ 轨迹全变（实测帧 10 差 84%）。

    统一成 RELATIVE（都是"相对载体"）后：
      · 方向 = 空位置 − 锚点，两侧同步变化 ⇒ 整体平移不变；
      · 距离 = |粒子局部位置 − 空相对位置| ⇒ 也随平移不变。
    载体默认在原点，RELATIVE 与 ORIGINAL 等价 ⇒ 本迁移不改变现有画面。
    """
    ng = _tpl_ng()
    if not ng:
        return False
    changed = []
    for n in ng.nodes:
        if n.bl_idname != 'GeometryNodeObjectInfo':
            continue
        # 只动本系统自己的引用节点，别碰别的插件/子组
        if n.name not in ("物体信息", "物体信息.001", "OI_显示区域",
                          "OI_方向锚点") and not n.name.startswith(MD_PREFIX):
            continue
        if n.transform_space != 'RELATIVE':
            n.transform_space = 'RELATIVE'
            changed.append(n.name)
    if changed:
        try:
            ng.update_tag()
        except Exception:
            pass
        log("Object Info 空间已统一为 RELATIVE：%s" % ", ".join(changed))
    return True


def ensure_direction_naming():
    """给方向空打「发射方向」标记，并把旧名改成 `方向_N`。

    打标记才是重点：**Shift+D 复制对象时会连自定义属性一起复制**，
    所以复制出来的空自动被 `_direction_objects()` 认成新的一股 ——
    用户不用改名字、不用回面板重挂，复制完就能用。

    幂等：都已带标记、且没有旧名前缀时直接返回（定时器每 0.5 秒会调）。
    """
    objs = [ob for ob in bpy.data.objects
            if ob.type == 'EMPTY' and not ob.name.startswith(ANCHOR_NAME)
            and (ob.get(DIR_FLAG) or ob.name == DIRECTION
                 or ob.name.startswith(DIRECTION + ".")
                 or ob.name.startswith(DIR_PREFIX))]
    if not objs:
        return False

    # ① 先认出「真正的老工程对象」：还没打标记、且名字是旧前缀。
    #    必须在补标记之前判定 —— 否则用户自己把某个方向改名叫 `CTRL_发射方向`
    #    也会被当成老工程强制改名（改名权要归用户）。
    legacy = [ob for ob in objs
              if not ob.get(DIR_FLAG)
              and (ob.name == DIRECTION or ob.name.startswith(DIRECTION + "."))]

    touched = 0
    # ② 补标记（复制出来的对象已带，不会重复加）
    for ob in objs:
        if not ob.get(DIR_FLAG):
            ob[DIR_FLAG] = True
            touched += 1

    # ③ 老工程的旧名 → 方向_N。先统一改成临时名，避免互相撞名
    legacy.sort(key=lambda o: (o.name != DIRECTION, o.name))
    if legacy:
        for i, ob in enumerate(legacy, 1):
            ob.name = "__tmp_dir_%02d" % i
        for i, ob in enumerate(legacy, 1):
            ob.name = "%s%d" % (DIR_PREFIX, i)
        touched += len(legacy)
        log("方向空已改名：%s" % " / ".join(o.name for o in legacy))

    # ③ 主方向只认一次：改名不该改变谁是力场中心，所以用标记固定下来。
    #    没有标记时（老工程）按当前名字顺序认第一个；之后随便改名都不影响主方向。
    #    注意这里**不再强制规范化名字** —— 名字归用户，识别靠标记。
    if not any(o.get(DIR_PRIMARY) for o in objs):
        primary = sorted(objs, key=lambda o: o.name)[0]
        primary[DIR_PRIMARY] = True
        touched += 1
        log("主方向已确定：%s（之后改名不会改变它）" % primary.name)

    if touched:
        try:
            ob = _tpl_ctrl()
            if ob:
                ob.update_tag(refresh={'DATA'})
            ng = _tpl_ng()
            if ng:
                ng.update_tag()
        except Exception:
            pass
    return True


def _system_members(include_root=True, ctrl_ob=_AUTO):
    """粒子系统包含的全部对象（可用于整体选择 / 复制 / 移动）。

    ctrl_ob 给定时只收集那套系统（根 + 子孙 + 松散方向空）；
    None 表示没有控制器，退回按固定名找原始系统。
    """
    co = ctrl() if ctrl_ob is _AUTO else ctrl_ob
    out = []
    if co is not None:
        for o in _members_of_system(co):
            if o not in out:
                out.append(o)
        # 还没整理过的原始系统：层次结构还不存在，按固定名补齐部件
        # （副本在创建时就重建了父级，不会走到这里）
        if co.name == CTRL_NAME and _root_of_object(co) is None:
            for n in (EMITTER, REGION, CARRIER_NAME, BALL_OBJ, ANCHOR_NAME,
                      PARAM_NAME, RANGE_WIND_NAME, RANGE_RADIAL_NAME):
                ob = bpy.data.objects.get(n)
                if ob is not None and ob not in out:
                    out.append(ob)
        for o in _own_directions(co):
            if o not in out:
                out.append(o)
    else:
        if include_root:
            r = _find_root(None)
            if r is not None:
                out.append(r)
        for n in (CTRL_NAME, PARAM_NAME, EMITTER, REGION, CARRIER_NAME, BALL_OBJ,
                  ANCHOR_NAME, RANGE_WIND_NAME, RANGE_RADIAL_NAME):
            ob = bpy.data.objects.get(n)
            if ob is not None and ob not in out:
                out.append(ob)
        for ob in _direction_objects():
            if ob not in out:
                out.append(ob)
    if not include_root:
        out = [o for o in out if not o.get(SYSTEM_ROOT_FLAG)]
    return out


def _find_root(ctrl_ob=_AUTO):
    """找整包根：优先沿控制器父级；没有控制器时按标记 / 名字兜底。"""
    co = ctrl() if ctrl_ob is _AUTO else ctrl_ob
    if co is not None:
        root = _root_of_object(co)
        if root is not None:
            return root
        return co.parent
    for ob in bpy.data.objects:
        if ob.get(SYSTEM_ROOT_FLAG):
            return ob
    return bpy.data.objects.get(SYSTEM_ROOT)


def _members_of_system(ctrl_ob=None):
    """同一套系统的全部对象：从根往下递归收集。"""
    co = ctrl_ob if ctrl_ob is not None else ctrl()
    if co is None:
        return []
    root = _root_of_object(co) or co.parent
    if root is None:
        return [co]
    out = [root]
    stack = list(root.children)
    while stack:
        o = stack.pop()
        out.append(o)
        stack.extend(o.children)
    return out


def _strip_disabled(nm):
    return nm[len(DISABLED_TAG):] if nm.startswith(DISABLED_TAG) else nm


def _is_default_root_name(nm):
    """默认根名（含自动副本名）不触发子项改名，避免一升级就改乱老工程。"""
    nm = _strip_disabled(nm)
    return (nm == SYSTEM_ROOT or nm.startswith(SYSTEM_ROOT + ".")
            or nm.startswith(SYSTEM_ROOT + "_副本"))


def _root_display(root):
    """根名 → 子项后缀；默认根名返回空串。"""
    nm = _strip_disabled(root.name)
    if _is_default_root_name(nm):
        return ""
    if nm.startswith(SYSTEM_NAME_PREFIX):
        nm = nm[len(SYSTEM_NAME_PREFIX):]
    return nm.strip()


def _rename_base(ob):
    """已知角色 → 固定前缀；用户自定义命名返回空串，保持原样。"""
    for base in (RANGE_WIND_NAME, RANGE_RADIAL_NAME, PARAM_NAME, CTRL_NAME,
                 EMITTER, REGION, CARRIER_NAME, BALL_OBJ, ANCHOR_NAME):
        if ob.name.startswith(base):
            return base
    if ob.get(DIR_FLAG):
        # 只改「方向_N」这种插件命名；用户自己起的名字不碰
        rest = ob.name[len(DIR_PREFIX):] if ob.name.startswith(DIR_PREFIX) else ""
        num = ""
        for ch in rest:
            if not ch.isdigit():
                break
            num += ch
        if num:
            return DIR_PREFIX + num
    return ""


def _sync_system_names(root, force=False):
    """根改名后，让这套系统的已知角色子项跟着改：<角色>_<根显示名>。

    只在根名变化时执行（ROOT_NAME_KEY 记录上次同步值），所以手动改过的
    子项名不会被每 0.5 秒的定时器覆盖；根名改回默认时子项也回到默认名。
    """
    if root is None or not root.get(SYSTEM_ROOT_FLAG):
        return False
    cur = _strip_disabled(root.name)
    last = str(root.get(ROOT_NAME_KEY, ""))
    if not force and cur == last:
        return False
    display = _root_display(root)
    if not force and display == "" and last == "":
        root[ROOT_NAME_KEY] = cur      # 老工程首次加载：默认名不动
        return False
    co = _ctrl_of_object(root)
    if co is None:
        root[ROOT_NAME_KEY] = cur
        return False
    changes = []
    for ob in _members_of_system(co):
        if ob is root:
            continue
        base = _rename_base(ob)
        if not base:
            continue
        target = base + ("_" + display if display else "")
        if ob.name != target:
            changes.append((ob, target))
    if changes:
        # 两段改名：先挪到临时名，避免 A→B、B→A 互相撞名被自动加 .001
        for i, (ob, _t) in enumerate(changes):
            ob.name = "__cpc_rename_%03d" % i
        for ob, target in changes:
            ob.name = target
        log("「%s」子项已跟随根名：%d 个" % (root.name, len(changes)))
    root[ROOT_NAME_KEY] = cur
    return bool(changes)


def ensure_system_names():
    """根改名 → 子项自动跟随。定时器 / load_post 都会走，根名没变零开销。"""
    changed = False
    for ob in list(bpy.data.objects):
        if not ob.get(SYSTEM_ROOT_FLAG):
            continue
        try:
            if _sync_system_names(ob):
                changed = True
        except Exception as ex:
            log("子项跟随根名失败:", ob.name, ex)
    return changed


def _find_system_object(co, prefix):
    """在系统根下按前缀找对象（子项可能已被根名同步改名）。"""
    if co is None:
        return None
    root = _root_of_object(co) or co.parent
    if root is None:
        return None
    stack = list(root.children)
    while stack:
        o = stack.pop()
        if o.name.startswith(prefix):
            return o
        stack.extend(o.children)
    return None


def _is_keep_visible(o):
    """禁用时仍留在视口的对象：根、控制器、方向空、锚点。

    这些是"要操作/要检查"的部件。其余（载体、发射体、显示区域、小球、范围球）
    禁用时隐藏视口 —— 画面才干净，Outliner 的显示器图标也会关闭，一眼能看出。
    """
    if o.get(SYSTEM_ROOT_FLAG) or o.get(DIR_FLAG):
        return True
    if o.name.startswith(ANCHOR_NAME) or o.name.startswith(CTRL_NAME):
        return True
    return False


def _apply_disabled_look(members, disabled):
    """禁用/启用时的视觉反馈。

    · 对象颜色：禁用标红（Outliner 颜色列 / 视口线框）
    · hide_render：禁用时不参与渲染，避免发射体、区域这些辅助网格出图
      （原始状态记在自定义属性里，启用时还原 —— 小球本来就是 hide_render=True）
    · 根名字加/去「[关] 」前缀：Outliner 和视口里最直观的一条
    """
    prop = "禁用前hide_render"
    prop_col = "禁用前color"
    for o in members:
        # 颜色：必须记录原值再还原 —— 插件给不同对象配了颜色编码
        # （方向空绿、小球橙、控制器蓝…），直接设回白色会把这些编码抹掉
        try:
            if disabled:
                if prop_col not in o.keys():
                    o[prop_col] = list(o.color)
                o.color = COLOR_OFF
            elif prop_col in o.keys():
                c0 = o[prop_col]
                o.color = (float(c0[0]), float(c0[1]), float(c0[2]), float(c0[3]))
                del o[prop_col]
        except Exception:
            pass
        try:
            if disabled:
                if prop not in o.keys():
                    o[prop] = bool(o.hide_render)
                o.hide_render = True
            elif prop in o.keys():
                o.hide_render = bool(o[prop])
                del o[prop]
        except Exception:
            pass
        # 视口可见性：辅助对象禁用时隐藏（Outliner 显示器图标关闭 + 视口不求值）
        prop_v = "禁用前hide_viewport"
        try:
            if disabled and not _is_keep_visible(o):
                if prop_v not in o.keys():
                    o[prop_v] = bool(o.hide_viewport)
                o.hide_viewport = True
            elif not disabled and prop_v in o.keys():
                o.hide_viewport = bool(o[prop_v])
                del o[prop_v]
        except Exception:
            pass
    root = next((o for o in members if o.get(SYSTEM_ROOT_FLAG)), None)
    if root is not None:
        try:
            nm = root.name
            if disabled and not nm.startswith(DISABLED_TAG):
                root.name = DISABLED_TAG + nm
            elif not disabled and nm.startswith(DISABLED_TAG):
                root.name = nm[len(DISABLED_TAG):]
        except Exception:
            pass


def ensure_system_root(ctrl_ob=None):
    """把所有系统对象挂到一个根 Empty（`粒子系统_根`）下。

    根固定在原点、不带变换，所以父级化不改变任何现有画面；
    之后「选中根」就等于选中整套，移动 / 复制都方便。
    已有父级的对象（范围球挂在方向空下）保持原样。

    ctrl_ob 为目标系统（副本也认）；None = 按固定名整理原始系统（迁移用）。
    """
    c = coll()
    if c is None:
        return False
    co = ctrl_ob if ctrl_ob is not None else _tpl_ctrl()
    if co is None:
        return False      # 文件里没有粒子系统：别为了"整理"凭空造一个根
    root = _find_root(co) if co is not None else bpy.data.objects.get(SYSTEM_ROOT)
    if root is None:
        root = bpy.data.objects.new(SYSTEM_ROOT, None)
        root.empty_display_type = 'PLAIN_AXES'
        root.empty_display_size = 2.5
        c.objects.link(root)
    if not root.get(SYSTEM_ROOT_FLAG):
        root[SYSTEM_ROOT_FLAG] = True
    changed = 0
    for ob in _system_members(include_root=False, ctrl_ob=co):
        if ob is root or ob.parent is not None:
            continue
        mw = ob.matrix_world.copy()
        ob.parent = root
        ob.matrix_parent_inverse = root.matrix_world.inverted()
        ob.matrix_world = mw
        changed += 1
    if changed:
        log("粒子系统已整理：%d 个对象挂到「%s」下" % (changed, root.name))
    return True


def _system_carriers():
    """场景里所有粒子系统的 (载体对象, 几何节点修改器)。副本也认（组名同前缀）。"""
    out = []
    for ob in bpy.data.objects:
        for m in ob.modifiers:
            if (m.type == 'NODES' and m.node_group is not None
                    and m.node_group.name.startswith(NG_NAME)):
                out.append((ob, m))
    return out


def _carrier_of(ctrl_ob):
    """从控制器反查同一套系统的载体：先沿根找，再按驱动目标兜底。"""
    if ctrl_ob is None:
        return None, None
    root = ctrl_ob.parent
    if root is not None:
        stack = list(root.children)
        seen = set()
        while stack:
            o = stack.pop()
            if o.name in seen:
                continue
            seen.add(o.name)
            for m in o.modifiers:
                if (m.type == 'NODES' and m.node_group is not None
                        and m.node_group.name.startswith(NG_NAME)):
                    return o, m
            stack.extend(o.children)
    # 兜底：看哪套节点组的驱动指向这个控制器
    for ob, m in _system_carriers():
        ng = m.node_group
        if not (ng and ng.animation_data):
            continue
        for fc in ng.animation_data.drivers:
            for v in fc.driver.variables:
                for t in v.targets:
                    try:
                        if t.id == ctrl_ob:
                            return ob, m
                    except Exception:
                        pass
    return None, None


def system_enabled(ctrl_ob=None):
    """这套系统是否处于启用状态（视口与渲染都开才算启用）。"""
    ob, m = _carrier_of(ctrl_ob if ctrl_ob is not None else ctrl())
    if m is None:
        return False
    return bool(m.show_viewport and m.show_render)


def set_system_enabled(flag, ctrl_ob=None):
    """启用 / 禁用整套系统。

    禁用后修改器不再求值（完全不占计算资源），同时：
      对象颜色标红、参与渲染的辅助网格隐藏、根名字加「[关] 」前缀 ——
      Outliner 和视口里都能一眼看出这套是关的。
    """
    co = ctrl_ob if ctrl_ob is not None else ctrl()
    ob, m = _carrier_of(co)
    if m is None:
        return None
    m.show_viewport = bool(flag)
    m.show_render = bool(flag)
    try:
        _apply_disabled_look(_members_of_system(co), not flag)
    except Exception as ex:
        log("禁用视觉反馈失败:", ex)
    try:
        bpy.context.view_layer.update()
    except Exception:
        pass
    return ob


def duplicate_system(offset=(0.0, 0.0, 0.0)):
    """整体复制一套**独立**的粒子系统。

    直接用 Shift+D 复制不行：修改器会共享同一个节点组、节点里的 Object Info
    仍指向原来那批对象、属性驱动也指向原来的控制器 —— 两套会互相联动。

    这里做完整复制：
      ① 节点组单独 copy 一份，载体的修改器改指新组；
      ② 所有对象（含网格数据）各 copy 一份；
      ③ 新节点组里所有 Object Info 的对象引用按映射重指；
      ④ 所有驱动的 target.id 按映射重指（并强制重新解析）；
      ⑤ 父级关系重建，整体按 offset 平移。

    返回 (ok, 消息, 新根对象名)。
    """
    import mathutils

    co = ctrl()
    ensure_system_root(co)
    ensure_migrations()
    src_ng = node_group()
    if src_ng is None:
        return False, "找不到 %s" % NG_NAME, None

    members = _system_members(include_root=True, ctrl_ob=co)
    if not members:
        return False, "没有可复制的对象", None

    new_ng = src_ng.copy()
    new_ng.name = src_ng.name + "_副本"

    mapping = {}
    new_objs = []
    for ob in members:
        dup = ob.copy()
        if ob.data is not None and hasattr(ob.data, "copy"):
            try:
                dup.data = ob.data.copy()
            except Exception:
                pass
        for col in ob.users_collection:
            col.objects.link(dup)
        mapping[ob] = dup
        new_objs.append(dup)

    # 父级关系
    for old, dup in mapping.items():
        if old.parent in mapping:
            dup.parent = mapping[old.parent]
            dup.matrix_parent_inverse = old.matrix_parent_inverse.copy()

    # 修改器指向新节点组，并给副本独立的烘焙目录（否则两套缓存写在同一处）
    for dup in new_objs:
        for m in dup.modifiers:
            if getattr(m, "node_group", None) == src_ng:
                m.node_group = new_ng
                try:
                    m.bake_directory = "//bakes/%s" % new_ng.name
                    # 只改路径不建目录的话，下次保存会报「…/meta 不是目录」
                    fix_meta_dirs(m)
                except Exception:
                    pass

    # 节点组内对象引用重指：① Object Info 节点；② 组节点的 OBJECT 类型 socket。
    # ②很容易漏 —— 比如「物体实例化」的「物体」是 socket 而不是 Object Info，
    # 漏了副本就会继续用原件的小球（移动原件会带歪副本）。
    for n in new_ng.nodes:
        if n.bl_idname == "GeometryNodeObjectInfo":
            try:
                cur = n.inputs[0].default_value
            except Exception:
                continue
            if cur in mapping:
                n.inputs[0].default_value = mapping[cur]
        elif n.bl_idname == "GeometryNodeGroup":
            for sock in n.inputs:
                if getattr(sock, "type", None) != 'OBJECT':
                    continue
                try:
                    cur = sock.default_value
                except Exception:
                    continue
                if cur in mapping:
                    sock.default_value = mapping[cur]

    # 带驱动的子组必须单独 copy 一份：否则副本的「整体放慢」等参数仍写在
    # 原件控制器上，两套会联动（子组是共享的数据块，copy 对象不会自动复制它）。
    copied_sub = {}
    for n in new_ng.nodes:
        if n.bl_idname != "GeometryNodeGroup" or n.node_tree is None:
            continue
        sub = n.node_tree
        if sub in copied_sub:
            n.node_tree = copied_sub[sub]
            continue
        if not (sub.animation_data and sub.animation_data.drivers):
            continue  # 无驱动，共享即可
        dup_sub = sub.copy()
        dup_sub.name = sub.name + "_副本"
        copied_sub[sub] = dup_sub
        n.node_tree = dup_sub
        for fc in dup_sub.animation_data.drivers:
            for v in fc.driver.variables:
                for t in v.targets:
                    try:
                        if t.id is not None and t.id in mapping:
                            t.id = mapping[t.id]
                    except Exception:
                        pass
            try:
                fc.driver.expression = fc.driver.expression
                fc.update()
            except Exception:
                pass
        log("子组已复制：%s → %s" % (sub.name, dup_sub.name))

    # 驱动目标重指
    if new_ng.animation_data:
        for fc in new_ng.animation_data.drivers:
            for v in fc.driver.variables:
                for t in v.targets:
                    try:
                        if t.id is not None and t.id in mapping:
                            t.id = mapping[t.id]
                    except Exception:
                        pass
            try:
                fc.driver.expression = fc.driver.expression
                fc.update()
            except Exception:
                pass

    # 整体平移（只动根，子级跟着走）
    src_root = _find_root(co)
    new_root = mapping.get(src_root)
    if new_root is not None:
        new_root.location = (new_root.location[0] + offset[0],
                             new_root.location[1] + offset[1],
                             new_root.location[2] + offset[2])
        # 源根是自定义名时，副本根沿用它的名字：粒子系统_集中 → 粒子系统_集中_副本
        src_nm = _strip_disabled(src_root.name) if src_root is not None else ""
        # 别把源根的「上次同步值」继承过来，否则副本会被当成"根改过名"而重置子项
        try:
            del new_root[ROOT_NAME_KEY]
        except Exception:
            pass
        if src_root is not None and not _is_default_root_name(src_nm):
            new_root.name = "%s%s_副本" % (SYSTEM_NAME_PREFIX, _root_display(src_root))
            _sync_system_names(new_root, force=True)
        else:
            new_root.name = SYSTEM_ROOT + "_副本"
            new_root[ROOT_NAME_KEY] = new_root.name
    else:
        for dup in new_objs:
            dup.location = (dup.location[0] + offset[0],
                            dup.location[1] + offset[1],
                            dup.location[2] + offset[2])

    # 让新组的多方向链路按新名字重建（副本的引用已在上面按映射重指）
    new_ng["多方向_对象"] = ""

    try:
        new_ng.update_tag()
        bpy.context.view_layer.update()
    except Exception:
        pass

    # 复制完自动把面板切到新系统（用户不用再手动选中）
    new_ctrl = mapping.get(co)
    if new_ctrl is not None:
        _set_active_ctrl(new_ctrl)

    log("已复制整套粒子系统：%d 个对象，节点组「%s」" % (len(new_objs), new_ng.name))
    return True, "已复制 %d 个对象" % len(new_objs), (new_root.name if new_root else None)


def ensure_direction_anchor():
    """方向原点 = 发射体（`CTRL_发射圆盘`）的原点，不再单独建 `方向锚点` 空。

    v2.5.36 起：发射体本来就在系统根下，整体平移/旋转时跟着走，
    「平移导致方向全变」的问题天然消失，也省掉一个要用户手动对位的空物体。

    老工程若还有 `方向锚点`：先把每股方向按新原点平移（方向向量保持不变），
    再删掉那个空 —— 画面不变，之后一律以发射体为准。
    """
    c, ng = _tpl_ctrl(), _tpl_ng()
    if not c or not ng:
        return False
    merge = ng.nodes.get("合并 XYZ")
    oi_emitter = ng.nodes.get("物体信息")
    if merge is None or oi_emitter is None:
        return False

    # 发射体：优先取节点上真实绑定的对象，取不到再按名字兜底
    try:
        emitter = oi_emitter.inputs["Object"].default_value
    except Exception:
        emitter = None
    if emitter is None:
        emitter = _find_system_object(c, EMITTER) or bpy.data.objects.get(EMITTER)
    if emitter is None:
        return False

    oi = ng.nodes.get("OI_方向锚点")
    if oi is None:
        oi = ng.nodes.new("GeometryNodeObjectInfo")
        oi.name = "OI_方向锚点"
    oi.transform_space = 'RELATIVE'
    oi.location = (430.0, -1430.0)
    try:
        # 注意用 != 而不是 is not：RNA 每次读取 .default_value 都可能给新的
        # Python wrapper，is 比较会误判成「变了」而反复重写。
        if oi.inputs["Object"].default_value != emitter:
            oi.inputs["Object"].default_value = emitter
    except Exception as ex:
        log("方向原点绑定发射体失败:", ex)
        return False

    sep = ng.nodes.get("分离方向锚点")
    if sep is None:
        sep = ng.nodes.new("ShaderNodeSeparateXYZ")
        sep.name = "分离方向锚点"
    sep.location = (620.0, -1430.0)
    _relink(ng, oi, "Location", sep, 0)
    for i in range(3):
        _relink(ng, sep, i, merge, i)

    # 老工程的锚点空：平移每股方向保持原方向向量，然后删掉它
    anchor_ob = _find_system_object(c, ANCHOR_NAME)
    if anchor_ob is None and (_root_of_object(c) or getattr(c, "parent", None)) is None:
        anchor_ob = bpy.data.objects.get(ANCHOR_NAME)
    if anchor_ob is not None and anchor_ob is not emitter:
        em = emitter.matrix_world.translation
        an = anchor_ob.matrix_world.translation
        dx, dy, dz = em.x - an.x, em.y - an.y, em.z - an.z
        moved = 0
        if abs(dx) + abs(dy) + abs(dz) > 1e-6:
            for ob in _direction_objects(c):
                mw = ob.matrix_world.copy()
                t = mw.translation
                mw.translation = (t.x + dx, t.y + dy, t.z + dz)
                ob.matrix_world = mw
                moved += 1
        gone = False
        try:
            bpy.data.objects.remove(anchor_ob, do_unlink=True)
            gone = True
        except Exception as ex:
            log("删除旧方向锚点失败:", ex)
        if gone:
            log("方向原点改用发射体「%s」%s"
                % (emitter.name,
                   ("，已平移 %d 股方向保持原朝向" % moved) if moved else ""))

    # 兜底：方向空与发射体重合 ⇒ 方向向量为 0，normalize 后粒子原地不动。
    # 老工程把空摆在旧锚点上时很容易踩到，直接上移到 +Z 3 米。
    et = emitter.matrix_world.translation
    for ob in _direction_objects(c):
        t = ob.matrix_world.translation
        if (t - et).length < 1e-6:
            mw = ob.matrix_world.copy()
            mw.translation = (et.x, et.y, et.z + 3.0)
            ob.matrix_world = mw
            log("方向「%s」与发射体重合，已上移至 +Z 3 米（否则不产生初速度）"
                % ob.name)

    try:
        c.update_tag(refresh={'DATA'})
        ng.update_tag()
    except Exception:
        pass
    return True


def add_direction():
    """新增一股发射方向：复制主方向空（连 DIR_FLAG 一起带走），并错开位置。

    只按「从发射体指向本空」定方向，所以新空必须挪开一点点 ——
    与发射体重合时方向向量是 0，normalize 之后等于没方向。
    """
    c = ctrl()
    if c is None:
        return False, "先选中一套粒子系统"
    dirs = _direction_objects(c)
    if len(dirs) >= MAX_DIRECTION:
        return False, "已是 %d 股上限" % MAX_DIRECTION
    root = _root_of_object(c) or c.parent
    src = dirs[0] if dirs else None

    if src is not None:
        new = src.copy()          # Shift+D 同款：自定义属性（DIR_FLAG）一起复制
        for col in list(src.users_collection):
            col.objects.link(new)
    else:
        ok, msg = add_control('DIRECTION')
        if not ok:
            return False, msg
        new = bpy.data.objects.get(DIR_PREFIX + "新建")
        if new is not None and root is not None:
            new.parent = root
    if new is None:
        return False, "创建方向失败"

    # 复制会把「主方向」标记一起搬过来，必须摘掉，否则力场中心跟着换对象
    try:
        del new[DIR_PRIMARY]
    except Exception:
        pass
    new[DIR_FLAG] = True
    new.name = "%s%d" % (DIR_PREFIX, len(dirs) + 1)

    mw = new.matrix_world.copy()
    t = mw.translation
    mw.translation = (t.x + 2.0, t.y, t.z)
    new.matrix_world = mw

    try:
        new.hide_set(False)
    except Exception:
        pass

    ensure_multi_direction()
    try:
        bpy.context.view_layer.update()
    except Exception:
        pass
    return True, "已添加「%s」（共 %d 股，挪动它即可改方向）" % (new.name, len(dirs) + 1)


def ensure_multi_direction():
    """多发射方向：每套系统按自己的方向集合，重建各自 NG 的多方向链。

    方向归属（v2.5.27）：
      · 在某个系统根下 → 只作用于该系统（私有）
      · 在系统根之外、但挂在包含该系统的外层父级下 → 该系统共享
      · 两层都不在 → 不生效

    原件与副本都参与；只在该系统的方向集合变化时重建（0.5 秒轮询快速路径）。
    每套系统的方向链互相独立，副本不会因为原件迁移而被重置。
    """
    changed = False
    seen = set()
    for co in _system_ctrls():
        ng = _ng_of_ctrl(co)
        if ng is None or ng.name in seen:
            continue
        seen.add(ng.name)
        anchor = ng.nodes.get("合并 XYZ")
        pos = ng.nodes.get("粒子位置")
        base_dir = ng.nodes.get("矢量运算.001")
        scale_node = ng.nodes.get("矢量运算.002")
        if not all((anchor, pos, base_dir, scale_node)):
            continue
        objs = _direction_objects(co)
        want = "|".join(o.name for o in objs)
        nodes_ok = (len(objs) <= 1) or all(
            ng.nodes.get("%s选择.%03d" % (MD_PREFIX, i)) for i in range(1, len(objs)))
        if str(ng.get("多方向_对象", "")) == want and nodes_ok:
            continue
        if _rebuild_multi_direction(ng, objs, want, anchor, pos, base_dir, scale_node):
            changed = True
    return changed


def _rebuild_multi_direction(ng, objs, want, anchor, pos, base_dir, scale_node):
    """把一套系统的多方向链按 objs 整条重建（调用方负责判断是否需要）。"""
    # 当前第一股就是这套系统的主方向：同步给 物体信息.001（力场中心也用它）
    if objs:
        oi_main = ng.nodes.get("物体信息.001")
        if oi_main is not None:
            try:
                oi_main.inputs["Object"].default_value = objs[0]
            except Exception as ex:
                log("主方向绑定失败:", ex)

    # ② 清掉上一次建的链路，按当前对象重来
    for n in [n for n in ng.nodes if n.name.startswith(MD_PREFIX)]:
        ng.nodes.remove(n)

    # ③ 只有一股方向：退回原始接法
    if len(objs) <= 1:
        _relink(ng, base_dir, 0, scale_node, 0)
        try:
            ng["多方向_对象"] = want
            ng.update_tag()
        except Exception:
            pass
        return True

    # ④ 每股方向：位置 − 锚点 → normalize；并算出生点到该空的距离
    dirs, diss = [], []
    for i, ob in enumerate(objs):
        if i == 0:
            d = base_dir          # 主空复用现有的 矢量运算.001（normalize 结果）
            src = ng.nodes.get("物体信息.001")
        else:
            oi = ng.nodes.new("GeometryNodeObjectInfo")
            oi.name = "%sOI.%03d" % (MD_PREFIX, i)
            oi.location = (2250.0, -2450.0 - 340.0 * i)
            # 必须 RELATIVE：与几何节点里的局部 `Position` 同一坐标系。
            # 用 ORIGINAL（世界坐标）会让整体平移载体后距离判断错位、方向选错。
            oi.transform_space = 'RELATIVE'
            try:
                oi.inputs["Object"].default_value = ob
            except Exception as ex:
                log("方向空绑定失败:", ob.name, ex)
            off = ng.nodes.new("ShaderNodeVectorMath")
            off.name = "%s偏移.%03d" % (MD_PREFIX, i)
            off.operation = 'SUBTRACT'
            off.location = (2500.0, -2450.0 - 340.0 * i)
            _relink(ng, oi, "Location", off, 0)
            _relink(ng, anchor, 0, off, 1)
            d = ng.nodes.new("ShaderNodeVectorMath")
            d.name = "%s方向.%03d" % (MD_PREFIX, i)
            d.operation = 'NORMALIZE'
            d.location = (2740.0, -2450.0 - 340.0 * i)
            _relink(ng, off, 0, d, 0)
            src = oi
        dis = ng.nodes.new("ShaderNodeVectorMath")
        dis.name = "%s距离.%03d" % (MD_PREFIX, i)
        dis.operation = 'DISTANCE'
        dis.location = (2500.0, -2750.0 - 340.0 * i)
        _relink(ng, pos, 0, dis, 0)
        _relink(ng, src, "Location", dis, 1)
        dirs.append(d)
        diss.append(dis)

    # ⑤ 就近认主：链式 Compare + Switch（矢量），距离用 MINIMUM 滚动取小
    cur_dir, cur_dis = dirs[0], diss[0]
    for i in range(1, len(objs)):
        cmp = ng.nodes.new("FunctionNodeCompare")
        cmp.name = "%s比较.%03d" % (MD_PREFIX, i)
        cmp.data_type = 'FLOAT'
        cmp.operation = 'LESS_THAN'
        cmp.location = (2980.0, -2450.0 - 340.0 * i)
        _relink(ng, diss[i], "Value", cmp, "A")
        _relink(ng, cur_dis, "Value", cmp, "B")

        sw = ng.nodes.new("GeometryNodeSwitch")
        sw.name = "%s选择.%03d" % (MD_PREFIX, i)
        sw.input_type = 'VECTOR'          # 坑：RNA 默认是 'GEOMETRY'，必须显式设
        sw.location = (3220.0, -2450.0 - 340.0 * i)
        _relink(ng, cmp, "Result", sw, "Switch")
        # cmp = LESS_THAN(A=这股距离, B=当前最近距离) ⇒ True 表示「这股更近」。
        # v2.5.14 修：原来 True 接的是 cur_dir、False 接的是 dirs[i]，正好接反 ——
        # 「更近的反被丢弃」。单方向工程看不出，多方向时等于永远用最远那股。
        _relink(ng, dirs[i], 0, sw, "True")
        _relink(ng, cur_dir, 0, sw, "False")

        mn = ng.nodes.new("ShaderNodeMath")
        mn.name = "%s最小.%03d" % (MD_PREFIX, i)
        mn.operation = 'MINIMUM'
        mn.location = (2980.0, -2750.0 - 340.0 * i)
        _relink(ng, cur_dis, "Value", mn, 0)
        _relink(ng, diss[i], "Value", mn, 1)

        cur_dir, cur_dis = sw, mn

    # ⑥ 选中的方向接回「初速度缩放」节点
    _relink(ng, cur_dir, "Output", scale_node, 0)
    try:
        ng["多方向_对象"] = want
        ng.update_tag()
    except Exception:
        pass
    log("多发射方向已就绪：%s（%s，就近认主）"
        % (" + ".join(o.name for o in objs), ng.name))
    return True


def set_time_scale(scale):
    """只改系数，不碰 fps / 帧数 / 任何接口。数学上任意正实数都成立，这里只挡非正数。"""
    c = ctrl()
    p = _params_of_ctrl(c)
    if c is None or p is None:
        return False, "找不到 %s" % PARAM_NAME
    try:
        v = float(scale)
    except (TypeError, ValueError):
        return False, "速度系数必须是正数"
    # driver 读的是原始属性：0 / 负数会让密度变成非正数，发射行为无意义
    if not (v > 0):
        return False, "速度系数必须 > 0（0 或负数会让发射量变成非正数）"
    try:
        ensure_emit_scale()
    except Exception as ex:
        log("密度驱动迁移失败:", ex)
    p[SCALE_KEY] = v
    p.update_tag(refresh={'DATA'})
    invalidate_bake_state()
    return True, "整体放慢 → %s（位移与发射量同步缩放；需清缓存重算）" % _slow_label(c)


def _slow_label(ctrl_ob=None):
    cur = time_scale(ctrl_ob)
    pct = cur * 100
    if pct >= 1:
        return "%d%% 速度" % round(pct)
    return "%.1f%% 速度（慢 %.1f 倍）" % (pct, 1.0 / cur)


# ---- 阻尼自动应用 ----
# 面板值只写到自定义属性上，节点用的是 socket，两者是分开的两份数据。
# 早期要求用户点「应用阻尼并清缓存」，但很容易漏（UI 显示 100、节点还是 0）。
# 这里用 0.5 秒轮询 + 0.8 秒去抖：值稳定后自动写入并清缓存，
# 拖动过程中不打断，烘焙中也不动（不能清掉正在烤的东西）。
DAMP_DEBOUNCE = 0.8
TIMER_VER = 10
TIMER_NS = "cherrivalier_damp_ver"
_damp_state = {"ctrl": "", "last": 0.0, "stamp": 0.0, "done": 0.0}


def damp_pending():
    """面板值与节点值是否不一致（面板用来显示状态，只读）"""
    sock = socket_of(DAMP_NAME)
    if sock is None:
        return False
    try:
        return abs(float(sock.default_value) - damp_k()) > 1e-9
    except Exception:
        return False


@bpy.app.handlers.persistent
def _on_save_pre(*args):
    """保存前补齐磁盘缓存目录。

    新建 / 复制系统时只写了 `bake_directory`，目录要等首次烘焙才被创建。
    但 Blender 保存时就会去读 `<bake_directory>/<bake_id>/meta`，目录不存在
    会报「…/meta 不是目录」，看起来像保存失败。这里在写盘前把所有
    DISK 缓存的目录补齐，对已存在的目录无副作用。
    """
    for ob in bpy.data.objects:
        for m in getattr(ob, "modifiers", []):
            if getattr(m, "type", "") != 'NODES':
                continue
            if not getattr(m, "bake_directory", ""):
                continue
            try:
                fix_meta_dirs(m)
            except Exception:
                pass


@bpy.app.handlers.persistent
def _on_load(*args):
    """加载文件会清空 driver_namespace，这里把定时器版本号补回去，
    否则 _damp_auto 会以为自己是旧插件留下的定时器而自注销。"""
    try:
        bpy.app.driver_namespace[TIMER_NS] = TIMER_VER
    except Exception as ex:
        log("恢复定时器版本号失败:", ex)
    try:
        ensure_migrations()
    except Exception as ex:
        log("迁移失败:", ex)


def _damp_auto():
    try:
        # 版本号对不上说明是旧插件留下的定时器，返回 None 让它自己注销
        if bpy.app.driver_namespace.get(TIMER_NS) != TIMER_VER:
            return None
        # 迁移只在 register / load_post / build_system / duplicate_system 跑。
        # 不要放进 0.5 秒定时器：迁移会碰 Action / 自定义属性 / 父级，
        # 渲染时每 0.5 秒触发一次依赖图更新，画面就会一直刷新/抖。
        if _busy["flag"]:
            return 0.5
        c = ctrl()
        sock = socket_of(DAMP_NAME, _ng_of_ctrl(c))
        if c is None or sock is None:
            return 0.5
        # 切换系统时重新计时：不能把 A 的待应用值写到 B 的节点组上
        if _damp_state["ctrl"] != c.name:
            _damp_state["ctrl"] = c.name
            _damp_state["last"] = damp_k(c)
            _damp_state["stamp"] = 0.0
        want = damp_k(c)
        cur = float(sock.default_value)
        if abs(want - cur) < 1e-9:
            _damp_state["stamp"] = 0.0
            return 0.5
        now = time.time()
        if abs(want - _damp_state["last"]) > 1e-9:   # 还在拖，重新计时
            _damp_state["last"] = want
            _damp_state["stamp"] = now
            return 0.5
        if now - _damp_state["stamp"] < DAMP_DEBOUNCE:
            return 0.5
        sock.default_value = want
        invalidate_bake_state()
        clear_cache(c)
        _damp_state["done"] = want
        log("阻尼自动应用: k=%.5f（缓存已清）" % want)
        redraw_ui()
    except Exception as ex:
        log("阻尼自动应用失败:", ex)
    return 0.5


# ---------------- 发射模式 ----------------
def emit_mode():
    """按两个 socket 的实际值反推当前模式"""
    e, v = socket_of(EMIT_SOCKET), socket_of(VOL_SOCKET)
    if e is None or v is None:
        return ""
    ev, vv = bool(e.default_value), bool(v.default_value)
    for key, _label, be, bv in EMIT_MODES:
        if ev == be and vv == bv:
            return key
    return "CUSTOM"


def emit_label():
    cur = emit_mode()
    for key, label, _e, _v in EMIT_MODES:
        if key == cur:
            return label
    return "自定义组合"


def set_emit_mode(key):
    for k, _label, be, bv in EMIT_MODES:
        if k != key:
            continue
        e, v = socket_of(EMIT_SOCKET), socket_of(VOL_SOCKET)
        if e is None or v is None:
            return False
        e.default_value = be
        v.default_value = bv
        invalidate_bake_state()
        return True
    return False


# ---------------- 从零搭建系统 ----------------
# ==== BEGIN GENERATED
# 由 tools/export_nodes.py 生成，勿手改

def build_nodes():
    """用 API 重建整套节点树。返回 {组名: 节点组}。

    本函数由 tools/export_nodes.py 从 .blend 生成，**请勿手改**。
    """
    out = {}
    # ---- 空气粘度（11 节点）----
    ng = bpy.data.node_groups.new('空气粘度', 'GeometryNodeTree')
    out['空气粘度'] = ng
    s = ng.interface.new_socket('Vector', in_out='OUTPUT', socket_type='NodeSocketVector')
    s = ng.interface.new_socket('Input', in_out='INPUT', socket_type='NodeSocketVector')
    s = ng.interface.new_socket('Value', in_out='INPUT', socket_type='NodeSocketFloat')
    n = ng.nodes.new('NodeGroupOutput')
    n.name = 'Group Output'
    n.location = (133.5, 24.2)
    n.warning_propagation = 'ALL'
    n.is_active_output = True
    n = ng.nodes.new('NodeGroupInput')
    n.name = 'Group Input'
    n.location = (-275.1, 37.1)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.012'
    n.location = (-57.2, 75.7)
    n.warning_propagation = 'ALL'
    n.operation = 'LENGTH'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.013'
    n.location = (-43.7, -157.3)
    n.warning_propagation = 'ALL'
    n.operation = 'NORMALIZE'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.015'
    n.location = (-55.5, -206.1)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math.006'
    n.location = (-60.7, 38.1)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.use_clamp = True
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute.009'
    n.location = (-56.9, -116.7)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT'
    n.inputs[0].default_value = 'lifetime'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math.007'
    n.location = (-58.3, 4.7)
    n.warning_propagation = 'ALL'
    n.operation = 'DIVIDE'
    n.use_clamp = True
    n.inputs[0].default_value = 1.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math.008'
    n.location = (-54.8, -78.3)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('NodeReroute')
    n.name = 'Reroute.004'
    n.location = (-95.7, -3.8)
    n.warning_propagation = 'ALL'
    n.socket_idname = 'NodeSocketVector'
    n = ng.nodes.new('ShaderNodeMapRange')
    n.name = 'Map Range'
    n.location = (-60.6, -36.6)
    n.warning_propagation = 'ALL'
    n.interpolation_type = 'LINEAR'
    n.data_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 5.0
    n.inputs[3].default_value = 1.0
    n.inputs[5].default_value = 4.0
    n.inputs[6].default_value = [0.0, 0.0, 0.0]
    n.inputs[7].default_value = [0.0, 0.0, 0.0]
    n.inputs[8].default_value = [1.0, 1.0, 1.0]
    n.inputs[9].default_value = [0.0, 0.0, 0.0]
    n.inputs[10].default_value = [1.0, 1.0, 1.0]
    n.inputs[11].default_value = [4.0, 4.0, 4.0]
    ng.links.new(ng.nodes['Vector Math.012'].outputs[1], ng.nodes['Math.006'].inputs[0])
    ng.links.new(ng.nodes['Map Range'].outputs[0], ng.nodes['Math.007'].inputs[1])
    ng.links.new(ng.nodes['Vector Math.013'].outputs[0], ng.nodes['Vector Math.015'].inputs[1])
    ng.links.new(ng.nodes['Reroute.004'].outputs[0], ng.nodes['Vector Math.013'].inputs[0])
    ng.links.new(ng.nodes['Math.006'].outputs[0], ng.nodes['Vector Math.015'].inputs[0])
    ng.links.new(ng.nodes['Math.007'].outputs[0], ng.nodes['Math.006'].inputs[1])
    ng.links.new(ng.nodes['Reroute.004'].outputs[0], ng.nodes['Vector Math.012'].inputs[0])
    ng.links.new(ng.nodes['Named Attribute.009'].outputs[0], ng.nodes['Math.008'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[0], ng.nodes['Reroute.004'].inputs[0])
    ng.links.new(ng.nodes['Vector Math.015'].outputs[0], ng.nodes['Group Output'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[1], ng.nodes['Math.008'].inputs[1])
    ng.links.new(ng.nodes['Math.008'].outputs[0], ng.nodes['Map Range'].inputs[0])
    ng.links.new(ng.nodes['Named Attribute.009'].outputs[0], ng.nodes['Map Range'].inputs[4])
    # ---- 简易粒子系统（100 节点）----
    ng = bpy.data.node_groups.new('简易粒子系统', 'GeometryNodeTree')
    out['简易粒子系统'] = ng
    s = ng.interface.new_socket('点', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    s = ng.interface.new_socket('几何数据', in_out='INPUT', socket_type='NodeSocketGeometry')
    s = ng.interface.new_socket('发射体/毛发', in_out='INPUT', socket_type='NodeSocketBool')
    s = ng.interface.new_socket('在体积中散布', in_out='INPUT', socket_type='NodeSocketBool')
    s = ng.interface.new_socket('密度', in_out='INPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('随机种', in_out='INPUT', socket_type='NodeSocketInt')
    s = ng.interface.new_socket('起始帧', in_out='INPUT', socket_type='NodeSocketInt')
    s = ng.interface.new_socket('结束帧', in_out='INPUT', socket_type='NodeSocketInt')
    s = ng.interface.new_socket('生命周期', in_out='INPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('半径', in_out='INPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('初速度矢量（恒定）', in_out='INPUT', socket_type='NodeSocketVector')
    s = ng.interface.new_socket('速度矢量（持续）', in_out='INPUT', socket_type='NodeSocketVector')
    s = ng.interface.new_socket('加速度矢量（累积）', in_out='INPUT', socket_type='NodeSocketVector')
    s = ng.interface.new_socket('碰撞体', in_out='INPUT', socket_type='NodeSocketGeometry')
    s = ng.interface.new_socket('碰撞表面扰动', in_out='INPUT', socket_type='NodeSocketVector')
    s = ng.interface.new_socket('碰撞粘度', in_out='INPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('发射权重', in_out='INPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('空气阻力', in_out='INPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('分流颜色', in_out='INPUT', socket_type='NodeSocketColor')
    s = ng.interface.new_socket('旋转', in_out='OUTPUT', socket_type='NodeSocketRotation')
    s = ng.interface.new_socket('生命周期渐变', in_out='OUTPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('正在碰撞的粒子', in_out='OUTPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('速度矢量', in_out='OUTPUT', socket_type='NodeSocketVector')
    s = ng.interface.new_socket('杂色', in_out='OUTPUT', socket_type='NodeSocketColor')
    s = ng.interface.new_socket('分流颜色', in_out='OUTPUT', socket_type='NodeSocketColor')
    n = ng.nodes.new('NodeGroupOutput')
    n.name = 'Group Output'
    n.location = (3727.7, -460.6)
    n.warning_propagation = 'ALL'
    n.is_active_output = True
    n = ng.nodes.new('NodeGroupInput')
    n.name = 'Group Input'
    n.location = (-1041.7, -216.5)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('GeometryNodeDistributePointsOnFaces')
    n.name = 'Distribute Points on Faces'
    n.location = (420.3, -89.4)
    n.warning_propagation = 'ALL'
    n.distribute_method = 'RANDOM'
    n.inputs[2].default_value = 0.0
    n.inputs[3].default_value = 10.0
    n.inputs[5].default_value = 1.0
    n = ng.nodes.new('GeometryNodeDistributePointsInVolume')
    n.name = 'Distribute Points in Volume'
    n.location = (420.3, -126.2)
    n.warning_propagation = 'ALL'
    n.inputs[1].default_value = 'Random'
    n.inputs[4].default_value = [0.30000001192092896, 0.30000001192092896, 0.30000001192092896]
    n.inputs[5].default_value = 0.10000000149011612
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = 'Switch'
    n.location = (613.6, -125.3)
    n.warning_propagation = 'ALL'
    n.input_type = 'GEOMETRY'
    n = ng.nodes.new('GeometryNodeMeshToVolume')
    n.name = 'Mesh to Volume'
    n.location = (423.1, -53.9)
    n.warning_propagation = 'ALL'
    n.inputs[1].default_value = 30.0
    n.inputs[2].default_value = 'Amount'
    n.inputs[3].default_value = 0.30000001192092896
    n.inputs[4].default_value = 128.0
    n.inputs[5].default_value = 0.20000000298023224
    n = ng.nodes.new('GeometryNodeDistributePointsOnFaces')
    n.name = 'Distribute Points on Faces.001'
    n.location = (420.5, -159.8)
    n.warning_propagation = 'ALL'
    n.distribute_method = 'RANDOM'
    n.inputs[2].default_value = 0.0
    n.inputs[3].default_value = 10.0
    n.inputs[5].default_value = 1.0
    n = ng.nodes.new('GeometryNodeJoinGeometry')
    n.name = 'Join Geometry'
    n.location = (614.3, -162.6)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math'
    n.location = (187.2, -75.1)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = 'Switch.001'
    n.location = (613.0, -86.1)
    n.warning_propagation = 'ALL'
    n.input_type = 'ROTATION'
    n = ng.nodes.new('GeometryNodeJoinGeometry')
    n.name = 'Join Geometry.001'
    n.location = (725.9, -175.7)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('GeometryNodeSimulationInput')
    n.name = 'Simulation Input'
    n.location = (595.1, -240.3)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('GeometryNodeSimulationOutput')
    n.name = 'Simulation Output'
    n.location = (2824.6, -255.4)
    n.warning_propagation = 'ALL'
    n.inputs[0].default_value = False
    n = ng.nodes.new('GeometryNodeSetPosition')
    n.name = 'Set Position'
    n.location = (585.3, -40.9)
    n.warning_propagation = 'ALL'
    n.inputs[1].default_value = True
    n = ng.nodes.new('NodeReroute')
    n.name = 'Reroute'
    n.location = (372.7, -144.5)
    n.warning_propagation = 'ALL'
    n.socket_idname = 'NodeSocketFloat'
    n = ng.nodes.new('GeometryNodeInputSceneTime')
    n.name = 'Scene Time'
    n.location = (186.1, -309.9)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math.001'
    n.location = (186.1, -173.1)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math.002'
    n.location = (186.1, -276.5)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[1].default_value = 1.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = 'Switch.002'
    n.location = (186.1, -207.6)
    n.warning_propagation = 'ALL'
    n.input_type = 'FLOAT'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math.003'
    n.location = (186.1, -241.6)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = 'Switch.003'
    n.location = (612.0, -197.2)
    n.warning_propagation = 'ALL'
    n.input_type = 'GEOMETRY'
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = 'Switch.004'
    n.location = (3016.6, -236.7)
    n.warning_propagation = 'ALL'
    n.input_type = 'GEOMETRY'
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math'
    n.location = (49.4, -126.6)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('GeometryNodeSetPointRadius')
    n.name = 'Set Point Radius'
    n.location = (3180.6, -238.5)
    n.warning_propagation = 'ALL'
    n.inputs[1].default_value = True
    n = ng.nodes.new('GeometryNodeStoreNamedAttribute')
    n.name = 'Store Named Attribute'
    n.location = (39.5, -40.5)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT'
    n.domain = 'POINT'
    n.inputs[1].default_value = True
    n.inputs[2].default_value = 'lifetime'
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute'
    n.location = (28.7, -158.5)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT'
    n.inputs[0].default_value = 'lifetime'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math.004'
    n.location = (36.3, -77.4)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[0].default_value = 1.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMapRange')
    n.name = 'Map Range'
    n.location = (31.8, -119.3)
    n.warning_propagation = 'ALL'
    n.interpolation_type = 'LINEAR'
    n.data_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n.inputs[3].default_value = 1.0
    n.inputs[4].default_value = 0.0
    n.inputs[5].default_value = 4.0
    n.inputs[6].default_value = [0.0, 0.0, 0.0]
    n.inputs[7].default_value = [0.0, 0.0, 0.0]
    n.inputs[8].default_value = [1.0, 1.0, 1.0]
    n.inputs[9].default_value = [0.0, 0.0, 0.0]
    n.inputs[10].default_value = [1.0, 1.0, 1.0]
    n.inputs[11].default_value = [4.0, 4.0, 4.0]
    n = ng.nodes.new('FunctionNodeBooleanMath')
    n.name = 'Boolean Math'
    n.location = (384.2, -166.5)
    n.warning_propagation = 'ALL'
    n.operation = 'NOT'
    n = ng.nodes.new('GeometryNodeDeleteGeometry')
    n.name = 'Delete Geometry.001'
    n.location = (216.5, -43.2)
    n.warning_propagation = 'ALL'
    n.mode = 'ALL'
    n.domain = 'POINT'
    n = ng.nodes.new('NodeReroute')
    n.name = 'Reroute.001'
    n.location = (370.6, -110.1)
    n.warning_propagation = 'ALL'
    n.socket_idname = 'NodeSocketGeometry'
    n = ng.nodes.new('GeometryNodeRealizeInstances')
    n.name = 'Realize Instances'
    n.location = (187.2, -40.9)
    n.warning_propagation = 'ALL'
    n.realize_to_point_domain = True
    n.inputs[1].default_value = True
    n.inputs[2].default_value = True
    n.inputs[3].default_value = 0
    n.inputs[4].default_value = False
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute.001'
    n.location = (52.4, -173.2)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.inputs[0].default_value = 'Avelocity'
    n = ng.nodes.new('GeometryNodeStoreNamedAttribute')
    n.name = 'Store Named Attribute.001'
    n.location = (46.9, -42.7)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.domain = 'POINT'
    n.inputs[1].default_value = True
    n.inputs[2].default_value = 'Avelocity'
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.001'
    n.location = (48.4, -88.3)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute.002'
    n.location = (32.2, -40.4)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.inputs[0].default_value = 'Avelocity'
    n = ng.nodes.new('GeometryNodeInputPosition')
    n.name = 'Position'
    n.location = (390.0, -85.2)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.002'
    n.location = (188.8, -72.7)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute.003'
    n.location = (31.7, -75.6)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.inputs[0].default_value = 'velocity'
    n = ng.nodes.new('GeometryNodeStoreNamedAttribute')
    n.name = 'Store Named Attribute.003'
    n.location = (733.3, -40.6)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.domain = 'POINT'
    n.inputs[2].default_value = 'velocity'
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.003'
    n.location = (729.6, -102.3)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('GeometryNodeSampleNearestSurface')
    n.name = 'Sample Nearest Surface'
    n.location = (220.7, -44.0)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.inputs[2].default_value = 0
    n.inputs[3].default_value = [0.0, 0.0, 0.0]
    n.inputs[4].default_value = 0
    n = ng.nodes.new('GeometryNodeInputPosition')
    n.name = 'Position.001'
    n.location = (71.9, -42.8)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('GeometryNodeSampleNearestSurface')
    n.name = 'Sample Nearest Surface.001'
    n.location = (219.0, -85.6)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.inputs[2].default_value = 0
    n.inputs[3].default_value = [0.0, 0.0, 0.0]
    n.inputs[4].default_value = 0
    n = ng.nodes.new('GeometryNodeInputNormal')
    n.name = 'Normal'
    n.location = (72.1, -77.6)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.004'
    n.location = (419.7, -44.7)
    n.warning_propagation = 'ALL'
    n.operation = 'SUBTRACT'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.005'
    n.location = (417.5, -77.6)
    n.warning_propagation = 'ALL'
    n.operation = 'NORMALIZE'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.006'
    n.location = (574.6, -46.8)
    n.warning_propagation = 'ALL'
    n.operation = 'DOT_PRODUCT'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('FunctionNodeCompare')
    n.name = 'Compare'
    n.location = (576.7, -79.3)
    n.warning_propagation = 'ALL'
    n.operation = 'GREATER_THAN'
    n.data_type = 'FLOAT'
    n.mode = 'ELEMENT'
    n.inputs[1].default_value = 0.0
    n = ng.nodes.new('GeometryNodeSetPosition')
    n.name = 'Set Position.001'
    n.location = (723.8, -213.8)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('NodeReroute')
    n.name = 'Reroute.002'
    n.location = (33.8, -48.1)
    n.warning_propagation = 'ALL'
    n.socket_idname = 'NodeSocketGeometry'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math.005'
    n.location = (3180.3, -274.4)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeValToRGB')
    n.name = 'Color Ramp'
    n.location = (409.6, -193.2)
    n.warning_propagation = 'ALL'
    n.color_ramp.interpolation = 'EASE'
    for _e in list(n.color_ramp.elements)[1:]:
        n.color_ramp.elements.remove(_e)
    e = n.color_ramp.elements[0]
    e.position = 0.0; e.color = [1.0, 1.0, 1.0, 1.0]
    e = n.color_ramp.elements.new(1.0)
    e.position = 1.0; e.color = [0.0, 0.0, 0.0, 1.0]
    n = ng.nodes.new('ShaderNodeMapRange')
    n.name = 'Map Range.001'
    n.location = (408.3, -153.1)
    n.warning_propagation = 'ALL'
    n.interpolation_type = 'LINEAR'
    n.data_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 5.0
    n.inputs[3].default_value = 0.0
    n.inputs[4].default_value = 1.0
    n.inputs[5].default_value = 4.0
    n.inputs[6].default_value = [0.0, 0.0, 0.0]
    n.inputs[7].default_value = [0.0, 0.0, 0.0]
    n.inputs[8].default_value = [1.0, 1.0, 1.0]
    n.inputs[9].default_value = [0.0, 0.0, 0.0]
    n.inputs[10].default_value = [1.0, 1.0, 1.0]
    n.inputs[11].default_value = [4.0, 4.0, 4.0]
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.007'
    n.location = (414.3, -112.2)
    n.warning_propagation = 'ALL'
    n.operation = 'DISTANCE'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.008'
    n.location = (580.3, -78.7)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('GeometryNodeStoreNamedAttribute')
    n.name = 'Store Named Attribute.004'
    n.location = (29.0, -40.8)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.domain = 'POINT'
    n.inputs[2].default_value = 'V'
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.009'
    n.location = (727.8, -44.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeMapRange')
    n.name = 'Map Range.002'
    n.location = (721.1, -84.6)
    n.warning_propagation = 'ALL'
    n.interpolation_type = 'LINEAR'
    n.data_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 1.0
    n.inputs[3].default_value = 1.0
    n.inputs[4].default_value = 0.8999999761581421
    n.inputs[5].default_value = 4.0
    n.inputs[6].default_value = [0.0, 0.0, 0.0]
    n.inputs[7].default_value = [0.0, 0.0, 0.0]
    n.inputs[8].default_value = [1.0, 1.0, 1.0]
    n.inputs[9].default_value = [0.0, 0.0, 0.0]
    n.inputs[10].default_value = [1.0, 1.0, 1.0]
    n.inputs[11].default_value = [4.0, 4.0, 4.0]
    n = ng.nodes.new('GeometryNodeStoreNamedAttribute')
    n.name = 'Store Named Attribute.005'
    n.location = (31.6, -40.7)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_COLOR'
    n.domain = 'POINT'
    n.inputs[2].default_value = 'thread color'
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute.005'
    n.location = (29.6, -116.2)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT'
    n.inputs[0].default_value = 'lifetime'
    n = ng.nodes.new('FunctionNodeCompare')
    n.name = 'Compare.002'
    n.location = (29.1, -78.9)
    n.warning_propagation = 'ALL'
    n.operation = 'EQUAL'
    n.data_type = 'FLOAT'
    n.mode = 'ELEMENT'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 0.0010000000474974513
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute.004'
    n.location = (3177.9, -314.9)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_COLOR'
    n.inputs[0].default_value = 'thread color'
    n = ng.nodes.new('NodeFrame')
    n.name = 'Frame'
    n.location = (1724.3, -210.7)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('NodeFrame')
    n.name = 'Frame.001'
    n.location = (797.9, -732.0)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('GeometryNodeStoreNamedAttribute')
    n.name = 'Store Named Attribute.002'
    n.location = (420.2, -40.6)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.domain = 'POINT'
    n.inputs[1].default_value = True
    n.inputs[2].default_value = 'V'
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute.006'
    n.location = (383.9, -130.8)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.inputs[0].default_value = 'V'
    n = ng.nodes.new('NodeFrame')
    n.name = 'Frame.002'
    n.location = (29.0, -209.3)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('FunctionNodeCompare')
    n.name = 'Compare.001'
    n.location = (730.4, -72.1)
    n.warning_propagation = 'ALL'
    n.operation = 'EQUAL'
    n.data_type = 'FLOAT'
    n.mode = 'ELEMENT'
    n.inputs[1].default_value = 1.0
    n.inputs[2].default_value = 0.0010000000474974513
    n = ng.nodes.new('GeometryNodeStoreNamedAttribute')
    n.name = 'Store Named Attribute.006'
    n.location = (219.6, -45.4)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.domain = 'POINT'
    n.inputs[1].default_value = True
    n.inputs[2].default_value = 'velocity all time'
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute.007'
    n.location = (32.2, -149.2)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.inputs[0].default_value = 'velocity all time'
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.010'
    n.location = (213.9, -85.7)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = 'Vector Math.011'
    n.location = (201.3, -141.0)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = '已命名属性'
    n.location = (3173.7, -354.8)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_COLOR'
    n.inputs[0].default_value = 'noise'
    n = ng.nodes.new('GeometryNodeStoreNamedAttribute')
    n.name = 'Store Named Attribute.007'
    n.location = (34.5, -40.7)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_COLOR'
    n.domain = 'POINT'
    n.inputs[2].default_value = 'noise'
    n = ng.nodes.new('GeometryNodeInputNamedAttribute')
    n.name = 'Named Attribute.008'
    n.location = (29.1, -122.2)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT'
    n.inputs[0].default_value = 'lifetime'
    n = ng.nodes.new('FunctionNodeCompare')
    n.name = 'Compare.003'
    n.location = (35.6, -79.7)
    n.warning_propagation = 'ALL'
    n.operation = 'EQUAL'
    n.data_type = 'FLOAT'
    n.mode = 'ELEMENT'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 0.0010000000474974513
    n = ng.nodes.new('ShaderNodeTexWhiteNoise')
    n.name = '白噪波纹理'
    n.location = (29.4, -162.2)
    n.warning_propagation = 'ALL'
    n.noise_dimensions = '3D'
    n.inputs[0].default_value = [0.0, 0.0, 0.0]
    n.inputs[1].default_value = 0.0
    n = ng.nodes.new('NodeFrame')
    n.name = '帧'
    n.location = (1937.7, -210.0)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('NodeReroute')
    n.name = '转接点'
    n.location = (147.9, -97.7)
    n.warning_propagation = 'ALL'
    n.socket_idname = 'NodeSocketFloat'
    n = ng.nodes.new('GeometryNodeInputSceneTime')
    n.name = '场景时间'
    n.location = (28.9, -190.7)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('FunctionNodeCompare')
    n.name = '比较'
    n.location = (32.8, -111.0)
    n.warning_propagation = 'ALL'
    n.operation = 'GREATER_EQUAL'
    n.data_type = 'INT'
    n.mode = 'ELEMENT'
    n = ng.nodes.new('GeometryNodeInputSceneTime')
    n.name = '场景时间.001'
    n.location = (30.7, -232.0)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('FunctionNodeCompare')
    n.name = '比较.001'
    n.location = (33.2, -149.5)
    n.warning_propagation = 'ALL'
    n.operation = 'LESS_EQUAL'
    n.data_type = 'INT'
    n.mode = 'ELEMENT'
    n = ng.nodes.new('FunctionNodeBooleanMath')
    n.name = '布尔运算'
    n.location = (33.7, -74.2)
    n.warning_propagation = 'ALL'
    n.operation = 'AND'
    n = ng.nodes.new('NodeReroute')
    n.name = '转接点.001'
    n.location = (61.7, -122.6)
    n.warning_propagation = 'ALL'
    n.socket_idname = 'NodeSocketBool'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '运算'
    n.location = (187.2, -139.7)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = '切换'
    n.location = (187.2, -109.6)
    n.warning_propagation = 'ALL'
    n.input_type = 'FLOAT'
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = '切换.002'
    n.location = (40.1, -198.6)
    n.warning_propagation = 'ALL'
    n.input_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n = ng.nodes.new('GeometryNodeStoreNamedAttribute')
    n.name = 'Store Named Attribute.008'
    n.location = (727.1, -138.7)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.domain = 'POINT'
    n.inputs[1].default_value = True
    n.inputs[2].default_value = 'velocity all time'
    n = ng.nodes.new('GeometryNodeGroup')
    n.name = '空气粘度'
    n.location = (30.6, -111.9)
    n.warning_propagation = 'ALL'
    n.node_tree = out['空气粘度']
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = 'Switch.005'
    n.location = (28.9, -187.2)
    n.warning_propagation = 'ALL'
    n.input_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n = ng.nodes.new('NodeFrame')
    n.name = 'Frame.003'
    n.location = (-341.0, -275.4)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('NodeFrame')
    n.name = 'Frame.004'
    n.location = (794.0, -237.4)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('NodeFrame')
    n.name = 'Frame.005'
    n.location = (2167.7, -210.0)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('NodeFrame')
    n.name = 'Frame.006'
    n.location = (2397.7, -212.0)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = '切换.001'
    n.location = (3168.3, -424.8)
    n.warning_propagation = 'ALL'
    n.input_type = 'ROTATION'
    n = ng.nodes.new('FunctionNodeAlignRotationToVector')
    n.name = '对齐旋转至矢量'
    n.location = (2427.9, -534.2)
    n.warning_propagation = 'ALL'
    n.axis = 'Z'
    n.pivot_axis = 'AUTO'
    n.inputs[1].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '时间缩放'
    n.location = (325.3, -200.9)
    n.warning_propagation = 'ALL'
    n.operation = 'SCALE'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n = ng.nodes.new('ShaderNodeValue')
    n.name = '缩放系数'
    n.location = (300.0, -700.0)
    n.warning_propagation = 'ALL'
    ng.nodes['Simulation Input'].pair_with_output(ng.nodes['Simulation Output'])
    ng.links.new(ng.nodes['Distribute Points on Faces.001'].outputs[0], ng.nodes['Join Geometry'].inputs[0])
    ng.links.new(ng.nodes['Join Geometry'].outputs[0], ng.nodes['Switch'].inputs[2])
    ng.links.new(ng.nodes['Distribute Points on Faces'].outputs[0], ng.nodes['Switch'].inputs[1])
    ng.links.new(ng.nodes['Distribute Points in Volume'].outputs[0], ng.nodes['Join Geometry'].inputs[0])
    ng.links.new(ng.nodes['Math'].outputs[0], ng.nodes['Distribute Points on Faces.001'].inputs[4])
    ng.links.new(ng.nodes['Mesh to Volume'].outputs[0], ng.nodes['Distribute Points in Volume'].inputs[0])
    ng.links.new(ng.nodes['Math'].outputs[0], ng.nodes['Distribute Points in Volume'].inputs[2])
    ng.links.new(ng.nodes['Reroute.001'].outputs[0], ng.nodes['Distribute Points on Faces'].inputs[0])
    ng.links.new(ng.nodes['Reroute.001'].outputs[0], ng.nodes['Mesh to Volume'].inputs[0])
    ng.links.new(ng.nodes['Reroute.001'].outputs[0], ng.nodes['Distribute Points on Faces.001'].inputs[0])
    ng.links.new(ng.nodes['Set Point Radius'].outputs[0], ng.nodes['Group Output'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[2], ng.nodes['Switch'].inputs[0])
    ng.links.new(ng.nodes['转接点'].outputs[0], ng.nodes['Math'].inputs[0])
    ng.links.new(ng.nodes['转接点'].outputs[0], ng.nodes['Distribute Points on Faces'].inputs[4])
    ng.links.new(ng.nodes['Reroute'].outputs[0], ng.nodes['Distribute Points on Faces.001'].inputs[6])
    ng.links.new(ng.nodes['Reroute'].outputs[0], ng.nodes['Distribute Points in Volume'].inputs[3])
    ng.links.new(ng.nodes['Reroute'].outputs[0], ng.nodes['Distribute Points on Faces'].inputs[6])
    ng.links.new(ng.nodes['Distribute Points on Faces'].outputs[2], ng.nodes['Switch.001'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[2], ng.nodes['Switch.001'].inputs[0])
    ng.links.new(ng.nodes['Distribute Points on Faces.001'].outputs[2], ng.nodes['Switch.001'].inputs[2])
    ng.links.new(ng.nodes['切换.001'].outputs[0], ng.nodes['Group Output'].inputs[1])
    ng.links.new(ng.nodes['Math.001'].outputs[0], ng.nodes['Reroute'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[4], ng.nodes['Math.001'].inputs[0])
    ng.links.new(ng.nodes['Scene Time'].outputs[1], ng.nodes['Math.002'].inputs[0])
    ng.links.new(ng.nodes['Scene Time'].outputs[1], ng.nodes['Math.003'].inputs[0])
    ng.links.new(ng.nodes['Math.003'].outputs[0], ng.nodes['Switch.002'].inputs[1])
    ng.links.new(ng.nodes['转接点.001'].outputs[0], ng.nodes['Switch.002'].inputs[0])
    ng.links.new(ng.nodes['Math.002'].outputs[0], ng.nodes['Switch.002'].inputs[2])
    ng.links.new(ng.nodes['Switch.002'].outputs[0], ng.nodes['Math.001'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[2], ng.nodes['Switch.003'].inputs[0])
    ng.links.new(ng.nodes['Switch'].outputs[0], ng.nodes['Switch.004'].inputs[1])
    ng.links.new(ng.nodes['转接点.001'].outputs[0], ng.nodes['Switch.004'].inputs[0])
    ng.links.new(ng.nodes['Switch.003'].outputs[0], ng.nodes['Simulation Input'].inputs[0])
    ng.links.new(ng.nodes['Switch'].outputs[0], ng.nodes['Join Geometry.001'].inputs[0])
    ng.links.new(ng.nodes['Delete Geometry.001'].outputs[0], ng.nodes['Simulation Output'].inputs[1])
    ng.links.new(ng.nodes['Store Named Attribute.002'].outputs[0], ng.nodes['Set Position'].inputs[0])
    ng.links.new(ng.nodes['Distribute Points on Faces'].outputs[0], ng.nodes['Switch.003'].inputs[1])
    ng.links.new(ng.nodes['Join Geometry'].outputs[0], ng.nodes['Switch.003'].inputs[2])
    ng.links.new(ng.nodes['Group Input'].outputs[11], ng.nodes['Vector Math'].inputs[0])
    ng.links.new(ng.nodes['Switch.004'].outputs[0], ng.nodes['Set Point Radius'].inputs[0])
    ng.links.new(ng.nodes['Math.005'].outputs[0], ng.nodes['Set Point Radius'].inputs[2])
    ng.links.new(ng.nodes['Named Attribute'].outputs[0], ng.nodes['Math.004'].inputs[1])
    ng.links.new(ng.nodes['Named Attribute'].outputs[0], ng.nodes['Map Range'].inputs[0])
    ng.links.new(ng.nodes['Map Range'].outputs[0], ng.nodes['Boolean Math'].inputs[0])
    ng.links.new(ng.nodes['Boolean Math'].outputs[0], ng.nodes['Delete Geometry.001'].inputs[1])
    ng.links.new(ng.nodes['Map Range'].outputs[0], ng.nodes['Group Output'].inputs[2])
    ng.links.new(ng.nodes['Group Input'].outputs[15], ng.nodes['Distribute Points on Faces'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[15], ng.nodes['Distribute Points on Faces.001'].inputs[1])
    ng.links.new(ng.nodes['Realize Instances'].outputs[0], ng.nodes['Reroute.001'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[0], ng.nodes['Realize Instances'].inputs[0])
    ng.links.new(ng.nodes['Vector Math'].outputs[0], ng.nodes['Vector Math.001'].inputs[0])
    ng.links.new(ng.nodes['Simulation Input'].outputs[0], ng.nodes['Vector Math'].inputs[1])
    ng.links.new(ng.nodes['Position'].outputs[0], ng.nodes['Set Position'].inputs[2])
    ng.links.new(ng.nodes['Vector Math.001'].outputs[0], ng.nodes['Store Named Attribute.001'].inputs[3])
    ng.links.new(ng.nodes['Named Attribute.001'].outputs[0], ng.nodes['Vector Math.001'].inputs[1])
    ng.links.new(ng.nodes['Named Attribute.002'].outputs[0], ng.nodes['Vector Math.002'].inputs[0])
    ng.links.new(ng.nodes['Vector Math.003'].outputs[0], ng.nodes['Store Named Attribute.003'].inputs[3])
    ng.links.new(ng.nodes['Group Input'].outputs[9], ng.nodes['Vector Math.003'].inputs[0])
    ng.links.new(ng.nodes['Simulation Output'].outputs[0], ng.nodes['Switch.004'].inputs[2])
    ng.links.new(ng.nodes['Reroute.002'].outputs[0], ng.nodes['Sample Nearest Surface'].inputs[0])
    ng.links.new(ng.nodes['Position.001'].outputs[0], ng.nodes['Sample Nearest Surface'].inputs[1])
    ng.links.new(ng.nodes['Reroute.002'].outputs[0], ng.nodes['Sample Nearest Surface.001'].inputs[0])
    ng.links.new(ng.nodes['Normal'].outputs[0], ng.nodes['Sample Nearest Surface.001'].inputs[1])
    ng.links.new(ng.nodes['Sample Nearest Surface'].outputs[0], ng.nodes['Vector Math.004'].inputs[0])
    ng.links.new(ng.nodes['Position.001'].outputs[0], ng.nodes['Vector Math.004'].inputs[1])
    ng.links.new(ng.nodes['Vector Math.004'].outputs[0], ng.nodes['Vector Math.005'].inputs[0])
    ng.links.new(ng.nodes['Vector Math.005'].outputs[0], ng.nodes['Vector Math.006'].inputs[0])
    ng.links.new(ng.nodes['Sample Nearest Surface.001'].outputs[0], ng.nodes['Vector Math.006'].inputs[1])
    ng.links.new(ng.nodes['Vector Math.006'].outputs[1], ng.nodes['Compare'].inputs[0])
    ng.links.new(ng.nodes['Set Position'].outputs[0], ng.nodes['Set Position.001'].inputs[0])
    ng.links.new(ng.nodes['Compare'].outputs[0], ng.nodes['Set Position.001'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[12], ng.nodes['Reroute.002'].inputs[0])
    ng.links.new(ng.nodes['Map Range'].outputs[0], ng.nodes['Math.005'].inputs[0])
    ng.links.new(ng.nodes['Map Range.001'].outputs[0], ng.nodes['Color Ramp'].inputs[0])
    ng.links.new(ng.nodes['Sample Nearest Surface'].outputs[0], ng.nodes['Vector Math.007'].inputs[0])
    ng.links.new(ng.nodes['Position.001'].outputs[0], ng.nodes['Vector Math.007'].inputs[1])
    ng.links.new(ng.nodes['Vector Math.007'].outputs[1], ng.nodes['Map Range.001'].inputs[0])
    ng.links.new(ng.nodes['Sample Nearest Surface'].outputs[0], ng.nodes['Set Position.001'].inputs[2])
    ng.links.new(ng.nodes['Sample Nearest Surface.001'].outputs[0], ng.nodes['Vector Math.008'].inputs[0])
    ng.links.new(ng.nodes['Vector Math.008'].outputs[0], ng.nodes['Set Position.001'].inputs[3])
    ng.links.new(ng.nodes['Group Input'].outputs[13], ng.nodes['Vector Math.008'].inputs[1])
    ng.links.new(ng.nodes['Store Named Attribute.004'].outputs[0], ng.nodes['Delete Geometry.001'].inputs[0])
    ng.links.new(ng.nodes['Color Ramp'].outputs[0], ng.nodes['Store Named Attribute.004'].inputs[1])
    ng.links.new(ng.nodes['Vector Math.009'].outputs[0], ng.nodes['Store Named Attribute.004'].inputs[3])
    ng.links.new(ng.nodes['Named Attribute.002'].outputs[0], ng.nodes['Vector Math.009'].inputs[0])
    ng.links.new(ng.nodes['Map Range.002'].outputs[0], ng.nodes['Vector Math.009'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[14], ng.nodes['Map Range.002'].inputs[0])
    ng.links.new(ng.nodes['Color Ramp'].outputs[0], ng.nodes['Group Output'].inputs[3])
    ng.links.new(ng.nodes['Named Attribute.005'].outputs[0], ng.nodes['Compare.002'].inputs[0])
    ng.links.new(ng.nodes['Compare.002'].outputs[0], ng.nodes['Store Named Attribute.005'].inputs[1])
    ng.links.new(ng.nodes['Named Attribute.004'].outputs[0], ng.nodes['Group Output'].inputs[6])
    ng.links.new(ng.nodes['Store Named Attribute.007'].outputs[0], ng.nodes['Store Named Attribute'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[17], ng.nodes['Store Named Attribute.005'].inputs[3])
    ng.links.new(ng.nodes['Store Named Attribute.006'].outputs[0], ng.nodes['Store Named Attribute.002'].inputs[0])
    ng.links.new(ng.nodes['Vector Math.011'].outputs[0], ng.nodes['Store Named Attribute.002'].inputs[3])
    ng.links.new(ng.nodes['Simulation Input'].outputs[0], ng.nodes['Vector Math.003'].inputs[1])
    ng.links.new(ng.nodes['Named Attribute'].outputs[0], ng.nodes['Compare.001'].inputs[0])
    ng.links.new(ng.nodes['Compare.001'].outputs[0], ng.nodes['Store Named Attribute.003'].inputs[1])
    ng.links.new(ng.nodes['Store Named Attribute.001'].outputs[0], ng.nodes['Store Named Attribute.006'].inputs[0])
    ng.links.new(ng.nodes['Vector Math.010'].outputs[0], ng.nodes['Store Named Attribute.006'].inputs[3])
    ng.links.new(ng.nodes['Group Input'].outputs[10], ng.nodes['Vector Math.010'].inputs[0])
    ng.links.new(ng.nodes['Simulation Input'].outputs[0], ng.nodes['Vector Math.010'].inputs[1])
    ng.links.new(ng.nodes['Vector Math.002'].outputs[0], ng.nodes['Vector Math.011'].inputs[0])
    ng.links.new(ng.nodes['Named Attribute.007'].outputs[0], ng.nodes['Vector Math.011'].inputs[1])
    ng.links.new(ng.nodes['Store Named Attribute.005'].outputs[0], ng.nodes['Store Named Attribute.007'].inputs[0])
    ng.links.new(ng.nodes['Named Attribute.008'].outputs[0], ng.nodes['Compare.003'].inputs[0])
    ng.links.new(ng.nodes['Compare.003'].outputs[0], ng.nodes['Store Named Attribute.007'].inputs[1])
    ng.links.new(ng.nodes['已命名属性'].outputs[0], ng.nodes['Group Output'].inputs[5])
    ng.links.new(ng.nodes['切换'].outputs[0], ng.nodes['转接点'].inputs[0])
    ng.links.new(ng.nodes['场景时间'].outputs[1], ng.nodes['比较'].inputs[0])
    ng.links.new(ng.nodes['场景时间.001'].outputs[1], ng.nodes['比较.001'].inputs[0])
    ng.links.new(ng.nodes['比较'].outputs[0], ng.nodes['布尔运算'].inputs[0])
    ng.links.new(ng.nodes['比较.001'].outputs[0], ng.nodes['布尔运算'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[1], ng.nodes['转接点.001'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[3], ng.nodes['运算'].inputs[0])
    ng.links.new(ng.nodes['布尔运算'].outputs[0], ng.nodes['运算'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[5], ng.nodes['比较'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[6], ng.nodes['比较.001'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[1], ng.nodes['切换'].inputs[0])
    ng.links.new(ng.nodes['运算'].outputs[0], ng.nodes['切换'].inputs[2])
    ng.links.new(ng.nodes['Group Input'].outputs[3], ng.nodes['切换'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[1], ng.nodes['切换.002'].inputs[0])
    ng.links.new(ng.nodes['Math.004'].outputs[0], ng.nodes['Store Named Attribute'].inputs[3])
    ng.links.new(ng.nodes['Group Input'].outputs[7], ng.nodes['切换.002'].inputs[2])
    ng.links.new(ng.nodes['切换.002'].outputs[0], ng.nodes['Map Range'].inputs[2])
    ng.links.new(ng.nodes['白噪波纹理'].outputs[1], ng.nodes['Store Named Attribute.007'].inputs[3])
    ng.links.new(ng.nodes['Simulation Input'].outputs[1], ng.nodes['Store Named Attribute.001'].inputs[0])
    ng.links.new(ng.nodes['Set Position.001'].outputs[0], ng.nodes['Join Geometry.001'].inputs[0])
    ng.links.new(ng.nodes['Vector Math.011'].outputs[0], ng.nodes['Group Output'].inputs[4])
    ng.links.new(ng.nodes['Join Geometry.001'].outputs[0], ng.nodes['Store Named Attribute.008'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[8], ng.nodes['Math.005'].inputs[1])
    ng.links.new(ng.nodes['Named Attribute.007'].outputs[0], ng.nodes['Store Named Attribute.008'].inputs[3])
    ng.links.new(ng.nodes['Store Named Attribute'].outputs[0], ng.nodes['Store Named Attribute.004'].inputs[0])
    ng.links.new(ng.nodes['Store Named Attribute.008'].outputs[0], ng.nodes['Store Named Attribute.003'].inputs[0])
    ng.links.new(ng.nodes['Store Named Attribute.003'].outputs[0], ng.nodes['Store Named Attribute.005'].inputs[0])
    ng.links.new(ng.nodes['Named Attribute.003'].outputs[0], ng.nodes['空气粘度'].inputs[0])
    ng.links.new(ng.nodes['空气粘度'].outputs[0], ng.nodes['Vector Math.002'].inputs[1])
    ng.links.new(ng.nodes['Switch.005'].outputs[0], ng.nodes['空气粘度'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[16], ng.nodes['Switch.005'].inputs[2])
    ng.links.new(ng.nodes['Group Input'].outputs[1], ng.nodes['Switch.005'].inputs[0])
    ng.links.new(ng.nodes['Switch.001'].outputs[0], ng.nodes['切换.001'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[1], ng.nodes['切换.001'].inputs[0])
    ng.links.new(ng.nodes['Vector Math.011'].outputs[0], ng.nodes['对齐旋转至矢量'].inputs[2])
    ng.links.new(ng.nodes['对齐旋转至矢量'].outputs[0], ng.nodes['切换.001'].inputs[2])
    ng.links.new(ng.nodes['时间缩放'].outputs[0], ng.nodes['Set Position'].inputs[3])
    ng.links.new(ng.nodes['Named Attribute.006'].outputs[0], ng.nodes['时间缩放'].inputs[0])
    ng.links.new(ng.nodes['缩放系数'].outputs[0], ng.nodes['时间缩放'].inputs[3])
    # ---- 物体实例化（10 节点）----
    ng = bpy.data.node_groups.new('物体实例化', 'GeometryNodeTree')
    out['物体实例化'] = ng
    s = ng.interface.new_socket('实例', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    s = ng.interface.new_socket('点', in_out='INPUT', socket_type='NodeSocketGeometry')
    s = ng.interface.new_socket('物体', in_out='INPUT', socket_type='NodeSocketObject')
    s = ng.interface.new_socket('缩放', in_out='INPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('缩放系数', in_out='INPUT', socket_type='NodeSocketFloat')
    s = ng.interface.new_socket('旋转', in_out='INPUT', socket_type='NodeSocketRotation')
    s = ng.interface.new_socket('缩放随机', in_out='INPUT', socket_type='NodeSocketBool')
    s = ng.interface.new_socket('在视图中使用代理', in_out='INPUT', socket_type='NodeSocketBool')
    n = ng.nodes.new('NodeGroupOutput')
    n.name = 'Group Output'
    n.location = (730.2, 31.9)
    n.warning_propagation = 'ALL'
    n.is_active_output = True
    n = ng.nodes.new('NodeGroupInput')
    n.name = 'Group Input'
    n.location = (-278.1, 35.5)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('GeometryNodeInstanceOnPoints')
    n.name = 'Instance on Points'
    n.location = (232.1, 21.7)
    n.warning_propagation = 'ALL'
    n.inputs[1].default_value = True
    n.inputs[3].default_value = True
    n.inputs[4].default_value = 0
    n = ng.nodes.new('FunctionNodeRandomValue')
    n.name = 'Random Value'
    n.location = (-74.7, 2.0)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT'
    n.inputs[0].default_value = 0.0
    n.inputs[2].default_value = 0
    n.inputs[3].default_value = 0
    n = ng.nodes.new('ShaderNodeMath')
    n.name = 'Math'
    n.location = (77.9, 43.8)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = 'Switch'
    n.location = (75.0, 7.3)
    n.warning_propagation = 'ALL'
    n.input_type = 'FLOAT'
    n = ng.nodes.new('GeometryNodeObjectInfo')
    n.name = '物体信息'
    n.location = (-72.6, 45.0)
    n.warning_propagation = 'ALL'
    n.transform_space = 'ORIGINAL'
    n.inputs[1].default_value = True
    n = ng.nodes.new('GeometryNodeIsViewport')
    n.name = 'Is Viewport'
    n.location = (380.0, 0.7)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = 'Switch.001'
    n.location = (380.0, 43.6)
    n.warning_propagation = 'ALL'
    n.input_type = 'GEOMETRY'
    n = ng.nodes.new('GeometryNodeSwitch')
    n.name = 'Switch.002'
    n.location = (536.8, 46.1)
    n.warning_propagation = 'ALL'
    n.input_type = 'GEOMETRY'
    ng.links.new(ng.nodes['Random Value'].outputs[0], ng.nodes['Switch'].inputs[2])
    ng.links.new(ng.nodes['Switch'].outputs[0], ng.nodes['Math'].inputs[0])
    ng.links.new(ng.nodes['Math'].outputs[0], ng.nodes['Instance on Points'].inputs[6])
    ng.links.new(ng.nodes['Group Input'].outputs[0], ng.nodes['Instance on Points'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[3], ng.nodes['Math'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[2], ng.nodes['Switch'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[2], ng.nodes['Random Value'].inputs[1])
    ng.links.new(ng.nodes['Group Input'].outputs[5], ng.nodes['Switch'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[4], ng.nodes['Instance on Points'].inputs[5])
    ng.links.new(ng.nodes['Group Input'].outputs[1], ng.nodes['物体信息'].inputs[0])
    ng.links.new(ng.nodes['物体信息'].outputs[4], ng.nodes['Instance on Points'].inputs[2])
    ng.links.new(ng.nodes['Is Viewport'].outputs[0], ng.nodes['Switch.001'].inputs[0])
    ng.links.new(ng.nodes['Switch.001'].outputs[0], ng.nodes['Switch.002'].inputs[2])
    ng.links.new(ng.nodes['Group Input'].outputs[0], ng.nodes['Switch.001'].inputs[2])
    ng.links.new(ng.nodes['Instance on Points'].outputs[0], ng.nodes['Switch.001'].inputs[1])
    ng.links.new(ng.nodes['Instance on Points'].outputs[0], ng.nodes['Switch.002'].inputs[1])
    ng.links.new(ng.nodes['Switch.002'].outputs[0], ng.nodes['Group Output'].inputs[0])
    ng.links.new(ng.nodes['Group Input'].outputs[6], ng.nodes['Switch.002'].inputs[0])
    # ---- NG_CoreFX（51 节点）----
    ng = bpy.data.node_groups.new('NG_CoreFX', 'GeometryNodeTree')
    out['NG_CoreFX'] = ng
    s = ng.interface.new_socket('几何数据', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    n = ng.nodes.new('NodeGroupOutput')
    n.name = '组输出'
    n.location = (900.0, 0.0)
    n.warning_propagation = 'ALL'
    n.is_active_output = True
    n = ng.nodes.new('GeometryNodeObjectInfo')
    n.name = '物体信息'
    n.location = (-700.0, 300.0)
    n.warning_propagation = 'ALL'
    n.transform_space = 'RELATIVE'
    n.inputs[1].default_value = False
    n = ng.nodes.new('GeometryNodeGroup')
    n.name = '简易粒子系统'
    n.location = (-350.0, 300.0)
    n.warning_propagation = 'ALL'
    n.node_tree = out['简易粒子系统']
    n.inputs[1].default_value = True
    n.inputs[2].default_value = False
    n.inputs[3].default_value = 100.0
    n.inputs[4].default_value = 133
    n.inputs[5].default_value = 0
    n.inputs[6].default_value = 1000
    n.inputs[7].default_value = 1000.0
    n.inputs[8].default_value = 0.10000000149011612
    n.inputs[10].default_value = [0.0, 0.0, 0.0]
    n.inputs[13].default_value = [0.0, 0.0, 0.0]
    n.inputs[14].default_value = 1.0
    n.inputs[15].default_value = 1.0
    n.inputs[16].default_value = 0.004999999888241291
    n.inputs[17].default_value = [0.0, 0.0, 0.0, 1.0]
    n = ng.nodes.new('GeometryNodeGroup')
    n.name = '物体实例化'
    n.location = (350.0, 300.0)
    n.warning_propagation = 'ALL'
    n.node_tree = out['物体实例化']
    n.inputs[2].default_value = 1.0
    n.inputs[5].default_value = False
    n.inputs[6].default_value = False
    n = ng.nodes.new('GeometryNodeObjectInfo')
    n.name = '物体信息.001'
    n.location = (-700.0, -100.0)
    n.warning_propagation = 'ALL'
    n.transform_space = 'RELATIVE'
    n.inputs[1].default_value = False
    n = ng.nodes.new('ShaderNodeCombineXYZ')
    n.name = '合并 XYZ'
    n.location = (-700.0, -350.0)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '矢量运算'
    n.location = (-450.0, -150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'SUBTRACT'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '矢量运算.001'
    n.location = (-220.0, -150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'NORMALIZE'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '矢量运算.002'
    n.location = (0.0, -150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'SCALE'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('FunctionNodeRandomValue')
    n.name = '尺寸随机'
    n.location = (20.0, -430.0)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT'
    n.inputs[0].default_value = 0.0
    n.inputs[1].default_value = 1.0
    n.inputs[2].default_value = 0
    n.inputs[3].default_value = 170
    n = ng.nodes.new('ShaderNodeMapRange')
    n.name = '尺寸映射'
    n.location = (270.0, -430.0)
    n.warning_propagation = 'ALL'
    n.interpolation_type = 'LINEAR'
    n.data_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 1.0
    n.inputs[3].default_value = 0.004999999888241291
    n.inputs[4].default_value = 0.009999999776482582
    n.inputs[5].default_value = 4.0
    n.inputs[6].default_value = [0.0, 0.0, 0.0]
    n.inputs[7].default_value = [0.0, 0.0, 0.0]
    n.inputs[8].default_value = [1.0, 1.0, 1.0]
    n.inputs[9].default_value = [0.0, 0.0, 0.0]
    n.inputs[10].default_value = [1.0, 1.0, 1.0]
    n.inputs[11].default_value = [4.0, 4.0, 4.0]
    n = ng.nodes.new('GeometryNodeObjectInfo')
    n.name = 'OI_显示区域'
    n.location = (-500.0, -650.0)
    n.warning_propagation = 'ALL'
    n.transform_space = 'RELATIVE'
    n.inputs[1].default_value = False
    n = ng.nodes.new('GeometryNodeInputPosition')
    n.name = '粒子位置'
    n.location = (-500.0, -800.0)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '尺寸×区域'
    n.location = (490.0, -500.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('FunctionNodeRandomValue')
    n.name = '速度随机'
    n.location = (20.0, -150.0)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT_VECTOR'
    n.inputs[0].default_value = [-1.0, -1.0, -1.0]
    n.inputs[1].default_value = [1.0, 1.0, 1.0]
    n.inputs[2].default_value = 0
    n.inputs[3].default_value = 206
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '速度平面'
    n.location = (250.0, -150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[1].default_value = [1.0, 1.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '随机速度幅度'
    n.location = (480.0, -150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'SCALE'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 0.20000000298023224
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '速度合成'
    n.location = (710.0, -150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('GeometryNodeRaycast')
    n.name = '内外检测'
    n.location = (-20.0, -900.0)
    n.warning_propagation = 'ALL'
    n.data_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 'Interpolated'
    n.inputs[4].default_value = [0.0, 0.0, 1.0]
    n.inputs[5].default_value = 50.0
    n = ng.nodes.new('GeometryNodeProximity')
    n.name = '表面距离'
    n.location = (-20.0, -700.0)
    n.warning_propagation = 'ALL'
    n.target_element = 'FACES'
    n.inputs[1].default_value = 0
    n.inputs[3].default_value = 0
    n = ng.nodes.new('ShaderNodeSeparateXYZ')
    n.name = '命中法线Z'
    n.location = (210.0, -1050.0)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '顶面判定'
    n.location = (430.0, -1050.0)
    n.warning_propagation = 'ALL'
    n.operation = 'GREATER_THAN'
    n.inputs[1].default_value = 0.5
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '外部标记'
    n.location = (650.0, -1050.0)
    n.warning_propagation = 'ALL'
    n.operation = 'SUBTRACT'
    n.inputs[0].default_value = 1.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '外部距离'
    n.location = (870.0, -900.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '杀死距离'
    n.location = (650.0, -1250.0)
    n.warning_propagation = 'ALL'
    n.operation = 'DIVIDE'
    n.inputs[0].default_value = 1.0
    n.inputs[1].default_value = 1.2200000286102295
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMapRange')
    n.name = '区域淡出'
    n.location = (1090.0, -900.0)
    n.warning_propagation = 'ALL'
    n.interpolation_type = 'LINEAR'
    n.data_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n.inputs[3].default_value = 1.0
    n.inputs[4].default_value = 0.0
    n.inputs[5].default_value = 4.0
    n.inputs[6].default_value = [0.0, 0.0, 0.0]
    n.inputs[7].default_value = [0.0, 0.0, 0.0]
    n.inputs[8].default_value = [1.0, 1.0, 1.0]
    n.inputs[9].default_value = [0.0, 0.0, 0.0]
    n.inputs[10].default_value = [1.0, 1.0, 1.0]
    n.inputs[11].default_value = [4.0, 4.0, 4.0]
    n = ng.nodes.new('FunctionNodeCompare')
    n.name = '出界判定'
    n.location = (-170.0, 80.0)
    n.warning_propagation = 'ALL'
    n.operation = 'LESS_THAN'
    n.data_type = 'FLOAT'
    n.mode = 'ELEMENT'
    n.inputs[1].default_value = 0.019999999552965164
    n = ng.nodes.new('GeometryNodeDeleteGeometry')
    n.name = '删除出界粒子'
    n.location = (50.0, 80.0)
    n.warning_propagation = 'ALL'
    n.mode = 'ALL'
    n.domain = 'POINT'
    n = ng.nodes.new('ShaderNodeTexNoise')
    n.name = '噪波纹理'
    n.location = (650.0, -1600.0)
    n.warning_propagation = 'ALL'
    n.noise_dimensions = '3D'
    n.noise_type = 'FBM'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 5.0
    n.inputs[3].default_value = 2.0
    n.inputs[4].default_value = 0.5
    n.inputs[5].default_value = 2.0
    n.inputs[6].default_value = 0.0
    n.inputs[7].default_value = 1.0
    n.inputs[8].default_value = 0.0
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '噪波展宽'
    n.location = (880.0, -1600.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[1].default_value = 2.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '噪波中心'
    n.location = (1100.0, -1600.0)
    n.warning_propagation = 'ALL'
    n.operation = 'SUBTRACT'
    n.inputs[1].default_value = 1.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '噪波加权'
    n.location = (1320.0, -1600.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[1].default_value = 0.5
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '内收合成'
    n.location = (1980.0, -1600.0)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '内收距离'
    n.location = (2200.0, -1600.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '边界距离'
    n.location = (2420.0, -1450.0)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('FunctionNodeRotateVector')
    n.name = '风向'
    n.location = (650.0, -1900.0)
    n.warning_propagation = 'ALL'
    n.inputs[0].default_value = [0.0, 0.0, 1.0]
    n = ng.nodes.new('ShaderNodeMapRange')
    n.name = '风衰减'
    n.location = (1100.0, -1900.0)
    n.warning_propagation = 'ALL'
    n.interpolation_type = 'SMOOTHSTEP'
    n.data_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 2.0
    n.inputs[3].default_value = 1.0
    n.inputs[4].default_value = 0.0
    n.inputs[5].default_value = 4.0
    n.inputs[6].default_value = [0.0, 0.0, 0.0]
    n.inputs[7].default_value = [0.0, 0.0, 0.0]
    n.inputs[8].default_value = [1.0, 1.0, 1.0]
    n.inputs[9].default_value = [0.0, 0.0, 0.0]
    n.inputs[10].default_value = [1.0, 1.0, 1.0]
    n.inputs[11].default_value = [4.0, 4.0, 4.0]
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '风力幅度'
    n.location = (1320.0, -1900.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[0].default_value = 0.5
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '风力'
    n.location = (1540.0, -1900.0)
    n.warning_propagation = 'ALL'
    n.operation = 'SCALE'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '力径向'
    n.location = (650.0, -2150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'SUBTRACT'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '力距离'
    n.location = (880.0, -2150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'LENGTH'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '径向单位'
    n.location = (1100.0, -2150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'NORMALIZE'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeMapRange')
    n.name = '径向衰减'
    n.location = (1320.0, -2150.0)
    n.warning_propagation = 'ALL'
    n.interpolation_type = 'SMOOTHSTEP'
    n.data_type = 'FLOAT'
    n.inputs[1].default_value = 0.0
    n.inputs[2].default_value = 2.0
    n.inputs[3].default_value = 1.0
    n.inputs[4].default_value = 0.0
    n.inputs[5].default_value = 4.0
    n.inputs[6].default_value = [0.0, 0.0, 0.0]
    n.inputs[7].default_value = [0.0, 0.0, 0.0]
    n.inputs[8].default_value = [1.0, 1.0, 1.0]
    n.inputs[9].default_value = [0.0, 0.0, 0.0]
    n.inputs[10].default_value = [1.0, 1.0, 1.0]
    n.inputs[11].default_value = [4.0, 4.0, 4.0]
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '径向幅度'
    n.location = (1540.0, -2150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[0].default_value = 0.5
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '径向力'
    n.location = (1760.0, -2150.0)
    n.warning_propagation = 'ALL'
    n.operation = 'SCALE'
    n.inputs[1].default_value = [0.0, 0.0, 0.0]
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n = ng.nodes.new('ShaderNodeVectorMath')
    n.name = '力合成'
    n.location = (1980.0, -2000.0)
    n.warning_propagation = 'ALL'
    n.operation = 'ADD'
    n.inputs[2].default_value = [0.0, 0.0, 0.0]
    n.inputs[3].default_value = 1.0
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '噪波总控'
    n.location = (1540.0, -1600.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[1].default_value = 1.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('ShaderNodeValue')
    n.name = '内收系数'
    n.location = (1540.0, -1760.0)
    n.warning_propagation = 'ALL'
    n = ng.nodes.new('ShaderNodeMath')
    n.name = '裁切总控'
    n.location = (1760.0, -1760.0)
    n.warning_propagation = 'ALL'
    n.operation = 'MULTIPLY'
    n.inputs[1].default_value = 1.0
    n.inputs[2].default_value = 0.5
    n = ng.nodes.new('GeometryNodeObjectInfo')
    n.name = 'OI_方向锚点'
    n.location = (430.0, -1430.0)
    n.warning_propagation = 'ALL'
    n.transform_space = 'RELATIVE'
    n.inputs[1].default_value = False
    n = ng.nodes.new('ShaderNodeSeparateXYZ')
    n.name = '分离方向锚点'
    n.location = (620.0, -1430.0)
    n.warning_propagation = 'ALL'
    ng.links.new(ng.nodes['物体信息.001'].outputs[1], ng.nodes['矢量运算'].inputs[0])
    ng.links.new(ng.nodes['合并 XYZ'].outputs[0], ng.nodes['矢量运算'].inputs[1])
    ng.links.new(ng.nodes['矢量运算'].outputs[0], ng.nodes['矢量运算.001'].inputs[0])
    ng.links.new(ng.nodes['矢量运算.001'].outputs[0], ng.nodes['矢量运算.002'].inputs[0])
    ng.links.new(ng.nodes['尺寸随机'].outputs[0], ng.nodes['尺寸映射'].inputs[0])
    ng.links.new(ng.nodes['尺寸映射'].outputs[0], ng.nodes['尺寸×区域'].inputs[0])
    ng.links.new(ng.nodes['尺寸×区域'].outputs[0], ng.nodes['物体实例化'].inputs[3])
    ng.links.new(ng.nodes['速度随机'].outputs[0], ng.nodes['速度平面'].inputs[0])
    ng.links.new(ng.nodes['速度平面'].outputs[0], ng.nodes['随机速度幅度'].inputs[0])
    ng.links.new(ng.nodes['矢量运算.002'].outputs[0], ng.nodes['速度合成'].inputs[0])
    ng.links.new(ng.nodes['随机速度幅度'].outputs[0], ng.nodes['速度合成'].inputs[1])
    ng.links.new(ng.nodes['速度合成'].outputs[0], ng.nodes['简易粒子系统'].inputs[9])
    ng.links.new(ng.nodes['OI_显示区域'].outputs[4], ng.nodes['内外检测'].inputs[0])
    ng.links.new(ng.nodes['粒子位置'].outputs[0], ng.nodes['内外检测'].inputs[3])
    ng.links.new(ng.nodes['OI_显示区域'].outputs[4], ng.nodes['表面距离'].inputs[0])
    ng.links.new(ng.nodes['粒子位置'].outputs[0], ng.nodes['表面距离'].inputs[2])
    ng.links.new(ng.nodes['内外检测'].outputs[2], ng.nodes['命中法线Z'].inputs[0])
    ng.links.new(ng.nodes['命中法线Z'].outputs[2], ng.nodes['顶面判定'].inputs[0])
    ng.links.new(ng.nodes['顶面判定'].outputs[0], ng.nodes['外部标记'].inputs[1])
    ng.links.new(ng.nodes['表面距离'].outputs[1], ng.nodes['外部距离'].inputs[0])
    ng.links.new(ng.nodes['外部标记'].outputs[0], ng.nodes['外部距离'].inputs[1])
    ng.links.new(ng.nodes['杀死距离'].outputs[0], ng.nodes['区域淡出'].inputs[2])
    ng.links.new(ng.nodes['区域淡出'].outputs[0], ng.nodes['尺寸×区域'].inputs[1])
    ng.links.new(ng.nodes['物体实例化'].outputs[0], ng.nodes['组输出'].inputs[0])
    ng.links.new(ng.nodes['物体信息'].outputs[4], ng.nodes['简易粒子系统'].inputs[0])
    ng.links.new(ng.nodes['区域淡出'].outputs[0], ng.nodes['出界判定'].inputs[0])
    ng.links.new(ng.nodes['出界判定'].outputs[0], ng.nodes['删除出界粒子'].inputs[1])
    ng.links.new(ng.nodes['简易粒子系统'].outputs[0], ng.nodes['删除出界粒子'].inputs[0])
    ng.links.new(ng.nodes['删除出界粒子'].outputs[0], ng.nodes['物体实例化'].inputs[0])
    ng.links.new(ng.nodes['物体信息.001'].outputs[2], ng.nodes['风向'].inputs[1])
    ng.links.new(ng.nodes['粒子位置'].outputs[0], ng.nodes['力径向'].inputs[0])
    ng.links.new(ng.nodes['物体信息.001'].outputs[1], ng.nodes['力径向'].inputs[1])
    ng.links.new(ng.nodes['力径向'].outputs[0], ng.nodes['力距离'].inputs[0])
    ng.links.new(ng.nodes['力距离'].outputs[1], ng.nodes['风衰减'].inputs[0])
    ng.links.new(ng.nodes['力距离'].outputs[1], ng.nodes['径向衰减'].inputs[0])
    ng.links.new(ng.nodes['力径向'].outputs[0], ng.nodes['径向单位'].inputs[0])
    ng.links.new(ng.nodes['风衰减'].outputs[0], ng.nodes['风力幅度'].inputs[1])
    ng.links.new(ng.nodes['风向'].outputs[0], ng.nodes['风力'].inputs[0])
    ng.links.new(ng.nodes['风力幅度'].outputs[0], ng.nodes['风力'].inputs[3])
    ng.links.new(ng.nodes['径向衰减'].outputs[0], ng.nodes['径向幅度'].inputs[1])
    ng.links.new(ng.nodes['径向单位'].outputs[0], ng.nodes['径向力'].inputs[0])
    ng.links.new(ng.nodes['径向幅度'].outputs[0], ng.nodes['径向力'].inputs[3])
    ng.links.new(ng.nodes['风力'].outputs[0], ng.nodes['力合成'].inputs[0])
    ng.links.new(ng.nodes['径向力'].outputs[0], ng.nodes['力合成'].inputs[1])
    ng.links.new(ng.nodes['力合成'].outputs[0], ng.nodes['简易粒子系统'].inputs[11])
    ng.links.new(ng.nodes['粒子位置'].outputs[0], ng.nodes['噪波纹理'].inputs[0])
    ng.links.new(ng.nodes['噪波纹理'].outputs[0], ng.nodes['噪波展宽'].inputs[0])
    ng.links.new(ng.nodes['噪波展宽'].outputs[0], ng.nodes['噪波中心'].inputs[0])
    ng.links.new(ng.nodes['噪波中心'].outputs[0], ng.nodes['噪波加权'].inputs[0])
    ng.links.new(ng.nodes['噪波加权'].outputs[0], ng.nodes['噪波总控'].inputs[0])
    ng.links.new(ng.nodes['噪波总控'].outputs[0], ng.nodes['内收合成'].inputs[0])
    ng.links.new(ng.nodes['内收系数'].outputs[0], ng.nodes['裁切总控'].inputs[0])
    ng.links.new(ng.nodes['裁切总控'].outputs[0], ng.nodes['内收合成'].inputs[1])
    ng.links.new(ng.nodes['内收合成'].outputs[0], ng.nodes['内收距离'].inputs[0])
    ng.links.new(ng.nodes['杀死距离'].outputs[0], ng.nodes['内收距离'].inputs[1])
    ng.links.new(ng.nodes['外部距离'].outputs[0], ng.nodes['边界距离'].inputs[0])
    ng.links.new(ng.nodes['内收距离'].outputs[0], ng.nodes['边界距离'].inputs[1])
    ng.links.new(ng.nodes['边界距离'].outputs[0], ng.nodes['区域淡出'].inputs[0])
    ng.links.new(ng.nodes['OI_方向锚点'].outputs[1], ng.nodes['分离方向锚点'].inputs[0])
    ng.links.new(ng.nodes['分离方向锚点'].outputs[0], ng.nodes['合并 XYZ'].inputs[0])
    ng.links.new(ng.nodes['分离方向锚点'].outputs[1], ng.nodes['合并 XYZ'].inputs[1])
    ng.links.new(ng.nodes['分离方向锚点'].outputs[2], ng.nodes['合并 XYZ'].inputs[2])
    return out

# ==== END GENERATED ====




def install_drivers(c, ng):
    """按 DRIVER_SPECS 建全部属性驱动，返回成功条数

    spec 可以是 4 元组（驱动挂在传入的 ng 上）或 5 元组（第 5 项指定目标组名）。
    变量构造统一走 _add_prop_driver，这里只负责挑目标组。
    """
    n = 0
    for spec in DRIVER_SPECS:
        prop, path, var, expr = spec[:4]
        target = ng
        if len(spec) > 4:
            target = bpy.data.node_groups.get(spec[4]) or ng
        if _add_prop_driver(target, c, prop, path, var, expr,
                            extra=EXTRA_DRIVER_VARS):
            n += 1
    return n


def build_system():
    """在当前文件里从零搭一套粒子系统（节点树由同目录 .py 模块用代码构建）"""
    if _tpl_ng() is not None:
        return False, "当前文件已有 %s，无需初始化" % NG_NAME
    try:
        built = build_nodes()
    except Exception as ex:
        return False, "节点树构建失败：%s" % ex
    ng = built.get(NG_NAME) or bpy.data.node_groups.get(NG_NAME)
    if ng is None:
        return False, "模块没有构建出 %s" % NG_NAME

    # 集合
    c = bpy.data.collections.get(COLL_NAME)
    if c is None:
        c = bpy.data.collections.new(COLL_NAME)
    try:
        bpy.context.scene.collection.children.link(c)
    except RuntimeError:
        pass  # 已经挂载过
    except Exception as ex:
        log("集合挂载失败:", ex)

    # 载体
    me = bpy.data.meshes.new(CARRIER_NAME)
    carrier_ob = bpy.data.objects.new(CARRIER_NAME, me)
    c.objects.link(carrier_ob)
    mod = carrier_ob.modifiers.new(MOD_NAME, 'NODES')
    mod.node_group = ng
    try:
        mod.bake_directory = "//bakes/particles"
        mod.bake_target = 'DISK'
        fix_meta_dirs(mod)
    except Exception as ex:
        log("烘焙目录设置失败:", ex)

    # 复用已有同名对象（重复初始化时不会造出 .001）
    dir_primary = DIR_PREFIX + "1"
    for name in (EMITTER, REGION, dir_primary, CTRL_NAME, PARAM_NAME):
        ob = bpy.data.objects.get(name)
        kind = {EMITTER: "EMITTER", REGION: "REGION",
                dir_primary: "DIRECTION", CTRL_NAME: "CTRL",
                PARAM_NAME: "PARAM"}.get(name)
        created = False
        if ob is None:
            if kind:
                ok, msg = add_control(kind, name=name)
                if not ok:
                    return False, msg
                ob = bpy.data.objects.get(name)
                created = True
        if ob is None:
            continue
        # 方向原点就是发射体：新建的方向空必须离开原点，
        # 否则「空位置 − 发射体」是零向量，normalize 之后粒子完全不飞。
        if created and name == dir_primary:
            ob.location = (0.0, 0.0, 3.0)
        for col in list(ob.users_collection):
            try:
                col.objects.unlink(ob)
            except RuntimeError:
                pass
        try:
            c.objects.link(ob)
        except RuntimeError:
            pass
        if kind != 'PARAM':
            try:
                ob.hide_set(False)
            except RuntimeError as ex:
                log("取消隐藏失败（对象不在视图层？）:", ob.name, ex)

    # 力场影响范围的可视化球：挂在 CTRL_发射方向 下，半径由 driver 跟随参数
    _ensure_range_balls()

    # 实例小球：代码生成 icosphere，不依赖任何资产
    ball = bpy.data.objects.get(BALL_OBJ)
    if ball is None:
        me_ball = bpy.data.meshes.new(BALL_OBJ)
        try:
            import bmesh
            bm = bmesh.new()
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
            bm.to_mesh(me_ball)
            bm.free()
        except Exception as ex:
            log("小球生成失败，改用空网格:", ex)
        ball = bpy.data.objects.new(BALL_OBJ, me_ball)
        c.objects.link(ball)
    if ball is not None:
        ball.hide_render = True

    # 尺寸对齐当前工程
    if bpy.data.objects.get(EMITTER):
        bpy.data.objects[EMITTER].scale = (1.6, 2.508, 1.0)
    if bpy.data.objects.get(REGION):
        bpy.data.objects[REGION].scale = (1.76, 1.12, 1.16)

    # 绑定
    for node_name, obj_name in ((NODE_EMITTER, EMITTER),
                                (NODE_REGION, REGION),
                                (NODE_DIRECTION, dir_primary)):
        node = ng.nodes.get(node_name)
        ob = bpy.data.objects.get(obj_name)
        if node is None or ob is None:
            log("绑定跳过:", node_name, obj_name)
            continue
        try:
            node.inputs["Object"].default_value = ob
        except Exception as ex:
            log("绑定失败:", node_name, ex)
    inst = ng.nodes.get("物体实例化")
    if inst is not None and ball is not None:
        try:
            inst.inputs["物体"].default_value = ball
        except Exception as ex:
            log("实例物体绑定失败:", ex)

    # 参数与驱动：参数存到不可选中的专属 Object，UI 直接画它的真实值
    ctrl_ob = bpy.data.objects[CTRL_NAME]
    param_ob = bpy.data.objects[PARAM_NAME]
    for k, v in DEFAULT_PARAMS.items():
        param_ob[k] = float(v)
    for k, v in DEFAULT_EXTRA.items():
        param_ob[k] = float(v)
    n = install_drivers(param_ob, ng)
    # 系数节点的输出被 driver 覆盖，重建瞬间可能是 0；先兜个 1.0（原速），
    # 否则在驱动首次求值前粒子会完全静止
    inner = bpy.data.node_groups.get(GROUP_INNER)
    if inner is not None and inner.nodes.get(SCALE_NODE) is not None:
        try:
            inner.nodes[SCALE_NODE].outputs[0].default_value = 1.0
        except Exception as ex:
            log("缩放系数默认值设置失败:", ex)
    try:
        ensure_migrations()   # 新工程也要补属性 UI 元数据 / 范围球 / 驱动
    except Exception as ex:
        log("迁移失败:", ex)
    try:
        apply_damping(ctrl_ob)
    except Exception as ex:
        log("阻尼初始化失败:", ex)
    try:
        bpy.context.view_layer.objects.active = ctrl_ob
    except Exception:
        pass
    return True, "已创建粒子系统：%d 条驱动、4 个控制部件" % n


# ---------------- 绑定 / 添加 ----------------
def bind_active(target):
    """把当前选中的对象接到节点组对应的引用槽上"""
    ng = node_group()
    ob = bpy.context.active_object
    if not ng or not ob:
        return False, "先选中一个对象"
    node_name = {"EMITTER": NODE_EMITTER, "REGION": NODE_REGION,
                 "DIRECTION": NODE_DIRECTION}.get(target)
    node = ng.nodes.get(node_name)
    if node is None:
        return False, "找不到节点 %s" % node_name
    try:
        node.inputs["Object"].default_value = ob
    except Exception as ex:
        return False, "绑定失败: %s" % ex
    return True, "%s 已设为%s" % (ob.name, {"EMITTER": "发射体", "REGION": "显示区域",
                                            "DIRECTION": "发射方向"}[target])


def current_binding(target):
    ng = node_group()
    node_name = {"EMITTER": NODE_EMITTER, "REGION": NODE_REGION,
                 "DIRECTION": NODE_DIRECTION}.get(target)
    node = ng.nodes.get(node_name) if ng else None
    if node is None:
        return None
    try:
        return node.inputs["Object"].default_value
    except Exception:
        return None


def add_control(kind, name=None):
    """新建控制部件。只用 bpy.data，不依赖 bpy.ops / 当前模式 / 活动集合"""
    import math
    c = coll()
    data = None
    empty_type = None
    default_name = {
        'EMITTER': "CTRL_发射圆盘.新建",
        'REGION': "CTRL_显示区域.新建",
        'DIRECTION': DIR_PREFIX + "新建",
        'ANCHOR': ANCHOR_NAME,
        'CTRL': "CTRL_参数.新建",
        'PARAM': PARAM_NAME,
        'RANGE_WIND': RANGE_WIND_NAME,
        'RANGE_RADIAL': RANGE_RADIAL_NAME,
    }.get(kind)
    if default_name is None:
        return False, "未知类型 %s" % kind
    name = name or default_name
    if kind == 'EMITTER':
        verts = [(0.5 * math.cos(2 * math.pi * i / 32),
                  0.5 * math.sin(2 * math.pi * i / 32), 0.0) for i in range(32)]
        data = bpy.data.meshes.new(name)
        data.from_pydata(verts, [], [list(range(32))])
        data.update()
    elif kind == 'REGION':
        v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 2, 6, 4),
             (1, 5, 7, 3), (0, 4, 5, 1), (2, 3, 7, 6)]
        data = bpy.data.meshes.new(name)
        data.from_pydata(v, [], f)
        data.update()
    elif kind == 'DIRECTION':
        empty_type = 'ARROWS'
    elif kind == 'ANCHOR':
        empty_type = 'PLAIN_AXES'
    elif kind == 'CTRL':
        empty_type = 'CUBE'
    elif kind == 'PARAM':
        empty_type = 'PLAIN_AXES'
    elif kind in ('RANGE_WIND', 'RANGE_RADIAL'):
        empty_type = 'SPHERE'
    if c is None:
        return False, "找不到集合"

    ob = bpy.data.objects.new(name, data)
    if data is None:
        ob.empty_display_type = empty_type
        # 范围球的半径由 driver 跟随参数；这里先给默认值，驱动求值前不至于看不见
        ob.empty_display_size = 2.0 if kind in ('RANGE_WIND', 'RANGE_RADIAL') else 0.5
    c.objects.link(ob)
    if kind == 'REGION':
        ob.scale = (1.0, 1.0, 0.25)
    if kind == 'PARAM':
        # 参数载体不可选中、不进渲染；UI 直接画它的 ID 属性，
        # 因为它从不参与多选，就不会被 Blender 的批量编辑写歪。
        ob[PARAM_FLAG] = True
        ob.empty_display_size = 0.2
        try:
            ob.hide_set(True)
        except RuntimeError:
            pass
        ob.hide_render = True
        ob.hide_select = True
    if kind == 'DIRECTION':
        # 标记随对象走：之后改名 / Shift+D 仍能被识别成一股方向
        ob[DIR_FLAG] = True
        if not any(o.get(DIR_PRIMARY) for o in bpy.data.objects):
            ob[DIR_PRIMARY] = True
    ob.show_name = True
    ob.display_type = 'WIRE'
    return True, "已添加 %s" % ob.name


# ---------------- 操作符 ----------------
class CPC_OT_toggle_system(bpy.types.Operator):
    """启用 / 禁用当前整套系统（禁用后完全不计算，只保留数据）"""
    bl_idname = "cpc.toggle_system"
    bl_label = "启用 / 禁用整套系统"
    bl_options = {'REGISTER', 'UNDO'}

    enable: BoolProperty(name="启用", default=True)

    def execute(self, context):
        ob = set_system_enabled(self.enable, ctrl())
        if ob is None:
            self.report({'ERROR'}, "找不到这套系统的粒子载体")
            return {'CANCELLED'}
        self.report({'INFO'}, "%s：%s" % (ob.name,
                    "已启用" if self.enable else "已禁用（不再计算）"))
        return {'FINISHED'}


class CPC_OT_toggle_all_systems(bpy.types.Operator):
    """一次性启用 / 禁用场景里所有粒子系统"""
    bl_idname = "cpc.toggle_all_systems"
    bl_label = "全部启用 / 禁用"
    bl_options = {'REGISTER', 'UNDO'}

    enable: BoolProperty(name="启用", default=True)

    def execute(self, context):
        n = 0
        for ob, m in _system_carriers():
            m.show_viewport = self.enable
            m.show_render = self.enable
            n += 1
        # 视觉反馈：每套系统按各自的根/成员分别处理
        by_ctrl = {}
        for ob, m in _system_carriers():
            ng = m.node_group
            co = None
            if ng and ng.animation_data:
                for fc in ng.animation_data.drivers:
                    for v in fc.driver.variables:
                        for t in v.targets:
                            try:
                                if t.id is not None and t.id.name.startswith(CTRL_NAME):
                                    co = t.id
                                    break
                            except Exception:
                                pass
                        if co:
                            break
                    if co:
                        break
            if co is not None and co.name not in by_ctrl:
                by_ctrl[co.name] = co
        for co in by_ctrl.values():
            try:
                _apply_disabled_look(_members_of_system(co), not self.enable)
            except Exception:
                pass
        try:
            bpy.context.view_layer.update()
        except Exception:
            pass
        self.report({'INFO'}, "%d 套系统：%s" % (n, "已启用" if self.enable else "已禁用"))
        return {'FINISHED'}


class CPC_OT_assemble(bpy.types.Operator):
    """把所有粒子系统对象挂到「粒子系统_根」下，方便整体选择/移动"""
    bl_idname = "cpc.assemble_system"
    bl_label = "整理为整体"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        co = ctrl()
        ok = ensure_system_root(co)
        if not ok:
            return {'CANCELLED'}
        n = len(_system_members(include_root=False, ctrl_ob=co))
        root = _find_root(co)
        self.report({'INFO'}, "已整理 %d 个对象到「%s」"
                    % (n, root.name if root else SYSTEM_ROOT))
        return {'FINISHED'}


class CPC_OT_duplicate_system(bpy.types.Operator):
    """整体复制一套独立的粒子系统（独立节点组 + 重绑定全部引用）"""
    bl_idname = "cpc.duplicate_system"
    bl_label = "整体复制粒子系统"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        ok, msg, root = duplicate_system((0.0, 0.0, 0.0))
        if not ok:
            self.report({'ERROR'}, msg)
            return {'CANCELLED'}
        if root:
            new_root = bpy.data.objects.get(root)
            if new_root:
                for o in bpy.context.selected_objects:
                    o.select_set(False)
                new_root.select_set(True)
                bpy.context.view_layer.objects.active = new_root
        self.report({'INFO'}, msg + "，可整体拖走新的「%s」" % (root or SYSTEM_ROOT))
        return {'FINISHED'}


class CPC_OT_set_emit_mode(bpy.types.Operator):
    bl_idname = "cpc.set_emit_mode"
    bl_label = "发射模式"
    bl_description = "切换发射方式：表面 / 体积 / 毛发"
    bl_options = {'REGISTER', 'UNDO'}
    mode: StringProperty(default="SURFACE")

    def execute(self, context):
        if not set_emit_mode(self.mode):
            self.report({'ERROR'}, "设置失败，找不到发射相关 socket")
            return {'CANCELLED'}
        clear_cache()
        self.report({'INFO'}, "发射模式：%s（缓存已清）" % emit_label())
        redraw_ui()
        return {'FINISHED'}


class CPC_MT_emit_mode(bpy.types.Menu):
    bl_idname = "CPC_MT_emit_mode"
    bl_label = "发射模式"

    def draw(self, context):
        cur = emit_mode()
        for key, label, _e, _v in EMIT_MODES:
            self.layout.operator(
                "cpc.set_emit_mode", text=label,
                icon='CHECKMARK' if key == cur else 'BLANK1').mode = key


class CPC_OT_set_layout(bpy.types.Operator):
    bl_idname = "cpc.set_layout"
    bl_label = "面板布局"
    bl_description = "参数面板单列 / 双列切换"
    bl_options = {'REGISTER', 'UNDO'}
    two_col: BoolProperty(default=True)

    def execute(self, context):
        c = ctrl()
        if not c:
            self.report({'ERROR'}, "找不到 %s" % CTRL_NAME)
            return {'CANCELLED'}
        c["面板_双列"] = 1.0 if self.two_col else 0.0
        redraw_ui()
        return {'FINISHED'}


class CPC_OT_set_time_scale(bpy.types.Operator):
    bl_idname = "cpc.set_time_scale"
    bl_label = "整体放慢"
    bl_description = "整体降速：每帧位移与发射量按同一系数缩放，参数不变；改完要清缓存"
    bl_options = {'REGISTER', 'UNDO'}
    # 不设 min/max：系数是纯乘性数学量，任意正数都成立（旧版 min=0.05 把 2% 按钮夹成 5%）
    scale: FloatProperty(default=1.0)

    def execute(self, context):
        ok, msg = set_time_scale(self.scale)
        self.report({'INFO'} if ok else {'ERROR'}, msg)
        redraw_ui()
        return {'FINISHED'} if ok else {'CANCELLED'}


class CPC_OT_build_system(bpy.types.Operator):
    bl_idname = "cpc.build_system"
    bl_label = "初始化粒子系统"
    bl_description = "在当前文件里从零搭一套粒子系统（节点组、载体、控制部件、驱动）"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        ok, msg = build_system()
        self.report({'INFO'} if ok else {'ERROR'}, msg)
        redraw_ui()
        return {'FINISHED'} if ok else {'CANCELLED'}


class CPC_OT_add(bpy.types.Operator):
    bl_idname = "cpc.add_control"
    bl_label = "添加控制部件"
    bl_options = {'REGISTER', 'UNDO'}
    kind: StringProperty(default='EMITTER')

    def execute(self, context):
        ok, msg = add_control(self.kind)
        self.report({'INFO'} if ok else {'ERROR'}, msg)
        return {'FINISHED'} if ok else {'CANCELLED'}


class CPC_OT_add_direction(bpy.types.Operator):
    """添加一股发射方向（复制主方向空并错开位置，方向=从发射体指向它）"""
    bl_idname = "cpc.add_direction"
    bl_label = "添加一股方向"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        ok, msg = add_direction()
        self.report({'INFO'} if ok else {'ERROR'}, msg)
        redraw_ui()
        return {'FINISHED'} if ok else {'CANCELLED'}


class CPC_OT_bind(bpy.types.Operator):
    bl_idname = "cpc.bind"
    bl_label = "绑定到节点"
    bl_options = {'REGISTER', 'UNDO'}
    target: StringProperty(default='EMITTER')

    def execute(self, context):
        ok, msg = bind_active(self.target)
        self.report({'INFO'} if ok else {'ERROR'}, msg)
        return {'FINISHED'} if ok else {'CANCELLED'}


class CPC_OT_select(bpy.types.Operator):
    bl_idname = "cpc.select"
    bl_label = "选中"
    bl_options = {'REGISTER'}
    name: StringProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if not ob:
            self.report({'WARNING'}, "对象不存在：%s" % self.name)
            return {'CANCELLED'}
        try:
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
        except Exception as ex:
            log("切换物体模式失败:", ex)
        for o in context.view_layer.objects:
            try:
                o.select_set(False)
            except RuntimeError:
                pass
        try:
            ob.hide_set(False)
        except Exception as ex:
            log("取消隐藏失败:", ex)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {'FINISHED'}


class CPC_OT_clear(bpy.types.Operator):
    bl_idname = "cpc.clear_cache"
    bl_label = "清除缓存"
    bl_options = {'REGISTER'}

    def execute(self, context):
        ok = clear_cache()
        self.report({'INFO'} if ok else {'ERROR'}, "已清除" if ok else "清除失败")
        return {'FINISHED'} if ok else {'CANCELLED'}


class CPC_OT_bake(bpy.types.Operator):
    """逐帧预热并显示进度，最后写入磁盘缓存"""
    bl_idname = "cpc.bake"
    bl_label = "烘焙（带进度）"
    bl_options = {'REGISTER'}

    _timer = None
    _cur = 0
    _start = 0
    _end = 0

    _ctrl = None
    _via_confirm = False

    def execute(self, context):
        # 从二次确认弹窗回来时启动模态；否则（无窗口调用）走同步烘焙
        if self._via_confirm:
            return self._begin(context)
        if self._ctrl is None:
            self._ctrl = ctrl()
        s, e = bake_range(self._ctrl)
        set_progress(0, max(1, e - s), "写入磁盘…", self._ctrl)
        ok = bake_cache(ctrl_ob=self._ctrl)
        set_progress(e - s, max(1, e - s), "完成" if ok else "失败", self._ctrl)
        self.report({'INFO'} if ok else {'ERROR'}, "烘焙完成" if ok else "烘焙失败")
        return {'FINISHED'} if ok else {'CANCELLED'}

    def invoke(self, context, event):
        self._ctrl = ctrl()
        ob, mod = _carrier_of(self._ctrl)
        if not ob or not mod:
            self.report({'ERROR'}, "找不到粒子载体")
            return {'CANCELLED'}
        if _busy["flag"]:
            self.report({'WARNING'}, "正在烘焙中")
            return {'CANCELLED'}
        # 不再给估算数字（历史公式对现在的场景严重失真），只做定性提示
        self._via_confirm = True
        try:
            return context.window_manager.invoke_confirm(
                self, event, title="烘焙确认",
                message="烘焙会占用较多磁盘缓存（与粒子数、帧数相关），确定继续？")
        except Exception as ex:
            log("确认弹窗不可用，直接烘焙:", ex)
        return self._begin(context)

    def _begin(self, context):
        if self._ctrl is None:
            self._ctrl = ctrl()
        s, e = bake_range(self._ctrl)
        clear_cache(self._ctrl)
        self._start, self._end = s, e
        self._cur = s
        _busy["flag"] = True
        set_progress(0, max(1, e - s), "预热中 %d/%d" % (s, e), self._ctrl)
        try:
            context.scene.frame_set(s)
        except Exception as ex:
            log("跳到起始帧失败:", ex)
        wm = context.window_manager
        self._timer = wm.event_timer_add(0.01, window=context.window)
        wm.modal_handler_add(self)
        redraw_ui()
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            return self._finish(context, cancelled=True)
        if event.type != 'TIMER':
            return {'PASS_THROUGH'}
        total = max(1, self._end - self._start)
        step = max(1, int(total / 50))
        remain = self._end - self._cur
        for _ in range(min(step, remain)):
            self._cur += 1
            context.scene.frame_set(self._cur)
        try:
            context.view_layer.update()
        except Exception:
            pass
        set_progress(self._cur - self._start, total,
                     "预热中 %d/%d" % (self._cur, self._end), self._ctrl)
        redraw_ui()
        if self._cur >= self._end:
            return self._finish(context, cancelled=False)
        return {'RUNNING_MODAL'}

    def _finish(self, context, cancelled=False):
        wm = context.window_manager
        if self._timer is not None:
            try:
                wm.event_timer_remove(self._timer)
            except Exception:
                pass
            self._timer = None
        if cancelled:
            _busy["flag"] = False
            set_progress(0, 1, "已取消", self._ctrl)
            redraw_ui()
            return {'CANCELLED'}
        set_progress(1, 1, "写入磁盘…", self._ctrl)
        redraw_ui()
        ok = bake_cache(ctrl_ob=self._ctrl)
        set_progress(1, 1, "完成" if ok else "写入失败", self._ctrl)
        _busy["flag"] = False
        redraw_ui()
        return {'FINISHED'} if ok else {'CANCELLED'}


# ---------------- 面板 ----------------
def _select_button(row, name):
    """一行的"跳转到对象"按钮"""
    op = row.operator("cpc.select", text="",
                      icon='RESTRICT_SELECT_OFF')
    op.name = name


def _role_of_name(name):
    """按名字前缀判断部件角色；副本（带 .001 后缀）也认。"""
    if name.startswith(CTRL_NAME):
        return 'CTRL'
    if name.startswith(EMITTER):
        return 'EMITTER'
    if name.startswith(REGION):
        return 'REGION'
    if name.startswith(CARRIER_NAME):
        return 'CARRIER'
    if name.startswith(RANGE_WIND_NAME):
        return 'RANGE_WIND'
    if name.startswith(RANGE_RADIAL_NAME):
        return 'RANGE_RADIAL'
    return None


def _carriers_of_ng(ng):
    """共用同一个节点组的载体（正常只有 1 个；Shift+D 载体才会出现多个）。"""
    out = []
    if ng is None:
        return out
    for ob in bpy.data.objects:
        for m in ob.modifiers:
            if m.type == 'NODES' and m.node_group is ng:
                out.append(ob)
                break
    return out


def _draw_params(layout, c, keys):
    p = _params_of_ctrl(c)
    if p is None:
        layout.label(text="找不到参数载体 %s" % PARAM_NAME, icon='ERROR')
        return
    for key, label in keys:
        if key in p.keys():
            layout.prop(p, '["%s"]' % key, text=label,
                        slider=(key == DAMP_KEY))


def _draw_params_two_col(layout, c, groups):
    """两列布局：按"组对"逐行渲染，行数不足的一侧补空行，保证组标题左右对齐"""
    p = _params_of_ctrl(c)
    if p is None:
        layout.label(text="找不到参数载体 %s" % PARAM_NAME, icon='ERROR')
        return

    def count(grp):
        return sum(1 for k, _l in grp[1] if k in p.keys())

    pairs = [(groups[i], groups[i + 1] if i + 1 < len(groups) else None)
             for i in range(0, len(groups), 2)]

    for left_g, right_g in pairs:
        n_max = max(count(left_g), count(right_g) if right_g else 0)
        row = layout.row(align=True)
        for grp in (left_g, right_g):
            col = row.column(align=True)
            if grp is None:
                col.label(text=" ")
                for _ in range(n_max):
                    col.label(text="")
                continue
            col.label(text=grp[0])
            n = 0
            for key, label in grp[1]:
                if key in p.keys():
                    col.prop(p, '["%s"]' % key, text=label,
                             slider=(key == DAMP_KEY))
                    n += 1
            # 补齐空行，让下一对标题仍然左右对齐
            for _ in range(n_max - n):
                col.label(text="")
        if right_g is None:
            row.column().label(text=" ")


class CPC_PT_main(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "粒子"
    bl_label = "Cherrivalier 粒子"

    def draw(self, context):
        layout = self.layout
        layout.label(text="添加内容 →", icon='ADD')
        layout.label(text="选中控制物件后在这里改参数", icon='INFO')


class CPC_PT_add(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "粒子"
    bl_parent_id = "CPC_PT_main"
    bl_label = "① 添加内容"

    def draw(self, context):
        layout = self.layout
        has_ng = node_group() is not None
        has_carrier = carrier() is not None
        if not has_ng:
            box = layout.box()
            box.label(text="还没有粒子系统", icon='ERROR')
            box.operator("cpc.build_system", icon='ADD',
                         text="初始化粒子系统")
            box.label(text="会创建节点组、载体与 4 个控制部件", icon='BLANK1')
            layout.separator()
        elif not has_carrier:
            box = layout.box()
            box.label(text="节点组在，但缺少载体对象", icon='ERROR')
            box.label(text="%s 不存在或被删除" % CARRIER_NAME, icon='BLANK1')
            layout.separator()
        col = layout.column(align=True)
        col.operator("cpc.add_control", text="发射体（圆盘）",
                     icon='MESH_CIRCLE').kind = 'EMITTER'
        col.operator("cpc.add_control", text="显示区域（体积）",
                     icon='MESH_CUBE').kind = 'REGION'
        col.operator("cpc.add_control", text="发射方向（箭头）",
                     icon='EMPTY_ARROWS').kind = 'DIRECTION'
        col.operator("cpc.add_control", text="参数控制器",
                     icon='EMPTY_DATA').kind = 'CTRL'
        co = ctrl()
        if co is not None and co.name != CTRL_NAME:
            layout.label(text="当前是副本；「添加内容」仍只作用于原始系统",
                         icon='INFO')

        box = layout.box()
        box.label(text="节点组引用的对象", icon='LINKED')
        for target, label in (("EMITTER", "发射体"), ("REGION", "显示区域"),
                              ("DIRECTION", "方向")):
            ob = current_binding(target)
            row = box.row(align=True)
            row.label(text="%s：%s" % (label, ob.name if ob else "未接入"),
                      icon='OBJECT_DATA' if ob else 'ERROR')
            if ob:
                _select_button(row, ob.name)

        box.separator()
        box.label(text="系统对象", icon='OUTLINER_OB_EMPTY')
        for label, ob2 in (("参数控制器", co), ("粒子载体", carrier())):
            row = box.row(align=True)
            row.label(text="%s：%s" % (label, ob2.name if ob2 else "缺失"),
                      icon='OBJECT_DATA' if ob2 else 'ERROR')
            if ob2:
                _select_button(row, ob2.name)

        act = context.active_object
        if act:
            box = layout.box()
            box.label(text="把「%s」接到：" % act.name, icon='FORWARD')
            r = box.row(align=True)
            r.operator("cpc.bind", text="发射体").target = 'EMITTER'
            r.operator("cpc.bind", text="显示区域").target = 'REGION'
            r.operator("cpc.bind", text="方向").target = 'DIRECTION'


# ---------------- 面板：各对象页面 ----------------
def _summary(layout, c):
    p = _params_of_ctrl(c) or {}
    box = layout.box()
    box.label(text="密度 %.0f · 初速 %.2f · 阻尼 %.0f · 寿命 %.0f"
               % (float(p.get("形状_密度", 0.0)), float(p.get("运动_初速度", 0.0)),
                  float(p.get(DAMP_KEY, 0.0)), float(p.get("形状_生命周期", 0.0))),
               icon='INFO')


def _layout_row(layout, c):
    """布局：两个互斥按钮，当前项按下"""
    row = layout.row(align=True)
    row.label(text="布局")
    two = float(c.get("面板_双列", 1.0)) >= 0.5
    row.operator("cpc.set_layout", text="单列",
                 depress=not two).two_col = False
    row.operator("cpc.set_layout", text="双列",
                 depress=two).two_col = True


def _slow_box(layout, c):
    """整体放慢：只缩放每帧位移，不改参数、不改 fps、不改帧数"""
    p = _params_of_ctrl(c)
    box = layout.box()
    box.label(text="整体放慢", icon='TIME')
    if p is None:
        box.label(text="找不到参数载体 %s" % PARAM_NAME, icon='ERROR')
        return
    box.prop(p, '["%s"]' % SCALE_KEY, text="速度", slider=True)
    row = box.row(align=True)
    cur = float(p.get(SCALE_KEY, 1.0)) if SCALE_KEY in p.keys() else 1.0
    for scale, txt in TIME_STEPS:
        op = row.operator("cpc.set_time_scale", text=txt,
                          depress=abs(cur - scale) < 1e-6)
        op.scale = scale
    box.label(text="当前：%s" % _slow_label(c), icon='CHECKMARK')
    box.label(text="位移与发射量同步缩放，粒子不会堆积", icon='BLANK1')
    box.label(text="备注：速度可手输任意正数，<1 减速 / >1 加速（须 >0）", icon='INFO')
    box.label(text="轨迹形状不变，只是整体变慢；改完要清缓存", icon='BLANK1')


def _page_ctrl(layout, ob, c):
    layout.label(text="参数控制器：%s" % ob.name, icon='EMPTY_DATA')
    _summary(layout, c)

    ng = _ng_of_ctrl(c)
    shared = _carriers_of_ng(ng)
    if len(shared) > 1:
        warn = layout.box()
        warn.alert = True
        warn.label(text="%d 个载体共用同一节点组，参数会互相影响" % len(shared),
                   icon='ERROR')
        warn.label(text="共用的载体：%s" % " / ".join(o.name for o in shared),
                   icon='BLANK1')

    _slow_box(layout, c)
    _layout_row(layout, c)
    if float(c.get("面板_双列", 1.0)) >= 0.5:
        _draw_params_two_col(layout, c, GROUPS)
    else:
        for title, items in GROUPS:
            box = layout.box()
            box.label(text=title)
            _draw_params(box.column(align=True), c, items)

    box = layout.box()
    box.label(text="整套系统", icon='OUTLINER_OB_EMPTY')
    row = box.row(align=True)
    row.operator("cpc.assemble_system", text="整理为整体")
    row.operator("cpc.duplicate_system", text="整体复制")

    on = system_enabled(c)
    if on:
        row = box.row(align=True)
        op = row.operator("cpc.toggle_system", text="已启用（点此禁用）",
                          icon='CHECKBOX_HLT', depress=True)
        op.enable = False
    else:
        row = box.row(align=True)
        op = row.operator("cpc.toggle_system", text="已禁用（点此启用）",
                          icon='CHECKBOX_DEHLT')
        op.enable = True
    row = box.row(align=True)
    op = row.operator("cpc.toggle_all_systems", text="全部启用")
    op.enable = True
    op = row.operator("cpc.toggle_all_systems", text="全部禁用")
    op.enable = False

    root = _find_root(c)
    if root is not None:
        box.label(text="根：%s" % root.name,
                  icon='CHECKBOX_DEHLT' if root.name.startswith(DISABLED_TAG) else 'CHECKBOX_HLT')
        row = box.row(align=True)
        row.operator("cpc.sync_system_names", text="子项跟随根名", icon='SORTALPHA')
        row.label(text="改根名后自动同步", icon='BLANK1')
    box.label(text="禁用后不计算、根名加「[关] 」、对象标红", icon='INFO')
    box.label(text="注意：禁用期间移动时间轴，重新启用会从头重算（建议先烘焙）", icon='BLANK1')
    box.label(text="整理后选「%s」= 选中整套，可整体移动" % SYSTEM_ROOT, icon='BLANK1')
    box.label(text="整体复制会同时复制节点组并重绑引用，两套互不影响", icon='BLANK1')


def _page_emitter(layout, ob, c):
    layout.label(text="发射体：%s" % ob.name, icon='MESH_CIRCLE')
    box = layout.box()
    box.label(text="形状")
    box.prop(ob, "scale", text="缩放")
    box.prop(ob, "location", text="位置")
    box.label(text="它同时是方向原点：所有方向从这里指向各方向空", icon='INFO')
    box = layout.box()
    box.label(text="发射")
    row = box.row(align=True)
    row.label(text="模式")
    row.menu("CPC_MT_emit_mode", text=emit_label())
    if emit_mode() == "CUSTOM":
        box.label(text="当前是手动组合，选一个模式可归位", icon='INFO')
    _draw_params(box.column(align=True), c,
                 [("形状_密度", "密度"), ("时间_起始帧", "起始帧"),
                  ("时间_结束帧", "结束帧")])


def _page_region(layout, ob, c):
    layout.label(text="显示区域：%s" % ob.name, icon='MESH_CUBE')
    box = layout.box()
    box.label(text="范围")
    box.prop(ob, "scale", text="缩放")
    box.prop(ob, "location", text="位置")
    box = layout.box()
    box.label(text="边界")
    _draw_params(box.column(align=True), c, BOUNDARY_ITEMS)
    layout.label(text="两组总控分开：裁切管「杀死+内收」，噪波管「强度+缩放」", icon='INFO')
    layout.label(text="杀死强度只管区域外；区内粒子靠「向内收」多杀", icon='BLANK1')
    box = layout.box()
    box.label(text="噪波边界")
    box.label(text="强度把杀死线变成起伏面；缩放越大噪波越密", icon='BLANK1')
    box.label(text="0 / 0 = 与原版完全一致；两者按杀死距离归一化", icon='INFO')
    box.label(text="改完要清缓存重算（模拟区按帧累积）", icon='BLANK1')


def _page_direction(layout, ob, c):
    layout.label(text="发射方向：%s" % ob.name, icon='EMPTY_ARROWS')
    objs = _direction_objects(c)
    box = layout.box()
    box.label(text="方向股数：%d / %d%s"
              % (len(objs), MAX_DIRECTION,
                 "（就近认主，各管一片）" if len(objs) > 1 else ""),
              icon='PARTICLES' if len(objs) > 1 else 'INFO')
    for o in objs:
        row = box.row(align=True)
        row.label(text="  " + o.name + ("  ← 主方向（力场中心）"
                                        if o.get(DIR_PRIMARY) else ""),
                  icon='BLANK1')
        _select_button(row, o.name)
    row = box.row(align=True)
    row.operator("cpc.add_direction", text="添加一股方向", icon='ADD')
    if len(objs) >= MAX_DIRECTION:
        row.enabled = False
        box.label(text="已达 %d 股上限" % MAX_DIRECTION, icon='ERROR')
    box.label(text="方向 = 从发射体指向本空；挪动空即改方向", icon='INFO')
    if len(objs) < MAX_DIRECTION:
        box.label(text="也可选中一股按 Shift+D 复制，效果相同", icon='BLANK1')
    box.label(text="删掉多余的方向空即退回单股", icon='BLANK1')
    box = layout.box()
    box.prop(ob, "rotation_euler", text="旋转")
    box.prop(ob, "location", text="位置")
    box = layout.box()
    box.label(text="运动")
    _draw_params(box.column(align=True), c,
                 [("运动_初速度", "初速度"), ("运动_随机初速度", "随机初速度")])
    box = layout.box()
    box.label(text="力场（让轨迹弯成弧线）")
    _draw_params(box.column(align=True), c, FORCE_ITEMS)
    box.label(text="中心 = 本物体位置；风向 = 本物体旋转的 +Z", icon='INFO')
    box.label(text="风力与初速度同向时只变速不成弧，转一下「旋转」即可", icon='BLANK1')
    box.label(text="径向力：正=推离、负=吸引，天然会弯。范围内越远越弱", icon='BLANK1')
    box.label(text="默认 0/0 = 不施力，与原版一致；改完要清缓存", icon='INFO')
    box.label(text="两个线框球就是影响范围，选中球也能直接改半径", icon='VIEWZOOM')


def _page_force_range(layout, ob, c):
    is_wind = ob.name.startswith(RANGE_WIND_NAME)
    rkey = WIND_RANGE_KEY if is_wind else RADIAL_RANGE_KEY
    title = "风力" if is_wind else "径向力"
    layout.label(text="影响范围：%s" % ob.name, icon='SPHERECURVE')
    box = layout.box()
    box.label(text="这是「%s」的作用边界，只用于显示" % title)
    _draw_params(box.column(align=True), c, [(rkey, "半径")])
    box.label(text="半径 = 从中心到球面；SMOOTHSTEP 在这里归零", icon='INFO')
    _d = _direction_objects(c)
    _dn = _d[0].name if _d else (DIR_PREFIX + "1")
    box.label(text="球挂在 %s 下面，中心移到哪球跟到哪" % _dn, icon='BLANK1')
    box.label(text="空物体不进渲染，只在视口提示", icon='BLANK1')
    box = layout.box()
    box.label(text="要调力的大小与方向")
    box.label(text="请选中 %s → 「力场」" % _dn, icon='INFO')


def _page_carrier(layout, ob, c):
    layout.label(text="粒子载体：%s" % ob.name, icon='POINTCLOUD_DATA')
    baked, stale = is_baked(), needs_bake(c)
    busy = _busy["flag"]
    shared = _carriers_of_ng(_ng_of_ctrl(c))
    if len(shared) > 1:
        warn = layout.box()
        warn.alert = True
        warn.label(text="此载体与另外 %d 个载体共用节点组，缓存也会共用"
                   % (len(shared) - 1), icon='ERROR')

    box = layout.box()
    box.label(text="烘焙", icon='FILE_CACHE')
    row = box.row(align=True)
    p = _params_of_ctrl(c)
    if p is None:
        row.label(text="找不到参数载体 %s" % PARAM_NAME, icon='ERROR')
    else:
        row.prop(p, '["烘焙_起始帧"]', text="起")
        row.prop(p, '["烘焙_结束帧"]', text="止")
    _s, e0 = bake_range(c)
    if e0 < bpy.context.scene.frame_end:
        box.label(text="%d 帧之后不再续算，会冻结在末帧" % e0, icon='ERROR')

    # 主操作行：烘焙按钮 + 旁边实时预估 + 清除
    row = layout.row(align=True)
    if busy:
        txt, ico = "烘焙中…", 'SORTTIME'
    elif baked and not stale:
        txt, ico = "重新烘焙", 'FILE_REFRESH'
    else:
        txt, ico = "烘焙", 'REC'
    split = row.split(factor=0.56, align=True)
    split.operator("cpc.bake", text=txt, icon=ico,
                   depress=baked and not stale)
    side = split.row(align=True)
    # 不显示估算数字（历史公式失真）：烘前只做定性提示，烘后显示实测
    if baked:
        side.label(text="实占 %s" % fmt_bytes(cache_size_bytes()), icon='DISK_DRIVE')
    else:
        side.label(text="会占较多缓存", icon='DISK_DRIVE')
    row.operator("cpc.clear_cache", text="", icon='TRASH')

    prog, cur, total, state = get_progress(c)
    pbox = layout.box()
    pbox.label(text="进度：%s" % state,
               icon='SORTTIME' if busy else 'TIME')
    if total > 1:
        try:
            pbox.progress(factor=prog, text="%d / %d" % (cur, total), type='BAR')
        except Exception:
            pbox.label(text="%d / %d（%.0f%%）" % (cur, total, prog * 100))
    else:
        pbox.label(text="%d / %d" % (cur, total) if total else "—")

    st = layout.box()
    if baked and not stale:
        st.label(text="已烘焙", icon='CHECKMARK')
        st.label(text="磁盘缓存实测 %s" % fmt_bytes(cache_size_bytes()),
                 icon='DISK_DRIVE')
        blend_sz = blend_size_bytes()
        if blend_sz > 0:
            st.label(text=".blend 文件实测 %s" % fmt_bytes(blend_sz),
                     icon='FILE_BLEND')
        else:
            st.label(text=".blend 尚未保存，保存后可测实际大小", icon='FILE_BLEND')
    elif baked:
        st.label(text="参数已改，缓存过期", icon='ERROR')
        st.label(text="磁盘缓存实测 %s（旧数据，重烘会覆盖）"
                 % fmt_bytes(cache_size_bytes()), icon='DISK_DRIVE')
    else:
        st.label(text="未烘焙（跳帧不会补算）", icon='INFO')
        st.label(text="烘焙会占用较多磁盘缓存（与粒子数、帧数相关）",
                 icon='DISK_DRIVE')
    st.label(text="烘焙 = 一次算完 0→止帧，中途不省", icon='BLANK1')


def _page_root(layout, ob, c):
    """选中系统根时的整包概览。"""
    layout.label(text="系统根：%s" % ob.name, icon='OUTLINER_OB_EMPTY')
    if c is None:
        layout.label(text="这套系统里找不到参数控制器", icon='ERROR')
        return
    box = layout.box()
    box.label(text="当前系统：%s" % c.name, icon='OBJECT_DATA')
    row = box.row(align=True)
    row.label(text="参数控制器：%s" % c.name, icon='EMPTY_DATA')
    _select_button(row, c.name)
    car = carrier()
    if car is not None:
        row = box.row(align=True)
        row.label(text="粒子载体：%s" % car.name, icon='POINTCLOUD_DATA')
        _select_button(row, car.name)

    members = _members_of_system(c)
    box.label(text="系统对象 %d 个" % len(members), icon='OUTLINER_OB_EMPTY')
    for o in members[:10]:
        box.label(text="  " + o.name, icon='BLANK1')
    if len(members) > 10:
        box.label(text="  …还有 %d 个" % (len(members) - 10), icon='BLANK1')

    row = box.row(align=True)
    row.operator("cpc.assemble_system", text="整理为整体")
    row.operator("cpc.duplicate_system", text="整体复制")
    on = system_enabled(c)
    op = row.operator("cpc.toggle_system",
                      text="已启用（点此禁用）" if on else "已禁用（点此启用）",
                      icon='CHECKBOX_HLT' if on else 'CHECKBOX_DEHLT',
                      depress=on)
    op.enable = not on
    layout.label(text="选中任意部件都会切到这套系统；选控制器可改参数", icon='INFO')


class CPC_PT_params(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "粒子"
    bl_parent_id = "CPC_PT_main"
    bl_label = "② 当前对象参数"

    def draw(self, context):
        layout = self.layout
        ob = context.active_object
        c = ctrl()
        layout.label(text="当前系统：%s" % (c.name if c else "未找到"),
                     icon='OBJECT_DATA')
        if ob is None:
            layout.label(text="未选中对象", icon='RESTRICT_SELECT_OFF')
            if c is not None:
                layout.label(text="面板仍跟随上一次的系统；选中任意部件可切换",
                             icon='INFO')
            return
        name = ob.name
        is_dir = (bool(ob.get(DIR_FLAG)) or name == DIRECTION
                  or name.startswith(DIRECTION + ".")
                  or name.startswith(DIR_PREFIX))
        role = _role_of_name(name)
        if (role is not None or is_dir) and c is None:
            layout.label(text="找不到参数控制器 %s" % CTRL_NAME, icon='ERROR')
            return
        if ob.get(SYSTEM_ROOT_FLAG):
            _page_root(layout, ob, c)
        elif role == 'CTRL':
            _page_ctrl(layout, ob, c)
        elif role == 'EMITTER':
            _page_emitter(layout, ob, c)
        elif role == 'REGION':
            _page_region(layout, ob, c)
        elif is_dir:
            _page_direction(layout, ob, c)
        elif role in ('RANGE_WIND', 'RANGE_RADIAL'):
            _page_force_range(layout, ob, c)
        elif role == 'CARRIER':
            _page_carrier(layout, ob, c)
        else:
            layout.label(text="「%s」不是控制部件" % name, icon='QUESTION')
            layout.label(text="请选中系统里的任意部件（CTRL_ / CoreFX_ / 方向_ …）")


class CPC_OT_sync_system_names(bpy.types.Operator):
    """按当前根名重命名子项（CTRL_粒子参数_集中、CoreFX_粒子_集中 …）"""
    bl_idname = "cpc.sync_system_names"
    bl_label = "子项跟随根名"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        co = ctrl()
        root = _find_root(co) if co is not None else None
        if root is None:
            self.report({'ERROR'}, "找不到这套系统的根")
            return {'CANCELLED'}
        if not _root_display(root):
            self.report({'INFO'}, "根名是默认名，先给根改个名再同步")
            return {'CANCELLED'}
        if _sync_system_names(root, force=True):
            self.report({'INFO'}, "子项名已跟随根「%s」" % root.name)
        else:
            self.report({'INFO'}, "子项名已是最新")
        return {'FINISHED'}


_CLASSES = (
    CPC_OT_assemble,
    CPC_OT_duplicate_system,
    CPC_OT_toggle_system,
    CPC_OT_toggle_all_systems,CPC_OT_set_time_scale,
           CPC_OT_set_layout, CPC_OT_set_emit_mode,
           CPC_MT_emit_mode,
           CPC_OT_build_system,
           CPC_OT_add,
           CPC_OT_add_direction,
           CPC_OT_bind, CPC_OT_select,
           CPC_OT_bake, CPC_OT_clear,
           CPC_OT_sync_system_names,
           CPC_PT_main, CPC_PT_add, CPC_PT_params)


def register():
    # 幂等：addon 与 .blend 文本块可能同时存在，后到的直接让路，避免重复注册
    if hasattr(bpy.types, "CPC_PT_main"):
        log("面板已由其他来源注册，跳过本次注册")
        return
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            pass
    try:
        for p in check_sockets():
            log("!! socket 校验:", p)
    except Exception as ex:
        log("socket 校验跳过:", ex)
    try:
        ensure_migrations()
        bpy.app.driver_namespace[TIMER_NS] = TIMER_VER
        if _on_load not in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.append(_on_load)
        if _on_save_pre not in bpy.app.handlers.save_pre:
            bpy.app.handlers.save_pre.append(_on_save_pre)
        if not bpy.app.background and not bpy.app.timers.is_registered(_damp_auto):
            bpy.app.timers.register(_damp_auto, first_interval=0.5, persistent=True)
    except Exception as ex:
        log("阻尼同步定时器注册失败:", ex)


def unregister():
    try:
        if bpy.app.timers.is_registered(_damp_auto):
            bpy.app.timers.unregister(_damp_auto)
    except Exception:
        pass
    try:
        if _on_load in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(_on_load)
        if _on_save_pre in bpy.app.handlers.save_pre:
            bpy.app.handlers.save_pre.remove(_on_save_pre)
    except Exception:
        pass
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass


if __name__ == "__main__":
    register()
