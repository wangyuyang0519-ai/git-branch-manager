#!/bin/bash
set -e

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "创建虚拟环境..."
  python3 -m venv .venv
fi

source .venv/bin/activate

if ! python -c "import flask" 2>/dev/null; then
  echo "安装依赖..."
  pip install -r requirements.txt
fi

echo "启动 Git Branch Manager，访问 http://127.0.0.1:5123"
python app.py
