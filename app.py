import os
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from config import load_config, save_config
from gitlab_client import build_mr_url, create_mr_via_api
from scanner import scan_all, repo_to_dict
from sql_extractor import extract_sql_scripts

app = Flask(__name__, static_folder="static")


cached_repos = []


@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/config", methods=["GET"])
def get_config():
    config = load_config()
    # token 返回是否已设置，不返回真实值
    safe_config = dict(config)
    safe_config["gitlab_token_set"] = bool(config.get("gitlab_token"))
    if "gitlab_token" in safe_config:
        del safe_config["gitlab_token"]
    return jsonify(safe_config)


@app.route("/api/config", methods=["POST"])
def update_config():
    config = load_config()
    data = request.json or {}

    for key in ["scan_paths", "exclude_dirs", "default_target_branch", "integration_branches", "gitlab_url"]:
        if key in data:
            config[key] = data[key]

    # token 特殊处理：空字符串表示清空，非空则更新
    if "gitlab_token" in data:
        token = data["gitlab_token"]
        if token:
            config["gitlab_token"] = token
        else:
            config["gitlab_token"] = ""

    save_config(config)
    return jsonify({"success": True})


@app.route("/api/repos", methods=["GET"])
def get_repos():
    global cached_repos
    if not cached_repos:
        config = load_config()
        cached_repos = scan_all(config)
    return jsonify([repo_to_dict(r) for r in cached_repos])


@app.route("/api/refresh", methods=["POST"])
def refresh_repos():
    global cached_repos
    config = load_config()
    cached_repos = scan_all(config)
    return jsonify([repo_to_dict(r) for r in cached_repos])


@app.route("/api/mr_url", methods=["GET"])
def get_mr_url():
    repo_path = request.args.get("repo_path")
    branch = request.args.get("branch")
    target_branch = request.args.get("target_branch")
    title = request.args.get("title", "")
    description = request.args.get("description", "")

    if not repo_path or not branch or not target_branch:
        return jsonify({"success": False, "error": "缺少参数"}), 400

    repo = next((r for r in cached_repos if r.path == repo_path), None)
    if not repo:
        return jsonify({"success": False, "error": "未找到仓库"}), 404

    if not repo.remote_url:
        return jsonify({"success": False, "error": "仓库没有 origin remote"}), 400

    config = load_config()
    mr_url = build_mr_url(
        config.get("gitlab_url", "https://gitlab.com"),
        repo.remote_url,
        branch,
        target_branch,
        title=title,
        description=description,
    )
    if not mr_url:
        return jsonify({"success": False, "error": "无法生成 MR URL"}), 400

    return jsonify({"success": True, "mr_url": mr_url})


@app.route("/api/sql_scripts", methods=["GET"])
def get_sql_scripts():
    repo_path = request.args.get("repo_path")
    branch = request.args.get("branch")
    target_branch = request.args.get("target_branch")

    if not repo_path or not branch or not target_branch:
        return jsonify({"success": False, "error": "缺少参数"}), 400

    repo = next((r for r in cached_repos if r.path == repo_path), None)
    if not repo:
        return jsonify({"success": False, "error": "未找到仓库"}), 404

    try:
        scripts = extract_sql_scripts(repo_path, branch, target_branch)
        return jsonify({
            "success": True,
            "scripts": [
                {
                    "filename": s.filename,
                    "status": s.status,
                    "diff": s.diff,
                    "full_content": s.full_content,
                }
                for s in scripts
            ],
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/mr", methods=["POST"])
def create_mr():
    data = request.json or {}
    repo_path = data.get("repo_path")
    branch = data.get("branch")
    target_branch = data.get("target_branch")
    title = data.get("title", "")
    description = data.get("description", "")

    if not repo_path or not branch or not target_branch:
        return jsonify({"success": False, "error": "缺少参数"}), 400

    repo = next((r for r in cached_repos if r.path == repo_path), None)
    if not repo:
        return jsonify({"success": False, "error": "未找到仓库"}), 404

    if not repo.remote_url:
        return jsonify({"success": False, "error": "仓库没有 origin remote"}), 400

    config = load_config()
    token = config.get("gitlab_token", "")
    if not token:
        return jsonify({"success": False, "error": "未配置 GitLab Token"}), 400

    result = create_mr_via_api(
        config.get("gitlab_url", "https://gitlab.com"),
        token,
        repo.remote_url,
        branch,
        target_branch,
        title=title,
        description=description,
    )
    return jsonify(result)


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="127.0.0.1", port=5123, debug=debug, use_reloader=debug)
