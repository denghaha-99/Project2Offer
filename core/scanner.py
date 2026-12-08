# -*- coding: utf-8 -*-
import os
import shutil
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

from core.sanitizer import sanitize_text

# 忽略的目录（构建产物、依赖、版本控制、缓存、隐藏辅助工具）
IGNORED_DIRS = {
    ".git", ".svn", ".hg", ".idea", ".vscode", ".vs", ".kilo", ".cursor", ".claude",
    "node_modules", "bower_components", "vendor",
    "target", "build", "dist", "out", "bin", "obj",
    "__pycache__", ".pytest_cache", ".mypy_cache", "venv", ".venv", "env",
    ".next", ".nuxt", ".cache", "coverage", "logs", "tmp", "temp",
    "Pods", "DerivedData", ".gradle", ".mvn",
}

# 忽略的文件名（锁文件、敏感环境文件、大体积自动生成文件）
IGNORED_FILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Cargo.lock", "go.sum",
    "poetry.lock", "composer.lock", "Gemfile.lock",
    ".env", ".env.local", ".env.production", ".env.development",
    ".DS_Store", "Thumbs.db",
}

# 支持读取的文本源码/配置后缀
ALLOWED_EXTENSIONS = {
    ".java", ".kt", ".py", ".go", ".rs", ".cs", ".cpp", ".c", ".h", ".php", ".rb",
    ".js", ".ts", ".jsx", ".tsx", ".vue", ".svelte", ".html", ".css", ".scss",
    ".xml", ".json", ".yml", ".yaml", ".toml", ".properties", ".sql", ".graphql",
    ".api", ".proto", ".mod", ".md", ".txt", ".dockerfile", ".sh", ".bat",
}

# 根目录指纹文件名（仅在根目录或浅层生效）
ROOT_MANIFEST_NAMES = {
    "readme.md", "go.mod", "pom.xml", "build.gradle", "build.gradle.kts",
    "package.json", "requirements.txt", "pyproject.toml", "cargo.toml",
    "docker-compose.yml", "docker-compose.yaml",
}

# 边缘/辅助目录（降权，防止挤占核心业务代码配额）
PERIPHERAL_TOP_DIRS = {
    "docs", "doc", "tools", "tool", "scripts", "script", "deploy", "deployment",
    "delivery", "assets", "static", "public", "k8s", "helm", "examples", "example",
    "benchmarks", "test", "tests", "__tests__", "e2e", "fixtures", "migrations",
}

# 路由 / 接口 / 数据结构关键词（桶 2）
SCHEMA_KEYWORDS = (
    "routes", "router", "route", "schema", "init.sql", "types", "model",
    "entity", "domain", "dto", "vo", "swagger", "openapi",
)

# 核心业务逻辑关键词（桶 3）
CORE_BIZ_KEYWORDS = (
    "/logic/", "/service/", "/services/", "/handler/", "/handlers/",
    "/controller/", "/controllers/", "/middleware/", "/repository/", "/dao/",
    "/mapper/", "/integration/", "/svc/", "/core/", "/engine/", "/views/",
    "/pages/", "/store/", "/stores/", "/api/", "/usecase/", "/internal/",
)


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, int(len(text) / 2.6))


def _is_test_file(lower_path: str) -> bool:
    name = os.path.basename(lower_path)
    return (
        "_test.go" in name
        or ".test." in name
        or ".spec." in name
        or name.startswith("test_")
        or name.endswith("test.java")
        or "/test/" in lower_path
        or "/tests/" in lower_path
    )


