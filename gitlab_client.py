import re
import urllib.parse
from typing import Optional

import requests


def parse_gitlab_project_path(remote_url: str) -> Optional[str]:
    """从 remote URL 中提取 GitLab project path（支持 HTTPS/SSH）。"""
    if not remote_url:
        return None

    # SSH: git@gitlab.com:group/project.git
    ssh_match = re.match(r"git@([^:]+):(.+?)(?:\.git)?$", remote_url)
    if ssh_match:
        return ssh_match.group(2).strip("/")

    # HTTPS: https://gitlab.com/group/project.git
    parsed = urllib.parse.urlparse(remote_url)
    if parsed.scheme in ("http", "https") and parsed.path:
        path = parsed.path.strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        return path or None

    return None


def _derive_gitlab_base_from_remote(remote_url: str, fallback_base: str) -> str:
    """优先从 remote URL 解析出 GitLab 站点地址，解析失败则使用 fallback。"""
    # HTTPS / HTTP
    parsed = urllib.parse.urlparse(remote_url)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"

    # SSH: git@host:group/project.git
    ssh_match = re.match(r"git@([^:]+):", remote_url)
    if ssh_match:
        return f"https://{ssh_match.group(1)}"

    return fallback_base.rstrip("/")


def build_mr_url(
    gitlab_base_url: str,
    remote_url: str,
    source_branch: str,
    target_branch: str,
    title: str = "",
    description: str = "",
) -> Optional[str]:
    project_path = parse_gitlab_project_path(remote_url)
    if not project_path:
        return None

    base = _derive_gitlab_base_from_remote(remote_url, gitlab_base_url)
    params = {
        "merge_request[source_branch]": source_branch,
        "merge_request[target_branch]": target_branch,
    }
    if title:
        params["merge_request[title]"] = title
    if description:
        params["merge_request[description]"] = description

    query = urllib.parse.urlencode(params)
    return f"{base}/{project_path}/-/merge_requests/new?{query}"


def create_mr_via_api(
    gitlab_base_url: str,
    token: str,
    remote_url: str,
    source_branch: str,
    target_branch: str,
    title: str,
    description: str = "",
) -> dict:
    project_path = parse_gitlab_project_path(remote_url)
    if not project_path:
        return {"success": False, "error": "无法从 remote URL 解析项目路径"}

    encoded_path = urllib.parse.quote(project_path, safe="")
    url = f"{gitlab_base_url.rstrip('/')}/api/v4/projects/{encoded_path}/merge_requests"
    headers = {"PRIVATE-TOKEN": token}
    payload = {
        "source_branch": source_branch,
        "target_branch": target_branch,
        "title": title,
    }
    if description:
        payload["description"] = description

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        data = resp.json()
        if resp.status_code == 201:
            return {
                "success": True,
                "mr_url": data.get("web_url"),
                "iid": data.get("iid"),
                "title": data.get("title"),
            }
        else:
            msg = data.get("message", data.get("error", resp.text))
            return {"success": False, "error": str(msg)}
    except requests.RequestException as e:
        return {"success": False, "error": f"请求失败: {e}"}
