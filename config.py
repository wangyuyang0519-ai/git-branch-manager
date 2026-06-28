import json
import os
from pathlib import Path

DEFAULT_CONFIG = {
    "scan_paths": [str(Path.home() / "metasimpleWorkspace" / "ims3")],
    "exclude_dirs": [
        "node_modules",
        ".idea",
        "target",
        "logs",
        ".git",
        "__pycache__",
        ".venv",
        "venv",
        "dist",
        "build",
    ],
    "default_target_branch": "main",
    "integration_branches": ["develop", "test"],
    "gitlab_url": "https://gitlab.com",
    "gitlab_token": "",
}

CONFIG_FILE = Path(__file__).parent / "config.json"


def load_config():
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            merged = dict(DEFAULT_CONFIG)
            merged.update(data)
            return merged
        except Exception as e:
            print(f"[warn] 读取配置失败: {e}, 使用默认配置")
    return dict(DEFAULT_CONFIG)


def save_config(config):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    return config
