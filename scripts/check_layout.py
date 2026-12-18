#!/usr/bin/env python3
"""只读检查项目文件布局与计划文档规范。有 ERROR 时退出码为 1。

用法：python3 check_layout.py [--root 项目根] [--workspace-layout]（默认检查现有资料）
"""
import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path

ROOT_ALLOWED = {
    "repos", "runs", "docs", "archive", "scripts", "data", "AGENTS.md", "README.md",
    ".env", ".dsh", ".agent-teams", ".claude", ".git", ".gitignore",
}
STATUS = {"有效", "已完成", "已废弃"}
PLAN_DIRS = {
    "docs/plans": "有效",
    "archive/plans/completed": "已完成",
    "archive/plans/deprecated": "已废弃",
}
PLAN_EXEMPT = {"INDEX.md", "STATUS.md"}
# 依赖与缓存目录默认放行：每个项目都会有，不是散落文件，不用逐个项目登记。
ROOT_ALLOWED_PATTERN = re.compile(
    r"^(\.venv.*|\.verify-venv|\.uv-cache|\.pytest_cache|\.ruff_cache|\.mypy_cache|node_modules|__pycache__)$"
)
ALLOW_FILE = ".dsh/layout-allow.txt"
ARCHIVE_CATEGORIES = {"plans", "runs", "results", "scripts", "agent-prompts", "skills", "tools"}
SCRATCH = re.compile(r"scratch-\d{8}$")
LINK = re.compile(r"\]\(<?([^)>\s]+)>?\)")
ABS_PATH = re.compile(r"(/Users/|/home/)[^\s)`'\"]+")

findings = []


def report(level, path, msg):
    findings.append((level, str(path), msg))


def first_status(path):
    line = path.read_text(encoding="utf-8", errors="replace").split("\n", 1)[0].strip()
    m = re.match(r"状态[:：]\s*(有效|已完成|已废弃)", line)
    return m.group(1) if m else None


def plan_files(root):
    # docs/plans 递归（允许 design/ 等子目录）；archive 下只看直接位于目录内的 .md
    for rel, expected in PLAN_DIRS.items():
        base = root / rel
        if not base.is_dir():
            continue
        files = base.rglob("*.md") if rel == "docs/plans" else base.glob("*.md")
        for path in sorted(files):
            if path.name not in PLAN_EXEMPT:
                yield path, expected


def load_allow(root):
    """读豁免清单：每行 `<项目相对路径>  # 理由`，只登记确实要留在原地的。"""
    path = root / ALLOW_FILE
    allow = {}
    if not path.is_file():
        return allow
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        rel, _, reason = line.partition("#")
        allow[rel.strip().rstrip("/")] = reason.strip()
    return allow


def check_allow(root, allow):
    for rel, reason in sorted(allow.items()):
        if not (root / rel).exists():
            report("WARN", ALLOW_FILE, f"豁免的路径已不存在，删掉这一行：{rel}")
        elif not reason:
            report("WARN", ALLOW_FILE, f"豁免没写理由：{rel}")


def check_root(root, allow):
    for entry in sorted(root.iterdir()):
        if entry.name in ROOT_ALLOWED or entry.name == ".DS_Store":
            continue
        if ROOT_ALLOWED_PATTERN.match(entry.name):
            continue
        rel = entry.relative_to(root)
        if str(rel) in allow:
            continue
        report("ERROR", rel, "项目根不应有这个文件或目录")


def check_archive(root, allow):
    archive = root / "archive"
    if not archive.is_dir():
        return
    for entry in sorted(archive.iterdir()):
        if not entry.is_dir() or entry.name == ".DS_Store":
            continue
        rel = entry.relative_to(root)
        if entry.name in ARCHIVE_CATEGORIES or SCRATCH.match(entry.name) or str(rel) in allow:
            continue
        report("WARN", rel, "archive 下没有归入已知类别（见 references/layout.md 的目录）")


