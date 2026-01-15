#!/bin/bash

# 停止 Grok2API 服务
# 可以放到任意位置

echo "🛑 停止 Grok2API 服务..."

pkill -f "python.*main.py" 2>/dev/null
pkill -f "uvicorn.*main:app" 2>/dev/null

echo "✅ 完成"
sleep 1
