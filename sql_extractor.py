import re
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class SqlScript:
    filename: str
    status: str  # added, modified, deleted, renamed
    commit_hash: Optional[str] = None
    commit_message: Optional[str] = None
    diff: str = ""
    full_content: str = ""


def _run_git(repo_path, *args, check=True):
    result = subprocess.run(
        ["git", "-C", repo_path, *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        if check:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip())
        return ""
    return result.stdout


def _parse_diff(diff_text: str) -> List[SqlScript]:
    """将统一 diff 文本按文件拆分。"""
    scripts = []
    if not diff_text.strip():
        return scripts

    # diff --git a/path b/path
    file_blocks = re.split(r"\ndiff --git ", "\n" + diff_text)
    for block in file_blocks[1:]:
        lines = block.splitlines()
        if not lines:
            continue

        # 解析文件名和状态
        filename = None
        status = "modified"
        for line in lines[:6]:
            if line.startswith("--- a/") and not line.startswith("--- a/dev/null"):
                pass
            elif line.startswith("+++ b/") and not line.startswith("+++ b/dev/null"):
                filename = line[6:]
            elif line.startswith("rename from "):
                status = "renamed"
            elif line.startswith("deleted file"):
                status = "deleted"
            elif line.startswith("new file"):
                status = "added"

        if not filename:
            # 尝试从 diff --git 行解析
            first_line = lines[0]
            m = re.search(r"b/(.+)$", first_line)
            if m:
                filename = m.group(1)

        if not filename:
            continue

        # 提取 diff 内容（从 @@ 开始）
        diff_lines = []
        in_diff = False
        for line in lines:
            if line.startswith("@@"):
                in_diff = True
            if in_diff:
                diff_lines.append(line)

        scripts.append(SqlScript(
            filename=filename,
            status=status,
            diff="\n".join(diff_lines),
        ))

    return scripts


def extract_sql_scripts(repo_path: str, branch: str, target_branch: str) -> List[SqlScript]:
    """提取分支相对目标分支中新增/修改的 SQL 脚本。"""
    # 1. 获取 diff
    diff_text = _run_git(
        repo_path,
        "diff",
        f"{target_branch}...{branch}",
        "--",
        "*.sql",
        check=False,
    )

    scripts = _parse_diff(diff_text)

    # 2. 补充完整内容（从分支最新提交获取）
    for script in scripts:
        if script.status == "deleted":
            continue
        try:
            content = _run_git(repo_path, "show", f"{branch}:{script.filename}", check=False)
            script.full_content = content
        except Exception:
            script.full_content = ""

    return scripts


def extract_all_sql_scripts(repo_path: str, target_branch: str, branches: List[str]) -> dict:
    """批量提取多个分支的 SQL 脚本。"""
    result = {}
    for branch in branches:
        try:
            scripts = extract_sql_scripts(repo_path, branch, target_branch)
            if scripts:
                result[branch] = [{
                    "filename": s.filename,
                    "status": s.status,
                    "diff": s.diff,
                    "full_content": s.full_content,
                } for s in scripts]
        except Exception as e:
            result[branch] = {"error": str(e)}
    return result