def check_plans(root, workspace_layout=False):
    index = root / "docs/plans/INDEX.md"
    index_text = index.read_text(encoding="utf-8") if index.is_file() else ""
    if workspace_layout and not index_text:
        report("ERROR", "docs/plans/INDEX.md", "缺少 INDEX.md")
    if workspace_layout and not (root / "docs/plans/STATUS.md").is_file():
        report("ERROR", "docs/plans/STATUS.md", "缺少 STATUS.md")
    # 短入口可以链接历史或分组 INDEX；只沿索引导航，不扫描其他文档。
    pending = [(index, index_text)] if index_text else []
    visited = {index.resolve()}
    while pending:
        current, text = pending.pop()
        for target in LINK.findall(text):
            if re.match(r"[a-z]+:", target) or target.startswith("#"):
                continue
            linked = (current.parent / target.split("#", 1)[0]).resolve()
            if linked.name != "INDEX.md" or linked in visited:
                continue
            visited.add(linked)
            if not linked.is_file():
                report("ERROR", current, f"索引链接不存在：{target}")
                continue
            linked_text = linked.read_text(encoding="utf-8")
            index_text += "\n" + linked_text
            pending.append((linked, linked_text))
    for path, expected in plan_files(root):
        rel = path.relative_to(root)
        status = first_status(path)
        if status is None and not workspace_layout:
            continue
        if status not in STATUS:
            report("ERROR", rel, "第一行没有写状态（状态：有效/已完成/已废弃）")
        elif status != expected:
            report("ERROR", rel, f"状态是“{status}”，但放在“{expected}”的文件夹里")
        # INDEX 或其链接的索引可只写文件名主干，不带 .zh.md。
        if index_text and path.name.split(".", 1)[0] not in index_text:
            report("ERROR", rel, "INDEX.md 及其链接的索引没有列出这个计划")


def markdown_files(root):
    for rel in ("docs", ".dsh/skills"):
        base = root / rel
        if base.is_dir():
            yield from sorted(base.rglob("*.md"))


def check_links_and_paths(root):
    for path in markdown_files(root):
        rel = path.relative_to(root)
        text = path.read_text(encoding="utf-8", errors="replace")
        for target in LINK.findall(text):
            if re.match(r"[a-z]+:", target) or target.startswith("#"):
                continue
            target = target.split("#", 1)[0]
            if target and not (path.parent / target).exists():
                report("ERROR", rel, f"相对链接指向不存在的文件：{target}")
        # 操作手册要能直接粘命令，允许本机绝对路径；其它文档用相对路径。
        if rel.parts[:2] == ("docs", "guides"):
            continue
        for m in ABS_PATH.finditer(text):
            report("WARN", rel, f"正文里有本机绝对路径：{m.group(0)[:80]}")


DOC_SIZE_WARN = 100_000
ACTIVE_DOC_LINE_CAPS = {
    "docs/NORTH_STAR.md": 30,
    "docs/plans/STATUS.md": 80,
    "docs/plans/INDEX.md": 60,
}

def check_active_doc_caps(root):
    """活跃入口行数水位线：防无限膨胀，超限时提示无损冷热分层归档（只重塑不删信息）。"""
    for rel, cap in ACTIVE_DOC_LINE_CAPS.items():
        path = root / rel
        if not path.is_file():
            continue
        lines = sum(1 for l in path.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip())
        if lines > cap:
            report(
                "WARN",
                rel,
                f"活跃入口 {lines} 行超过建议上限 {cap}，请无损冷热分层将旧史迁入 archive/（只重塑不删信息）",
            )

# skill 自身的维护上限：SKILL.md 是每次装载的固定成本，reference 是按需读的全量（同时限行数与字节，防单行塞长段）。
SKILL_ROOT = ".dsh/skills"
SKILL_CAP = 50
SKILL_BYTES_CAP = 2600
REFERENCE_CAP = 100
REFERENCE_BYTES_CAP = 7000

