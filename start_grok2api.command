#!/bin/bash

# Grok2API 一键启动脚本
# 可以放到任意位置，双击即可运行

# ========== 配置项目路径 ==========
PROJECT_DIR="/Users/xiangfeng/obj/aiObj/ai2api"
# ==================================

cd "$PROJECT_DIR" || {
    echo "❌ 项目目录不存在: $PROJECT_DIR"
    read -p "按回车键退出..."
    exit 1
}

echo "🚀 启动 Grok2API..."
echo "📁 项目目录: $PROJECT_DIR"
echo ""

# 检查 Python 环境
if [ -d ".venv" ]; then
    echo "✅ 激活虚拟环境..."
    source .venv/bin/activate
elif command -v python3 &> /dev/null; then
    echo "⚠️  使用系统 Python"
else
    echo "❌ 未找到 Python"
    read -p "按回车键退出..."
    exit 1
fi

# 启动服务信息
echo ""
echo "🌐 服务启动中..."
echo "📍 访问地址: http://localhost:8001"
echo "📍 管理后台: http://localhost:8001/admin"
echo ""
echo "按 Ctrl+C 停止服务"
echo "================================"
echo ""

# 1. 后台构建前端界面 (与后端并行)
if [ -d "web" ]; then
    echo "🏗️  后台构建前端界面..."
    (
        set -e
        cd web
        if [ ! -x "node_modules/.bin/vite" ]; then
            echo "[前端] 依赖未就绪，尝试安装..."
            npm install
        fi
        npm run build:dist -- --emptyOutDir 2>&1 | while read line; do echo "[前端] $line"; done
        echo ""
        echo "✅ 前端构建完成！刷新浏览器即可看到最新界面"
        echo ""
    )
fi

# 2. 启动后端服务 (前台运行)
python3 main.py

read -p "按回车键退出..."
