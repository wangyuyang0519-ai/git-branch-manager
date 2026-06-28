import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class BranchInfo:
    name: str
    is_current: bool = False
    tracked_remote: Optional[str] = None
    last_commit_message: str = ""
    last_commit_author: str = ""
    last_commit_date: Optional[datetime] = None
    status: str = "unknown"  # developing, merged, stale, unknown
    ahead: int = 0
    behind: int = 0
    purpose: str = ""


@dataclass
class RepoInfo:
    path: str
    name: str
    remote_url: Optional[str] = None
    target_branch: str = "main"
    branches: List[BranchInfo] = field(default_factory=list)
    error: Optional[str] = None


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
    return result.stdout.strip()


def _parse_git_date(date_str: str) -> Optional[datetime]:
    if not date_str:
        return None
    try:
        ts = int(date_str)
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    except ValueError:
        return None


def discover_repos(scan_paths: List[str], exclude_dirs: List[str]) -> List[str]:
    repos = []
    exclude_set = set(exclude_dirs)

    for scan_path in scan_paths:
        base = Path(scan_path).expanduser().resolve()
        if not base.exists() or not base.is_dir():
            continue
        for root, dirs, _ in os.walk(base):
            dirs[:] = [d for d in dirs if d not in exclude_set]
            git_dir = Path(root) / ".git"
            if git_dir.is_dir():
                repos.append(str(Path(root).resolve()))
                dirs[:] = []  # 不再深入子目录
    return sorted(set(repos))


def _detect_target_branch(repo_path: str, default_target: str) -> str:
    branches_output = _run_git(repo_path, "branch", "--format=%(refname:short)")
    branches = branches_output.splitlines() if branches_output else []
    candidates = [default_target]
    if default_target != "main":
        candidates.append("main")
    if default_target != "master":
        candidates.append("master")
    for candidate in candidates:
        if candidate in branches:
            return candidate
    for candidate in ["main", "master"]:
        if candidate in branches:
            return candidate
    return branches[0] if branches else default_target


def _get_remote_url(repo_path: str) -> Optional[str]:
    try:
        return _run_git(repo_path, "remote", "get-url", "origin") or None
    except RuntimeError:
        return None


def _get_merged_branches(repo_path: str, target: str) -> set:
    try:
        output = _run_git(repo_path, "branch", "--merged", target, "--format=%(refname:short)")
        return set(output.splitlines()) if output else set()
    except RuntimeError:
        return set()


def _get_branch_details(repo_path: str, target: str) -> Dict[str, dict]:
    """获取所有本地分支的最近提交和追踪信息。"""
    details = {}
    fmt = "%(refname:short)\t%(upstream:short)\t%(objectname:short)\t%(contents:subject)\t%(authorname)\t%(committerdate:unix)"
    try:
        output = _run_git(repo_path, "for-each-ref", "--format=" + fmt, "refs/heads/")
    except RuntimeError:
        return details

    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) < 6:
            continue
        name, upstream, commit_hash, subject, author, date_str = parts[:6]
        upstream = upstream if upstream else None
        details[name] = {
            "upstream": upstream,
            "commit_hash": commit_hash,
            "subject": subject,
            "author": author,
            "date": _parse_git_date(date_str),
        }
    return details


def _get_ahead_behind(repo_path: str, branch: str, target: str) -> tuple:
    try:
        output = _run_git(repo_path, "rev-list", "--left-right", "--count", f"{target}...{branch}")
        parts = output.split()
        if len(parts) == 2:
            return int(parts[1]), int(parts[0])  # ahead, behind
    except (RuntimeError, ValueError):
        pass
    return 0, 0


def _infer_purpose(branch_name: str, commit_message: str) -> str:
    if branch_name in ("main", "master"):
        return "主分支"
    if branch_name in ("develop", "test"):
        return "集成分支"

    known_prefixes = {
        "feature/": "功能开发",
        "feat/": "功能开发",
        "bugfix/": "缺陷修复",
        "fix/": "缺陷修复",
        "hotfix/": "线上修复",
        "release/": "版本发布",
        "dev/": "开发分支",
        "test/": "测试分支",
        "refactor/": "重构",
        "docs/": "文档",
        "chore/": "杂项",
    }

    for prefix, label in known_prefixes.items():
        if branch_name.startswith(prefix):
            rest = branch_name[len(prefix):].replace("-", " ").replace("_", " ")
            return f"{label}: {rest}" if rest else label

    return commit_message.strip() or branch_name


def scan_repo(repo_path: str, default_target: str, integration_branches=None) -> RepoInfo:
    if integration_branches is None:
        integration_branches = ["develop", "test"]
    repo = RepoInfo(path=repo_path, name=Path(repo_path).name)
    try:
        target = _detect_target_branch(repo_path, default_target)
        repo.target_branch = target
        repo.remote_url = _get_remote_url(repo_path)
        merged = _get_merged_branches(repo_path, target)
        details = _get_branch_details(repo_path, target)

        current_branch = ""
        try:
            current_branch = _run_git(repo_path, "branch", "--show-current")
        except RuntimeError:
            pass

        for name, info in details.items():
            ahead, behind = _get_ahead_behind(repo_path, name, target)
            is_merged = name in merged or name == target

            if name == target:
                status = "target"
            elif is_merged:
                status = "merged"
            elif name in integration_branches:
                status = "integration"
            else:
                status = "developing"

            purpose = _infer_purpose(name, info.get("subject", ""))
            branch = BranchInfo(
                name=name,
                is_current=(name == current_branch),
                tracked_remote=info.get("upstream"),
                last_commit_message=info.get("subject", ""),
                last_commit_author=info.get("author", ""),
                last_commit_date=info.get("date"),
                status=status,
                ahead=ahead,
                behind=behind,
                purpose=purpose,
            )
            repo.branches.append(branch)

        order = {"developing": 0, "integration": 1, "merged": 2, "target": 3, "unknown": 4}
        repo.branches.sort(key=lambda b: (order.get(b.status, 5), b.name))
    except Exception as e:
        repo.error = str(e)
    return repo


def scan_all(config: dict) -> List[RepoInfo]:
    repos_paths = discover_repos(config.get("scan_paths", []), config.get("exclude_dirs", []))
    integration_branches = config.get("integration_branches", ["develop", "test"])
    results = []
    for path in repos_paths:
        repo = scan_repo(path, config.get("default_target_branch", "main"), integration_branches)
        results.append(repo)
    return results


def repo_to_dict(repo: RepoInfo) -> dict:
    return {
        "path": repo.path,
        "name": repo.name,
        "remote_url": repo.remote_url,
        "target_branch": repo.target_branch,
        "error": repo.error,
        "branches": [
            {
                "name": b.name,
                "is_current": b.is_current,
                "tracked_remote": b.tracked_remote,
                "last_commit_message": b.last_commit_message,
                "last_commit_author": b.last_commit_author,
                "last_commit_date": b.last_commit_date.isoformat() if b.last_commit_date else None,
                "status": b.status,
                "ahead": b.ahead,
                "behind": b.behind,
                "purpose": b.purpose,
            }
            for b in repo.branches
        ],
    }