def _classify_and_score(rel_path: str, size: int) -> Tuple[str, int, str]:
    """
    将文件归类到四大配额桶，并计算桶内优先级与子模块分组键（用于跨模块均衡采样）。
    返回: (bucket, score, group_key)
    bucket 取值: 'manifest' | 'schema' | 'core' | 'other'
    """
    norm = rel_path.replace("\\", "/")
    lower = norm.lower()
    parts = lower.split("/")
    depth = len(parts) - 1
    top_dir = parts[0] if depth > 0 else ""
    name = parts[-1]
    ext = Path(name).suffix.lower()

    if _is_test_file(lower):
        return ("other", -50, top_dir)

    # 判断是否为边缘目录或辅助小工具（如 cmd/*-tool, deploy/, docs/ 等）
    is_peripheral = top_dir in PERIPHERAL_TOP_DIRS
    if top_dir == "cmd" and depth >= 2:
        cmd_sub = parts[1]
        if any(k in cmd_sub for k in ("tool", "assistant", "workbench", "offline", "audit", "init", "identity", "release", "license", "support")):
            is_peripheral = True

    # 1. 桶一：项目根目录指纹、主入口与核心上下文配置
    if depth == 0:
        if name in ROOT_MANIFEST_NAMES:
            return ("manifest", 200 if name != "readme.md" else 180, "root")
        if ext in {".go", ".java", ".py", ".ts", ".js"} and "test" not in name:
            return ("manifest", 160, "root_entry")
        if name in {"dockerfile", "makefile"}:
            return ("manifest", 100, "root")

    if not is_peripheral and (
        "servicecontext" in name
        or "/svc/" in f"/{lower}"
        or "/config/" in f"/{lower}"
        or (top_dir == "etc" and ext in {".yaml", ".yml"})
        or name in {"application.yml", "application.yaml", "application.properties", "main.py", "app.py", "main.ts", "app.vue", "app.tsx"}
    ):
        return ("manifest", 140 - depth * 5, top_dir or "config")

    # 2. 桶二：接口定义 / 路由 / 数据表结构 / 核心模型
    if not is_peripheral:
        if ext in {".api", ".proto"} or (ext == ".sql" and "migration" not in lower):
            return ("schema", 150, top_dir or "schema")
        if any(kw in name for kw in ("routes", "router")) and ext in {".go", ".ts", ".js", ".py", ".java"}:
            return ("schema", 145, "routes")
        if any(f"/{kw}/" in f"/{lower}" for kw in ("types", "model", "models", "entity", "entities", "schema", "schemas")):
            group = parts[min(2, len(parts) - 2)] if len(parts) >= 3 else top_dir
            return ("schema", 110 - depth * 3, group)

    # 3. 桶三：核心业务代码（按业务子模块均衡采样）
    if not is_peripheral and ext in {".go", ".java", ".kt", ".py", ".ts", ".tsx", ".js", ".jsx", ".vue", ".rs", ".cs", ".php"}:
        padded = f"/{lower}"
        if any(kw in padded for kw in CORE_BIZ_KEYWORDS) or top_dir in {"src", "internal", "app", "pkg", "server"}:
            score = 100
            if "/logic/" in padded or "/service/" in padded or "/services/" in padded:
                score += 40
            elif "/handler/" in padded or "/controller/" in padded or "/api/" in padded:
                score += 30
            elif "/middleware/" in padded or "/repository/" in padded or "/integration/" in padded:
                score += 20
            # 偏好信息密度适中的业务文件
            if 800 <= size <= 18_000:
                score += 15
            elif size < 300:
                score -= 20
            # 提取子模块分组键（例如 internal/logic/device/xxx.go -> logic/device）
            if len(parts) >= 4:
                group = f"{parts[1]}/{parts[2]}"
            elif len(parts) >= 3:
                group = f"{parts[0]}/{parts[1]}"
            else:
                group = top_dir or "core"
            return ("core", score, group)

    # 4. 桶四：其余边缘工具、文档、脚本（兜底）
    base_score = 10 if not is_peripheral else -10
    if name == "readme.md" and not is_peripheral:
        base_score = 30
    return ("other", base_score, top_dir or "other")