MEMORY_ROOT = "docs/memory"
# 只有热记忆有上限；usage/review 是迭代证据，不受限。
MEMORY_CAPS = {"MEMORY.md": 40, "conventions.md": 60, "recipes.md": 60, "history.md": 60}
MEMORY_TOTAL_CAP = 220
def check_memory(root):
    base = root / MEMORY_ROOT
    if not base.is_dir():
        return
    for repo in sorted(p for p in base.iterdir() if p.is_dir()):
        if repo.name == "project":
            continue
        index = repo / "MEMORY.md"
        if not index.is_file():
            report("ERROR", index.relative_to(root), "记忆目录缺少 MEMORY.md")
            continue
        seen = set()
        for line in index.read_text(encoding="utf-8").splitlines():
            if not line.strip().startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells[0].lower() == "id" or set(cells[0]) <= set("-: "):
                continue
            if len(cells) != 5:
                report("ERROR", index.relative_to(root), f"索引行应有 5 个字段，实际 {len(cells)}")
                continue
            mem_id, when, _one, pointer, evidence = cells
            if when in ("", "-", "—"):
                report("ERROR", index.relative_to(root), f"{mem_id} 没有 when（触发条件）")
            if evidence in ("", "-", "—"):
                report("ERROR", index.relative_to(root), f"{mem_id} 没有证据锚点")
            if mem_id in seen:
                report("ERROR", index.relative_to(root), f"id 重复：{mem_id}")
            seen.add(mem_id)
            fname, _, anchor = pointer.partition("#")
            target = repo / fname
            if not fname or not target.is_file():
                report("ERROR", index.relative_to(root), f"{mem_id} 指向的文件不存在：{fname or '(空)'}")
            elif anchor and anchor not in target.read_text(encoding="utf-8"):
                report("ERROR", index.relative_to(root), f"{mem_id} 的锚点在 {fname} 里找不到：{anchor}")
        total = 0
        for name, cap in MEMORY_CAPS.items():
            path = repo / name
            if not path.is_file():
                continue
            lines = sum(1 for l in path.read_text(encoding="utf-8").splitlines() if l.strip())
            total += lines
            if lines > cap:
                report("WARN", path.relative_to(root), f"{lines} 行超过上限 {cap}，先合并或淘汰")
        if total > MEMORY_TOTAL_CAP:
            report("WARN", repo.relative_to(root), f"热记忆合计 {total} 行超过 {MEMORY_TOTAL_CAP}，先淘汰再新增")

def check_sizes(root):
    base = root / "docs/plans"
    if not base.is_dir():
        return
    for path in sorted(base.rglob("*.md")):
        size = path.stat().st_size
        if size > DOC_SIZE_WARN:
            report("WARN", path.relative_to(root),
                   f"{size // 1024}K 过大，按阶段拆分（见 references/layout.md 的计划一节）")


def check_skill_size(root):
    """SKILL.md 是每次装载的固定成本，reference 是按需读也是全读，两者都有上限。"""
    skills = [p for p in (root / SKILL_ROOT).iterdir() if p.is_dir()] if (root / SKILL_ROOT).is_dir() else []
    own = Path(__file__).resolve().parents[1]  # 本脚本所在的 skill 目录，可能装在项目外
    if own not in skills:
        skills.append(own)

    def show(path):
        return str(path.relative_to(root)) if root in path.parents else str(path)

    for skill in sorted(skills):
        main_file = skill / "SKILL.md"
        if main_file.is_file():
            raw = main_file.read_text(encoding="utf-8")
            lines = sum(1 for l in raw.splitlines() if l.strip())
            nbytes = len(raw.encode("utf-8"))
            if lines > SKILL_CAP:
                report("WARN", show(main_file), f"{lines} 行超过 {SKILL_CAP}：它是每次装载的成本，先合并条目")
            if nbytes > SKILL_BYTES_CAP:
                report("WARN", show(main_file), f"{nbytes} 字节超过 {SKILL_BYTES_CAP}：它是每次装载的成本，避免把多条塞成巨长单行")
        refs = skill / "references"
        if refs.is_dir():
            for ref in sorted(refs.glob("*.md")):
                raw = ref.read_text(encoding="utf-8")
                lines = sum(1 for l in raw.splitlines() if l.strip())
                nbytes = len(raw.encode("utf-8"))
                if lines > REFERENCE_CAP:
                    report("WARN", show(ref), f"{lines} 行超过 {REFERENCE_CAP}：按需读也是全读，先合并同类规则")
                if nbytes > REFERENCE_BYTES_CAP:
                    report("WARN", show(ref), f"{nbytes} 字节超过 {REFERENCE_BYTES_CAP}：按需读也是全读，先精简冗余")


