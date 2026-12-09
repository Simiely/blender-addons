#!/usr/bin/env python3
"""任务队列的最小工具。

任务文件是真相，本工具只做原子操作与生成视图：

    new      从 tasks/_template.md 建一个新任务
    list     列出任务（按状态/owner 过滤）
    show     查看一个任务
    claim    认领（本地独占锁 + 更新 owner/status）
    release  释放（校验交接；不合格转 dirty）
    done     完成（必须带证据）
    index    扫描工作区，生成 .tasks-index.md
    stats    规模统计

任务目录：<项目根>/tasks/*.md
锁目录：  <项目根>/tasks/.locks/<id>.lock
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("DEPENDENCY_MISSING: 需要 PyYAML（python -m pip install -r requirements.txt）", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parent.parent
MACHINE = socket.gethostname()
STATUSES = ("open", "claimed", "blocked", "dirty", "done")
STATUS_ORDER = {name: index for index, name in enumerate(STATUSES)}
PRIORITY_ORDER = {"high": 0, "normal": 1, "low": 2}
ID_RE = re.compile(r"^T-\d{8}-\d{3}$")


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def read_page(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            try:
                fm = yaml.safe_load(parts[1]) or {}
            except yaml.YAMLError:
                fm = {}
            if isinstance(fm, dict):
                return fm, parts[2]
    return {}, text


def write_page(path: Path, fm: dict, body: str) -> None:
    front = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False).rstrip()
    path.write_text(f"---\n{front}\n---\n{body}", encoding="utf-8", newline="\n")


def task_paths(root: Path) -> list[Path]:
    folder = root / "tasks"
    if not folder.exists():
        return []
    return [p for p in sorted(folder.glob("*.md")) if not p.name.startswith("_")]


def load_tasks(root: Path) -> list[dict]:
    tasks = []
    for path in task_paths(root):
        fm, body = read_page(path)
        if fm.get("id"):
            tasks.append({"path": path, "fm": fm, "body": body})
    return tasks


def find_task(root: Path, task_id: str) -> dict:
    for task in load_tasks(root):
        if str(task["fm"].get("id")) == task_id:
            return task
    print(f"ERROR: 找不到任务 {task_id}", file=sys.stderr)
    raise SystemExit(2)


def section(body: str, heading: str) -> str:
    match = re.search(rf"^{re.escape(heading)}\s*$", body, re.M)
    if not match:
        return ""
    start = match.end()
    nxt = re.search(r"^# ", body[start:], re.M)
    end = start + nxt.start() if nxt else len(body)
    return body[start:end].strip()


def replace_section(body: str, heading: str, content: str) -> str:
    match = re.search(rf"^{re.escape(heading)}\s*$", body, re.M)
    if not match:
        return body.rstrip() + f"\n\n{heading}\n\n{content}\n"
    start = match.end()
    nxt = re.search(r"^# ", body[start:], re.M)
    end = start + nxt.start() if nxt else len(body)
    return body[:start] + "\n\n" + content.strip() + "\n\n" + body[end:]


def commit_hint(task_path: Path, task_id: str) -> str:
    """任务文件在 git 仓库内就给提交命令；工作区级 tasks/ 不在仓库里就说明无需提交。"""
    try:
        proc = subprocess.run(["git", "-C", str(task_path.parent), "rev-parse", "--show-toplevel"],
                              capture_output=True, text=True)
    except OSError:
        proc = None
    if proc is not None and proc.returncode == 0:
        try:
            rel = task_path.resolve().relative_to(Path(proc.stdout.strip()).resolve()).as_posix()
        except ValueError:
            rel = ""
        if rel:
            return f"接下来：git add {rel} && git commit -m 'claim {task_id}'"
    return "tasks/ 不在 git 仓库内：交接以任务文件为准，无需提交。"


def close_next_step(body: str, owner: str) -> str:
    """done 收尾：旧「下一步」搬进交接日志，再写终态，避免任务文件自相矛盾。"""
    old = " ".join(section(body, "# 唯一下一步").split())
    if old:
        handoff = section(body, "# 交接日志")
        note = f"- {now()} {owner or '-'}：done；完成前下一步：{old}"
        body = replace_section(body, "# 交接日志", (handoff + "\n" + note).strip())
    return replace_section(body, "# 唯一下一步", "无（任务已完成）。")


def next_id(root: Path) -> str:
    stamp = datetime.now().strftime("%Y%m%d")
    used = []
    for task in load_tasks(root):
        match = re.match(rf"^T-{stamp}-(\d{{3}})$", str(task["fm"].get("id", "")))
        if match:
            used.append(int(match.group(1)))
    return f"T-{stamp}-{(max(used) + 1 if used else 1):03d}"


def cmd_new(args) -> int:
    root = Path(args.root).resolve()
    if not args.title.strip():
        print("ERROR: --title 必填", file=sys.stderr)
        return 2
    template = root / "tasks" / "_template.md"
    if not template.exists():
        print(f"ERROR: 缺模板 {template}", file=sys.stderr)
        return 2
    task_id = next_id(root)
    project = args.project or root.name
    text = template.read_text(encoding="utf-8")
    text = text.replace("T-YYYYMMDD-NNN", task_id)
    text = text.replace("title: 一句话说清要做什么", f"title: {args.title}")
    text = re.sub(r"^project:.*$", f"project: {project}", text, count=1, flags=re.M)
    text = re.sub(r"^priority:.*$", f"priority: {args.priority}", text, count=1, flags=re.M)
    text = re.sub(r"^updated_at:.*$", f"updated_at: {now()}", text, count=1, flags=re.M)
    if args.repo:
        text = re.sub(r"^repo:.*$", f"repo: {args.repo}", text, count=1, flags=re.M)
    if args.base_commit:
        text = re.sub(r"^base_commit:.*$", f"base_commit: {args.base_commit}", text, count=1, flags=re.M)
    target = root / "tasks" / f"{task_id}.md"
    if target.exists():
        print(f"ERROR: 目标已存在 {target}", file=sys.stderr)
        return 2
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"CREATED {task_id} -> {target}")
    return 0


def cmd_list(args) -> int:
    root = Path(args.root).resolve()
    tasks = load_tasks(root)
    if args.status:
        tasks = [t for t in tasks if t["fm"].get("status") == args.status]
    if args.owner:
        tasks = [t for t in tasks if str(t["fm"].get("owner", "")) == args.owner]
    tasks.sort(key=lambda t: (
        STATUS_ORDER.get(str(t["fm"].get("status", "")), 99),
        PRIORITY_ORDER.get(str(t["fm"].get("priority", "")), 99),
        str(t["fm"].get("id", "")),
    ))
    if args.json:
        print(json.dumps([t["fm"] for t in tasks], ensure_ascii=False, indent=2))
        return 0
    if not tasks:
        print("（无任务）")
        return 0
    print("ID               STATUS    OWNER        PRIORITY  TITLE")
    for task in tasks:
        fm = task["fm"]
        print(f"{str(fm.get('id', '')):<16} {str(fm.get('status', '')):<9} "
              f"{str(fm.get('owner') or '-'):<12} {str(fm.get('priority', '')):<9} {fm.get('title', '')}")
        if str(fm.get("status") or "") == "done":
            continue
        nxt = section(task["body"], "# 唯一下一步").splitlines()
        if nxt:
            print(f"  下一步：{nxt[0].strip()}")
    return 0


def cmd_show(args) -> int:
    task = find_task(Path(args.root).resolve(), args.id)
    print(task["path"].read_text(encoding="utf-8"))
    return 0


def lock_path(root: Path, task_id: str) -> Path:
    return root / "tasks" / ".locks" / f"{task_id}.lock"


def stale_lock_hours(root: Path) -> float:
    config = load_config(root)
    try:
        return float(config.get("stale_lock_hours", 24) or 24)
    except (TypeError, ValueError):
        return 24.0


def cmd_claim(args) -> int:
    root = Path(args.root).resolve()
    task = find_task(root, args.id)
    fm = task["fm"]
    status = str(fm.get("status") or "open")
    path = lock_path(root, args.id)
    limit = stale_lock_hours(root)
    lock_meta: dict = {}
    if path.exists():
        try:
            lock_meta = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            lock_meta = {}
    lock_age = (time.time() - path.stat().st_mtime) / 3600 if path.exists() else 0.0
    foreign = bool(lock_meta.get("machine")) and lock_meta.get("machine") != MACHINE
    stale = path.exists() and (foreign or lock_age >= limit)
    if status != "open" and not args.force and not (status == "claimed" and stale):
        print(f"ERROR: 状态 {status} 不可认领；先处理到 open，或 --force", file=sys.stderr)
        return 2
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"owner": args.owner, "ts": now(), "machine": MACHINE}, ensure_ascii=False)
    if path.exists():
        if not args.force and not stale:
            print(f"ERROR: 锁已存在 {path}（{lock_age:.1f}h）；"
                  f"超过 {limit:g}h 或来自其他机器可接管，或 --force", file=sys.stderr)
            return 2
        if not args.force:
            reason = f"来自其他机器 {lock_meta.get('machine')}" if foreign else f"陈旧 {lock_age:.1f}h"
            print(f"WARN: 接管锁（{reason}）")
        path.write_text(payload, encoding="utf-8")
    else:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
    fm["owner"] = args.owner
    fm["status"] = "claimed"
    fm["updated_at"] = now()
    write_page(task["path"], fm, task["body"])
    print(f"CLAIMED {args.id} by {args.owner}")
    print(commit_hint(task["path"], args.id))
    return 0


def handoff_problems(task: dict) -> list[str]:
    problems = []
    acceptance = section(task["body"], "# 验收场景（不超过 3 条）") or section(task["body"], "# 验收场景")
    if not re.search(r"^\s*\d+\.\s*操作[:：]\s*\S+", acceptance, re.M):
        problems.append("验收场景缺具体操作")
    if not re.search(r"预期[:：]\s*\S+", acceptance):
        problems.append("验收场景缺预期现象")
    if not section(task["body"], "# 唯一下一步"):
        problems.append("缺唯一下一步")
    if not section(task["body"], "# 证据"):
        problems.append("缺证据")
    if not section(task["body"], "# 交接日志"):
        problems.append("缺交接日志")
    return problems


def load_config(root: Path) -> dict:
    path = root / "tasks" / "config.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"_error": "tasks/config.json 无法解析"}
    return data if isinstance(data, dict) else {"_error": "tasks/config.json 必须是对象"}


def run_release_checks(root: Path, task: dict) -> tuple[list[str], list[str]]:
    """执行项目配置的释放检查；只认退出码，不认识任何具体工具。"""
    config = load_config(root)
    if config.get("_error"):
        return [str(config["_error"])], []
    checks = config.get("release_checks") or []
    if not isinstance(checks, list):
        return ["tasks/config.json 的 release_checks 必须是数组"], []
    try:
        timeout = int(config.get("check_timeout", 120) or 120)
    except (TypeError, ValueError):
        timeout = 120
    base_commit = str(task["fm"].get("base_commit") or "")
    outputs: list[str] = []
    for command in checks:
        if not isinstance(command, str) or not command.strip():
            continue
        if "{base_commit}" in command and not base_commit:
            return [f"命令需要 base_commit，但任务里为空：{command}"], outputs
        cmd = command.replace("{base_commit}", base_commit)
        cmd = cmd.replace("{task_id}", str(task["fm"].get("id") or ""))
        try:
            proc = subprocess.run(cmd, cwd=root, shell=True, capture_output=True,
                                  text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return [f"检查超时（{timeout}s）：{cmd}"], outputs + [f"$ {cmd}"]
        raw = ((proc.stdout or "") + (proc.stderr or "")).strip()
        tail = "\n".join(raw.splitlines()[-20:])
        if proc.returncode != 0:
            return [f"检查未通过（exit {proc.returncode}）：{cmd}"], outputs + [f"$ {cmd}\n{tail}".strip()]
        outputs.append(f"OK {cmd}")
    return [], outputs


def cmd_release(args) -> int:
    root = Path(args.root).resolve()
    task = find_task(root, args.id)
    problems = handoff_problems(task)
    outputs: list[str] = []
    if not problems and not args.dirty and not args.no_check:
        problems, outputs = run_release_checks(root, task)
    elif args.no_check and not args.dirty:
        print("WARN: 已跳过 release_checks（仅限检查本身故障时使用）")
    fm = task["fm"]
    fm["updated_at"] = now()
    if problems or args.dirty:
        fm["status"] = "dirty"
        write_page(task["path"], fm, task["body"])
        print(f"DIRTY {args.id}: " + "；".join(problems or ["手动标记 dirty"]))
        for line in outputs:
            print(line)
        print("补齐后重新 release；dirty 任务不可被接手。")
        return 1
    fm["status"] = "open"
    fm["owner"] = ""
    write_page(task["path"], fm, task["body"])
    path = lock_path(root, args.id)
    if path.exists():
        path.unlink()
    print(f"RELEASED {args.id}")
    for line in outputs:
        print(line)
    return 0


def cmd_done(args) -> int:
    root = Path(args.root).resolve()
    task = find_task(root, args.id)
    if not args.evidence.strip():
        print("ERROR: --evidence 必填（文件/commit/命令输出）", file=sys.stderr)
        return 2
    if not args.no_check:
        problems, outputs = run_release_checks(root, task)
        if problems:
            print(f"ERROR: release_checks 未通过，不能 done：{'；'.join(problems)}", file=sys.stderr)
            for line in outputs:
                print(line)
            return 1
    else:
        print("WARN: 已跳过 release_checks（仅限检查本身故障时使用）")
    fm = task["fm"]
    body = close_next_step(task["body"], str(fm.get("owner") or ""))
    evidence = section(body, "# 证据")
    evidence = (evidence + "\n- " + args.evidence).strip()
    body = replace_section(body, "# 证据", evidence)
    fm["status"] = "done"
    fm["updated_at"] = now()
    write_page(task["path"], fm, body)
    path = lock_path(root, args.id)
    if path.exists():
        path.unlink()
    print(f"DONE {args.id}")
    return 0


def cmd_doctor(args) -> int:
    root = Path(args.root).resolve()
    problems: list[str] = []
    warnings: list[str] = []
    if not (root / "tasks").exists():
        problems.append("缺 tasks/ 目录")
    if not (root / "tasks" / "_template.md").exists():
        problems.append("缺 tasks/_template.md")
    config = load_config(root)
    if config.get("_error"):
        problems.append(str(config["_error"]))
    checks = config.get("release_checks")
    if checks is not None and not isinstance(checks, list):
        problems.append("tasks/config.json 的 release_checks 必须是数组")

    locks = sorted((root / "tasks" / ".locks").glob("*.lock")) if (root / "tasks" / ".locks").exists() else []
    limit = stale_lock_hours(root)
    removable: list[tuple[Path, str]] = []
    for lock in locks:
        age = (time.time() - lock.stat().st_mtime) / 3600
        meta: dict = {}
        try:
            meta = json.loads(lock.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            meta = {}
        foreign = bool(meta.get("machine")) and meta.get("machine") != MACHINE
        if foreign:
            removable.append((lock, f"其他机器 {meta.get('machine')}"))
        elif age >= limit:
            removable.append((lock, f"陈旧 {age:.1f}h"))
        else:
            warnings.append(f"活动锁：{lock.name}（{age:.1f}h）")

    ids: dict[str, dict] = {}
    for task in load_tasks(root):
        fm = task["fm"]
        tid = str(fm.get("id") or "")
        if not tid:
            problems.append(f"{task['path'].name} 缺 id")
            continue
        if tid in ids:
            problems.append(f"任务 id 重复：{tid}")
        ids[tid] = task
        status = str(fm.get("status") or "")
        if status not in STATUSES:
            problems.append(f"{tid} status 非法：{status}")
        repo = str(fm.get("repo") or "")
        if repo.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", repo):
            warnings.append(f"{tid} repo 是绝对路径，换机后可能失效：{repo}")
        if not fm.get("base_commit"):
            warnings.append(f"{tid} 缺 base_commit；release_checks 用到 {{base_commit}} 时会失败")

    if args.fix:
        for lock, reason in removable:
            lock.unlink()
            print(f"REMOVED {lock.name}（{reason}）")
    for lock, reason in removable:
        suffix = "，已清理" if args.fix else "，用 --fix 清理"
        warnings.append(f"可清理锁：{lock.name}（{reason}）{suffix}")

    print(f"DOCTOR {root}")
    for item in problems:
        print(f"ERROR {item}")
    for item in warnings:
        print(f"WARN  {item}")
    if problems:
        print(f"RESULT FAIL (errors={len(problems)}, warns={len(warnings)})")
        return 1
    print(f"RESULT PASS (tasks={len(ids)}, locks={len(locks)})")
    return 0


def workspace_projects(workspace: Path) -> list[Path]:
    """workspace 一级目录 + workspace.json 的 code_root 一级目录。"""
    projects = [p for p in sorted(workspace.iterdir())
                if p.is_dir() and not p.name.startswith(".") and ".backup-" not in p.name]
    config = workspace / "workspace.json"
    config_root = workspace
    if not config.exists():
        config = workspace.parent / "workspace.json"
        config_root = workspace.parent
    code_root = ""
    if config.exists():
        try:
            code_root = str(json.loads(config.read_text(encoding="utf-8")).get("code_root") or "")
        except (OSError, json.JSONDecodeError):
            code_root = ""
    if code_root:
        root = Path(code_root)
        if not root.is_absolute():
            root = config_root / root
        if root.is_dir():
            projects += [p for p in sorted(root.iterdir())
                         if p.is_dir() and not p.name.startswith(".") and ".backup-" not in p.name]
    return projects


def cmd_index(args) -> int:
    workspace = Path(args.workspace).resolve()
    records = [("跨项目", task) for task in load_tasks(workspace)]
    for project in workspace_projects(workspace):
        if project == workspace / "tasks":
            continue
        for task in load_tasks(project):
            records.append((project.name, task))
    lines = [
        "# 任务总览（生成物）",
        "",
        f"> 生成时间：{now()}；来源：`*/tasks/*.md`；勿手改。",
        "",
    ]
    for status in STATUSES:
        subset = [(name, task) for name, task in records if task["fm"].get("status") == status]
        lines += [f"## {status}（{len(subset)}）", ""]
        if not subset:
            lines += ["（无）", ""]
            continue
        lines += ["| 项目 | ID | 标题 | 优先级 | 下一步 |", "|---|---|---|---|---|"]
        for name, task in subset:
            fm = task["fm"]
            nxt = "" if status == "done" else (section(task["body"], "# 唯一下一步").splitlines() or [""])[0].strip()
            nxt = nxt.replace("|", "\\|")
            lines.append(f"| {name} | {fm.get('id', '')} | {fm.get('title', '')} | "
                         f"{fm.get('priority', '')} | {nxt} |")
        lines.append("")
    target = workspace / ".tasks-index.md"
    target.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")
    print(f"INDEX {target} ({len(records)} tasks)")
    return 0


def cmd_stats(args) -> int:
    root = Path(args.root).resolve()
    tasks = load_tasks(root)
    counts: dict[str, int] = {}
    owners: dict[str, int] = {}
    for task in tasks:
        status = str(task["fm"].get("status") or "?")
        counts[status] = counts.get(status, 0) + 1
        owner = str(task["fm"].get("owner") or "-")
        owners[owner] = owners.get(owner, 0) + 1
    print(f"tasks={len(tasks)}")
    print("status: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print("owner: " + ", ".join(f"{k}={v}" for k, v in sorted(owners.items())))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="任务队列最小工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("new", help="新建任务")
    p.add_argument("--root", default=str(ROOT))
    p.add_argument("--title", required=True)
    p.add_argument("--project", default="")
    p.add_argument("--repo", default="")
    p.add_argument("--base-commit", default="")
    p.add_argument("--priority", default="normal", choices=["low", "normal", "high"])
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("list", help="列出任务")
    p.add_argument("--root", default=str(ROOT))
    p.add_argument("--status", choices=STATUSES)
    p.add_argument("--owner")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="查看一个任务")
    p.add_argument("--root", default=str(ROOT))
    p.add_argument("--id", required=True)
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("claim", help="认领任务")
    p.add_argument("--root", default=str(ROOT))
    p.add_argument("--id", required=True)
    p.add_argument("--owner", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_claim)

    p = sub.add_parser("release", help="释放任务")
    p.add_argument("--root", default=str(ROOT))
    p.add_argument("--id", required=True)
    p.add_argument("--dirty", action="store_true")
    p.add_argument("--no-check", action="store_true")
    p.set_defaults(func=cmd_release)

    p = sub.add_parser("done", help="完成任务（必须带证据）")
    p.add_argument("--root", default=str(ROOT))
    p.add_argument("--id", required=True)
    p.add_argument("--evidence", required=True)
    p.add_argument("--no-check", action="store_true")
    p.set_defaults(func=cmd_done)

    p = sub.add_parser("doctor", help="换机/拷贝后的自检")
    p.add_argument("--root", default=str(ROOT))
    p.add_argument("--fix", action="store_true")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("index", help="扫描工作区并生成总览")
    p.add_argument("--workspace", default=str(ROOT.parent))
    p.set_defaults(func=cmd_index)

    p = sub.add_parser("stats", help="任务统计")
    p.add_argument("--root", default=str(ROOT))
    p.set_defaults(func=cmd_stats)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
