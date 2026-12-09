#!/usr/bin/env python3
"""任务与知识点的提交前校验。

返回可直接执行的修复提示：
  FAIL 必须修，否则 release/done 不应继续
  WARN 可以继续，但要在交接日志里说明
  INFO 提示，不阻塞

用法：
  python tools/preflight.py --task T-20261201-001
  python tools/preflight.py --task T-... --knowledge <知识点目录>
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("DEPENDENCY_MISSING: 需要 PyYAML", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "tasks"
DEFAULT_KNOWLEDGE = "knowledge-base/用户库/知识点"
DEFAULT_KNOWLEDGE_PY = "knowledge-base/模板库/知识系统/knowledge.py"


def read_page(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    fm: dict = {}
    body = text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            try:
                data = yaml.safe_load(parts[1]) or {}
            except yaml.YAMLError:
                data = {}
            if isinstance(data, dict):
                fm = data
            body = parts[2]
    return fm, body


def get_section(body: str, name: str) -> str:
    lines = body.splitlines()
    start = None
    level = 0
    for index, line in enumerate(lines):
        match = re.match(r"^(#+)\s*(.*)$", line)
        if match and name in match.group(2):
            start = index + 1
            level = len(match.group(1))
            break
    if start is None:
        return ""
    out: list[str] = []
    for line in lines[start:]:
        match = re.match(r"^(#+)\s+", line)
        if match and len(match.group(1)) <= level:
            break
        out.append(line)
    return "\n".join(out).strip()


def load_config() -> dict:
    path = TASKS / "config.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def resolve(raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else (ROOT / path)


def check_task(task_id: str, knowledge_dir: Path) -> list[tuple[str, str]]:
    issues: list[tuple[str, str]] = []
    path = TASKS / f"{task_id.removesuffix('.md')}.md"
    if not path.exists():
        return [("FAIL", f"任务文件不存在：{path}")]

    fm, body = read_page(path)
    for key in ("id", "title", "status", "repo", "base_commit", "priority"):
        if not str(fm.get(key) or "").strip():
            issues.append(("FAIL", f"frontmatter 缺 `{key}`"))

    status = str(fm.get("status") or "")
    if status not in {"open", "claimed", "blocked", "dirty", "done"}:
        issues.append(("FAIL", f"status 非法：{status}"))

    for title in ("目标", "验收场景", "当前状态", "唯一下一步"):
        if not get_section(body, title):
            issues.append(("FAIL", f"缺少「{title}」或内容为空"))

    if not get_section(body, "证据"):
        issues.append(("WARN", "「证据」为空；完成或交接前补文件、commit 或命令输出"))

    decision = get_section(body, "决策日志")
    if not decision:
        issues.append(("WARN", "没有「决策日志」；做过选择就补一条"))
    else:
        matches = list(re.finditer(r"^##\s+.*决策[:：].*$", decision, re.M))
        if not matches:
            issues.append(("WARN", "决策日志没有「## ... 决策：」条目"))
        for index, match in enumerate(matches):
            start = match.start()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(decision)
            block = decision[start:end]
            head = match.group(0).strip()
            for field in ("选择", "理由", "放弃"):
                if f"- {field}" not in block:
                    issues.append(("FAIL", f"决策日志「{head}」缺「{field}」"))
            for field in ("背景", "选项", "不确定", "何时重审", "证据"):
                if f"- {field}" not in block:
                    issues.append(("WARN", f"决策日志「{head}」缺「{field}」"))

    depends = fm.get("depends_on") or []
    if isinstance(depends, list):
        for dep in depends:
            dep_path = TASKS / f"{dep}.md"
            if not dep_path.exists():
                issues.append(("FAIL", f"depends_on 指向不存在的任务：{dep}"))
                continue
            dep_fm, _ = read_page(dep_path)
            if dep_fm.get("status") != "done":
                issues.append(("WARN", f"依赖 {dep} 尚未 done（当前 {dep_fm.get('status')}）"))

    refs = fm.get("knowledge") or []
    if isinstance(refs, str):
        refs = [refs]
    if isinstance(refs, list):
        for kid in refs:
            if not any(knowledge_dir.glob(f"{kid}*.md")):
                issues.append(("FAIL", f"knowledge 引用的 {kid} 不存在"))

    return issues


def check_knowledge(knowledge_dir: Path) -> list[tuple[str, str]]:
    issues: list[tuple[str, str]] = []
    if not knowledge_dir.exists():
        return [("FAIL", f"知识点目录不存在：{knowledge_dir}")]
    files = sorted(knowledge_dir.glob("K-*.md"))
    if not files:
        return [("INFO", "知识点目录为空（0 条）")]

    for path in files:
        fm, body = read_page(path)
        kid = str(fm.get("id") or path.stem)
        for key in ("id", "title"):
            if not str(fm.get(key) or "").strip():
                issues.append(("FAIL", f"{kid} 缺 `{key}`"))
        tags = fm.get("tags") or []
        if isinstance(tags, str):
            tags = [tags]
        if not tags:
            issues.append(("FAIL", f"{kid} 缺 tags"))
        elif not any(str(tag).startswith("类型/") for tag in tags):
            issues.append(("WARN", f"{kid} 缺 `类型/` 标签（事实/步骤/判断/反例）"))
        if not fm.get("evidence"):
            issues.append(("WARN", f"{kid} 缺 evidence"))
        for title in ("一句话", "判据"):
            if not get_section(body, title):
                issues.append(("FAIL", f"{kid} 缺「{title}」"))
        if not get_section(body, "反例"):
            issues.append(("WARN", f"{kid} 缺「反例」"))
        if any(str(tag) == "类型/步骤" for tag in tags) and not get_section(body, "步骤"):
            issues.append(("FAIL", f"{kid} 是 类型/步骤，但缺「步骤」"))
    return issues


def check_index(config: dict, knowledge_dir: Path) -> list[tuple[str, str]]:
    raw = str(config.get("knowledge_py") or DEFAULT_KNOWLEDGE_PY)
    knowledge_py = resolve(raw)
    if not knowledge_py.exists():
        return [("WARN", f"找不到 knowledge.py，跳过索引检查：{knowledge_py}")]
    cmd = [sys.executable, str(knowledge_py), "index", "--workspace", str(ROOT),
           "--knowledge", str(knowledge_dir), "--check"]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stdout or result.stderr).strip().splitlines()
        reason = detail[-1] if detail else "索引或 metrics 过期"
        return [("FAIL", f"{reason}；运行 `python {raw} index --workspace . --knowledge "
                         f"{knowledge_dir.relative_to(ROOT).as_posix()}`")]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description="任务 / 知识点提交前校验")
    parser.add_argument("--task", required=True, help="任务 ID，如 T-20261201-001")
    parser.add_argument("--knowledge", default="", help="知识点目录，默认读 tasks/config.json")
    parser.add_argument("--no-index", action="store_true", help="跳过知识索引检查")
    args = parser.parse_args()

    config = load_config()
    raw_knowledge = args.knowledge or str(config.get("knowledge_dir") or DEFAULT_KNOWLEDGE)
    knowledge_dir = resolve(raw_knowledge)

    issues = check_task(args.task, knowledge_dir)
    issues += check_knowledge(knowledge_dir)
    if not args.no_index:
        issues += check_index(config, knowledge_dir)

    print(f"PREFLIGHT {args.task}")
    for level, message in issues:
        print(f"{level:<4} {message}")
    fails = sum(1 for level, _ in issues if level == "FAIL")
    warns = sum(1 for level, _ in issues if level == "WARN")
    print(f"RESULT {'FAIL' if fails else 'PASS'} (fail={fails}, warn={warns})")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