DECISIONS_FILE = "docs/memory/project/decisions.md"
NATIVE_DECISIONS_FILE = "docs/plans/DECISIONS.md"
DECISIONS_SIZE_WARN = 100_000


def check_decisions(root):
    """决策日志是 append-only 记录，不是计划：不写状态，只校验编号与体积；兼容项目既有 DECISIONS.md。"""
    native = root / NATIVE_DECISIONS_FILE
    if native.is_file():
        size = native.stat().st_size
        if size > DECISIONS_SIZE_WARN:
            report("WARN", NATIVE_DECISIONS_FILE,
                   f"{size // 1024}K 过大，按阶段切分归档（保留原编号与引用）")
    path = root / DECISIONS_FILE
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    first = text.split("\n", 1)[0].strip()
    if not first.startswith("append-only"):
        report("ERROR", DECISIONS_FILE, "首行应是 append-only 标记；决策日志不是计划，不写状态")
    nums = re.findall(r"^(\d+[a-z]?)\. ", text, re.M)
    dup = sorted({n for n in nums if nums.count(n) > 1})
    if dup:
        # 历史遗留：重排会破坏"见第 N 条"的引用，只能人工加后缀消歧，不自动改号。
        report("WARN", DECISIONS_FILE, f"编号重复 {dup[:5]}：重排会指错引用，需人工加后缀消歧")
    size = path.stat().st_size
    if size > DECISIONS_SIZE_WARN:
        report("WARN", DECISIONS_FILE,
               f"{size // 1024}K 过大，按 references/layout.md 的切分步骤拆（编号保留）")


WORKFLOW_LOG = "docs/workflow-log.jsonl"
WORKFLOW_KINDS = {"rule_friction", "rule_gap", "rule_waived", "stage_summary"}

def check_workflow_log(root):
    """工作流日志：迭代 skill 与 lean 模式的证据，只增不改、不设上限。"""
    path = root / WORKFLOW_LOG
    if not path.is_file():
        return
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            report("ERROR", WORKFLOW_LOG, f"第 {i} 行不是合法 JSON：{exc.msg}")
            continue
        if not isinstance(record, dict):
            report("ERROR", WORKFLOW_LOG, f"第 {i} 行应为 JSON 对象")
            continue
        kind = record.get("kind")
        if kind not in WORKFLOW_KINDS:
            report("ERROR", WORKFLOW_LOG, f"第 {i} 行 kind 只能是 {sorted(WORKFLOW_KINDS)}，实际 {kind!r}")
            continue


ENV_TEMPLATE_RE = re.compile(r"(^|\.)(template|example|sample)(\.env)?$|\.env\.(template|example|sample)$", re.I)


def check_secrets(root):
    for path in sorted({root / ".env", *root.glob("*.env")}):
        if ENV_TEMPLATE_RE.search(path.name):
            continue
        if path.is_file() and stat.S_IMODE(path.stat().st_mode) & 0o077:
            report("ERROR", path.relative_to(root), "密钥文件权限应为 600")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", default=os.getcwd())
    parser.add_argument("--workspace-layout", action="store_true", help="检查标准多仓工作区布局及必需的计划索引")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    if args.workspace_layout:
        allow = load_allow(root)
        check_root(root, allow)
        check_archive(root, allow)
        check_allow(root, allow)
    check_plans(root, args.workspace_layout)
    check_sizes(root)
    check_active_doc_caps(root)
    check_skill_size(root)
    check_memory(root)
    check_decisions(root)
    check_workflow_log(root)
    check_links_and_paths(root)
    check_secrets(root)
    for level, path, msg in findings:
        print(f"{level}  {path}  {msg}")
    errors = sum(1 for f in findings if f[0] == "ERROR")
    print(f"共 {errors} 个 ERROR，{len(findings) - errors} 个 WARN")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