def _select_round_robin(items: List[Tuple[int, str, Path, int, str]]) -> List[Tuple[int, str, Path, int, str]]:
    """
    按子模块分组进行轮询（Round-Robin）排序：
    每轮从每个业务子模块各取 1 个最高分文件，确保所有核心业务线都能被均匀覆盖，
    避免某一个大模块把预算全部吃光。
    """
    groups: Dict[str, List[Tuple[int, str, Path, int, str]]] = defaultdict(list)
    for item in items:
        groups[item[4]].append(item)

    for g in groups.values():
        g.sort(key=lambda x: (-x[0], x[1]))

    # 组间按各自最高分降序排列
    group_keys = sorted(groups.keys(), key=lambda k: (-groups[k][0][0], k))

    ordered: List[Tuple[int, str, Path, int, str]] = []
    idx = 0
    while True:
        added = False
        for k in group_keys:
            if idx < len(groups[k]):
                ordered.append(groups[k][idx])
                added = True
        if not added:
            break
        idx += 1
    return ordered


def _build_tree(root_dir: Path, max_depth: int = 3, max_entries: int = 180) -> str:
    """生成干净的目录树字符串（优先展示业务目录结构）"""
    lines: List[str] = [f"{root_dir.name}/"]
    count = 0

    def walk(current: Path, prefix: str, depth: int):
        nonlocal count
        if depth > max_depth or count >= max_entries:
            return
        try:
            entries = sorted(current.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            return

        filtered = [
            e for e in entries
            if not (e.is_dir() and (e.name in IGNORED_DIRS or e.name.startswith(".")))
            and not (e.is_file() and e.name in IGNORED_FILES)
        ]

        for idx, entry in enumerate(filtered):
            if count >= max_entries:
                lines.append(f"{prefix}└── ... (已截断更多文件)")
                return
            is_last = idx == len(filtered) - 1
            connector = "└── " if is_last else "├── "
            display = f"{entry.name}/" if entry.is_dir() else entry.name
            lines.append(f"{prefix}{connector}{display}")
            count += 1
            if entry.is_dir():
                extension = "    " if is_last else "│   "
                walk(entry, prefix + extension, depth + 1)

    walk(root_dir, "", 1)
    return "\n".join(lines)


def scan_local_project(folder_path: str, max_chars: int = 55000) -> Dict:
    """
    智能分桶扫描本地项目目录：
    1. 桶一（~20%）：根目录配置、依赖清单与主入口；
    2. 桶二（~20%）：路由、接口定义、SQL 表结构与核心模型；
    3. 桶三（~55%）：跨业务子模块均衡采样的核心业务代码；
    4. 桶四（余量）：其他兜底文件。
    """
    root = Path(folder_path).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"目录不存在或无法访问：{folder_path}")

    tree_str = _build_tree(root)

    buckets: Dict[str, List[Tuple[int, str, Path, int, str]]] = {
        "manifest": [],
        "schema": [],
        "core": [],
        "other": [],
    }
    total_scanned = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS and not d.startswith(".")]
        for fname in filenames:
            if fname in IGNORED_FILES:
                continue
            fpath = Path(dirpath) / fname
            ext = fpath.suffix.lower()
            if ext not in ALLOWED_EXTENSIONS and fname.lower() not in {"dockerfile", "makefile"}:
                continue
            try:
                size = fpath.stat().st_size
            except OSError:
                continue
            if size == 0 or size > 250_000:
                continue

            total_scanned += 1
            rel = str(fpath.relative_to(root)).replace("\\", "/")
            bucket, score, group = _classify_and_score(rel, size)
            buckets[bucket].append((score, rel, fpath, size, group))

    # 桶内排序：core 与 schema 采用跨子模块均衡轮询，manifest 与 other 按分数降序
    buckets["manifest"].sort(key=lambda x: (-x[0], x[1]))
    buckets["schema"] = _select_round_robin(buckets["schema"])
    buckets["core"] = _select_round_robin(buckets["core"])
    buckets["other"].sort(key=lambda x: (-x[0], x[1]))

    sections: List[str] = [
        f"# 项目名称: {root.name}",
        "",
        "## 目录结构",
        "```text",
        tree_str,
        "```",
        "",
        "## 核心代码与配置摘要",
    ]
    base_chars = sum(len(s) for s in sections)
    available = max(12000, max_chars - base_chars)

    # 分桶预算分配（未用完的预算自动顺延给后续核心桶）
    quotas = {
        "manifest": int(available * 0.20),
        "schema": int(available * 0.22),
        "core": int(available * 0.55),
        "other": int(available * 0.03),
    }

    included_files: List[str] = []
    included_set = set()
    total_sanitize_stats: Dict[str, int] = {}
    used_total = 0

    def consume_bucket(bucket_name: str, budget_limit: int, per_file_cap: int) -> int:
        nonlocal used_total
        used_in_bucket = 0
        for score, rel, fpath, size, _ in buckets[bucket_name]:
            if rel in included_set:
                continue
            if used_in_bucket >= budget_limit or used_total >= available:
                break
            try:
                raw = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            if len(raw) > per_file_cap:
                raw = raw[:per_file_cap] + "\n... [文件内容过长已截断] ..."

            cleaned, stats = sanitize_text(raw)
            block = f"\n### File: `{rel}`\n```\n{cleaned}\n```\n"
            if used_in_bucket + len(block) > budget_limit and used_in_bucket > 0:
                continue
            if used_total + len(block) > available and included_files:
                break

            for k, v in stats.items():
                total_sanitize_stats[k] = total_sanitize_stats.get(k, 0) + v

            sections.append(block)
            included_files.append(rel)
            included_set.add(rel)
            used_in_bucket += len(block)
            used_total += len(block)
        return used_in_bucket

    # 按顺序消费：先吃配置指纹和接口表结构，把省下的全部预算追加给核心业务代码桶
    m_used = consume_bucket("manifest", quotas["manifest"], per_file_cap=3200)
    carry_1 = max(0, quotas["manifest"] - m_used)

    s_used = consume_bucket("schema", quotas["schema"] + int(carry_1 * 0.3), per_file_cap=3200)
    carry_2 = max(0, quotas["manifest"] + quotas["schema"] - m_used - s_used)

    c_used = consume_bucket("core", quotas["core"] + carry_2, per_file_cap=2200)

    # 若仍有较多余量（如中小型项目），再补充 other 桶
    remaining = available - used_total
    if remaining > 1500:
        consume_bucket("other", remaining, per_file_cap=2000)

    context_text = "\n".join(sections)
    return {
        "project_name": root.name,
        "source_type": "local",
        "total_files": total_scanned,
        "included_files": len(included_files),
        "included_file_list": included_files,
        "tree": tree_str,
        "sanitize_stats": total_sanitize_stats,
        "estimated_tokens": estimate_tokens(context_text),
        "context": context_text,
    }


def scan_git_repo(repo_url: str, max_chars: int = 55000) -> Dict:
    """
    浅克隆公开 GitHub / Gitee 仓库到临时目录，完成扫描后自动清理临时文件。
    """
    url = repo_url.strip()
    if not (url.startswith("http://") or url.startswith("https://") or url.startswith("git@")):
        raise ValueError("请输入有效的 Git 仓库地址（https://github.com/... 或 gitee.com/...）")

    tmp_dir = tempfile.mkdtemp(prefix="p2o_repo_")
    try:
        repo_name = url.rstrip("/").split("/")[-1]
        if repo_name.endswith(".git"):
            repo_name = repo_name[:-4]
        target_dir = os.path.join(tmp_dir, repo_name or "repository")

        cmd = ["git", "clone", "--depth", "1", url, target_dir]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "克隆失败").strip()
            raise RuntimeError(f"仓库克隆失败，请检查链接是否公开或网络连接：{err}")

        result = scan_local_project(target_dir, max_chars=max_chars)
        result["source_type"] = "git"
        result["repo_url"] = url
        return result
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
